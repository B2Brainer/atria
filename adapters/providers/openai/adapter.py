"""AIProviderAdapter — implements AIProviderPort against an external AI provider over HTTPS.

Public contract (per the Interfaces specification): ``execute()``.
``_prepare_provider_request()``, ``_send_request()``, and
``_normalize_response()`` are internal, invoked only from ``execute()``.

The authoritative documentation specifies no concrete third-party provider
API, so this increment settles on a single, fixed HTTP contract (Increment 4
Scope/Constraints) rather than a provider-agnostic abstraction: the OpenAI
Chat Completions wire shape (``POST {endpoint}`` with a ``{"model", "messages"}``
body, a ``{"choices": [{"message": {"content"}}], "usage"}`` response) — the
shape the acceptance-level test (criterion 13) exercises against the real
OpenAI API. ``ProviderConfiguration.endpoint`` is still fully configurable;
only the body/response shape is fixed to this one contract, not to an
OpenAI SDK.

OpenAI's response carries token counts but no monetary cost, so cost is
computed from ``PRICING_PER_MILLION_TOKENS`` (USD per 1,000,000 tokens),
keyed by the REQUESTED ``model_id`` — not the ``model`` OpenAI's response
echoes back, which is often a more specific, versioned string. A
``model_id`` absent from that table leaves ``ExecutionMetrics.cost`` as
``None`` (never ``Decimal("0")``); the tokens/duration already observed are
still returned.

Expansion 05 (Perplexity Integration) extracted this adapter's request-
building, HTTPS enforcement, HTTP send/error handling, and response-parsing
logic into ``_openai_compatible.py`` so a second OpenAI-compatible provider
(Perplexity's Orchestrator API) can reuse it without duplication. This
module's own ``execute()`` behavior, request/response shape, and
pricing-table-based metrics derivation are unchanged by that extraction.
``InsecureEndpointError``/``ProviderResponseError`` are re-exported here
(rather than only living in ``_openai_compatible``) so existing import sites
(e.g. this module's own test suite) continue to work unmodified.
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

__all__ = [
    "AIProviderAdapter",
    "InsecureEndpointError",
    "ProviderResponseError",
    "PRICING_PER_MILLION_TOKENS",
    "DEFAULT_TIMEOUT",
    "DEFAULT_VALIDATION_MODEL_ID",
]

DEFAULT_TIMEOUT = 30.0

# A fixed, minimal-cost model id used only to probe whether a stored secret is
# accepted (Settings Refinement expansion) — not a user-selectable model;
# unrelated to PRICING_PER_MILLION_TOKENS/AVAILABLE_MODELS.
DEFAULT_VALIDATION_MODEL_ID = "gpt-4o-mini"

# USD per 1,000,000 tokens. Public OpenAI pricing, recorded here only to
# derive ExecutionMetrics.cost from the token usage OpenAI's response
# actually reports; not an exhaustive or auto-updating price list.
PRICING_PER_MILLION_TOKENS: dict[str, tuple[Decimal, Decimal]] = {
    "gpt-4o-mini": (Decimal("0.15"), Decimal("0.60")),
}


class AIProviderAdapter(AIProviderPort):
    def __init__(
        self,
        providers: Mapping[str, ProviderConfiguration],
        credentials: CredentialPort,
        timeout: float = DEFAULT_TIMEOUT,
        client: httpx.Client | None = None,
    ) -> None:
        self._providers = providers
        self._credentials = credentials
        self._timeout = timeout
        # TLS certificate validation is httpx's default (verify=True) and is never
        # disabled here; an injected client (tests) carries its own transport but
        # still goes through this same, unmodified verification path.
        self._client = client if client is not None else httpx.Client()

    def execute(self, request: InteractionRequest) -> InteractionResult:
        prepared = self._prepare_provider_request(request)
        response = self._send_request(prepared)
        return self._normalize_response(response, request.model_id)

    def _prepare_provider_request(self, request: InteractionRequest) -> httpx.Request:
        try:
            configuration = self._providers[request.provider_id]
        except KeyError:
            raise KeyError(
                f"no ProviderConfiguration registered for {request.provider_id!r}"
            ) from None

        require_https_or_loopback(configuration.endpoint, request.provider_id)

        secret = self._credentials.get(configuration.credential_reference)

        return build_chat_completion_request(
            self._client, configuration.endpoint, secret, request, self._timeout
        )

    def _send_request(self, prepared_request: httpx.Request) -> httpx.Response:
        return send_request(self._client, prepared_request)

    def validate_credential(self, provider_id: str, secret: str) -> bool:
        try:
            configuration = self._providers[provider_id]
        except KeyError:
            raise KeyError(f"no ProviderConfiguration registered for {provider_id!r}") from None
        require_https_or_loopback(configuration.endpoint, provider_id)
        return _validate_credential(
            self._client, configuration.endpoint, secret, DEFAULT_VALIDATION_MODEL_ID, self._timeout
        )

    def _normalize_response(self, response: httpx.Response, model_id: str) -> InteractionResult:
        payload, output = parse_chat_completion_response(response)
        metrics = self._derive_metrics(payload, response, model_id)
        return InteractionResult(output=output, status="success", metrics=metrics)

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
        # (below): malformed usage data must raise regardless of whether
        # this model happens to have a pricing-table entry — a missing
        # entry is "no price available," never a license to skip validating
        # what the provider actually sent.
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

        # Priced by the model_id THIS request asked for, not payload["model"]:
        # OpenAI's response often echoes a more specific, versioned model
        # string (e.g. "gpt-4o-mini-2024-07-18") that would never match a
        # pricing-table entry keyed by the configured alias. reported_model_id
        # is recorded for observability only and never substituted here.
        pricing = PRICING_PER_MILLION_TOKENS.get(model_id)
        cost = None
        if pricing is not None:
            # A model this adapter has no pricing for: cost stays unknown,
            # but the tokens/duration already observed are never discarded.
            input_price, output_price = pricing
            amount = (input_tokens * input_price + output_tokens * output_price) / Decimal(
                1_000_000
            )
            cost = CostInfo(
                amount=amount,
                source="openai_static_table",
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
