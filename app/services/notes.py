"""Project note mutations, including recording the prior version on edit."""

from ..db import db_session
from ..errors import ApplicationError
from ..validation import normalize_fields
from . import note_history
from .projects import get_project, touch_project


def add_note(
    *,
    project_id: int,
    category: str = 'note',
    title: str,
    content_markdown: str,
    priority: str = 'normal',
) -> int:
    category, title, content_markdown, priority = normalize_fields("note", locals())
    with db_session(write=True) as connection:
        get_project(connection, project_id)
        connection.execute(
            """
            INSERT INTO notes (project_id, category, title, content_markdown, priority)
            VALUES (?, ?, ?, ?, ?)
            """,
            (project_id, category, title.strip(), content_markdown.strip(), priority),
        )
        touch_project(connection, project_id)
    return int(project_id)


def update_note(
    *,
    note_id: int,
    category: str = 'note',
    title: str,
    content_markdown: str,
    priority: str = 'normal',
) -> int:
    values = normalize_fields("note", locals())
    with db_session(write=True) as connection:
        item = note_history.get_note(connection, note_id)
        project_id = item["project_id"]
        note_history.record_before_edit(connection, item, values)
        note_history.write_note(connection, note_id, values)
        touch_project(connection, project_id)
    return int(project_id)


def delete_note(*, note_id: int) -> int:
    with db_session(write=True) as connection:
        item = connection.execute(
            "SELECT project_id FROM notes WHERE id = ?", (note_id,)
        ).fetchone()
        if item is None:
            raise ApplicationError(status_code=404, detail="找不到此備註")
        project_id = item["project_id"]
        connection.execute("DELETE FROM notes WHERE id = ?", (note_id,))
        touch_project(connection, project_id)
    return int(project_id)
