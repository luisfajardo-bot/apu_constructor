"""Acceso a la biblioteca de APUs de referencia (vive en corridas.db). Implementa
RepositorioReferencias.

Una fuente (un pliego) se escribe ENTERA, con todos sus APUs, en una transacción; si
ya existe —mismos entidad, tipo, clave y huella— se devuelve su id y no se toca nada.
Así el doble clic, o una corrida que falla después de guardar, no duplican ni dejan
una fuente a medias.

Como ComposicionesDB, comparte el archivo corridas.db y no tiene init_schema propio:
las tablas se crean con el resto del esquema (`db/corridas.sql`, cargado por
CorridasDB). LLEVA DINERO: nada de acá va a la IA.
"""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, Optional

from apu_tool import config

_FUENTE = ("entidad", "tipo", "clave", "objeto", "region", "huella", "cargado_por",
           "creado_en")
_APU = ("fuente_id", "item", "descripcion", "unidad", "grupo_ajuste", "costo_directo",
        "aiu_json", "precio_unitario", "componentes_ref_json")


def _params_apu(fuente_id: int, a: dict) -> tuple:
    return (fuente_id, a["item"], a["descripcion"], a["unidad"], a["grupo_ajuste"],
            a["costo_directo"], json.dumps(a["aiu"], ensure_ascii=False),
            a["precio_unitario"], json.dumps(a["componentes_ref"], ensure_ascii=False))


def _apu(r) -> dict:
    return {"item": r["item"], "descripcion": r["descripcion"], "unidad": r["unidad"],
            "grupo_ajuste": r["grupo_ajuste"], "costo_directo": r["costo_directo"],
            "aiu": json.loads(r["aiu_json"]) if r["aiu_json"] else None,
            "precio_unitario": r["precio_unitario"],
            "componentes_ref": json.loads(r["componentes_ref_json"])}


class ReferenciasDB:
    """Backend SQLite de la biblioteca de referencias."""

    def __init__(self, path: Path | str = config.CORRIDAS_DB_PATH):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            yield conn
            conn.commit()      # si algo levantó, se cierra sin commit: rollback
        finally:
            conn.close()

    def guardar_fuente(self, fuente: dict, apus: list[dict]) -> int:
        with self.connect() as conn:
            cur = conn.execute(
                f"INSERT INTO referencia_fuente ({', '.join(_FUENTE)}) "
                f"VALUES ({', '.join('?' * len(_FUENTE))}) "
                "ON CONFLICT (entidad, tipo, clave, huella) DO NOTHING",
                tuple(fuente[k] for k in _FUENTE))
            if cur.rowcount == 0:
                return int(conn.execute(
                    "SELECT id FROM referencia_fuente "
                    "WHERE entidad=? AND tipo=? AND clave=? AND huella=?",
                    (fuente["entidad"], fuente["tipo"], fuente["clave"],
                     fuente["huella"])).fetchone()["id"])
            fid = int(cur.lastrowid)
            conn.executemany(
                f"INSERT INTO referencia_apu ({', '.join(_APU)}) "
                f"VALUES ({', '.join('?' * len(_APU))})",
                [_params_apu(fid, a) for a in apus])
            return fid

    def apu(self, fuente_id: int, item: str) -> Optional[dict]:
        with self.connect() as conn:
            r = conn.execute(
                "SELECT * FROM referencia_apu WHERE fuente_id=? AND item=?",
                (int(fuente_id), item)).fetchone()
        return _apu(r) if r else None

    def apus_de_fuente(self, fuente_id: int) -> list[dict]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM referencia_apu WHERE fuente_id=? ORDER BY id",
                (int(fuente_id),)).fetchall()
        return [_apu(r) for r in rows]
