"""Create the first admin from ADMIN_USERNAME and ADMIN_PASSWORD at startup.

Runs only when no admin exists yet, so a later change of the .env values does
not overwrite or add accounts. Without an admin, nobody can create users.
"""

import logging

from compliance_search.auth import user_store
from compliance_search.auth.passwords import hash_password
from compliance_search.auth.user_store import StoredUser, UsernameTakenError
from compliance_search.clients.clients_config import load_auth_settings

logger = logging.getLogger(__name__)


def ensure_initial_admin() -> None:
    if any(user.role == "admin" for user in user_store.list_users()):
        return

    settings = load_auth_settings()
    if not settings.adminUsername or not settings.adminPassword:
        logger.warning("No admin exists. Set ADMIN_USERNAME and ADMIN_PASSWORD to create one.")
        return

    username = settings.adminUsername.strip().lower()
    try:
        user_store.create_user(StoredUser(
            username=username,
            display_name=username,
            password_hash=hash_password(settings.adminPassword),
            role="admin",
        ))
    except UsernameTakenError:
        # Only a non-admin with this name exists. Leave it alone and say so.
        logger.warning("ADMIN_USERNAME is taken by a non-admin user; no admin was created.")
        return
    logger.info("Created the initial admin user.")
