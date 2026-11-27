"""Compatibility imports for project content mutations.

Import the feature's service module when adding new code.
"""

from .checklist import add_checklist_item as add_checklist_item
from .checklist import delete_checklist_item as delete_checklist_item
from .checklist import toggle_checklist as toggle_checklist
from .checklist import update_checklist_item as update_checklist_item
from .environment_variables import add_environment_variable as add_environment_variable
from .environment_variables import delete_environment_variable as delete_environment_variable
from .environment_variables import update_environment_variable as update_environment_variable
from .notes import add_note as add_note
from .notes import delete_note as delete_note
from .notes import update_note as update_note
from .urls import add_url as add_url
from .urls import delete_url as delete_url
from .urls import update_url as update_url
