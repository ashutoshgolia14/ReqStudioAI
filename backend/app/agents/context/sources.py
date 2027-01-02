"""Typed boundary to authoritative engineering context sources."""
from typing import Protocol
from app.agents.context.models import ContextSourceRequest, ContextSourceResult, ExecutionAuthorization

class ContextSource(Protocol):
    source_id: str
    def retrieve(self, request: ContextSourceRequest,
                 authorization: ExecutionAuthorization) -> ContextSourceResult:
        """Return only data visible within the trusted execution authorization."""
        ...
