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
    parse_chat_completion_response,
    require_https_or_loopback,
    send_request,
)
from adapters.providers.perplexity_catalog import PerplexityCatalogClient

__all__ = [
    "PerplexityProviderAdapter",
    "InsecureEndpointError",
    "ProviderResponseError",
    "DEFAULT_TIMEOUT",
]

DEFAULT_TIMEOUT = 30.0

# A model above the configured account's usage tier (402), blocked by the
# account's data-retention settings (403), or simply unknown/unavailable
# (404) are all, from Atria's perspective, the same caller-facing outcome:
# the requested model cannot be reached right now, and Atria must not
# silently substitute another one.
_MODEL_UNAVAILABLE_STATUSES = frozenset({402, 403, 404})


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
            self._client, prepared, build_error_message=self._build_error_message
        )
        payload, output = parse_chat_completion_response(response)
        metrics = self._derive_metrics(payload, response, request.model_id)
        return InteractionResult(output=output, status="success", metrics=metrics)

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
        if error is None and (
            not isinstance(input_tokens, int) or not isinstance(output_tokens, int)
        ):
            # A non-dict/missing-key usage is caught above; a token count
            # present but of the WRONG TYPE (e.g. a string) would otherwise
            # pass this far unnoticed, since nothing yet attempted to use it
            # as a number — and the only place that previously did (the
            # Decimal arithmetic below) is itself skipped whenever pricing is
            # unavailable, which would let a malformed value through
            # silently. isinstance, not bool(), is used because bool is an
            # int subclass in Python and a true/false token count would be
            # just as malformed.
            error = ProviderResponseError(
                "provider response usage data could not be parsed: "
                f"expected int token counts, got {type(input_tokens).__name__}/"
                f"{type(output_tokens).__name__}"
            )
        if error is not None:
            raise error

        # Never raises on a catalog failure: an unreachable catalog or a
        # model absent from it both mean "no price can be derived right
        # now" — identical treatment to the OpenAI adapter's own
        # pricing-table-miss case.
        pricing = self._catalog.pricing_for(model_id)
        if pricing is None:
            return None

        input_price, output_price = pricing
        cost = (input_tokens * input_price + output_tokens * output_price) / Decimal(1_000_000)

        return ExecutionMetrics(
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            duration=response.extensions["atria_duration"],
            cost=cost,
        )
