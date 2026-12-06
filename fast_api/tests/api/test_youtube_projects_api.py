from datetime import datetime, timezone
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import ProductionProjectRecord, WorkspaceRecord
from tests.api.test_api import client  # noqa: F401 (pytest fixture)


SHEET = {
    "title_options": ["Supply chains explained", "How goods reach you"],
    "hook": "How does a product cross the world?",
    "script_outline": "Ports move containers\nWarehouses sort deliveries",
    "visual_editing_notes": "Show a cargo ship\nCut to a distribution center",
    "thumbnail_idea": "A ship beside a delivery truck",
    "description": "A short guide to global logistics.",
    "hashtags": "#trade #logistics",
    "cta": "Subscribe for more explainers.",
}


def test_create_list_and_update_production_project(client):
    created = client.post("/api/projects", json=SHEET)
    assert created.status_code == 201, created.text
    project = created.json()
    assert project["sheet"]["script_outline"] == ["Ports move containers", "Warehouses sort deliveries"]
    assert project["sheet"]["visual_editing_notes"] == ["Show a cargo ship", "Cut to a distribution center"]
    assert project["sheet"]["hashtags"] == ["trade", "logistics"]
    assert project["selected_title"] == SHEET["title_options"][0]
    assert project["checked_items"] == []

    listed = client.get("/api/projects")
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()["projects"]] == [project["id"]]

    updated = client.patch(f"/api/projects/{project['id']}", json={
        "selected_title": SHEET["title_options"][1], "checked_items": [0],
    })
    assert updated.status_code == 200, updated.text
    assert updated.json()["selected_title"] == SHEET["title_options"][1]
    assert updated.json()["checked_items"] == [0]


def test_production_project_validation_auth_and_csrf(client):
    for body in (
        {**SHEET, "title_options": []},
        {**SHEET, "unexpected": True},
        {**SHEET, "script_outline": ""},
    ):
        assert client.post("/api/projects", json=body).status_code == 422

    created = client.post("/api/projects", json=SHEET).json()
    assert client.patch(f"/api/projects/{created['id']}", json={}).status_code == 422
    assert client.patch(f"/api/projects/{created['id']}", json={"selected_title": "other"}).status_code == 422
    assert client.patch(f"/api/projects/{created['id']}", json={"checked_items": [2]}).status_code == 422
    assert client.patch(f"/api/projects/{created['id']}", json={"checked_items": [0, 0]}).status_code == 422

    client.headers.pop("X-CSRF-Token", None)
    assert client.post("/api/projects", json=SHEET).status_code == 403
    client.headers["X-CSRF-Token"] = "invalid"
    assert client.patch(f"/api/projects/{created['id']}", json={"checked_items": []}).status_code == 403

    client.cookies.clear()
    assert client.get("/api/projects").status_code == 401
    assert client.post("/api/projects", json=SHEET).status_code == 401


def test_projects_are_scoped_to_workspace(client, database_engine):
    foreign_id = str(uuid.uuid4())
    timestamp = datetime.now(timezone.utc)
    with Session(database_engine) as session:
        other = WorkspaceRecord(id=foreign_id, name="Other workspace", created_at=timestamp)
        session.add(other)
        session.flush()
        project = ProductionProjectRecord(
            id=str(uuid.uuid4()), workspace_id=other.id, sheet=SHEET,
            selected_title=SHEET["title_options"][0], checked_items=[],
            created_at=timestamp, updated_at=timestamp,
        )
        session.add(project)
        session.commit()
        project_id = project.id

    assert client.get("/api/projects").json() == {"projects": []}
    assert client.patch(f"/api/projects/{project_id}", json={"checked_items": []}).status_code == 404
    with Session(database_engine) as session:
        assert session.scalar(select(ProductionProjectRecord).where(ProductionProjectRecord.id == project_id))
