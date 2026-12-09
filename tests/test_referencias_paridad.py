"""Paridad SQLite ↔ Postgres de la biblioteca de referencias: los mismos `CASOS`.

Se saltan sin TEST_DATABASE_URL. OJO: hacen DROP SCHEMA — solo contra el Postgres
local desechable (127.0.0.1:55433), nunca contra producción (ver el guard autouse de
tests/conftest.py).
"""
import os

import pytest

from tests.test_referencias_db import CASOS

pytest.importorskip("psycopg", reason="psycopg no instalado")
URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="sin TEST_DATABASE_URL")


@pytest.fixture()
def repo_pg():
    from apu_tool.datos.pg.conexion import Conexion
    from apu_tool.datos.pg.corridas_pg import CorridasPg
    from apu_tool.datos.pg.referencias_pg import ReferenciasPg
    cx = Conexion(URL)
    CorridasPg(cx).reset()          # las tablas viven en el schema corridas
    yield ReferenciasPg(cx)
    cx.cerrar()


@pytest.mark.parametrize("caso", CASOS, ids=lambda c: c.__name__)
def test_postgres(repo_pg, caso):
    caso(repo_pg)
