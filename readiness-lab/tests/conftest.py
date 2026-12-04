import sqlite3

import pytest

from triage_mcp.seed_db import seed


@pytest.fixture()
def db_file(tmp_path):
    """A freshly seeded temp database. Never touches triage_mcp/triage.db."""
    path = tmp_path / "triage_test.db"
    seed(path)
    return path


@pytest.fixture()
def con(db_file):
    connection = sqlite3.connect(f"file:{db_file}?mode=ro", uri=True)
    yield connection
    connection.close()
