from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import sqlite3

import pytest

from app import db
from app.backup import BackupValidationError, create_database_backup, recovery_directory, restore_database, validate_backup
from app.backup_inspection import inspect_backup
from app.errors import ApplicationError
from app.form_errors import FormDocument
from app.main import create_app
from app.runtime import AppRuntime
from app.services import accounts, content, exports, lifecycle, note_history, notes, projects, vault
from tests.client import TestClient
from tests.test_migrations import legacy_database, logical_state, patch_step, snapshots


@pytest.fixture
def database(tmp_path, monkeypatch):
    path = tmp_path / "history.db"
    monkeypatch.setenv("PROJMEMO_DB_PATH", str(path))
    db.init_db(path)
    projects.create_project(name="Fixture project")
    projects.create_project(name="Other project")
    content.add_note(project_id=1, title="Original one", content_markdown="Original body")
    content.add_note(project_id=2, title="Original two", content_markdown="Other body")
    return path


def edit(note_id, body, title="Changed"):
    content.update_note(note_id=note_id, title=title, content_markdown=body)


def compare(note_id, version_id):
    return note_history.history(note_id, version_id=version_id)


def hidden_form(html, action):
    form = next(node for node in FormDocument(html).root.walk()
                if node.tag == "form" and node.attrs.get("action") == action)
    return {node.attrs["name"]: node.attrs.get("value", "") for node in form.walk()
            if node.tag == "input" and node.attrs.get("type") == "hidden"}


@pytest.mark.parametrize("language", ["zh-Hant", "en"])
def test_opt_in_http_comparison_escaped_diff_confirmed_restore_and_scope(database, language):
    with TestClient(create_app(), follow_redirects=False) as client:
        client.cookies.set("projmemo_language", language)
        settings_url = "/settings/note-history"
        assert note_history.settings() == {"enabled": False, "keep": 20}
        edit(1, "Plain old <script>history</script>", "Before enabling")
        assert note_history.history(1)["count"] == 0
        settings = {"note_history_enabled": "true", "note_history_keep": "3"}
        assert client.post(settings_url, data=settings).status_code == 400
        assert client.post(settings_url, data=settings | {"acknowledged": "true"},
                           headers={"X-CSRF-Token": "wrong"}).status_code == 403
        assert client.post(settings_url, data=settings | {"acknowledged": "true"}).status_code == 303
        edit(1, "Only current body", "Current title")
        edit(1, "Only current body", "Current title")
        assert note_history.history(1)["count"] == 1
        assert 'href="/note-history/1"' in client.get("/projects/1").text
        base = client.get("/note-history/1?version_id=1")
        assert base.status_code == 200 and "no-store" in base.headers["Cache-Control"]
        assert ("Compare note versions" if language == "en" else "比較備註版本") in base.text
        assert "&lt;script&gt;history&lt;/script&gt;" in base.text and "<script>history</script>" not in base.text
        assert client.get("/note-history/2?version_id=1").status_code == 404
        assert client.get(f"/note-history/{2**63}").status_code == 404
        assert client.get(f"/note-history/1?version_id={2**63}").status_code == 404
        path = "/note-history/1/versions/1/restore"
        fields = hidden_form(base.text, path)
        assert client.post(path, data=fields).status_code == 400
        data = fields | {"confirmed": "true"}
        assert client.post(path, data=data, headers={"Accept": "text/html"}).status_code == 303
        assert client.post(path, data=data, headers={"Accept": "text/html"}).status_code == 303  # Replay.
        assert note_history.history(1)["note"]["title"] == "Before enabling"
        assert note_history.history(1)["count"] == 2
        assert compare(1, 2)["revision"]["content_markdown"] == "Only current body"
        assert note_history.history(2)["note"]["content_markdown"] == "Other body"
        assert note_history.history(2)["count"] == 0


def test_stale_restore_and_cleanup_and_concurrent_restore_keep_correct_history(database):
    note_history.save_settings(True, 1, True)
    edit(1, "Second")
    edit(2, "Own edit")
    stale = compare(1, 1)
    edit(1, "Third")
    for operation in (lambda: note_history.restore(1, 1, stale["restore_marker"], True),
                      lambda: note_history.cleanup(1, "all", stale["cleanup_marker"], True)):
        with pytest.raises(ApplicationError) as error:
            operation()
        assert error.value.status_code == 409
    with pytest.raises(ApplicationError) as error:
        note_history.restore(1, 2, stale["restore_marker"], True)  # Version 2 belongs to the other note.
    assert error.value.status_code == 404

    expected = compare(1, 1)["restore_marker"]
    def restore_once():
        try:
            note_history.restore(1, 1, expected, True)
            return 303
        except ApplicationError as error:
            return error.status_code
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = [pool.submit(restore_once) for _ in range(2)]
        assert sorted(result.result() for result in results) == [303, 409]
    details = note_history.history(1)
    assert details["count"] == 3
    same_content = compare(1, 1)
    note_history.restore(1, 1, same_content["restore_marker"], True)
    with db.db_session(write=True) as connection:
        connection.execute("UPDATE notes SET updated_at = ? WHERE id = 1", (same_content["note"]["updated_at"],))
    with pytest.raises(ApplicationError) as error:
        note_history.restore(1, 1, same_content["restore_marker"], True)
    assert error.value.status_code == 409
    details = note_history.history(1)
    note_history.save_settings(False, 1, False)
    edit(1, "Off change")
    note_history.cleanup(1, "older", details["cleanup_marker"], True)
    kept = note_history.history(1)
    assert kept["count"] == 1 and kept["versions"][0]["id"] == details["versions"][0]["id"]
    version = kept["versions"][0]["id"]
    note_history.restore(1, version, compare(1, version)["restore_marker"], True)
    kept = note_history.history(1)
    assert kept["note"]["content_markdown"] == "Original body" and kept["count"] == 2
    note_history.cleanup(1, "all", kept["cleanup_marker"], True)
    assert note_history.history(1)["count"] == 0 and note_history.history(2)["count"] == 1


def test_failed_edits_and_restores_roll_back_history_and_current_note(database, monkeypatch):
    note_history.save_settings(True, 20, True)
    edit(1, "Current body")
    marker = compare(1, 1)["restore_marker"]
    before = logical_state(database)
    def fail_after_update(*_args):
        raise sqlite3.OperationalError("test-only write failure")
    monkeypatch.setattr(notes, "touch_project", fail_after_update)
    monkeypatch.setattr(note_history, "touch_project", fail_after_update)
    with pytest.raises(sqlite3.OperationalError):
        edit(1, "Reverted")
    with pytest.raises(sqlite3.OperationalError):
        note_history.restore(1, 1, marker, True)
    assert logical_state(database) == before


def test_history_paging_and_bounded_diff_for_long_notes(database):
    note_history.save_settings(True, 3, True)
    edit(1, "line\n" * 1800)
    for number in range(22):
        edit(1, f"Version {number}")
    listing = note_history.history(1)
    assert listing["count"] == 23 and len(listing["versions"]) == 20 and listing["pages"] == 2
    assert [row["id"] for row in note_history.history(1, page=2)["versions"]] == [3, 2, 1]
    selected = compare(1, 2)["comparison"]
    assert selected["body_changed"] and selected["diff"] is None and "line\n" in selected["former"]


def test_recent_backup_round_trip_and_delete_boundaries_and_vault_exclusion(database, tmp_path):
    runtime = AppRuntime()
    key = vault.setup(runtime, "fixture-only-master", "fixture-only-master")
    token = vault.issue_session(runtime, key, None)
    accounts.add_access_account(runtime=runtime, token=token, project_id=1,
                                label="Fixture vault", secret_value="FAKE-VAULT-SECRET-BOUNDARY")
    note_history.save_settings(True, 4, True)
    edit(1, "Public note replacement")
    edit(2, "Second note replacement")
    copied = tmp_path / "download.db"
    create_database_backup(database, copied)
    values = inspect_backup(copied)
    assert values["note_history_count"] == 2 and values["note_history_enabled"]
    with closing(sqlite3.connect(copied)) as connection:
        assert {row[1] for row in connection.execute("PRAGMA table_info(note_revisions)")} == {
            "id", "note_id", "category", "title", "content_markdown", "priority", "recorded_at"}
        assert "FAKE-VAULT-SECRET-BOUNDARY" not in repr(connection.execute("SELECT * FROM note_revisions").fetchall())
    report = exports.export_project(1, "markdown").content
    assert "Public note replacement" in report and "Original body" not in report
    content.delete_note(note_id=1)
    with db.db_session() as connection:
        assert connection.execute("SELECT note_id FROM note_revisions").fetchall()[0][0] == 2
    restore_database(copied, database)
    assert compare(1, 1)["revision"]["content_markdown"] == "Original body"
    assert note_history.settings() == {"enabled": True, "keep": 4}

    def transition(action):
        project = lifecycle.management_data(1)["project"]
        return lifecycle.transition(project_id=1, action=action, revision=project["revision"],
                                    confirmation_name=project["name"], confirmed=True, runtime=runtime)
    transition("archive")
    assert note_history.history(1)["count"] == 1
    transition("trash")
    with pytest.raises(ApplicationError) as error:
        compare(1, 1)
    assert error.value.status_code == 404
    transition("purge")
    with db.db_session() as connection:
        assert [row[0] for row in connection.execute("SELECT note_id FROM note_revisions")] == [2]
    recovery, = recovery_directory(database).glob("projmemo-pre-delete-*.sqlite3")
    assert inspect_backup(recovery)["note_history_count"] == 2


@pytest.mark.parametrize("fails", [False, True])
def test_v4_upgrade_and_failed_v5_recover_original_without_inventing_history(tmp_path, monkeypatch, fails):
    path = legacy_database(tmp_path / "v4.db")
    with closing(sqlite3.connect(path)) as connection, connection:
        for step in db.MIGRATIONS[1:4]:
            step.apply(connection)
            connection.execute("INSERT INTO schema_migrations(version,name) VALUES (?,?)", (step.version, step.name))
        connection.execute("PRAGMA user_version=4")
    before = logical_state(path)
    if fails:
        actual = db.MIGRATIONS[-1].apply
        def fail_after_ddl(connection):
            actual(connection)
            raise sqlite3.OperationalError("test-only v5 failure")
        patch_step(monkeypatch, 5, fail_after_ddl)
        with pytest.raises(db.MigrationError) as error:
            db.init_db(path)
        assert error.value.recovered and logical_state(path) == before
    else:
        db.init_db(path)
        validate_backup(path)
        assert inspect_backup(path)["note_history_count"] == 0
        assert not inspect_backup(path)["note_history_enabled"]
    saved, = snapshots(path)
    assert logical_state(saved) == before


@pytest.mark.parametrize("mutation", [
    "PRAGMA user_version=4", "DROP INDEX idx_note_revisions_order",
    "UPDATE note_revisions SET note_id=999", "UPDATE note_revisions SET recorded_at='invalid'",
])
def test_malformed_history_backup_is_rejected(database, mutation):
    note_history.save_settings(True, 20, True)
    edit(1, "Recorded")
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute(mutation)
    with pytest.raises(BackupValidationError):
        validate_backup(database)
