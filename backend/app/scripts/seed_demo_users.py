
import asyncio
from getpass import getpass

from sqlalchemy.engine import make_url

from app.core.config import settings
from app.core.rbac import RoleName
from app.db.session import AsyncSessionLocal
from app.schemas.user import UserCreate
from app.services.role_service import get_role_by_name
from app.services.user_service import create_user, get_user_by_email


DEMO_USERS = [
    (
        RoleName.ADMIN,
        "admin@factorypulse.local",
        "FactoryPulse Demo Administrator",
    ),
    (
        RoleName.MANAGER,
        "manager@factorypulse.local",
        "Factory Operations Manager",
    ),
    (
        RoleName.TECHNICIAN,
        "technician@factorypulse.local",
        "Maintenance Technician",
    ),
    (
        RoleName.OPERATOR,
        "operator@factorypulse.local",
        "Production Operator",
    ),
]


def request_password(email: str) -> str:
    while True:
        password = getpass(
            f"Set password for {email} (minimum 12 characters): "
        )

        if len(password) < 12:
            print("Password must contain at least 12 characters.")
            continue

        confirmation = getpass("Confirm password: ")

        if password != confirmation:
            print("Passwords do not match. Try again.")
            continue

        return password


async def seed_demo_users() -> None:
    database_url = make_url(settings.database_url)

    # Strict safety guard: this script must only run against the demo DB.
    if (
        settings.environment.lower() != "demo"
        or database_url.database != "factorypulse_demo"
    ):
        raise SystemExit(
            "REFUSED: expected environment=demo "
            "and database=factorypulse_demo. No users were created."
        )

    async with AsyncSessionLocal() as db:
        # Verify that all four roles exist before creating any accounts.
        role_ids = {}

        for role_name, _, _ in DEMO_USERS:
            role = await get_role_by_name(db, role_name.value)

            if role is None:
                raise RuntimeError(
                    f"Missing role: {role_name.value}. "
                    "Run seed_rbac first."
                )

            role_ids[role_name] = role.id

        created_count = 0
        skipped_count = 0

        for role_name, email, full_name in DEMO_USERS:
            existing_user = await get_user_by_email(db, email)

            if existing_user is not None:
                if existing_user.role_id == role_ids[role_name]:
                    print(f"Already exists, unchanged: {email}")
                else:
                    print(
                        f"WARNING: {email} already exists with a different "
                        "role assignment. It was left unchanged."
                    )

                skipped_count += 1
                continue

            password = request_password(email)

            user = await create_user(
                db,
                UserCreate(
                    email=email,
                    full_name=full_name,
                    password=password,
                    role_id=role_ids[role_name],
                ),
            )

            # Avoid retaining the plaintext reference longer than needed.
            del password

            print(
                f"Created: {user.email} -> {role_name.value}"
            )
            created_count += 1

        print("\nDemo user seeding completed.")
        print(f"Created: {created_count}")
        print(f"Skipped: {skipped_count}")


if __name__ == "__main__":
    asyncio.run(seed_demo_users())
