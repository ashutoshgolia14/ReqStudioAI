"""Req Man context read contract and authoritative ContextSource adapter."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Protocol
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.agents.context.models import (
    ContextItem,
    ContextSourceRequest,
    ContextSourceResult,
    ExecutionAuthorization,
    canonical_json,
)


class ReqManContextError(RuntimeError):
    """Base class for sanitized Req Man context retrieval failures."""


class RequirementNotFound(ReqManContextError):
    """Requirement does not exist in the authorized project."""


class RequirementAccessDenied(ReqManContextError):
    """Requirement is outside the caller's authorized project scope."""


class RequirementRevisionNotFound(ReqManContextError):
    """Requested revision cannot be resolved or accessed."""


class RequirementReferenceAmbiguous(ReqManContextError):
    """Human-readable requirement identifier is ambiguous."""


class ReqManUnavailable(ReqManContextError):
    """Req Man application service is unavailable."""


class ReqManContractViolation(ReqManContextError):
    """Req Man returned data inconsistent with the agreed contract."""


class ReqManRecord(BaseModel):
    """Read-only projection returned by the Req Man application service."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    requirement_id: UUID
    primary_identifier: str = Field(min_length=1, max_length=200)
    organization_id: UUID
    project_id: UUID
    requirement_type: str = Field(min_length=1, max_length=100)
    source_type: str = Field(min_length=1, max_length=100)
    engineering_level: str = Field(min_length=1, max_length=100)
    text: str = Field(min_length=1)
    derived: bool
    terminal: bool
    injection_level: str | None = None
    lifecycle_state: str = Field(min_length=1, max_length=100)
    rationale: str | None = None
    verification_criteria: str | None = None
    verification_method: str | None = None
    verification_status: str | None = None
    quality_review_status: str | None = None
    extension_attributes: dict[str, Any] = Field(default_factory=dict)
    revision_id: UUID | None = None
    revision_number: str | None = None
    revision_state: str | None = None
    content_etag: str | None = None
    updated_at: datetime
    related_opl_references: tuple[dict[str, Any], ...] = ()


class ReqManContextReader(Protocol):
    """Req Man-owned application-service port; never a database repository."""

    def read_requirement_context(
        self,
        *,
        organization_id: UUID,
        project_id: UUID,
        subject: str,
        requirement_ref: str,
        revision_ref: str | None,
        revision_selection: str,
        include_opl_references: bool,
    ) -> ReqManRecord:
        """Resolve and authorize a requirement, returning one coherent content view."""
        ...


class ReqManContextSource:
    """Maps an authorized Req Man read into the shared Context Manager contract."""

    source_id = "reqman"
    contract_version = "1.0"

    def __init__(
        self,
        reader: ReqManContextReader,
        *,
        revision_selection: str = "current_working",
        include_opl_references: bool = True,
    ) -> None:
        if revision_selection != "current_working":
            raise ValueError("revision_selection must be 'current_working'")
        self._reader = reader
        self._revision_selection = revision_selection
        self._include_opl_references = include_opl_references

    def retrieve(
        self,
        request: ContextSourceRequest,
        authorization: ExecutionAuthorization,
    ) -> ContextSourceResult:
        if request.scope != "requirement":
            raise ReqManContractViolation("Req Man provider currently supports requirement scope only")
        if (request.organization_id, request.project_id) != (
            authorization.organization_id,
            authorization.project_id,
        ):
            raise ReqManContractViolation("context request scope differs from trusted authorization")

        revision_ref = request.query.get("revision_ref")
        if revision_ref is not None and not isinstance(revision_ref, str):
            raise ReqManContractViolation("revision_ref must be a string")
        if revision_ref is not None:
            # Explicit revisions override the default policy; Req Man must not silently substitute.
            selection = "explicit"
        else:
            selection = self._revision_selection

        try:
            record = self._reader.read_requirement_context(
                organization_id=authorization.organization_id,
                project_id=authorization.project_id,
                subject=authorization.subject,
                requirement_ref=request.requirement_id,
                revision_ref=revision_ref,
                revision_selection=selection,
                include_opl_references=self._include_opl_references,
            )
        except ReqManContextError:
            raise
        except Exception as exc:  # noqa: BLE001 - sanitize implementation/provider failures
            raise ReqManUnavailable("Req Man context service is unavailable") from exc

        if (record.organization_id, record.project_id) != (
            authorization.organization_id,
            authorization.project_id,
        ):
            raise ReqManContractViolation("Req Man returned a record outside the authorized project")
        if revision_ref is not None and record.revision_id is not None:
            if str(record.revision_id) != revision_ref:
                raise ReqManContractViolation("Req Man substituted a different requirement revision")
        if revision_ref is not None and record.revision_id is None:
            raise ReqManContractViolation("Req Man did not identify the explicitly requested revision")

        payload = {
            "schema_version": "1.0",
            "requirement": {
                "id": str(record.requirement_id),
                "identifier": record.primary_identifier,
                "type": record.requirement_type,
                "source_type": record.source_type,
                "engineering_level": record.engineering_level,
                "text": record.text,
                "derived": record.derived,
                "terminal": record.terminal,
                "injection_level": record.injection_level,
                "lifecycle_state": record.lifecycle_state,
                "rationale": record.rationale,
                "verification": {
                    "criteria": record.verification_criteria,
                    "method": record.verification_method,
                    "status": record.verification_status,
                },
                "quality_review_status": record.quality_review_status,
                "extension_attributes": record.extension_attributes,
            },
            "revision": {
                "id": str(record.revision_id) if record.revision_id else None,
                "number": record.revision_number,
                "state": record.revision_state,
                "content_etag": record.content_etag,
                "selection": selection,
            },
            "related_opl_references": list(record.related_opl_references)
            if self._include_opl_references else [],
        }
        # Validate the complete projection before it enters an immutable snapshot.
        canonical_json(payload)
        item = ContextItem(
            source_id=self.source_id,
            artifact_id=str(record.requirement_id),
            artifact_type="reqman.requirement",
            revision=str(record.revision_id) if record.revision_id else None,
            content=payload,
            retrieved_at=datetime.now(timezone.utc),
        )
        revision_evidence = (
            {"revision_id": str(record.revision_id)}
            if record.revision_id
            else {"revision_id": None, "revision_absence_reason": "working_content_has_no_immutable_revision"}
        )
        provenance = ({
            "requested_reference": request.requirement_id,
            "resolved_identifier": record.primary_identifier,
            "resolution": "reqman_application_service",
            "organization_id": str(record.organization_id),
            "project_id": str(record.project_id),
            "updated_at": record.updated_at.isoformat(),
            "content_etag": record.content_etag,
            "revision_selection": selection,
            **revision_evidence,
        },)
        return ContextSourceResult(items=(item,), source_version=self.contract_version,
                                   provenance=provenance)
