"""FastAPI dependencies."""
from core.database.db import get_db


def get_database():
    return get_db()