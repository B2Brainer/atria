"""AIProviderPort — the boundary between the application core and an AI model provider."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from core.interaction.models import InteractionRequest, InteractionResult


class AIProviderPort(ABC):
    @abstractmethod
    def execute(self, request: InteractionRequest) -> InteractionResult:
        raise NotImplementedError


class ProviderAuthenticationError(RuntimeError):
    """Raised by an AIProviderPort implementation when the provider rejects the credential.

    A port-level signal (not an adapter-specific exception) so core code —
    which must never import from adapters/ — can distinguish "the
    credential itself was rejected" from any other execute() failure without
    inspecting HTTP status codes or adapter-specific exception types itself.
    """
