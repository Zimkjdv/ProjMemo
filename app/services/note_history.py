"""Local note revisions and explicit recovery operations."""

from difflib import unified_diff
from hashlib import sha256
import json

from ..db import db_session
from ..errors import ApplicationError
from ..migrations import NOTE_HISTORY_MAX
from .projects import get_project, touch_project


NOTE_FIELDS = ("category", "title", "content_markdown", "priority")
HISTORY_PAGE_SIZE = 20


def _policy(connection):
    row = connection.execute("SELECT note_history_enabled, note_history_keep FROM app_settings WHERE id = 1").fetchone()
    return {"enabled": bool(row[0]), "keep": row[1]}


def settings():
    with db_session() as connection:
        return _policy(connection)


def save_settings(enabled: bool, keep: int, acknowledged: bool):
    if not 1 <= keep <= NOTE_HISTORY_MAX:
        raise ApplicationError(400, "請輸入 1 至 100 的保留份數。")
    with db_session(write=True) as connection:
        if enabled and not _policy(connection)["enabled"] and not acknowledged:
            raise ApplicationError(400, "請先確認備註歷程的明文保存範圍。")
        connection.execute("UPDATE app_settings SET note_history_enabled = ?, note_history_keep = ? WHERE id = 1",
                           (int(enabled), keep))


def get_note(connection, note_id):
    note = None
    if -(2**63) <= note_id < 2**63:
        note = connection.execute("SELECT * FROM notes WHERE id = ?", (note_id,)).fetchone()
    if note is None:
        raise ApplicationError(404, "找不到此備註")
    return note


def _values(row):
    return tuple(row[field] for field in NOTE_FIELDS)


def _record(connection, note):
    connection.execute(
        "INSERT INTO note_revisions (note_id, category, title, content_markdown, priority) VALUES (?, ?, ?, ?, ?)",
        (note["id"], *_values(note)),
    )


def record_before_edit(connection, note, values):
    if _policy(connection)["enabled"] and _values(note) != values:
        _record(connection, note)


def write_note(connection, note_id, values):
    connection.execute(
        "UPDATE notes SET category = ?, title = ?, content_markdown = ?, priority = ?, "
        "updated_at = CURRENT_TIMESTAMP WHERE id = ?",
        (*values, note_id),
    )


def _revision(connection, note_id, version_id):
    row = None
    if -(2**63) <= version_id < 2**63:
        row = connection.execute("SELECT * FROM note_revisions WHERE note_id = ? AND id = ?",
                                 (note_id, version_id)).fetchone()
    if row is None:
        raise ApplicationError(404, "找不到此備註版本。")
    return row


def _marker(*values):
    return sha256(json.dumps(values, ensure_ascii=True).encode()).hexdigest()


def _restore_marker(note, revision, newest):
    return _marker(note["id"], note["project_id"], note["updated_at"], _values(note),
                   revision["id"], revision["recorded_at"], _values(revision), newest)


def _inventory(connection, note_id):
    return connection.execute(
        "SELECT COUNT(*), MAX(id) FROM note_revisions WHERE note_id = ?", (note_id,),
    ).fetchone()


def _comparison(note, revision):
    current, former = note["content_markdown"], revision["content_markdown"]
    limit = 100000
    comparison = {"current": current[:limit], "former": former[:limit], "diff": None,
                  "body_changed": current != former}
    if len(current) <= limit and len(former) <= limit:
        before, after = current.splitlines(keepends=True), former.splitlines(keepends=True)
        if len(before) + len(after) <= 1500:
            lines = list(unified_diff(before, after))[2:]
            comparison["diff"] = "\n".join(line.rstrip("\r\n") for line in lines)
    return comparison


def history(note_id: int, *, version_id: int | None = None, page: int = 1):
    with db_session() as connection:
        note = get_note(connection, note_id)
        project = get_project(connection, note["project_id"])
        policy = _policy(connection)
        count, newest = _inventory(connection, note_id)
        pages = max(1, (count + HISTORY_PAGE_SIZE - 1) // HISTORY_PAGE_SIZE)
        page = min(max(page, 1), pages)
        versions = connection.execute(
            "SELECT id, substr(title, 1, 200) AS title, recorded_at FROM note_revisions WHERE note_id = ? "
            "ORDER BY id DESC LIMIT ? OFFSET ?", (note_id, HISTORY_PAGE_SIZE, (page - 1) * HISTORY_PAGE_SIZE),
        ).fetchall()
        revision = _revision(connection, note_id, version_id) if version_id is not None else None
    return {"note": note, "project": project, "policy": policy, "versions": versions,
            "page": page, "pages": pages, "count": count,
            "cleanup_marker": _marker(note_id, count, newest, policy["keep"]),
            "revision": revision, "comparison": _comparison(note, revision) if revision is not None else None,
            "restore_marker": _restore_marker(note, revision, newest) if revision is not None else ""}


def restore(note_id: int, version_id: int, expected: str, confirmed: bool):
    if not confirmed:
        raise ApplicationError(400, "請確認要復原這份備註版本。")
    with db_session(write=True) as connection:
        note = get_note(connection, note_id)
        get_project(connection, note["project_id"])
        revision = _revision(connection, note_id, version_id)
        _, newest = _inventory(connection, note_id)
        if expected != _restore_marker(note, revision, newest):
            raise ApplicationError(409, "備註已變更，請重新比較後再復原。")
        _record(connection, note)
        write_note(connection, note_id, _values(revision))
        touch_project(connection, note["project_id"])


def cleanup(note_id: int, mode: str, expected: str, confirmed: bool):
    if mode not in {"older", "all"} or not confirmed:
        raise ApplicationError(400, "請確認要清理這筆備註的歷程。")
    with db_session(write=True) as connection:
        note = get_note(connection, note_id)
        get_project(connection, note["project_id"])
        keep = _policy(connection)["keep"]
        count, newest = _inventory(connection, note_id)
        if expected != _marker(note_id, count, newest, keep):
            raise ApplicationError(409, "備註歷程或保留設定已變更，請重新確認。")
        if mode == "all":
            connection.execute("DELETE FROM note_revisions WHERE note_id = ?", (note_id,))
        else:
            connection.execute(
                "DELETE FROM note_revisions WHERE note_id = ? AND id NOT IN ("
                "SELECT id FROM note_revisions WHERE note_id = ? ORDER BY id DESC LIMIT ?)",
                (note_id, note_id, keep),
            )
