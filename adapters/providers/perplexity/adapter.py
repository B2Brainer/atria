"""PerplexityProviderAdapter — implements AIProviderPort against Perplexity's Orchestrator API.

Public contract (matching the existing OpenAI adapter's convention):
``execute()``. Perplexity's Orchestrator API is an OpenAI-compatible
chat-completions wire shape (stateless, non-grounded by construction — it
rejects ``web_search_options`` with HTTP 400), so request building, HTTPS
enforcement, HTTP send/error handling, and response parsing are reused
verbatim from ``adapters/providers/_openai_compatible.py``.

The one Perplexity-specific behavior is pricing: OpenAI's API returns no
pricing data at all (the OpenAI adapter hardcodes a static table), but
Perplexity's live, authenticated model catalog already returns per-model,
tier-aware pricing — so this adapter derives ``ExecutionMetrics.cost`` from
the injected ``PerplexityCatalogClient`` instead of a hardcoded table, never
fabricating metrics when usage or pricing is unavailable (matching the
OpenAI adapter's existing "never fabricate" rule exactly).

A 402 (model above the account's usage tier), 403 (blocked by the account's
data-retention settings), or 404 (unknown model id) response is reported as
"model unavailable to this account" — Atria never silently substitutes a
different model for one it cannot reach.
"""

from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal

import httpx
from core.interaction.models import (
    CostInfo,
    ExecutionMetrics,
    InteractionRequest,
    InteractionResult,
    ProviderConfiguration,
)
from core.ports.credentials import CredentialPort
from core.ports.provider import AIProviderPort

from adapters.providers._openai_compatible import (
    InsecureEndpointError,
    ProviderResponseError,
    build_chat_completion_request,
    is_valid_token_count,
    parse_chat_completion_response,
    require_https_or_loopback,
    send_request,
)
from adapters.providers._openai_compatible import validate_credential as _validate_credential
from adapters.providers.perplexity.catalog import PerplexityCatalogClient

__all__ = [
    "PerplexityProviderAdapter",
    "InsecureEndpointError",
    "ProviderResponseError",
    "DEFAULT_TIMEOUT",
    "DEFAULT_VALIDATION_MODEL_ID",
]

DEFAULT_TIMEOUT = 30.0

# A fixed, minimal-cost model id used only to probe whether a stored secret is
# accepted (Settings Refinement expansion) — not sourced from the live
# catalog, since validating that catalog call itself requires the very
# credential being validated.
DEFAULT_VALIDATION_MODEL_ID = "sonar"

# A model above the configured account's usage tier (402), blocked by the
# account's data-retention settings (403), or simply unknown/unavailable
# (404) are all, from Atria's perspective, the same caller-facing outcome:
# the requested model cannot be reached right now, and Atria must not
# silently substitute another one.
_MODEL_UNAVAILABLE_STATUSES = frozenset({402, 403, 404})

# Perplexity's own 403 means "blocked by the account's data-retention
# settings" (see _MODEL_UNAVAILABLE_STATUSES above), not "the credential was
# rejected" — unlike _openai_compatible.py's default auth-rejection set,
# which includes 403. Using that default here would mark a perfectly valid
# Perplexity credential invalid on an ordinary model-availability block, both
# during a live interaction (core/interaction/operations.py's opportunistic
# capture) and during Settings' Save/Replace validation. Only a genuine 401
# is treated as an auth rejection for this provider.
_AUTH_REJECTION_STATUSES = frozenset({401})


class PerplexityProviderAdapter(AIProviderPort):
    def __init__(
        self,
        providers: Mapping[str, ProviderConfiguration],
        credentials: CredentialPort,
        catalog: PerplexityCatalogClient,
        timeout: float = DEFAULT_TIMEOUT,
        client: httpx.Client | None = None,
    ) -> None:
        self._providers = providers
        self._credentials = credentials
        self._catalog = catalog
        self._timeout = timeout
        # TLS certificate validation is httpx's default (verify=True) and is
        # never disabled here, matching the OpenAI adapter's own guarantee.
        self._client = client if client is not None else httpx.Client()

    def execute(self, request: InteractionRequest) -> InteractionResult:
        try:
            configuration = self._providers[request.provider_id]
        except KeyError:
            raise KeyError(
                f"no ProviderConfiguration registered for {request.provider_id!r}"
            ) from None

        require_https_or_loopback(configuration.endpoint, request.provider_id)
        secret = self._credentials.get(configuration.credential_reference)

        prepared = build_chat_completion_request(
            self._client, configuration.endpoint, secret, request, self._timeout
        )
        response = send_request(
            self._client,
            prepared,
            build_error_message=self._build_error_message,
            auth_rejection_statuses=_AUTH_REJECTION_STATUSES,
        )
        payload, output = parse_chat_completion_response(response)
        metrics = self._derive_metrics(payload, response, request.model_id)
        return InteractionResult(output=output, status="success", metrics=metrics)

    def validate_credential(self, secret: str) -> bool:
        configuration = self._providers["perplexity"]
        require_https_or_loopback(configuration.endpoint, "perplexity")
        return _validate_credential(
            self._client,
            configuration.endpoint,
            secret,
            DEFAULT_VALIDATION_MODEL_ID,
            self._timeout,
            auth_rejection_statuses=_AUTH_REJECTION_STATUSES,
        )

    @staticmethod
    def _build_error_message(response: httpx.Response) -> str:
        if response.status_code in _MODEL_UNAVAILABLE_STATUSES:
            return (
                "model is unavailable to the configured Perplexity account "
                f"(HTTP {response.status_code})"
            )
        return f"provider returned HTTP {response.status_code}"

    def _derive_metrics(
        self, payload: dict, response: httpx.Response, model_id: str
    ) -> ExecutionMetrics | None:
        usage = payload.get("usage")
        if usage is None:
            # No usage data at all: cost cannot be derived, so metrics as a
            # whole are left absent rather than reporting a partial/
            # fabricated ExecutionMetrics.
            return None

        # Usage SHAPE is validated independently of pricing availability
        # (below): malformed usage data must raise regardless of whether the
        # catalog happens to have a price for this model — a missing or
        # unreachable catalog is "no price available," never a license to
        # skip validating what the provider actually sent.
        error: ProviderResponseError | None = None
        input_tokens = output_tokens = None
        try:
            input_tokens = usage["prompt_tokens"]
            output_tokens = usage["completion_tokens"]
        except (KeyError, TypeError) as exc:
            # TypeError also covers a non-dict `usage` (unsubscriptable).
            error = ProviderResponseError(
                f"provider response usage data could not be parsed: {exc}"
            )
        if error is None and not (
            is_valid_token_count(input_tokens) and is_valid_token_count(output_tokens)
        ):
            # A non-dict/missing-key usage is caught above; a token count
            # present but of the WRONG TYPE (e.g. a string, or a bool — see
            # is_valid_token_count) would otherwise pass this far unnoticed,
            # since nothing yet attempted to use it as a number — and the
            # only place that previously did (the Decimal arithmetic below)
            # is itself skipped whenever pricing is unavailable, which would
            # let a malformed value through silently.
            error = ProviderResponseError(
                "provider response usage data could not be parsed: "
                f"expected int token counts, got {type(input_tokens).__name__}/"
                f"{type(output_tokens).__name__}"
            )
        if error is not None:
            raise error

        reported_model_id = payload.get("model")
        if not isinstance(reported_model_id, str):
            reported_model_id = None

        # Never raises on a catalog failure: an unreachable catalog or a
        # model absent from it both mean "no price can be derived right
        # now" — identical treatment to the OpenAI adapter's own
        # pricing-table-miss case. Tokens/duration already observed are
        # still returned, with cost left unknown rather than fabricated.
        pricing = self._catalog.pricing_for(model_id)
        cost = None
        if pricing is not None:
            input_price, output_price = pricing
            amount = (input_tokens * input_price + output_tokens * output_price) / Decimal(
                1_000_000
            )
            cost = CostInfo(
                amount=amount,
                source="perplexity_catalog",
                input_price_per_million=input_price,
                output_price_per_million=output_price,
            )

        return ExecutionMetrics(
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            duration=response.extensions["atria_duration"],
            cost=cost,
            requested_model_id=model_id,
            reported_model_id=reported_model_id,
        )
