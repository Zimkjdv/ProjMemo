"""Project URL mutations."""

from ..db import db_session
from ..errors import ApplicationError
from ..validation import normalize_fields
from .projects import get_project, touch_project


def add_url(*, project_id: int, type: str = 'other', title: str, url: str, note: str = '') -> int:
    type, title, url, note = normalize_fields("url", locals())
    with db_session(write=True) as connection:
        get_project(connection, project_id)
        connection.execute(
            "INSERT INTO project_urls (project_id, type, title, url, note) VALUES (?, ?, ?, ?, ?)",
            (project_id, type, title.strip(), url.strip(), note.strip()),
        )
        touch_project(connection, project_id)
    return int(project_id)


def update_url(*, url_id: int, type: str = 'other', title: str, url: str, note: str = '') -> int:
    type, title, url, note = normalize_fields("url", locals())
    with db_session(write=True) as connection:
        item = connection.execute(
            "SELECT project_id FROM project_urls WHERE id = ?", (url_id,)
        ).fetchone()
        if item is None:
            raise ApplicationError(status_code=404, detail="找不到此 URL")
        project_id = item["project_id"]
        connection.execute(
            """
            UPDATE project_urls SET type = ?, title = ?, url = ?, note = ?
            WHERE id = ?
            """,
            (type, title.strip(), url.strip(), note.strip(), url_id),
        )
        touch_project(connection, project_id)
    return int(project_id)


def delete_url(*, url_id: int) -> int:
    with db_session(write=True) as connection:
        item = connection.execute(
            "SELECT project_id FROM project_urls WHERE id = ?", (url_id,)
        ).fetchone()
        if item is None:
            raise ApplicationError(status_code=404, detail="找不到此 URL")
        project_id = item["project_id"]
        connection.execute("DELETE FROM project_urls WHERE id = ?", (url_id,))
        touch_project(connection, project_id)
    return int(project_id)
