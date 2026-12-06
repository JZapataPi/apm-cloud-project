import os
import sys
import tempfile
from pathlib import Path

import pytest

# Base SQLite temporal para las pruebas (en producción es PostgreSQL).
_tmp = tempfile.mkdtemp()
os.environ["MES_DATABASE_URL"] = f"sqlite:///{Path(_tmp) / 'pruebas.db'}"
os.environ["MES_API_KEY"] = "clave-pruebas"
os.environ["MES_ACCESO_LIBRE"] = "false"  # las pruebas cubren el modo con contraseñas; el libre se prueba aparte
os.environ["MES_SEED_DEMO"] = "true"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient  # noqa: E402

from app.db import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture()
def cliente():
    Base.metadata.drop_all(engine)
    with TestClient(app) as c:  # el arranque crea las tablas y carga la semilla
        yield c


@pytest.fixture()
def db(cliente):
    with SessionLocal() as s:
        yield s


def entrar(c: TestClient, usuario: str) -> None:
    clave = "cremia2026" if usuario == "admin" else "demo2026"
    r = c.post("/api/auth/login", json={"usuario": usuario, "clave": clave})
    assert r.status_code == 200, r.text


PLANTA = {"X-API-Key": "clave-pruebas"}
