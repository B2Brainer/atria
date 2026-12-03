"""Shared OpenAI-compatible chat-completions wire logic.

Extracted from the original ``AIProviderAdapter`` (Increment 4) so a second
OpenAI-compatible provider (Perplexity's Orchestrator API) can reuse the same
request-building, HTTPS enforcement, HTTP send/error handling, and response
parsing without duplicating it (Expansion 05 Expected Behavior 1). Pricing/
metrics derivation is deliberately NOT here: each adapter sources pricing
differently (a hardcoded table for OpenAI, a live catalog for Perplexity), so
each adapter keeps its own ``_derive_metrics``.

This module is internal to ``adapters/providers/`` — it is not a port and
carries no public contract of its own.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from urllib.parse import urlsplit

import httpx
from core.interaction.models import InteractionRequest
from core.ports.provider import ProviderAuthenticationError

# A production ProviderConfiguration.endpoint must be HTTPS; a bare local
# loopback host is the one universal, well-known exception (no real external
# AI provider is ever reachable at these hosts), so it needs no configurable
# flag — nothing a caller could misuse against a real endpoint.
_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


class InsecureEndpointError(ValueError):
    """Raised when a ProviderConfiguration's endpoint is not HTTPS.

    Every adapter using this module authenticates with a Bearer credential;
    sending it to a non-HTTPS endpoint would transmit it in plaintext.
    """


class ProviderResponseError(RuntimeError):
    """Raised when a provider's HTTP response cannot be parsed into an InteractionResult.

    The message is deliberately redacted of the raw response body: a
    provider's error text can itself carry credential-derived content (e.g.
    OpenAI's own auth-failure responses echo a redacted key fragment, such as
    "Incorrect API key provided: sk-...1234"), and this message is what a
    caller's default exception logging would surface verbatim. The raw body
    is still available, for deliberate inspection only, via ``response_body``.
    """

    def __init__(
        self, message: str, *, response_body: str | None = None, status_code: int | None = None
    ) -> None:
        super().__init__(message)
        self.response_body = response_body
        self.status_code = status_code


class ProviderAuthRejectedError(ProviderResponseError, ProviderAuthenticationError):
    """A ProviderResponseError raised specifically for an auth-shaped (401/403) rejection.

    Still a ProviderResponseError (existing callers/tests that catch that
    type are unaffected) and also a ProviderAuthenticationError (the
    port-level signal core/ code reacts to) — raised only when the
    provider's response status indicates the credential itself was
    rejected, never for an unrelated 4xx/5xx.
    """


def require_https_or_loopback(endpoint: str, provider_id: str) -> None:
    # The Bearer credential would otherwise go out in plaintext. The one
    # exemption is a local loopback host — no real external AI provider is
    # ever reachable there, so it's exempt by what it IS, not by a
    # configurable flag a production call site could misuse.
    parsed = urlsplit(endpoint)
    if parsed.scheme == "https":
        return
    if parsed.scheme == "http" and parsed.hostname in _LOOPBACK_HOSTS:
        return
    raise InsecureEndpointError(
        f"ProviderConfiguration.endpoint for {provider_id!r} is not HTTPS "
        f"(and not a local loopback host): {endpoint!r}"
    )


def build_messages(request: InteractionRequest) -> list[dict]:
    # One prior-interaction pair per request.history entry (in sequence
    # order, since InteractionRecordManagement.list_by_cycle() already
    # returns records sequence-ordered), followed by exactly one message for
    # the current input. For a Clean Interaction (history empty) this is a
    # single-message body.
    messages: list[dict] = []
    for turn in request.history:
        messages.append({"role": "user", "content": turn.input})
        messages.append({"role": "assistant", "content": turn.output})
    messages.append({"role": "user", "content": request.input})
    return messages


def build_chat_completion_request(
    client: httpx.Client,
    endpoint: str,
    secret: str,
    request: InteractionRequest,
    timeout: float,
) -> httpx.Request:
    messages = build_messages(request)

    # request.parameters is spread FIRST: model/messages are the adapter's
    # own, and must not be overridable by caller-supplied parameters.
    body = {
        **request.parameters,
        "model": request.model_id,
        "messages": messages,
    }
    headers = {"Authorization": f"Bearer {secret}"}

    return client.build_request("POST", endpoint, json=body, headers=headers, timeout=timeout)


# The default: 401/403 means "the credential was rejected" for a provider
# with no other, competing meaning for 403. Perplexity overrides this (see
# perplexity_adapter.py) because its own API already uses 403 for an
# unrelated, non-auth reason (a model-tier/data-retention block) — treating
# it as an auth rejection there would mark a perfectly valid credential
# invalid on an ordinary "this model isn't available to your account" error.
_DEFAULT_AUTH_REJECTION_STATUSES = frozenset({401, 403})


def send_request(
    client: httpx.Client,
    prepared_request: httpx.Request,
    *,
    build_error_message: Callable[[httpx.Response], str] | None = None,
    auth_rejection_statuses: frozenset[int] = _DEFAULT_AUTH_REJECTION_STATUSES,
) -> httpx.Response:
    start = time.monotonic()
    error: ProviderResponseError | None = None
    try:
        response = client.send(prepared_request)
    except httpx.HTTPError as exc:
        # Built and raised OUTSIDE this except block (below): httpx sets
        # `.request` (headers included) on its own exceptions, so chaining
        # `exc` here (implicitly, via __context__, or via `from exc`) would
        # carry the Bearer credential as this exception's __cause__/__context__
        # — reachable by anything that introspects the exception chain, not
        # just its message.
        error = ProviderResponseError(f"provider request failed: {exc}")
    if error is not None:
        raise error
    duration = time.monotonic() - start

    if not response.is_success:
        message = (
            build_error_message(response)
            if build_error_message is not None
            else f"provider returned HTTP {response.status_code}"
        )
        error_cls = (
            ProviderAuthRejectedError
            if response.status_code in auth_rejection_statuses
            else ProviderResponseError
        )
        raise error_cls(message, response_body=response.text, status_code=response.status_code)

    # Stashed on the response for the caller's own metrics derivation; httpx.
    # Response allows arbitrary attribute assignment and this keeps the
    # duration measurement colocated with the call it measures.
    response.extensions["atria_duration"] = duration
    return response


def is_valid_token_count(value: object) -> bool:
    # bool is an int subclass in Python (isinstance(True, int) is True), so a
    # plain `isinstance(value, int)` check silently accepts a boolean token
    # count as if it were a real one — excluded explicitly here rather than
    # left to each call site to remember.
    return isinstance(value, int) and not isinstance(value, bool)


def parse_chat_completion_response(response: httpx.Response) -> tuple[dict, str]:
    # error/payload/output set inside the except/try below, then
    # raised/used AFTER it: a json.JSONDecodeError's .doc (or a
    # UnicodeDecodeError's .object) carries the full raw response body, so
    # chaining the original exception here (implicitly or via `from exc`)
    # would put that body on this exception's __cause__/__context__, not just
    # a safe message.
    error: ProviderResponseError | None = None
    payload = output = None
    try:
        payload = response.json()
        output = payload["choices"][0]["message"]["content"]
        if not isinstance(output, str):
            raise TypeError(f"expected a string message content, got {type(output).__name__}")
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        error = ProviderResponseError(f"provider response could not be parsed: {exc}")
    if error is not None:
        raise error

    return payload, output


def validate_credential(
    client: httpx.Client,
    endpoint: str,
    secret: str,
    model_id: str,
    timeout: float,
    *,
    auth_rejection_statuses: frozenset[int] = _DEFAULT_AUTH_REJECTION_STATUSES,
) -> bool:
    """Performs a minimal provider call to confirm `secret` is accepted.

    Returns True when the provider accepts it, False when it is rejected
    with an auth-shaped response (per `auth_rejection_statuses`, 401/403 by
    default). Any other failure (a network error, a 5xx, a malformed
    response, or an unrelated 4xx such as a model-availability block)
    propagates as ProviderResponseError — the caller must leave any prior
    validation outcome unchanged rather than infer invalidity from an
    inconclusive signal (Settings Refinement Expected Behavior 6).
    """
    body = {"model": model_id, "messages": [{"role": "user", "content": "ping"}], "max_tokens": 1}
    headers = {"Authorization": f"Bearer {secret}"}
    prepared = client.build_request("POST", endpoint, json=body, headers=headers, timeout=timeout)
    try:
        send_request(client, prepared, auth_rejection_statuses=auth_rejection_statuses)
    except ProviderAuthRejectedError:
        return False
    return True
