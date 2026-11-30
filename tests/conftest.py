"""Les tests unitaires tournent toujours en mode simulé, sur une base temporaire."""
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from bibliobot import base  # noqa: E402


@pytest.fixture(autouse=True)
def mode_simule(tmp_path, monkeypatch):
    monkeypatch.setenv("MODE", "simule")
    monkeypatch.setenv("SEUIL", "0.70")
    monkeypatch.setenv("DB_PATH", str(tmp_path / "test.db"))
    yield


@pytest.fixture
def conn():
    c = base.connexion_memoire()
    yield c
    c.close()
