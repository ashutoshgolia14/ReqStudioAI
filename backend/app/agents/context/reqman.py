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
    resolved_reference: str | None = Field(default=None, max_length=200)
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

    def read_related_requirement_context(
        self, *, organization_id: UUID, project_id: UUID, subject: str,
        requirement_ref: str, direction: str, relationship_types: list[str],
        limit: int,
    ) -> tuple[list[ReqManRecord], list[dict[str, Any]]]:
        """Return bounded, authorized one-hop requirements and relationship evidence."""
        ...


class ReqManContextSource:
    """Maps an authorized Req Man read into the shared Context Manager contract."""

    source_id = "reqman"
    contract_version = "1.0"
    supported_scopes = frozenset({"requirement"})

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
        try:
            requested_requirement_uuid = UUID(request.requirement_id)
        except (ValueError, TypeError):
            requested_requirement_uuid = None
        if requested_requirement_uuid is not None and record.requirement_id != requested_requirement_uuid:
            raise ReqManContractViolation("Req Man returned a different requirement identity")
        if requested_requirement_uuid is None and (record.resolved_reference or record.primary_identifier) != request.requirement_id:
            raise ReqManContractViolation("Req Man returned a different requirement identifier or did not resolve the requested alias")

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


class SqlAlchemyReqManContextReader:
    """Concrete Req Man application-service read port backed by Req Man-owned models."""

    def __init__(self, db):
        self._db = db

    def read_requirement_context(
        self, *, organization_id: UUID, project_id: UUID, subject: str,
        requirement_ref: str, revision_ref: str | None, revision_selection: str,
        include_opl_references: bool,
    ) -> ReqManRecord:
        from sqlalchemy import or_, select
        from app.models import (
            OrganizationMembership, Project, ProjectMembership, ReqManOPL,
            ReqManRequirement, ReqManRequirementIdentifier, ReqManRequirementRevision,
        )

        project = self._db.scalar(select(Project).where(
            Project.id == project_id, Project.organization_id == organization_id
        ))
        org_role = self._db.scalar(select(OrganizationMembership.role).where(
            OrganizationMembership.organization_id == organization_id,
            OrganizationMembership.user_subject == subject,
        ))
        project_role = self._db.scalar(select(ProjectMembership.role).where(
            ProjectMembership.project_id == project_id,
            ProjectMembership.user_subject == subject,
        ))
        if project is None or org_role is None or (org_role not in {"owner", "admin"} and project_role is None):
            raise RequirementAccessDenied("Requirement is not available in the authorized project")

        # Join against the project tenant as well as filtering the requirement row.
        # This prevents a malformed/mismatched requirement.organization_id value
        # from making a record visible across tenant boundaries.
        query = select(ReqManRequirement).join(
            Project, Project.id == ReqManRequirement.project_id
        ).where(
            Project.organization_id == organization_id,
            ReqManRequirement.organization_id == organization_id,
            ReqManRequirement.project_id == project_id,
        )
        try:
            requirement_uuid = UUID(requirement_ref)
        except (ValueError, TypeError):
            requirement_uuid = None
        if requirement_uuid is not None:
            query = query.where(ReqManRequirement.id == requirement_uuid)
        else:
            query = query.outerjoin(
                ReqManRequirementIdentifier,
                ReqManRequirementIdentifier.requirement_id == ReqManRequirement.id,
            ).where(
                or_(
                    ReqManRequirementIdentifier.identifier == requirement_ref,
                    ReqManRequirement.primary_identifier == requirement_ref,
                )
            )
        requirement = self._db.scalar(query)
        if requirement is None:
            raise RequirementNotFound("Requirement was not found in the authorized project")

        revision = None
        if revision_ref is not None:
            try:
                revision_uuid = UUID(revision_ref)
            except (ValueError, TypeError) as exc:
                raise RequirementRevisionNotFound("Requested requirement revision was not found") from exc
            revision = self._db.scalar(select(ReqManRequirementRevision).where(
                ReqManRequirementRevision.id == revision_uuid,
                ReqManRequirementRevision.requirement_id == requirement.id,
            ))
            if revision is None:
                raise RequirementRevisionNotFound("Requested requirement revision was not found")
            content = revision.content_snapshot
            required_fields = {
                "requirement_type", "source_type", "engineering_level", "text",
                "derived", "terminal", "lifecycle_state",
            }
            if not isinstance(content, dict) or not required_fields.issubset(content):
                raise ReqManContractViolation("Req Man revision snapshot is incomplete or malformed")
        elif revision_selection == "current_working":
            content = {
                "requirement_type": requirement.requirement_type,
                "source_type": requirement.source_type,
                "engineering_level": requirement.engineering_level,
                "text": requirement.text,
                "derived": requirement.derived,
                "terminal": requirement.terminal,
                "injection_level": requirement.injection_level,
                "lifecycle_state": requirement.lifecycle_state,
                "rationale": requirement.rationale,
                "verification_criteria": requirement.verification_criteria,
                "verification_method": requirement.verification_method,
                "verification_status": requirement.verification_status,
                "quality_review_status": requirement.quality_review_status,
                "extension_attributes": requirement.extension_attributes or {},
            }
        else:
            raise ReqManContractViolation("Unsupported requirement revision selection")

        opl_rows = []
        if include_opl_references:
            opl_rows = self._db.scalars(select(ReqManOPL).where(
                ReqManOPL.organization_id == organization_id,
                ReqManOPL.project_id == project_id,
                ReqManOPL.origin_requirement_id == requirement.id,
            ).order_by(ReqManOPL.created_at, ReqManOPL.id).limit(100)).all()

        return ReqManRecord(
            requirement_id=requirement.id,
            primary_identifier=requirement.primary_identifier,
            resolved_reference=requirement_ref,
            organization_id=requirement.organization_id,
            project_id=requirement.project_id,
            requirement_type=content["requirement_type"],
            source_type=content["source_type"],
            engineering_level=content["engineering_level"],
            text=content["text"],
            derived=content["derived"],
            terminal=content["terminal"],
            injection_level=content.get("injection_level"),
            lifecycle_state=content["lifecycle_state"],
            rationale=content.get("rationale"),
            verification_criteria=content.get("verification_criteria"),
            verification_method=content.get("verification_method"),
            verification_status=content.get("verification_status"),
            quality_review_status=content.get("quality_review_status"),
            extension_attributes=content.get("extension_attributes", {}),
            revision_id=revision.id if revision else None,
            revision_number=revision.revision_number if revision else None,
            revision_state=revision.revision_state if revision else None,
            content_etag=f'"{requirement.version}"' if revision is None else str(revision.id),
            updated_at=requirement.updated_at,
            related_opl_references=tuple({
                "opl_id": str(opl.id), "title": opl.title, "question": opl.question,
                "category": opl.category, "priority": opl.priority, "state": opl.state,
                "responsible_subject": opl.responsible_subject,
                "due_at": opl.due_at.isoformat() if opl.due_at else None,
                "resolution": opl.resolution,
                "resolving_requirement_id": str(opl.resolving_requirement_id)
                if opl.resolving_requirement_id else None,
                "version": opl.version,
            } for opl in opl_rows),
        )


    def read_related_requirement_context(
        self, *, organization_id: UUID,
        project_id: UUID, subject: str, requirement_ref: str,
        direction: str, relationship_types: list[str], limit: int,
    ):
        from sqlalchemy import or_, select
        from app.models import ReqManRequirementRelationship, ReqManRelationshipTypeRegistry
    
        if direction not in {"upstream", "downstream", "both"}:
            raise ReqManContractViolation("Unsupported related-requirement direction")
        if not 1 <= limit <= 1000:
            raise ReqManContractViolation("Related-requirement limit is outside supported bounds")
        root = self.read_requirement_context(
            organization_id=organization_id, project_id=project_id, subject=subject,
            requirement_ref=requirement_ref, revision_ref=None,
            revision_selection="current_working", include_opl_references=False,
        )
        root_id = root.requirement_id
        query = select(ReqManRequirementRelationship).where(
            ReqManRequirementRelationship.organization_id == organization_id,
            ReqManRequirementRelationship.project_id == project_id,
            ReqManRequirementRelationship.active.is_(True),
            or_(
                ReqManRequirementRelationship.source_requirement_id == root_id,
                ReqManRequirementRelationship.target_requirement_id == root_id,
            ),
        )
        registry = self._db.scalar(select(ReqManRelationshipTypeRegistry).where(
            ReqManRelationshipTypeRegistry.organization_id == organization_id,
            ReqManRelationshipTypeRegistry.project_id == project_id,
        ))
        if registry is None:
            raise ReqManContractViolation(
                "Requirement relationship registry is not configured for related context"
            )
        registered_types = {
            item["key"] for item in (registry.definitions or [])
            if isinstance(item, dict) and isinstance(item.get("key"), str)
        }
        if len(relationship_types) > 50 or len(set(relationship_types)) != len(relationship_types):
            raise ReqManContractViolation("Relationship type selection is invalid")
        unknown = set(relationship_types) - registered_types
        if unknown:
            raise ReqManContractViolation("Related context requested an unregistered relationship type")
        if relationship_types:
            query = query.where(
                ReqManRequirementRelationship.relationship_type.in_(relationship_types)
            )
        edges = self._db.scalars(query.order_by(
            ReqManRequirementRelationship.created_at,
            ReqManRequirementRelationship.id,
        ).limit(limit + 1)).all()
        if len(edges) > limit:
            raise ReqManContractViolation(
                "Related-requirement result exceeds the configured item limit"
            )
        neighbors: dict[UUID, list] = {}
        for edge in edges:
            neighbor_id = None
            if direction in {"both", "downstream"} and edge.source_requirement_id == root_id:
                neighbor_id = edge.target_requirement_id
            if direction in {"both", "upstream"} and edge.target_requirement_id == root_id:
                neighbor_id = edge.source_requirement_id
            if neighbor_id is not None:
                neighbors.setdefault(neighbor_id, []).append(edge)
        records = []
        provenance = []
        for neighbor_id in sorted(neighbors, key=str):
            record = self.read_requirement_context(
                organization_id=organization_id, project_id=project_id, subject=subject,
                requirement_ref=str(neighbor_id), revision_ref=None,
                revision_selection="current_working", include_opl_references=True,
            )
            records.append(record)
            provenance.extend({
                "relationship_id": edge.id,
                "source_requirement_id": edge.source_requirement_id,
                "target_requirement_id": edge.target_requirement_id,
                "relationship_type": edge.relationship_type,
                "registry_version": edge.registry_version,
                "source_revision_id": edge.source_revision_id,
                "target_revision_id": edge.target_revision_id,
            } for edge in neighbors[neighbor_id])
        return records, provenance

class ReqManRelatedContextSource:
    """One-hop related requirement and attached OPL context from Req Man."""

    source_id = "reqman_related"
    contract_version = "1.0"
    supported_scopes = frozenset({"related_requirements"})

    def __init__(self, reader: SqlAlchemyReqManContextReader):
        self._reader = reader

    def retrieve(
        self, request: ContextSourceRequest,
        authorization: ExecutionAuthorization,
    ) -> ContextSourceResult:
        if request.scope != "related_requirements":
            raise ReqManContractViolation(
                "Related Req Man provider supports related_requirements scope only"
            )
        if (request.organization_id, request.project_id) != (
            authorization.organization_id, authorization.project_id
        ):
            raise ReqManContractViolation(
                "context request scope differs from trusted authorization"
            )
        if request.target_ref is not None:
            raise ReqManContractViolation(
                "Related-requirement context does not accept an arbitrary target reference"
            )
        if request.query.get("direction", "both") not in {"upstream", "downstream", "both"}:
            raise ReqManContractViolation("Unsupported related-requirement direction")
        relationship_types = request.query.get("relationship_types", [])
        if (not isinstance(relationship_types, list)
                or any(not isinstance(value, str) or not value for value in relationship_types)):
            raise ReqManContractViolation("Relationship type selection must be a list of non-empty strings")
        try:
            records, relationships = self._reader.read_related_requirement_context(
                organization_id=authorization.organization_id,
                project_id=authorization.project_id,
                subject=authorization.subject,
                requirement_ref=request.requirement_id,
                direction=request.query.get("direction", "both"),
                relationship_types=relationship_types,
                limit=request.limit,
            )
        except ReqManContextError:
            raise
        except Exception as exc:  # noqa: BLE001 - provider details are not model-visible
            raise ReqManUnavailable("Req Man related-requirement service is unavailable") from exc

        items = []
        for record in records:
            if (record.organization_id, record.project_id) != (
                authorization.organization_id, authorization.project_id
            ):
                raise ReqManContractViolation(
                    "Req Man returned a related requirement outside the authorized project"
                )
            content = {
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
                    "selection": "current_working",
                },
                "related_opl_references": list(record.related_opl_references),
            }
            canonical_json(content)
            items.append(ContextItem(
                source_id=self.source_id,
                artifact_id=str(record.requirement_id),
                artifact_type="reqman.related_requirement",
                revision=str(record.revision_id) if record.revision_id else None,
                content=content,
            ))
        provenance = tuple({
            "relationship_id": str(edge["relationship_id"]),
            "source_requirement_id": str(edge["source_requirement_id"]),
            "target_requirement_id": str(edge["target_requirement_id"]),
            "relationship_type": edge["relationship_type"],
            "registry_version": edge["registry_version"],
            "source_revision_id": (
                str(edge["source_revision_id"]) if edge["source_revision_id"] else None
            ),
            "target_revision_id": (
                str(edge["target_revision_id"]) if edge["target_revision_id"] else None
            ),
        } for edge in relationships)
        return ContextSourceResult(
            items=tuple(items), source_version=self.contract_version,
            provenance=provenance,
        )


def _read_related_requirement_context(
    self: SqlAlchemyReqManContextReader, *, organization_id: UUID,
    project_id: UUID, subject: str, requirement_ref: str,
    direction: str, relationship_types: list[str], limit: int,
):
    from sqlalchemy import or_, select
    from app.models import ReqManRequirementRelationship

    if not 1 <= limit <= 1000:
        raise ReqManContractViolation("Related-requirement limit is outside supported bounds")
    root = self.read_requirement_context(
        organization_id=organization_id, project_id=project_id, subject=subject,
        requirement_ref=requirement_ref, revision_ref=None,
        revision_selection="current_working", include_opl_references=False,
    )
    root_id = root.requirement_id
    query = select(ReqManRequirementRelationship).where(
        ReqManRequirementRelationship.organization_id == organization_id,
        ReqManRequirementRelationship.project_id == project_id,
        ReqManRequirementRelationship.active.is_(True),
        or_(
            ReqManRequirementRelationship.source_requirement_id == root_id,
            ReqManRequirementRelationship.target_requirement_id == root_id,
        ),
    )
    if relationship_types:
        if len(relationship_types) > 50 or len(set(relationship_types)) != len(relationship_types):
            raise ReqManContractViolation("Relationship type selection is invalid")
        query = query.where(
            ReqManRequirementRelationship.relationship_type.in_(relationship_types)
        )
    edges = self._db.scalars(query.order_by(
        ReqManRequirementRelationship.created_at,
        ReqManRequirementRelationship.id,
    ).limit(limit + 1)).all()
    if len(edges) > limit:
        raise ReqManContractViolation(
            "Related-requirement result exceeds the configured item limit"
        )
    neighbors: dict[UUID, list] = {}
    for edge in edges:
        neighbor_id = None
        if direction in {"both", "downstream"} and edge.source_requirement_id == root_id:
            neighbor_id = edge.target_requirement_id
        if direction in {"both", "upstream"} and edge.target_requirement_id == root_id:
            neighbor_id = edge.source_requirement_id
        if neighbor_id is not None:
            neighbors.setdefault(neighbor_id, []).append(edge)
    records = []
    provenance = []
    for neighbor_id in sorted(neighbors, key=str):
        record = self.read_requirement_context(
            organization_id=organization_id, project_id=project_id, subject=subject,
            requirement_ref=str(neighbor_id), revision_ref=None,
            revision_selection="current_working", include_opl_references=True,
        )
        records.append(record)
        provenance.extend({
            "relationship_id": edge.id,
            "source_requirement_id": edge.source_requirement_id,
            "target_requirement_id": edge.target_requirement_id,
            "relationship_type": edge.relationship_type,
            "registry_version": edge.registry_version,
            "source_revision_id": edge.source_revision_id,
            "target_revision_id": edge.target_revision_id,
        } for edge in neighbors[neighbor_id])
    return records, provenance

