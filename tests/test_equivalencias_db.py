"""Equivalencias INVÍAS (ítem de pago -> APU): upsert por triple, sin dinero.

Este archivo prueba SQLite; `tests/test_equivalencias_paridad.py` corre LOS MISMOS
`CASOS` contra Postgres.
"""
import pytest

from apu_tool.datos.almacen import Almacen
from apu_tool.datos.repositorio import RepositorioEquivalencias


def eq(**kw) -> dict:
    base = {"item_pago": "320.1.1", "descripcion_norm": "SUBBASE GRANULAR CLASE A",
            "unidad_norm": "M3", "descripcion": "SUBBASE GRANULAR CLASE A",
            "unidad": "m3", "apu_codigo": "4556", "sin_equivalente": False,
            "confirmado_por": "yo@test.co", "confirmado_en": "2026-12-10T10:00:00"}
    return {**base, **kw}


def caso_guarda_y_lista(repo):
    g = repo.guardar_apu(eq())
    assert g["id"] and g["apu_codigo"] == "4556" and g["sin_equivalente"] is False
    assert [(e["item_pago"], e["apu_codigo"]) for e in repo.listar_apu()] == [
        ("320.1.1", "4556")]


def caso_mismo_triple_reemplaza(repo):
    a = repo.guardar_apu(eq())
    b = repo.guardar_apu(eq(apu_codigo="4489", confirmado_por="otra@test.co"))
    assert a["id"] == b["id"]                       # upsert: conserva el id
    [unica] = repo.listar_apu()
    assert (unica["apu_codigo"], unica["confirmado_por"]) == ("4489", "otra@test.co")


def caso_otro_triple_convive(repo):
    repo.guardar_apu(eq())
    repo.guardar_apu(eq(descripcion_norm="SUBBASE GRANULAR PARA BACHEO",
                        apu_codigo="4489"))
    assert len(repo.listar_apu()) == 2


def caso_sin_equivalente(repo):
    g = repo.guardar_apu(eq(apu_codigo=None, sin_equivalente=True))
    assert g["apu_codigo"] is None and g["sin_equivalente"] is True


def caso_incoherente_falla(repo):
    # `Exception` y no el tipo concreto: lo corren los dos backends.
    with pytest.raises(Exception):
        repo.guardar_apu(eq(apu_codigo=None, sin_equivalente=False))


CASOS = [caso_guarda_y_lista, caso_mismo_triple_reemplaza, caso_otro_triple_convive,
         caso_sin_equivalente, caso_incoherente_falla]


@pytest.fixture()
def repo(tmp_path):
    alm = Almacen(tmp_path / "p.db", tmp_path / "a.db", tmp_path / "c.db")
    alm.init_schema()
    return alm.equivalencias


@pytest.mark.parametrize("caso", CASOS, ids=lambda c: c.__name__)
def test_sqlite(repo, caso):
    caso(repo)


def test_el_almacen_cumple_el_contrato(repo):
    assert isinstance(repo, RepositorioEquivalencias)


def test_guarda_dentro_de_una_transaccion_externa(tmp_path):
    alm = Almacen(tmp_path / "p.db", tmp_path / "a.db", tmp_path / "c.db")
    alm.init_schema()
    with alm.transaccion("corridas") as conn:
        alm.equivalencias.guardar_apu(eq(), conn=conn)
    assert len(alm.equivalencias.listar_apu()) == 1
