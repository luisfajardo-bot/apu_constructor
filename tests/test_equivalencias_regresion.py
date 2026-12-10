"""Regresión de las equivalencias INVÍAS contra los dos pliegos reales.

Los pliegos NO se versionan: se salta si `APU_INVIAS_062_XLSX` / `APU_INVIAS_064_XLSX`
no apuntan al archivo. Las propuestas además necesitan la biblioteca local
(`data/apus.db`, no versionada).
"""
import os
from pathlib import Path

import pytest

from apu_tool.dominio.presupuesto_invias import leer_licitacion_invias, vista_sin_dinero


def _lectura(clave: str):
    ruta = os.environ.get(f"APU_INVIAS_{clave}_XLSX", "")
    if not ruta or not Path(ruta).is_file():
        pytest.skip(f"sin APU_INVIAS_{clave}_XLSX")
    return leer_licitacion_invias(ruta)


def _precio(c: dict) -> float:
    """Precio de UNA unidad de lo que cuenta la vista, sacado de la hoja."""
    g = c["grupo"]
    if g == "material":
        return c["precio"]
    if g == "equipo":
        return c["tarifa_hora"]
    if g == "mano_obra":
        return c["jornal_total"] / c["trabajadores"]       # jornal de una persona
    return c["tarifa"]                                       # transporte


@pytest.mark.parametrize("clave", ["062", "064"])
def test_la_vista_reconstruye_el_costo_directo(clave):
    """Σ(cantidad × precio de la hoja) = costo directo. Detecta el error de contar
    días de cuadrilla como jornales de una persona."""
    lectura = _lectura(clave)
    assert len(lectura.referencias) == 54
    for ref in lectura.referencias:
        filas = [c for c in ref["componentes_ref"] if c.get("valor")]
        vista = vista_sin_dinero(ref)
        assert len(vista) == len(filas), ref["item"]
        total = 0.0
        for c, v in zip(filas, vista):
            if v["unidad"] == "%MO":
                total += c["valor"]                          # herramienta menor
            else:
                total += v["cantidad"] * _precio(c)
        assert total == pytest.approx(ref["costo_directo"], abs=0.05), ref["item"]
