"""Handover checklist mutations."""

from ..db import db_session
from ..errors import ApplicationError
from ..validation import normalize_fields
from .projects import get_project, touch_project


def add_checklist_item(
    *,
    project_id: int,
    category: str = 'other',
    title: str,
    description: str = '',
    owner: str = '',
    note: str = '',
) -> int:
    category, title, description, owner, note = normalize_fields("checklist", locals())
    with db_session(write=True) as connection:
        get_project(connection, project_id)
        connection.execute(
            """
            INSERT INTO checklist_items
                (project_id, category, title, description, owner, note)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (project_id, category, title.strip(), description.strip(), owner.strip(), note.strip()),
        )
        touch_project(connection, project_id)
    return int(project_id)


def toggle_checklist(*, item_id: int) -> int:
    with db_session(write=True) as connection:
        item = connection.execute(
            "SELECT project_id, completed FROM checklist_items WHERE id = ?", (item_id,)
        ).fetchone()
        if item is None:
            raise ApplicationError(status_code=404, detail="找不到此交接項目")
        connection.execute(
            """
            UPDATE checklist_items
            SET completed = ?, updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (0 if item["completed"] else 1, item_id),
        )
        touch_project(connection, item["project_id"])
        project_id = item["project_id"]
    return int(project_id)


def update_checklist_item(
    *,
    item_id: int,
    category: str = 'other',
    title: str,
    description: str = '',
    owner: str = '',
    note: str = '',
) -> int:
    category, title, description, owner, note = normalize_fields("checklist", locals())
    with db_session(write=True) as connection:
        item = connection.execute(
            "SELECT project_id FROM checklist_items WHERE id = ?", (item_id,)
        ).fetchone()
        if item is None:
            raise ApplicationError(status_code=404, detail="找不到此交接項目")
        project_id = item["project_id"]
        connection.execute(
            """
            UPDATE checklist_items
            SET category = ?, title = ?, description = ?, owner = ?, note = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (category, title.strip(), description.strip(), owner.strip(), note.strip(), item_id),
        )
        touch_project(connection, project_id)
    return int(project_id)


def delete_checklist_item(*, item_id: int) -> int:
    with db_session(write=True) as connection:
        item = connection.execute(
            "SELECT project_id FROM checklist_items WHERE id = ?", (item_id,)
        ).fetchone()
        if item is None:
            raise ApplicationError(status_code=404, detail="找不到此交接項目")
        project_id = item["project_id"]
        connection.execute("DELETE FROM checklist_items WHERE id = ?", (item_id,))
        touch_project(connection, project_id)
    return int(project_id)
