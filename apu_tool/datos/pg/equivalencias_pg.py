"""Backend Postgres de las equivalencias INVÍAS. Implementa RepositorioEquivalencias.
Port de equivalencias_db.py; duplica (no importa) sus constantes, como
referencias_pg.py.
"""
from __future__ import annotations

from apu_tool.datos.pg.conexion import Conexion

_EQ = ("item_pago", "descripcion_norm", "unidad_norm", "descripcion", "unidad",
       "apu_codigo", "sin_equivalente", "confirmado_por", "confirmado_en")

_UPSERT = (
    f"INSERT INTO corridas.equivalencia_apu ({', '.join(_EQ)}) "
    f"VALUES ({', '.join(['%s'] * len(_EQ))}) "
    "ON CONFLICT (item_pago, descripcion_norm, unidad_norm) DO UPDATE SET "
    "descripcion=EXCLUDED.descripcion, unidad=EXCLUDED.unidad, "
    "apu_codigo=EXCLUDED.apu_codigo, sin_equivalente=EXCLUDED.sin_equivalente, "
    "confirmado_por=EXCLUDED.confirmado_por, confirmado_en=EXCLUDED.confirmado_en "
    "RETURNING *")


def _eq(r) -> dict:
    return {"id": int(r["id"]), **{k: r[k] for k in _EQ},
            "sin_equivalente": bool(r["sin_equivalente"])}


def _params(eq: dict) -> tuple:
    return tuple(bool(eq[k]) if k == "sin_equivalente" else eq[k] for k in _EQ)


class EquivalenciasPg:
    def __init__(self, cx: Conexion):
        self.cx = cx

    def listar_apu(self) -> list[dict]:
        with self.cx.connection() as conn:
            rows = conn.execute(
                "SELECT * FROM corridas.equivalencia_apu ORDER BY item_pago, id"
            ).fetchall()
        return [_eq(r) for r in rows]

    def guardar_apu(self, eq: dict, conn=None) -> dict:
        if conn is not None:
            return _eq(conn.execute(_UPSERT, _params(eq)).fetchone())
        with self.cx.connection() as c:
            return _eq(c.execute(_UPSERT, _params(eq)).fetchone())
