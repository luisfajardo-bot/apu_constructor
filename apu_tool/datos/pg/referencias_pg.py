"""Backend Postgres de la biblioteca de referencias. Implementa RepositorioReferencias.
Port de referencias_db.py.

Duplica (no importa) `_FUENTE`/`_APU`/`_params_apu`/`_apu` del backend SQLite: ningún
módulo de este paquete importa de su gemelo `apu_tool/datos/*_db.py` (mismo criterio
que composiciones_pg.py).
"""
from __future__ import annotations

import json
from typing import Optional

from apu_tool.datos.pg.conexion import Conexion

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


class ReferenciasPg:
    def __init__(self, cx: Conexion):
        self.cx = cx

    def guardar_fuente(self, fuente: dict, apus: list[dict]) -> int:
        # Una conexión = una transacción: el pool hace commit al salir y rollback si
        # algo levanta, así que un APU que falla no deja la fuente a medias.
        with self.cx.connection() as conn:
            r = conn.execute(
                f"INSERT INTO corridas.referencia_fuente ({', '.join(_FUENTE)}) "
                f"VALUES ({', '.join(['%s'] * len(_FUENTE))}) "
                "ON CONFLICT (entidad, tipo, clave, huella) DO NOTHING RETURNING id",
                tuple(fuente[k] for k in _FUENTE)).fetchone()
            if r is None:
                return int(conn.execute(
                    "SELECT id FROM corridas.referencia_fuente "
                    "WHERE entidad=%s AND tipo=%s AND clave=%s AND huella=%s",
                    (fuente["entidad"], fuente["tipo"], fuente["clave"],
                     fuente["huella"])).fetchone()["id"])
            fid = int(r["id"])
            with conn.cursor() as cur:
                cur.executemany(
                    f"INSERT INTO corridas.referencia_apu ({', '.join(_APU)}) "
                    f"VALUES ({', '.join(['%s'] * len(_APU))})",
                    [_params_apu(fid, a) for a in apus])
            return fid

    def apu(self, fuente_id: int, item: str) -> Optional[dict]:
        with self.cx.connection() as conn:
            r = conn.execute(
                "SELECT * FROM corridas.referencia_apu WHERE fuente_id=%s AND item=%s",
                (int(fuente_id), item)).fetchone()
        return _apu(r) if r else None

    def apus_de_fuente(self, fuente_id: int) -> list[dict]:
        with self.cx.connection() as conn:
            rows = conn.execute(
                "SELECT * FROM corridas.referencia_apu WHERE fuente_id=%s ORDER BY id",
                (int(fuente_id),)).fetchall()
        return [_apu(r) for r in rows]
