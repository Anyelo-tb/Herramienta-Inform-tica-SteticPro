from __future__ import annotations

import pytest

from database.connection import initialize_database
from database.seed import seed_initial_data


@pytest.fixture
def database_path(tmp_path):
    path = tmp_path / "steticpro_test.sqlite3"
    initialize_database(path)
    seed_initial_data(path)
    return path
