"""Recovery-point creation and retrieval through the regular HTTP entry points."""

from errno import EPERM
import os
import subprocess

import pytest

from app.backup import create_database_backup, recovery_directory, validate_backup
from app.backup_inspection import database_fingerprint
from app.db import db_session
from app.main import create_app
from app.runtime import VAULT_COOKIE_NAME
from app.services import vault
from tests.client import TestClient
from tests.test_backup_r11 import preview, restore, sources, token_from


@pytest.fixture(params=["restore-confirm", "restore-upload", "delete", "vault-change"])
def recovery_operation(request, sources):
    current, incoming = sources
    application = create_app()
    runtime = application.state.runtime
    with TestClient(application, follow_redirects=False) as client:
        operation = request.param
        password = "Synthetic primary passphrase"
        key = vault.setup(runtime, password, password)
        session = vault.issue_session(runtime, key, None)
        client.cookies.set(VAULT_COOKIE_NAME, session, domain="127.0.0.1", path="/")

        if operation == "restore-confirm":
            kind = "restore"
            plan = token_from(preview(client, incoming))
            submit = lambda: restore(client, plan)
        elif operation == "restore-upload":
            kind = "restore"
            upload = {"backup_file": ("incoming.sqlite3", incoming.read_bytes())}
            submit = lambda: client.post("/settings/backup/restore", files=upload)
        elif operation == "delete":
            kind = "delete"
            with db_session(write=True) as connection:
                connection.execute("UPDATE projects SET deleted_at = CURRENT_TIMESTAMP WHERE id = 1")
                revision, name = connection.execute("SELECT revision, name FROM projects WHERE id = 1").fetchone()
            data = {"revision": revision, "confirmation_name": name, "confirmed": "true"}
            submit = lambda: client.post("/projects/1/lifecycle/purge", data=data)
        else:
            kind = "vault-change"
            new_password = "Synthetic replacement passphrase"
            data = {"current_master_password": password, "new_master_password": new_password,
                    "confirm_new_password": new_password, "confirm_password_change": "true"}
            submit = lambda: client.post("/settings/vault/change-password", data=data)

        yield current, kind, client, submit


def test_ordinary_recovery_point_is_listed_downloadable_and_valid(recovery_operation):
    current, kind, client, submit = recovery_operation
    original = database_fingerprint(current)
    assert client.get("/settings/vault/status").json()["unlocked"]
    response = submit()
    assert response.status_code == 303, response.text
    assert database_fingerprint(current) != original
    assert not client.get("/settings/vault/status").json()["unlocked"]

    snapshot, = recovery_directory(current).glob(f"projmemo-pre-{kind}-*.sqlite3")
    assert snapshot.name in client.get("/settings/backup").text
    downloaded = client.get(f"/settings/backup/files/{snapshot.name}")
    assert downloaded.status_code == 200
    independent_copy = current.parent / "downloaded.sqlite3"
    independent_copy.write_bytes(downloaded.content)
    validate_backup(independent_copy)
    assert database_fingerprint(independent_copy) == original


@pytest.mark.parametrize("link_kind", ["symlink", "junction"])
def test_linked_recovery_directory_rejects_operation_before_changes(recovery_operation, link_kind):
    current, _, client, submit = recovery_operation
    directory = recovery_directory(current)
    target = current.parent / "other-storage"
    target.mkdir()
    existing = target / "projmemo-pre-restore-20261019-010000-000001.sqlite3"
    create_database_backup(current, existing)
    if link_kind == "junction":
        if os.name != "nt":
            pytest.skip("Directory junctions require Windows")
        result = subprocess.run(["cmd.exe", "/d", "/c", "mklink", "/J", directory.name, target.name],
                                cwd=current.parent, capture_output=True, check=True)
        assert directory.is_junction(), result.stdout
    else:
        try:
            directory.symlink_to(target, target_is_directory=True)
        except OSError as error:
            if error.errno == EPERM or getattr(error, "winerror", None) == 1314:
                pytest.skip("This test account cannot create directory symlinks")
            raise
        assert directory.is_symlink()

    try:
        before = current.read_bytes()
        original_recovery_file = existing.read_bytes()
        client.post("/settings/language", data={"language": "en"})
        assert client.get("/settings/vault/status").json()["unlocked"]

        response = submit()
        assert response.status_code == 400, response.text
        assert "Recovery-point directories cannot be links." in response.text
        assert current.read_bytes() == before
        assert client.get("/settings/vault/status").json()["unlocked"]
        assert list(target.iterdir()) == [existing]
        assert existing.read_bytes() == original_recovery_file
        assert not list(current.parent.glob(".projmemo-upload-*"))

        assert existing.name not in client.get("/settings/backup").text
        assert client.get(f"/settings/backup/files/{existing.name}").status_code == 404
        assert client.post(f"/settings/backup/files/{existing.name}/preview").status_code == 404
    finally:
        if link_kind == "junction":
            directory.rmdir()
        else:
            directory.unlink()
