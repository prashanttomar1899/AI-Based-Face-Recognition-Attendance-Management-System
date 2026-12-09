"""Owner-assisted local Admin password recovery CLI.

Usage (from backend/ directory):
    python -m app.cli_reset_admin_password --identifier <admin_username_or_email>
"""

import argparse
import getpass
import sys
from pathlib import Path

from sqlalchemy import func

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.api.deps import record_audit_log
from app.core.security import (
    generate_temporary_password,
    hash_password,
    revoke_all_user_sessions,
    validate_password_strength,
)
from app.db.database import SessionLocal
from app.db.init_db import init_database
from app.db.models import Admin


def reset_admin_password_cli(identifier: str, *, generate: bool = False) -> int:
    init_database()
    clean_id = identifier.strip()
    if not clean_id:
        print("Error: Admin username or email is required.", file=sys.stderr)
        return 1

    db = SessionLocal()
    try:
        admin = (
            db.query(Admin)
            .filter(
                (func.lower(Admin.username) == clean_id.lower())
                | (func.lower(Admin.email) == clean_id.lower())
            )
            .first()
        )
        if admin is None:
            print("Error: No matching Administrator account found.", file=sys.stderr)
            return 1

        if generate:
            new_password = generate_temporary_password(16)
        else:
            new_password = getpass.getpass("Enter new Administrator password: ")
            confirm_password = getpass.getpass("Confirm new Administrator password: ")
            if new_password != confirm_password:
                print("Error: Passwords do not match.", file=sys.stderr)
                return 1

        try:
            validate_password_strength(new_password)
        except ValueError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1

        admin.password_hash = hash_password(new_password)
        admin.token_version += 1
        revoke_all_user_sessions(db, "admin", admin.id)
        record_audit_log(
            db,
            actor_role="owner_cli",
            actor_id="local_server_cli",
            action="OWNER_CLI_PASSWORD_RESET",
            target_type="admin",
            target_id=admin.username,
            details="Administrator password reset via local server CLI",
        )
        db.commit()

        print(f"Administrator password updated for '{admin.username}'. All active sessions invalidated.")
        if generate:
            print(f"Generated temporary password (save securely, will not be shown again): {new_password}")
        return 0
    finally:
        db.close()


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Owner-assisted local Administrator password recovery CLI."
    )
    parser.add_argument(
        "--identifier",
        "-i",
        required=True,
        help="Existing Admin username or email address",
    )
    parser.add_argument(
        "--generate",
        action="store_true",
        help="Generate a strong random password instead of prompting interactively",
    )
    args = parser.parse_args()
    return reset_admin_password_cli(args.identifier, generate=args.generate)


if __name__ == "__main__":
    raise SystemExit(main())
