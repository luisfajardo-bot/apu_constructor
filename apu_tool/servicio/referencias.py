"""Biblioteca de APUs de referencia: guardar la fuente de una licitación al crear la
corrida y leer el APU de una fila para el panel.

LLEVA DINERO (costo directo, AIU, precios de cada componente): es para la pantalla y
nunca entra a un payload hacia la IA.
"""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from apu_tool.datos.almacen import Almacen
from apu_tool.dominio.presupuesto import LecturaPresupuesto
from apu_tool.dominio.presupuesto_invias import huella
from apu_tool.nucleo.models import EntidadOrigen


def guardar_de_lectura(alm: Almacen, lectura: LecturaPresupuesto,
                       entidad: EntidadOrigen, cargado_por: str) -> int:
    """Guarda (o reusa) la fuente de la licitación con todos sus APUs.

    Atómico e idempotente: la huella es de las referencias YA parseadas, así que el
    mismo pliego da la misma fuente y el repo devuelve su id sin escribir nada."""
    fuente = {**lectura.fuente_referencia, "entidad": entidad.value,
              "tipo": "licitacion", "huella": huella(lectura.referencias),
              "cargado_por": cargado_por or "",
              "creado_en": datetime.now().isoformat(timespec="seconds")}
    return alm.referencias.guardar_fuente(fuente, lectura.referencias)


def referencia_de_item(alm: Almacen, corrida_id: int, seq: int) -> Optional[dict]:
    """El APU de referencia del ítem de pago de la fila, en la fuente de ESA corrida
    (valores regionales de esa licitación). None si la corrida no guardó fuente (IDU,
    plana) o la fila no tiene ítem de pago (el Rutinario)."""
    meta = alm.corridas.get_corrida(corrida_id)
    fid = (meta.origen or {}).get("referencia_fuente_id") if meta else None
    if not fid:
        return None
    fila = alm.corridas.get_item(corrida_id, seq)
    if fila is None or not fila.item.item_pago_original:
        return None
    return alm.referencias.apu(int(fid), fila.item.item_pago_original)
