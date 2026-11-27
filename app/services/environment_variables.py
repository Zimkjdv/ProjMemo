"""Project environment variable description mutations."""

from ..db import db_session
from ..errors import ApplicationError
from ..validation import normalize_fields
from .projects import get_project, touch_project


def add_environment_variable(
    *,
    project_id: int,
    key: str,
    environment: str = 'local',
    description: str = '',
    source_or_owner: str = '',
    is_secret: bool = False,
) -> int:
    key, environment, description, source_or_owner = normalize_fields("environment", locals())
    with db_session(write=True) as connection:
        get_project(connection, project_id)
        connection.execute(
            """
            INSERT INTO environment_variables
                (project_id, key, environment, description, source_or_owner, is_secret)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                project_id,
                key.strip(),
                environment,
                description.strip(),
                source_or_owner.strip(),
                int(is_secret),
            ),
        )
        touch_project(connection, project_id)
    return int(project_id)


def update_environment_variable(
    *,
    variable_id: int,
    key: str,
    environment: str = 'local',
    description: str = '',
    source_or_owner: str = '',
    is_secret: bool = False,
) -> int:
    key, environment, description, source_or_owner = normalize_fields("environment", locals())
    with db_session(write=True) as connection:
        item = connection.execute(
            "SELECT project_id FROM environment_variables WHERE id = ?", (variable_id,)
        ).fetchone()
        if item is None:
            raise ApplicationError(status_code=404, detail="找不到此環境變數")
        project_id = item["project_id"]
        connection.execute(
            """
            UPDATE environment_variables
            SET key = ?, environment = ?, description = ?, source_or_owner = ?,
                is_secret = ?, updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (
                key.strip(),
                environment,
                description.strip(),
                source_or_owner.strip(),
                int(is_secret),
                variable_id,
            ),
        )
        touch_project(connection, project_id)
    return int(project_id)


def delete_environment_variable(*, variable_id: int) -> int:
    with db_session(write=True) as connection:
        item = connection.execute(
            "SELECT project_id FROM environment_variables WHERE id = ?", (variable_id,)
        ).fetchone()
        if item is None:
            raise ApplicationError(status_code=404, detail="找不到此環境變數")
        project_id = item["project_id"]
        connection.execute("DELETE FROM environment_variables WHERE id = ?", (variable_id,))
        touch_project(connection, project_id)
    return int(project_id)
