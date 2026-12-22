# -*- coding: utf-8 -*-
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.db import resolve_db  # noqa: E402


@pytest.fixture(scope="session")
def db_path() -> Path:
    return resolve_db()
