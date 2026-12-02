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

    def __init__(self, message: str, *, response_body: str | None = None) -> None:
        super().__init__(message)
        self.response_body = response_body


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


def send_request(
    client: httpx.Client,
    prepared_request: httpx.Request,
    *,
    build_error_message: Callable[[httpx.Response], str] | None = None,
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
        raise ProviderResponseError(message, response_body=response.text)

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
