from psycopg.errors import UniqueViolation
from sqlalchemy.exc import IntegrityError


def is_duplicate_service_name(
    exc: IntegrityError,
) -> bool:
    original = exc.orig
    return (
        isinstance(original, UniqueViolation)
        and original.diag.constraint_name == "services_name_key"
    )
