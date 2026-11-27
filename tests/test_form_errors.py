from contextlib import closing
import sqlite3
import re

import pytest

from app.main import create_app
from tests.client import TestClient


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("PROJMEMO_DB_PATH", str(tmp_path / "forms.db"))
    with TestClient(create_app()) as client:
        client.post("/projects/new", data={"name": "Fixture"})
        original_post = client.post
        def native_form_post(path, **kwargs):
            if "text/html" in kwargs.get("headers", {}).get("Accept", ""):
                token = re.search(r'name="_submission_token" value="([^"]+)"', client.get("/projects/new").text)[1]
                kwargs["data"] = {**kwargs.get("data", {}), "_submission_token": token}
            return original_post(path, **kwargs)
        client.post = native_form_post
        yield client


@pytest.mark.parametrize("language,message", [("zh-Hant", "請檢查輸入資料"), ("en", "Check your input")])
@pytest.mark.parametrize("path,data", [
    ("/projects/new", {"name": " ", "description": '<script>alert("draft")</script>', "owner": "Team"}),
    ("/projects/1/notes", {"title": "", "content_markdown": "Keep this draft"}),
    ("/projects/1/urls", {"title": "Draft", "url": "invalid", "note": "Keep this draft"}),
    ("/projects/1/checklist", {"title": " ", "description": "Keep this draft"}),
    ("/projects/1/environment-variables", {"key": " ", "description": "Keep this draft"}),
    ("/projects/1/accounts", {"label": "Draft account", "secret_value": "NEVER-ECHO-THIS-SECRET"}),
])
def test_native_errors_recover_original_forms(client, language, message, path, data):
    client.cookies.set("projmemo_language", language)
    response = client.post(path, data=data, headers={"Accept": "text/html"})
    assert response.status_code in {400, 422, 423}
    assert response.headers["content-type"].startswith("text/html")
    assert "no-store" in response.headers["cache-control"]
    assert message in response.text and 'data-recovered-form="true"' in response.text
    assert "NEVER-ECHO-THIS-SECRET" not in response.text
    assert '<script>alert("draft")</script>' not in response.text
    if "Keep this draft" in data.values():
        assert "Keep this draft" in response.text


def test_missing_password_does_not_echo_other_password_in_validation(client):
    response = client.post("/settings/vault/setup", data={"master_password": "DO-NOT-ECHO-THIS-SECRET"},
                           headers={"Accept": "text/html"})
    assert response.status_code == 422
    assert "DO-NOT-ECHO-THIS-SECRET" not in response.text
    assert 'aria-invalid="true"' in response.text
    assert "confirm_password" in response.text


def test_json_errors_remain_json_and_never_serialize_validation_input(client):
    response = client.post("/projects/new", data={"name": " "})
    assert response.status_code == 400
    assert response.json() == {"detail": "專案名稱不可為空白"}
    response = client.post("/settings/vault/setup", data={"master_password": "PRIVATE"})
    assert response.status_code == 422 and "PRIVATE" not in response.text


def test_edit_error_reopens_correct_editor_and_preserves_markup(client):
    client.post("/projects/1/notes", data={"title": "Original", "content_markdown": "Original body"})
    response = client.post("/notes/1/edit", data={"title": " ", "content_markdown": "Draft & <b>literal</b>"},
                           headers={"Accept": "text/html"})
    assert response.status_code == 400
    assert "Draft &amp; &lt;b&gt;literal&lt;/b&gt;" in response.text
    assert 'class="item-actions" open' in response.text
    assert 'aria-invalid="true"' in response.text
    assert "Original body" in client.get("/projects/1").text


def test_cross_origin_errors_are_not_converted_to_draft_pages(client):
    response = client.post("/projects/new", data={"name": " "},
                           headers={"Accept": "text/html", "Origin": "https://evil.invalid"})
    assert response.status_code == 403 and "data-recovered-form" not in response.text


def project_revision(client):
    return re.search(r'name="_project_revision" value="([^"]+)"', client.get("/projects/1/edit").text)[1]


def test_project_edit_preserves_legacy_callers_and_rejects_stale_opt_in_revision(client):
    original = project_revision(client)
    assert client.post("/projects/1/edit", data={"name": "Legacy update"}, follow_redirects=False).status_code == 303
    stale = client.post("/projects/1/edit", data={"name": "Stale edit", "_project_revision": original})
    assert stale.status_code == 409
    assert "Legacy update" in client.get("/projects/1").text


def test_child_change_requires_review_and_validation_retry_keeps_version_protection(client):
    path = "/projects/1/edit"
    original = project_revision(client)
    client.post("/projects/1/notes", data={"title": "New note", "content_markdown": "Keep this note"})
    native = {"Accept": "text/html"}
    invalid = client.post(path, data={"name": " ", "description": "Draft details",
                                      "_project_revision": original}, headers=native)
    assert invalid.status_code == 400
    assert 'id="saved-project-title"' in invalid.text and "Draft details" in invalid.text
    reviewed = project_revision(client)
    assert reviewed != original
    assert f'name="_project_revision" value="{reviewed}"' in invalid.text
    client.post(path, data={"name": "Another saved edit"})
    stale = client.post(path, data={"name": "Reviewed draft", "_project_revision": reviewed}, headers=native)
    assert stale.status_code == 409
    assert "Another saved edit" in stale.text and "Reviewed draft" in stale.text
    assert "Keep this note" in client.get("/projects/1").text


def test_native_project_edit_requires_revision_but_create_form_does_not_send_one(client):
    response = client.post("/projects/1/edit", data={"name": "Missing revision"},
                           headers={"Accept": "text/html"})
    assert response.status_code == 409
    assert 'id="saved-project-title"' in response.text
    assert 'name="_project_revision"' not in client.get("/projects/new").text


def test_successful_project_edit_replay_never_rewrites_a_newer_edit(client):
    path = "/projects/1/edit"
    page = client.get(path).text
    token = re.search(r'name="_submission_token" value="([^"]+)"', page)[1]
    original = project_revision(client)
    data = {"name": "First save", "_project_revision": original, "_submission_token": token}
    first = client.post(path, data=data, follow_redirects=False)
    assert first.status_code == 303
    client.post(path, data={"name": "Newer save"})
    revision = project_revision(client)
    replay = client.post(path, data=data, follow_redirects=False)
    assert replay.status_code == 303 and replay.headers["location"] == first.headers["location"]
    assert project_revision(client) == revision
    assert "Newer save" in client.get("/projects/1").text
