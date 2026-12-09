"""Standalone database initialization CLI."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from app.db.init_db import init_database


if __name__ == "__main__":
    init_database()
    print("Database initialized successfully.")
