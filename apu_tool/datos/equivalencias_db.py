"""Equivalencias INVÍAS confirmadas por personas (vive en corridas.db). Implementa
RepositorioEquivalencias.

Repo aparte por dominio, como ComposicionesDB y ReferenciasDB: comparte el archivo
corridas.db y no tiene init_schema propio (la tabla se crea con `db/corridas.sql`,
cargado por CorridasDB). SIN dinero: es lo único de INVÍAS que podría viajar a la IA.
"""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from apu_tool import config

_EQ = ("item_pago", "descripcion_norm", "unidad_norm", "descripcion", "unidad",
       "apu_codigo", "sin_equivalente", "confirmado_por", "confirmado_en")

_UPSERT = (
    f"INSERT INTO equivalencia_apu ({', '.join(_EQ)}) "
    f"VALUES ({', '.join('?' * len(_EQ))}) "
    "ON CONFLICT (item_pago, descripcion_norm, unidad_norm) DO UPDATE SET "
    "descripcion=excluded.descripcion, unidad=excluded.unidad, "
    "apu_codigo=excluded.apu_codigo, sin_equivalente=excluded.sin_equivalente, "
    "confirmado_por=excluded.confirmado_por, confirmado_en=excluded.confirmado_en "
    "RETURNING *")


def _eq(r) -> dict:
    return {"id": int(r["id"]), **{k: r[k] for k in _EQ},
            "sin_equivalente": bool(r["sin_equivalente"])}


def _params(eq: dict) -> tuple:
    return tuple(int(bool(eq[k])) if k == "sin_equivalente" else eq[k] for k in _EQ)


class EquivalenciasDB:
    """Backend SQLite de las equivalencias INVÍAS."""

    def __init__(self, path: Path | str = config.CORRIDAS_DB_PATH):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()      # si algo levantó, se cierra sin commit: rollback
        finally:
            conn.close()

    def listar_apu(self) -> list[dict]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM equivalencia_apu ORDER BY item_pago, id").fetchall()
        return [_eq(r) for r in rows]

    def guardar_apu(self, eq: dict, conn=None) -> dict:
        if conn is not None:
            return _eq(conn.execute(_UPSERT, _params(eq)).fetchone())
        with self.connect() as c:
            return _eq(c.execute(_UPSERT, _params(eq)).fetchone())
