"""Biblioteca de APUs de referencia: guardado atómico e idempotente.

Este archivo prueba SQLite. La paridad con Postgres (`tests/test_referencias_paridad.py`)
corre LOS MISMOS casos (`CASOS`): una lista aparte se desincroniza el día que alguien
agrega un caso en un solo lado.
"""
import pytest

from apu_tool.datos.almacen import Almacen
from apu_tool.datos.repositorio import RepositorioReferencias


def fuente(**kw) -> dict:
    base = {"entidad": "INVIAS", "tipo": "licitacion", "clave": "LP-DEO-SGI-999-2026",
            "objeto": "MANTENIMIENTO DEL CORREDOR DE PRUEBA",
            "region": "PRESUPUESTO OBRA CORREDOR PRUEBA - FICTICIO (9999)",
            "huella": "a" * 64, "cargado_por": "yo@test.co",
            "creado_en": "2026-12-07T10:00:00"}
    return {**base, **kw}


def apu(item: str = "232.1.1", **kw) -> dict:
    base = {"item": item, "descripcion": "MEZCLA DENSA EN CALIENTE MDC-19",
            "unidad": "M3", "grupo_ajuste": "GRUPO 3",
            "costo_directo": 9077.992297958439,
            "aiu": {"a": 0.2, "i": 0.05, "u": 0.05}, "precio_unitario": 11801,
            "componentes_ref": [{"grupo": "material", "descripcion": "MATERIAL DE SUBBASE",
                                 "codigo_insumo": "", "unidad": "M3", "cantidad": 1.2,
                                 "precio": 50000.0, "valor": 60000.0}]}
    return {**base, **kw}


def caso_guarda_y_lee(repo):
    fid = repo.guardar_fuente(fuente(), [apu(), apu("700.1", descripcion="LÍNEAS")])
    assert repo.apu(fid, "232.1.1") == apu()          # el costo directo vuelve crudo
    assert repo.apu(fid, "700.1")["descripcion"] == "LÍNEAS"


def caso_idempotente(repo):
    primera = repo.guardar_fuente(fuente(), [apu()])
    segunda = repo.guardar_fuente(fuente(cargado_por="otra@test.co"),
                                  [apu(), apu("700.1")])
    assert primera == segunda
    assert repo.apu(primera, "700.1") is None          # la fuente existente no se toca


def caso_otra_huella_es_otra_fuente(repo):
    vieja = repo.guardar_fuente(fuente(), [apu()])
    nueva = repo.guardar_fuente(fuente(huella="b" * 64), [apu(costo_directo=1.0)])
    assert vieja != nueva                              # append-only: la vieja se conserva
    assert repo.apu(vieja, "232.1.1")["costo_directo"] == 9077.992297958439
    assert repo.apu(nueva, "232.1.1")["costo_directo"] == 1.0


def caso_falla_a_mitad_no_deja_fuente(repo):
    # El segundo APU viola el NOT NULL de costo_directo: la transacción entera se cae.
    # `Exception` y no el tipo concreto porque el caso lo corren los dos backends
    # (sqlite3.IntegrityError / psycopg NotNullViolation).
    with pytest.raises(Exception):
        repo.guardar_fuente(fuente(), [apu(), apu("700.1", costo_directo=None)])
    # Si la fuente hubiera quedado (sin APUs), este guardado chocaría con ella,
    # devolvería su id y NO escribiría el APU: por eso leerlo prueba que no quedó nada.
    fid = repo.guardar_fuente(fuente(), [apu()])
    assert repo.apu(fid, "232.1.1") is not None


def caso_apu_inexistente(repo):
    fid = repo.guardar_fuente(fuente(), [apu()])
    assert repo.apu(fid, "999.9") is None
    assert repo.apu(fid + 1000, "232.1.1") is None


def caso_apus_de_fuente(repo):
    fid = repo.guardar_fuente(fuente(), [apu(), apu("700.1", descripcion="LÍNEAS")])
    otra = repo.guardar_fuente(fuente(huella="c" * 64), [apu("999.1")])
    assert [a["item"] for a in repo.apus_de_fuente(fid)] == ["232.1.1", "700.1"]
    assert [a["item"] for a in repo.apus_de_fuente(otra)] == ["999.1"]
    assert repo.apus_de_fuente(fid + otra + 1000) == []


CASOS = [caso_guarda_y_lee, caso_idempotente, caso_otra_huella_es_otra_fuente,
         caso_falla_a_mitad_no_deja_fuente, caso_apu_inexistente,
         caso_apus_de_fuente]


@pytest.fixture()
def repo(tmp_path):
    alm = Almacen(tmp_path / "p.db", tmp_path / "a.db", tmp_path / "c.db")
    alm.init_schema()
    return alm.referencias


@pytest.mark.parametrize("caso", CASOS, ids=lambda c: c.__name__)
def test_sqlite(repo, caso):
    caso(repo)


def test_el_almacen_cumple_el_contrato(repo):
    assert isinstance(repo, RepositorioReferencias)
