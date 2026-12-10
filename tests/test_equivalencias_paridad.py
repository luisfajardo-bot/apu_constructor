"""Paridad SQLite ↔ Postgres de las equivalencias: los mismos `CASOS`.

Se saltan sin TEST_DATABASE_URL. OJO: hacen DROP SCHEMA — solo contra el Postgres
local desechable (127.0.0.1:55433), nunca contra producción.
"""
import os

import pytest

from tests.test_equivalencias_db import CASOS

pytest.importorskip("psycopg", reason="psycopg no instalado")
URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="sin TEST_DATABASE_URL")


@pytest.fixture()
def repo_pg():
    from apu_tool.datos.pg.conexion import Conexion
    from apu_tool.datos.pg.corridas_pg import CorridasPg
    from apu_tool.datos.pg.equivalencias_pg import EquivalenciasPg
    cx = Conexion(URL)
    CorridasPg(cx).reset()          # la tabla vive en el schema corridas
    yield EquivalenciasPg(cx)
    cx.cerrar()


@pytest.mark.parametrize("caso", CASOS, ids=lambda c: c.__name__)
def test_postgres(repo_pg, caso):
    caso(repo_pg)
