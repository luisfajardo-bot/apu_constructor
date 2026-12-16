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


import time

from apu_tool import config
from apu_tool.dominio.equivalencias_invias import indice_de_biblioteca

# Pares revisados contra la composición. El 320.1.1 se extiende con motoniveladora
# (4161), no a mano (4556, el que salía por nombre). El 330.1.1 no está: la biblioteca
# no tiene base clase A mecanizada sin reciclado.
PARES = {"320.1.1": "4161", "460.1P": "7751", "661.1.3": "3978",
         "701.1.1": "5241", "700.1P": "5225"}


def _almacen_local():
    if not Path(config.APUS_DB_PATH).is_file():
        pytest.skip("sin data/apus.db local")
    from apu_tool.datos.almacen import Almacen
    return Almacen(config.PRECIOS_DB_PATH, config.APUS_DB_PATH, config.CORRIDAS_DB_PATH)


def test_los_pares_medidos_salen_de_primeros_y_rapido():
    lectura = _lectura("062")
    alm = _almacen_local()
    # El mejor de 3: el tiempo de una sola corrida depende de lo que más esté corriendo
    # en la máquina (con la CPU ocupada por otros procesos, una corrida sola pasaba del
    # tope sin que el código cambiara). El tope no se mueve.
    dt = float("inf")
    for _ in range(3):
        t0 = time.perf_counter()
        indice, _nombres = indice_de_biblioteca(alm)
        tops = {ref["item"]: indice.candidatos(ref["descripcion"], ref["unidad"],
                                               vista_sin_dinero(ref), "DIURNO")
                for ref in lectura.referencias}
        dt = min(dt, time.perf_counter() - t0)
    for item, codigo in PARES.items():
        assert tops[item] and tops[item][0]["apu_codigo"] == codigo, (item, tops[item])
    assert dt < 2.0, f"propuestas del 062 en {dt:.2f} s"
