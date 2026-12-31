from datetime import datetime, timezone
from uuid import uuid4

import pytest

from app.agents.context.models import ContextSourceRequest, ExecutionAuthorization
from app.agents.context.reqman import (
    ReqManContextSource,
    ReqManContractViolation,
    ReqManRecord,
    RequirementNotFound,
)


class FakeReqManReader:
    def __init__(self, record=None, error=None):
        self.record = record or ReqManRecord(
            requirement_id=uuid4(),
            primary_identifier="REQ-SYS-001",
            organization_id=ORG_ID,
            project_id=PROJECT_ID,
            requirement_type="functional",
            source_type="customer",
            engineering_level="SYS",
            text="The system shall provide a safe state.",
            derived=False,
            terminal=True,
            injection_level=None,
            lifecycle_state="Draft",
            rationale="Safety rationale",
            verification_criteria="Safe state is reached under the specified fault.",
            verification_method="test",
            verification_status="planned",
            quality_review_status="pending",
            extension_attributes={"safety_related": True},
            revision_id=None,
            revision_number=None,
            revision_state="Draft",
            content_etag='W/"draft-7"',
            updated_at=datetime(2026, 12, 30, tzinfo=timezone.utc),
            related_opl_references=({"opl_id": "OPL-7", "identifier": "OPL-007"},),
        )
        self.error = error
        self.calls = []

    def read_requirement_context(self, **kwargs):
        self.calls.append(kwargs)
        if self.error:
            raise self.error
        return self.record


ORG_ID = uuid4()
PROJECT_ID = uuid4()


def make_request(requirement_id="REQ-SYS-001", query=None):
    return ContextSourceRequest(
        run_id=uuid4(),
        organization_id=ORG_ID,
        project_id=PROJECT_ID,
        requirement_id=requirement_id,
        scope="requirement",
        query=query or {},
    )


def make_auth():
    return ExecutionAuthorization(
        run_id=uuid4(),
        organization_id=ORG_ID,
        project_id=PROJECT_ID,
        subject="reviewer-1",
        allowed_scopes=frozenset({"requirement"}),
        allowed_source_ids=frozenset({"reqman"}),
    )


def test_provider_maps_current_working_requirement_and_revision_provenance():
    reader = FakeReqManReader()
    provider = ReqManContextSource(reader)

    result = provider.retrieve(make_request(), make_auth())

    assert len(result.items) == 1
    item = result.items[0]
    assert item.source_id == "reqman"
    assert item.artifact_type == "reqman.requirement"
    assert item.artifact_id == str(reader.record.requirement_id)
    assert item.revision is None  # Current working content is not falsely labelled immutable.
    assert item.content["requirement"]["text"] == "The system shall provide a safe state."
    assert item.content["revision"]["selection"] == "current_working"
    assert item.content["related_opl_references"][0]["opl_id"] == "OPL-7"
    assert reader.calls[0]["revision_selection"] == "current_working"
    assert result.provenance[0]["requested_reference"] == "REQ-SYS-001"
    assert result.provenance[0]["revision_absence_reason"] == "working_content_has_no_immutable_revision"


def test_provider_passes_explicit_revision_without_fallback():
    revision_id = uuid4()
    record = ReqManRecord(
        requirement_id=uuid4(), primary_identifier="REQ-2",
        organization_id=ORG_ID, project_id=PROJECT_ID,
        requirement_type="functional", source_type="internal", engineering_level="SYS",
        text="The system shall ...", derived=False, terminal=False,
        lifecycle_state="InReview", revision_id=revision_id,
        revision_number="2", revision_state="InReview",
        updated_at=datetime.now(timezone.utc),
    )
    reader = FakeReqManReader(record=record)
    provider = ReqManContextSource(reader)

    result = provider.retrieve(make_request(requirement_id="REQ-2", query={"revision_ref": str(revision_id)}), make_auth())

    assert reader.calls[0]["revision_ref"] == str(revision_id)
    assert reader.calls[0]["revision_selection"] == "explicit"
    assert result.items[0].revision == str(revision_id)


def test_provider_rejects_revision_substitution():
    requested_revision = uuid4()
    record = ReqManRecord(
        requirement_id=uuid4(), primary_identifier="REQ-2",
        organization_id=ORG_ID, project_id=PROJECT_ID,
        requirement_type="functional", source_type="internal", engineering_level="SYS",
        text="The system shall ...", derived=False, terminal=False,
        lifecycle_state="InReview", revision_id=uuid4(),
        updated_at=datetime.now(timezone.utc),
    )
    provider = ReqManContextSource(FakeReqManReader(record=record))

    with pytest.raises(ReqManContractViolation, match="substituted"):
        provider.retrieve(make_request(query={"revision_ref": str(requested_revision)}), make_auth())


def test_provider_rejects_cross_project_response():
    record = ReqManRecord(
        requirement_id=uuid4(), primary_identifier="REQ-2",
        organization_id=ORG_ID, project_id=uuid4(),
        requirement_type="functional", source_type="internal", engineering_level="SYS",
        text="The system shall ...", derived=False, terminal=False,
        lifecycle_state="Draft", updated_at=datetime.now(timezone.utc),
    )
    provider = ReqManContextSource(FakeReqManReader(record=record))

    with pytest.raises(ReqManContractViolation, match="outside the authorized project"):
        provider.retrieve(make_request(), make_auth())


def test_provider_does_not_include_opl_references_when_disabled():
    reader = FakeReqManReader()
    provider = ReqManContextSource(reader, include_opl_references=False)

    result = provider.retrieve(make_request(), make_auth())

    assert result.items[0].content["related_opl_references"] == []
    assert reader.calls[0]["include_opl_references"] is False


def test_provider_preserves_typed_reqman_errors():
    provider = ReqManContextSource(FakeReqManReader(error=RequirementNotFound("not found")))

    with pytest.raises(RequirementNotFound):
        provider.retrieve(make_request(), make_auth())


def test_provider_sanitizes_unexpected_reader_errors():
    provider = ReqManContextSource(FakeReqManReader(error=RuntimeError("SQL details must not leak")))

    with pytest.raises(Exception) as error:
        provider.retrieve(make_request(), make_auth())

    assert "SQL details" not in str(error.value)



def test_provider_rejects_different_requirement_identity_even_within_same_project():
    record = ReqManRecord(
        requirement_id=uuid4(), primary_identifier="REQ-OTHER",
        organization_id=ORG_ID, project_id=PROJECT_ID,
        requirement_type="functional", source_type="internal", engineering_level="SYS",
        text="Different requirement.", derived=False, terminal=False,
        lifecycle_state="Draft", updated_at=datetime.now(timezone.utc),
    )
    provider = ReqManContextSource(FakeReqManReader(record=record))

    with pytest.raises(ReqManContractViolation, match="different requirement identifier"):
        provider.retrieve(make_request(), make_auth())


def test_provider_rejects_invalid_explicit_revision_reference():
    reader = FakeReqManReader(error=RequirementNotFound("not found"))
    provider = ReqManContextSource(reader)

    with pytest.raises(ReqManContractViolation, match="revision_ref must be a string"):
        provider.retrieve(make_request(query={"revision_ref": 123}), make_auth())
