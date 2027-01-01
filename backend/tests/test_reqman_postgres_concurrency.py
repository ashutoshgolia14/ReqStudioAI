"""PostgreSQL-only concurrency checks for Req Man optimistic updates.

Set REQSTUDIO_TEST_POSTGRES_URL to a disposable PostgreSQL database URL to run.
"""
from concurrent.futures import ThreadPoolExecutor
from os import environ
from threading import Barrier
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.db import Base
from app.models import Organization, Project
from app.reqman.service import (
    RequirementVersionConflict,
    create_requirement,
    set_lifecycle_policy,
    update_requirement,
)


POSTGRES_URL = environ.get("REQSTUDIO_TEST_POSTGRES_URL", "")
pytestmark = pytest.mark.skipif(
    not POSTGRES_URL.startswith("postgresql"),
    reason="requires disposable PostgreSQL database via REQSTUDIO_TEST_POSTGRES_URL",
)


@pytest.fixture()
def postgres_scope():
    engine = create_engine(POSTGRES_URL, pool_pre_ping=True)
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        suffix = uuid4().hex[:10]
        org = Organization(
            name=f"Concurrency Org {suffix}", slug=f"concurrency-{suffix}",
            created_by_subject="owner",
        )
        db.add(org)
        db.flush()
        project = Project(
            organization_id=org.id, name="Concurrency Project",
            key=f"C{suffix[:6].upper()}", created_by_subject="owner",
        )
        db.add(project)
        db.commit()
        set_lifecycle_policy(
            db, organization_id=org.id, project_id=project.id, actor="owner",
            values={
                "policy_id": "reqman.lifecycle.test", "policy_version": "1.0",
                "enabled_states": ["Draft", "InReview", "Accepted", "Rejected", "Obsolete"],
                "transitions": [
                    {"from_state": "Draft", "to_state": "InReview", "command": "submit",
                     "roles": ["engineer"], "require_assigned_reviewer": True},
                    {"from_state": "Rejected", "to_state": "InReview", "command": "resubmit",
                     "roles": ["engineer"], "require_assigned_reviewer": True},
                    {"from_state": "InReview", "to_state": "Accepted", "command": "accept",
                     "roles": ["reviewer"]},
                    {"from_state": "InReview", "to_state": "Rejected", "command": "reject",
                     "roles": ["reviewer"], "require_reason": True},
                    {"from_state": "Draft", "to_state": "Obsolete", "command": "obsolete",
                     "roles": ["project_manager"], "require_reason": True},
                ],
                "allow_self_review": False, "editable_states": ["Draft", "Rejected"],
                "reviewer_roles": ["reviewer", "project_manager", "project_owner"],
            },
        )
        requirement = create_requirement(
            db, organization_id=org.id, project_id=project.id, actor="engineer",
            values={
                "primary_identifier": "REQ-CONCURRENT-1",
                "requirement_type": "functional", "source_type": "customer",
                "engineering_level": "SYS",
                "text": "The system shall detect obstacles.", "derived": False,
                "terminal": False, "extension_attributes": {},
            },
        )
        yield engine, org.id, project.id, requirement.id
    Base.metadata.drop_all(engine)
    engine.dispose()


def test_postgres_compare_and_swap_allows_only_one_concurrent_update(postgres_scope):
    engine, organization_id, project_id, requirement_id = postgres_scope
    barrier = Barrier(2)

    def update_text(value):
        with Session(engine) as db:
            barrier.wait(timeout=10)
            try:
                row = update_requirement(
                    db, organization_id=organization_id, project_id=project_id,
                    requirement_id=requirement_id, actor=f"writer-{value}",
                    expected_version=1, values={"text": f"Concurrent candidate {value}."},
                )
                return ("updated", row.version, row.text)
            except RequirementVersionConflict:
                return ("conflict", None, None)

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(update_text, ("A", "B")))

    assert sorted(result[0] for result in results) == ["conflict", "updated"]
    with Session(engine) as db:
        from app.reqman.service import get_requirement
        current = get_requirement(
            db, organization_id=organization_id, project_id=project_id,
            requirement_id=requirement_id,
        )
        assert current.version == 2
        assert current.text in {"Concurrent candidate A.", "Concurrent candidate B."}
