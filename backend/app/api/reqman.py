"""Tenant- and project-scoped Req Man requirement APIs."""
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.authorization import require_project_role
from app.core.security import CurrentUser
from app.db import get_db
from app.reqman.schemas import (
    RequirementCreate, RequirementIdentifierOut, RequirementIdentifierPromotion,
    RequirementIdentifierPolicyOut, RequirementIdentifierPolicyUpsert,
    RequirementLifecyclePolicyOut, RequirementLifecyclePolicyUpsert,
    RequirementOut, RequirementRevisionCreate, RequirementRevisionOut, RequirementUpdate,
    RequirementReviewerAssignment, RequirementReviewDecisionCreate, RequirementObsoleteCommand,
    RequirementLifecycleEventOut, RequirementReviewDecisionOut,
    OPLPolicyUpsert, OPLPolicyOut, OPLCreate, OPLUpdate, OPLTransitionCommand,
    OPLDuplicateNominationCreate, OPLDuplicateDecisionCreate,
    OPLDuplicateCandidateOut, OPLDuplicateLinkOut,
    OPLOut, OPLEventOut, RelationshipRegistryUpsert, RelationshipCreate,
    RelationshipOut, RelationshipDeactivation, TraceabilityTraversalOut,
    TraceabilityTraversalRequest, TraceabilityMatrixRequest, TraceabilityMatrixOut,
    OrphanDetectionRequest, OrphanDetectionOut, ImpactAnalysisOut,
)
from app.reqman.service import (
    InvalidRevisionHistory, RequirementNotFoundError, RequirementVersionConflict,
    create_requirement, create_revision, get_requirement, list_identifiers, list_revisions,
    get_identifier_policy, get_lifecycle_policy, promote_requirement_identifier,
    set_identifier_policy, set_lifecycle_policy, update_requirement,
    assign_requirement_reviewer, submit_requirement_for_review, decide_requirement_review,
    obsolete_requirement, list_lifecycle_events, list_review_decisions,
    OPLNotFoundError, OPLVersionConflict, get_opl_policy, set_opl_policy,
    create_opl, get_opl, list_opls, update_opl, transition_opl, list_opl_events,
    nominate_opl_duplicate, decide_opl_duplicate,
    list_opl_duplicate_candidates, list_opl_duplicate_links, OPLDuplicateConflict,
    get_relationship_registry, set_relationship_registry,
    create_requirement_relationship, list_requirement_relationships,
    deactivate_requirement_relationship, RelationshipNotFoundError,
    traverse_requirement_traceability, build_traceability_matrix,
    detect_requirement_orphans, analyze_requirement_impact,
)

router = APIRouter(
    prefix="/organizations/{organization_id}/projects/{project_id}/requirements",
    tags=["Requirements"],
)
READ_ROLES = None
WRITE_ROLES = {"project_owner", "project_manager", "engineer"}


def _expected_version(value: str | None) -> int:
    if value is None:
        raise HTTPException(status_code=428, detail="If-Match header is required")
    token = value.strip()
    if token.startswith("W/"):
        raise HTTPException(status_code=400, detail="Weak ETags are not supported")
    token = token.strip('"')
    try:
        version = int(token)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="If-Match must contain the requirement version ETag") from exc
    if version < 1:
        raise HTTPException(status_code=400, detail="If-Match version must be positive")
    return version


def _handle_service_error(exc: Exception) -> HTTPException:
    if isinstance(exc, PermissionError):
        return HTTPException(status_code=403, detail=str(exc))
    if isinstance(exc, RequirementNotFoundError):
        return HTTPException(status_code=404, detail="Requirement not found")
    if isinstance(exc, RequirementVersionConflict):
        return HTTPException(status_code=409, detail=str(exc))
    if isinstance(exc, InvalidRevisionHistory):
        return HTTPException(status_code=409, detail=str(exc))
    if isinstance(exc, OPLNotFoundError):
        return HTTPException(status_code=404, detail="OPL not found")
    if isinstance(exc, OPLVersionConflict):
        return HTTPException(status_code=409, detail=str(exc))
    if isinstance(exc, OPLDuplicateConflict):
        return HTTPException(status_code=409, detail=str(exc))
    if isinstance(exc, RelationshipNotFoundError):
        return HTTPException(status_code=404, detail="Requirement relationship not found")
    return HTTPException(status_code=422, detail=str(exc))


@router.post("", response_model=RequirementOut, status_code=status.HTTP_201_CREATED)
def create_requirement_endpoint(
    organization_id: UUID, project_id: UUID, payload: RequirementCreate,
    response: Response, user: CurrentUser, db: Session = Depends(get_db),
):
    require_project_role(db, user, organization_id, project_id, WRITE_ROLES)
    try:
        row = create_requirement(
            db, organization_id=organization_id, project_id=project_id,
            actor=user.subject, values=payload.model_dump(),
        )
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Requirement identifier already exists in this project") from exc
    response.headers["ETag"] = f'"{row.version}"'
    return row




@router.get("/identifier-policy", response_model=RequirementIdentifierPolicyOut)
def get_requirement_identifier_policy_endpoint(
    organization_id: UUID, project_id: UUID, user: CurrentUser,
    namespace: str = "requirement", db: Session = Depends(get_db),
):
    require_project_role(db, user, organization_id, project_id)
    policy = get_identifier_policy(
        db, organization_id=organization_id, project_id=project_id, namespace=namespace
    )
    if policy is None:
        raise HTTPException(status_code=404, detail="Identifier allocation policy not configured")
    return policy


@router.put("/identifier-policy", response_model=RequirementIdentifierPolicyOut)
def set_requirement_identifier_policy_endpoint(
    organization_id: UUID, project_id: UUID, payload: RequirementIdentifierPolicyUpsert,
    user: CurrentUser, db: Session = Depends(get_db),
):
    require_project_role(db, user, organization_id, project_id, {"project_owner", "project_manager"})
    values = payload.model_dump()
    for field in ("prefix", "suffix"):
        if values[field] is not None and (not values[field].strip() or any(ord(c) < 32 for c in values[field])):
            raise HTTPException(status_code=422, detail=f"{field} must be non-blank and contain no control characters")
        if values[field] is not None:
            values[field] = values[field].strip()
    try:
        return set_identifier_policy(
            db, organization_id=organization_id, project_id=project_id,
            actor=user.subject, values=values,
        )
    except Exception as exc:
        raise _handle_service_error(exc) from exc


@router.get("/lifecycle-policy", response_model=RequirementLifecyclePolicyOut)
def get_requirement_lifecycle_policy_endpoint(
    organization_id: UUID, project_id: UUID, user: CurrentUser,
    db: Session = Depends(get_db),
):
    require_project_role(db, user, organization_id, project_id)
    policy = get_lifecycle_policy(
        db, organization_id=organization_id, project_id=project_id
    )
    if policy is None:
        raise HTTPException(status_code=404, detail="Lifecycle policy not configured")
    return policy


@router.put("/lifecycle-policy", response_model=RequirementLifecyclePolicyOut)
def set_requirement_lifecycle_policy_endpoint(
    organization_id: UUID, project_id: UUID, payload: RequirementLifecyclePolicyUpsert,
    user: CurrentUser, db: Session = Depends(get_db),
):
    require_project_role(
        db, user, organization_id, project_id, {"project_owner", "project_manager"}
    )
    try:
        return set_lifecycle_policy(
            db, organization_id=organization_id, project_id=project_id,
            actor=user.subject, values=payload.model_dump(),
        )
    except Exception as exc:
        raise _handle_service_error(exc) from exc


@router.get("/opl-policy", response_model=OPLPolicyOut)
def get_opl_policy_endpoint(
    organization_id: UUID, project_id: UUID, user: CurrentUser,
    db: Session = Depends(get_db),
):
    require_project_role(db, user, organization_id, project_id)
    policy = get_opl_policy(db, organization_id=organization_id, project_id=project_id)
    if policy is None:
        raise HTTPException(status_code=404, detail="OPL policy not configured")
    return policy


@router.put("/opl-policy", response_model=OPLPolicyOut)
def set_opl_policy_endpoint(
    organization_id: UUID, project_id: UUID, payload: OPLPolicyUpsert,
    user: CurrentUser, db: Session = Depends(get_db),
):
    require_project_role(
        db, user, organization_id, project_id, {"project_owner", "project_manager"}
    )
    try:
        return set_opl_policy(
            db, organization_id=organization_id, project_id=project_id,
            actor=user.subject, values=payload.model_dump(),
        )
    except Exception as exc:
        raise _handle_service_error(exc) from exc


@router.post("/opls", response_model=OPLOut, status_code=status.HTTP_201_CREATED)
def create_opl_endpoint(
    organization_id: UUID, project_id: UUID, payload: OPLCreate,
    response: Response, user: CurrentUser, db: Session = Depends(get_db),
):
    role = require_project_role(db, user, organization_id, project_id)
    try:
        row = create_opl(
            db, organization_id=organization_id, project_id=project_id,
            actor=user.subject, actor_role=role, values=payload.model_dump(),
        )
    except Exception as exc:
        raise _handle_service_error(exc) from exc
    response.headers["ETag"] = f'"{row.version}"'
    return row


@router.get("/opls", response_model=list[OPLOut])
def list_opls_endpoint(
    organization_id: UUID, project_id: UUID, user: CurrentUser,
    state: str | None = None, origin_requirement_id: UUID | None = None,
    db: Session = Depends(get_db),
):
    require_project_role(db, user, organization_id, project_id)
    return list_opls(
        db, organization_id=organization_id, project_id=project_id,
        state=state, origin_requirement_id=origin_requirement_id,
    )


@router.get("/opls/{opl_id}", response_model=OPLOut)
def get_opl_endpoint(
    organization_id: UUID, project_id: UUID, opl_id: UUID,
    response: Response, user: CurrentUser, db: Session = Depends(get_db),
):
    require_project_role(db, user, organization_id, project_id)
    try:
        row = get_opl(db, organization_id=organization_id, project_id=project_id, opl_id=opl_id)
    except Exception as exc:
        raise _handle_service_error(exc) from exc
    response.headers["ETag"] = f'"{row.version}"'
    return row


@router.patch("/opls/{opl_id}", response_model=OPLOut)
def update_opl_endpoint(
    organization_id: UUID, project_id: UUID, opl_id: UUID,
    payload: OPLUpdate, response: Response, user: CurrentUser,
    if_match: str | None = Header(default=None, alias="If-Match"),
    db: Session = Depends(get_db),
):
    role = require_project_role(db, user, organization_id, project_id)
    expected = _expected_version(if_match)
    try:
        row = update_opl(
            db, organization_id=organization_id, project_id=project_id,
            opl_id=opl_id, actor=user.subject, actor_role=role,
            expected_version=expected, values=payload.model_dump(exclude_unset=True),
        )
    except Exception as exc:
        raise _handle_service_error(exc) from exc
    response.headers["ETag"] = f'"{row.version}"'
    return row


@router.post("/opls/{opl_id}/transition/{command}", response_model=OPLOut)
def transition_opl_endpoint(
    organization_id: UUID, project_id: UUID, opl_id: UUID, command: str,
    payload: OPLTransitionCommand, response: Response, user: CurrentUser,
    if_match: str | None = Header(default=None, alias="If-Match"),
    db: Session = Depends(get_db),
):
    role = require_project_role(db, user, organization_id, project_id)
    expected = _expected_version(if_match)
    if command not in {"answer", "reject", "defer", "reopen", "obsolete"}:
        raise HTTPException(status_code=404, detail="OPL command not found")
    try:
        row = transition_opl(
            db, organization_id=organization_id, project_id=project_id,
            opl_id=opl_id, actor=user.subject, actor_role=role,
            expected_version=expected, command=command,
            rationale=payload.rationale,
            resolving_requirement_id=payload.resolving_requirement_id,
        )
    except Exception as exc:
        raise _handle_service_error(exc) from exc
    response.headers["ETag"] = f'"{row.version}"'
    return row


@router.post("/opls/{opl_id}/duplicate-candidates",
             response_model=OPLDuplicateCandidateOut, status_code=status.HTTP_201_CREATED)
def nominate_opl_duplicate_endpoint(
    organization_id: UUID, project_id: UUID, opl_id: UUID,
    payload: OPLDuplicateNominationCreate, user: CurrentUser,
    if_match: str | None = Header(default=None, alias="If-Match"),
    db: Session = Depends(get_db),
):
    role = require_project_role(db, user, organization_id, project_id)
    expected = _expected_version(if_match)
    try:
        return nominate_opl_duplicate(
            db, organization_id=organization_id, project_id=project_id,
            candidate_opl_id=opl_id, canonical_opl_id=payload.canonical_opl_id,
            actor=user.subject, actor_role=role, expected_candidate_version=expected,
            rationale=payload.rationale,
        )
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Duplicate nomination already exists") from exc
    except Exception as exc:
        raise _handle_service_error(exc) from exc


@router.get("/opls/{opl_id}/duplicate-candidates",
            response_model=list[OPLDuplicateCandidateOut])
def list_opl_duplicate_candidates_endpoint(
    organization_id: UUID, project_id: UUID, opl_id: UUID,
    user: CurrentUser, db: Session = Depends(get_db),
):
    require_project_role(db, user, organization_id, project_id)
    try:
        return list_opl_duplicate_candidates(
            db, organization_id=organization_id, project_id=project_id, opl_id=opl_id
        )
    except Exception as exc:
        raise _handle_service_error(exc) from exc


@router.post("/opl-duplicate-candidates/{candidate_id}/{decision}",
             response_model=OPLDuplicateCandidateOut)
def decide_opl_duplicate_endpoint(
    organization_id: UUID, project_id: UUID, candidate_id: UUID, decision: str,
    payload: OPLDuplicateDecisionCreate, user: CurrentUser,
    db: Session = Depends(get_db),
):
    role = require_project_role(
        db, user, organization_id, project_id,
        {"reviewer", "project_manager", "project_owner"},
    )
    if decision not in {"confirm", "reject"}:
        raise HTTPException(status_code=404, detail="Duplicate decision not found")
    try:
        return decide_opl_duplicate(
            db, organization_id=organization_id, project_id=project_id,
            candidate_id=candidate_id, actor=user.subject, actor_role=role,
            decision=decision, rationale=payload.rationale,
        )
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="OPL duplicate link conflicts with an existing link") from exc
    except Exception as exc:
        raise _handle_service_error(exc) from exc


@router.get("/opls/{opl_id}/duplicate-links", response_model=list[OPLDuplicateLinkOut])
def list_opl_duplicate_links_endpoint(
    organization_id: UUID, project_id: UUID, opl_id: UUID,
    user: CurrentUser, db: Session = Depends(get_db),
):
    require_project_role(db, user, organization_id, project_id)
    try:
        return list_opl_duplicate_links(
            db, organization_id=organization_id, project_id=project_id, opl_id=opl_id
        )
    except Exception as exc:
        raise _handle_service_error(exc) from exc


@router.get("/opls/{opl_id}/events", response_model=list[OPLEventOut])
def list_opl_events_endpoint(
    organization_id: UUID, project_id: UUID, opl_id: UUID,
    user: CurrentUser, db: Session = Depends(get_db),
):
    require_project_role(db, user, organization_id, project_id)
    try:
        return list_opl_events(
            db, organization_id=organization_id, project_id=project_id, opl_id=opl_id
        )
    except Exception as exc:
        raise _handle_service_error(exc) from exc



@router.get("/relationship-registry", response_model=dict)
def get_relationship_registry_endpoint(
    organization_id: UUID, project_id: UUID, user: CurrentUser,
    db: Session = Depends(get_db),
):
    require_project_role(db, user, organization_id, project_id)
    registry = get_relationship_registry(
        db, organization_id=organization_id, project_id=project_id
    )
    if registry is None:
        raise HTTPException(status_code=404, detail="Relationship registry not configured")
    return {
        "id": str(registry.id),
        "organization_id": str(registry.organization_id),
        "project_id": str(registry.project_id),
        "registry_id": registry.registry_id,
        "registry_version": registry.registry_version,
        "definitions": registry.definitions,
        "updated_by": registry.updated_by,
        "updated_at": registry.updated_at,
    }


@router.put("/relationship-registry", response_model=dict)
def set_relationship_registry_endpoint(
    organization_id: UUID, project_id: UUID, payload: RelationshipRegistryUpsert,
    user: CurrentUser, db: Session = Depends(get_db),
):
    require_project_role(
        db, user, organization_id, project_id, {"project_owner", "project_manager"}
    )
    try:
        registry = set_relationship_registry(
            db, organization_id=organization_id, project_id=project_id,
            actor=user.subject, values=payload.model_dump(),
        )
    except Exception as exc:
        raise _handle_service_error(exc) from exc
    return {
        "id": str(registry.id),
        "organization_id": str(registry.organization_id),
        "project_id": str(registry.project_id),
        "registry_id": registry.registry_id,
        "registry_version": registry.registry_version,
        "definitions": registry.definitions,
        "updated_by": registry.updated_by,
        "updated_at": registry.updated_at,
    }


@router.post("/{requirement_id}/relationships", response_model=RelationshipOut,
             status_code=status.HTTP_201_CREATED)
def create_requirement_relationship_endpoint(
    organization_id: UUID, project_id: UUID, requirement_id: UUID,
    payload: RelationshipCreate, user: CurrentUser, db: Session = Depends(get_db),
):
    require_project_role(
        db, user, organization_id, project_id, WRITE_ROLES
    )
    if payload.source_requirement_id != requirement_id:
        raise HTTPException(
            status_code=422,
            detail="source_requirement_id must match the requirement_id path",
        )
    try:
        return create_requirement_relationship(
            db, organization_id=organization_id, project_id=project_id,
            actor=user.subject, values=payload.model_dump(),
        )
    except Exception as exc:
        raise _handle_service_error(exc) from exc


@router.get("/{requirement_id}/relationships", response_model=list[RelationshipOut])
def list_requirement_relationships_endpoint(
    organization_id: UUID, project_id: UUID, requirement_id: UUID,
    user: CurrentUser, include_inactive: bool = False,
    db: Session = Depends(get_db),
):
    require_project_role(db, user, organization_id, project_id)
    try:
        return list_requirement_relationships(
            db, organization_id=organization_id, project_id=project_id,
            requirement_id=requirement_id, include_inactive=include_inactive,
        )
    except Exception as exc:
        raise _handle_service_error(exc) from exc


@router.post("/relationships/{relationship_id}/deactivate", response_model=RelationshipOut)
def deactivate_requirement_relationship_endpoint(
    organization_id: UUID, project_id: UUID, relationship_id: UUID,
    payload: RelationshipDeactivation, user: CurrentUser,
    db: Session = Depends(get_db),
):
    require_project_role(
        db, user, organization_id, project_id, {"project_owner", "project_manager"}
    )
    try:
        return deactivate_requirement_relationship(
            db, organization_id=organization_id, project_id=project_id,
            relationship_id=relationship_id, actor=user.subject, reason=payload.reason,
        )
    except Exception as exc:
        raise _handle_service_error(exc) from exc



@router.get("/{requirement_id}/traceability", response_model=TraceabilityTraversalOut)
def traceability_traversal_endpoint(
    organization_id: UUID, project_id: UUID, requirement_id: UUID,
    user: CurrentUser, direction: str = "both",
    relationship_types: list[str] | None = Query(default=None),
    max_depth: int = 3, max_nodes: int = 200,
    db: Session = Depends(get_db),
):
    require_project_role(db, user, organization_id, project_id)
    try:
        return traverse_requirement_traceability(
            db, organization_id=organization_id, project_id=project_id,
            requirement_id=requirement_id, direction=direction,
            relationship_types=relationship_types or [],
            max_depth=max_depth, max_nodes=max_nodes,
        )
    except Exception as exc:
        raise _handle_service_error(exc) from exc


@router.post("/traceability/matrix", response_model=TraceabilityMatrixOut)
def traceability_matrix_endpoint(
    organization_id: UUID, project_id: UUID, payload: TraceabilityMatrixRequest,
    user: CurrentUser, db: Session = Depends(get_db),
):
    require_project_role(db, user, organization_id, project_id)
    try:
        return build_traceability_matrix(
            db, organization_id=organization_id, project_id=project_id,
            requirement_ids=payload.requirement_ids,
            relationship_types=payload.relationship_types,
        )
    except Exception as exc:
        raise _handle_service_error(exc) from exc


@router.post("/traceability/orphans", response_model=OrphanDetectionOut)
def traceability_orphans_endpoint(
    organization_id: UUID, project_id: UUID, payload: OrphanDetectionRequest,
    user: CurrentUser, db: Session = Depends(get_db),
):
    require_project_role(db, user, organization_id, project_id)
    try:
        return detect_requirement_orphans(
            db, organization_id=organization_id, project_id=project_id,
            direction=payload.direction, relationship_types=payload.relationship_types,
            requirement_ids=payload.requirement_ids,
        )
    except Exception as exc:
        raise _handle_service_error(exc) from exc


@router.get("/{requirement_id}/impact", response_model=ImpactAnalysisOut)
def requirement_impact_endpoint(
    organization_id: UUID, project_id: UUID, requirement_id: UUID,
    user: CurrentUser, max_depth: int = 5, max_nodes: int = 200,
    relationship_types: list[str] | None = Query(default=None),
    db: Session = Depends(get_db),
):
    require_project_role(db, user, organization_id, project_id)
    try:
        return analyze_requirement_impact(
            db, organization_id=organization_id, project_id=project_id,
            requirement_id=requirement_id, max_depth=max_depth,
            max_nodes=max_nodes, relationship_types=relationship_types or [],
        )
    except Exception as exc:
        raise _handle_service_error(exc) from exc


@router.get("/{requirement_id}", response_model=RequirementOut)
def get_requirement_endpoint(
    organization_id: UUID, project_id: UUID, requirement_id: UUID,
    response: Response, user: CurrentUser, db: Session = Depends(get_db),
):
    require_project_role(db, user, organization_id, project_id)
    try:
        row = get_requirement(
            db, organization_id=organization_id, project_id=project_id,
            requirement_id=requirement_id,
        )
    except Exception as exc:
        raise _handle_service_error(exc) from exc
    response.headers["ETag"] = f'"{row.version}"'
    return row


@router.patch("/{requirement_id}", response_model=RequirementOut)
def update_requirement_endpoint(
    organization_id: UUID, project_id: UUID, requirement_id: UUID,
    payload: RequirementUpdate, response: Response, user: CurrentUser,
    if_match: str | None = Header(default=None, alias="If-Match"),
    db: Session = Depends(get_db),
):
    require_project_role(db, user, organization_id, project_id, WRITE_ROLES)
    expected = _expected_version(if_match)
    try:
        row = update_requirement(
            db, organization_id=organization_id, project_id=project_id,
            requirement_id=requirement_id, actor=user.subject, expected_version=expected,
            values=payload.model_dump(exclude_unset=True),
        )
    except Exception as exc:
        raise _handle_service_error(exc) from exc
    response.headers["ETag"] = f'"{row.version}"'
    return row


@router.post("/{requirement_id}/revisions", response_model=RequirementRevisionOut,
             status_code=status.HTTP_201_CREATED)
def create_requirement_revision_endpoint(
    organization_id: UUID, project_id: UUID, requirement_id: UUID,
    payload: RequirementRevisionCreate, response: Response, user: CurrentUser,
    if_match: str | None = Header(default=None, alias="If-Match"),
    db: Session = Depends(get_db),
):
    require_project_role(db, user, organization_id, project_id, WRITE_ROLES)
    expected = _expected_version(if_match)
    try:
        revision = create_revision(
            db, organization_id=organization_id, project_id=project_id,
            requirement_id=requirement_id, actor=user.subject, expected_version=expected,
            change_summary=payload.change_summary,
        )
        response.headers["ETag"] = f'"{expected + 1}"'
    except Exception as exc:
        raise _handle_service_error(exc) from exc
    return revision


@router.get("/{requirement_id}/revisions", response_model=list[RequirementRevisionOut])
def list_requirement_revisions_endpoint(
    organization_id: UUID, project_id: UUID, requirement_id: UUID,
    user: CurrentUser, db: Session = Depends(get_db),
):
    require_project_role(db, user, organization_id, project_id)
    try:
        return list_revisions(
            db, organization_id=organization_id, project_id=project_id,
            requirement_id=requirement_id,
        )
    except Exception as exc:
        raise _handle_service_error(exc) from exc


@router.get("/{requirement_id}/identifiers", response_model=list[RequirementIdentifierOut])
def list_requirement_identifiers_endpoint(
    organization_id: UUID, project_id: UUID, requirement_id: UUID,
    user: CurrentUser, db: Session = Depends(get_db),
):
    require_project_role(db, user, organization_id, project_id)
    try:
        return list_identifiers(
            db, organization_id=organization_id, project_id=project_id,
            requirement_id=requirement_id,
        )
    except Exception as exc:
        raise _handle_service_error(exc) from exc


@router.post("/{requirement_id}/identifiers/promote", response_model=RequirementOut)
def promote_requirement_identifier_endpoint(
    organization_id: UUID, project_id: UUID, requirement_id: UUID,
    payload: RequirementIdentifierPromotion, response: Response, user: CurrentUser,
    if_match: str | None = Header(default=None, alias="If-Match"),
    db: Session = Depends(get_db),
):
    require_project_role(db, user, organization_id, project_id, WRITE_ROLES)
    expected = _expected_version(if_match)
    try:
        row = promote_requirement_identifier(
            db, organization_id=organization_id, project_id=project_id,
            requirement_id=requirement_id, actor=user.subject,
            expected_version=expected, permanent_identifier=payload.permanent_identifier,
        )
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Permanent requirement identifier already exists in this project",
        ) from exc
    except Exception as exc:
        raise _handle_service_error(exc) from exc
    response.headers["ETag"] = f'"{row.version}"'
    return row



@router.put("/{requirement_id}/reviewer", response_model=RequirementOut)
def assign_requirement_reviewer_endpoint(
    organization_id: UUID, project_id: UUID, requirement_id: UUID,
    payload: RequirementReviewerAssignment, response: Response, user: CurrentUser,
    if_match: str | None = Header(default=None, alias="If-Match"),
    db: Session = Depends(get_db),
):
    role = require_project_role(
        db, user, organization_id, project_id, {"project_owner", "project_manager"}
    )
    expected = _expected_version(if_match)
    try:
        row = assign_requirement_reviewer(
            db, organization_id=organization_id, project_id=project_id,
            requirement_id=requirement_id, actor=user.subject, actor_role=role,
            expected_version=expected, reviewer_subject=payload.reviewer_subject,
        )
    except Exception as exc:
        raise _handle_service_error(exc) from exc
    response.headers["ETag"] = f'"{row.version}"'
    return row


@router.post("/{requirement_id}/submit-review", response_model=RequirementOut,
             status_code=status.HTTP_200_OK)
def submit_requirement_for_review_endpoint(
    organization_id: UUID, project_id: UUID, requirement_id: UUID,
    response: Response, user: CurrentUser,
    if_match: str | None = Header(default=None, alias="If-Match"),
    db: Session = Depends(get_db),
):
    role = require_project_role(db, user, organization_id, project_id, WRITE_ROLES)
    expected = _expected_version(if_match)
    try:
        row, revision = submit_requirement_for_review(
            db, organization_id=organization_id, project_id=project_id,
            requirement_id=requirement_id, actor=user.subject, actor_role=role,
            expected_version=expected,
        )
    except Exception as exc:
        raise _handle_service_error(exc) from exc
    response.headers["ETag"] = f'"{row.version}"'
    response.headers["X-ReqMan-Review-Revision"] = str(revision.id)
    return row


@router.post("/{requirement_id}/review-decision", response_model=RequirementOut)
def decide_requirement_review_endpoint(
    organization_id: UUID, project_id: UUID, requirement_id: UUID,
    payload: RequirementReviewDecisionCreate, response: Response, user: CurrentUser,
    if_match: str | None = Header(default=None, alias="If-Match"),
    db: Session = Depends(get_db),
):
    role = require_project_role(
        db, user, organization_id, project_id,
        {"reviewer", "project_manager", "project_owner"},
    )
    expected = _expected_version(if_match)
    try:
        row = decide_requirement_review(
            db, organization_id=organization_id, project_id=project_id,
            requirement_id=requirement_id, actor=user.subject, actor_role=role,
            expected_version=expected, revision_id=payload.revision_id,
            decision=payload.decision, rationale=payload.rationale,
        )
    except Exception as exc:
        raise _handle_service_error(exc) from exc
    response.headers["ETag"] = f'"{row.version}"'
    return row


@router.post("/{requirement_id}/obsolete", response_model=RequirementOut)
def obsolete_requirement_endpoint(
    organization_id: UUID, project_id: UUID, requirement_id: UUID,
    payload: RequirementObsoleteCommand, response: Response, user: CurrentUser,
    if_match: str | None = Header(default=None, alias="If-Match"),
    db: Session = Depends(get_db),
):
    role = require_project_role(
        db, user, organization_id, project_id, {"project_owner", "project_manager"}
    )
    expected = _expected_version(if_match)
    try:
        row = obsolete_requirement(
            db, organization_id=organization_id, project_id=project_id,
            requirement_id=requirement_id, actor=user.subject, actor_role=role,
            expected_version=expected, rationale=payload.rationale,
        )
    except Exception as exc:
        raise _handle_service_error(exc) from exc
    response.headers["ETag"] = f'"{row.version}"'
    return row


@router.get("/{requirement_id}/lifecycle-events",
            response_model=list[RequirementLifecycleEventOut])
def list_requirement_lifecycle_events_endpoint(
    organization_id: UUID, project_id: UUID, requirement_id: UUID,
    user: CurrentUser, db: Session = Depends(get_db),
):
    require_project_role(db, user, organization_id, project_id)
    try:
        return list_lifecycle_events(
            db, organization_id=organization_id, project_id=project_id,
            requirement_id=requirement_id,
        )
    except Exception as exc:
        raise _handle_service_error(exc) from exc


@router.get("/{requirement_id}/review-decisions",
            response_model=list[RequirementReviewDecisionOut])
def list_requirement_review_decisions_endpoint(
    organization_id: UUID, project_id: UUID, requirement_id: UUID,
    user: CurrentUser, db: Session = Depends(get_db),
):
    require_project_role(db, user, organization_id, project_id)
    try:
        return list_review_decisions(
            db, organization_id=organization_id, project_id=project_id,
            requirement_id=requirement_id,
        )
    except Exception as exc:
        raise _handle_service_error(exc) from exc


