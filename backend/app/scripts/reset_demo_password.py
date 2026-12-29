
import asyncio
from getpass import getpass

from sqlalchemy.engine import make_url

from app.core.config import settings
from app.db.session import AsyncSessionLocal
from app.schemas.user import UserUpdate
from app.services.user_service import (
    get_user_by_email,
    update_user,
)


DEMO_EMAILS = {
    "admin@factorypulse.local",
    "manager@factorypulse.local",
    "technician@factorypulse.local",
    "operator@factorypulse.local",
}


async def reset_demo_password():
    database_url = make_url(settings.database_url)

    # Strict safety guard.
    if (
        settings.environment.strip().lower() != "demo"
        or database_url.database != "factorypulse_demo"
    ):
        raise SystemExit(
            "REFUSED: expected environment=demo "
            "and database=factorypulse_demo."
        )

    email = (
        input(
            "Account email [admin@factorypulse.local]: "
        ).strip().lower()
        or "admin@factorypulse.local"
    )

    if email not in DEMO_EMAILS:
        raise SystemExit("This is not an approved demo account.")

    password = getpass("Enter new password (minimum 12 characters): ")

    if len(password) < 12:
        raise SystemExit("Password must contain at least 12 characters.")

    confirmation = getpass("Confirm new password: ")

    if password != confirmation:
        raise SystemExit("Passwords do not match.")

    async with AsyncSessionLocal() as db:
        user = await get_user_by_email(db, email)

        if user is None:
            raise SystemExit(f"Demo account not found: {email}")

        await update_user(
            db,
            user,
            UserUpdate(password=password),
        )

    print(f"\nPassword reset successfully for: {email}")


if __name__ == "__main__":
    asyncio.run(reset_demo_password())
