"""Un `item_json` o `plan_json` con una clave que esta versión no conoce se lee igual.

Es lo que protege el solape de un deploy (la instancia vieja lee lo que escribió la
nueva) y un rollback. Los tres puntos de lectura pasan por el mismo helper."""
import json
from dataclasses import asdict

import pytest

from apu_tool.datos.almacen import Almacen
from apu_tool.nucleo.models import CorridaMeta, LicitacionItem, licitacion_item_desde_dict
from apu_tool.servicio import corridas as svc

ITEM = LicitacionItem(item="1", descripcion="EXCAVACIÓN MANUAL", unidad="M3",
                      cantidad=2.0, precio_contractual=1000.0, shift="DIURNO")


def test_el_helper_ignora_las_claves_desconocidas():
    assert licitacion_item_desde_dict({**asdict(ITEM), "campo_del_futuro": "x"}) == ITEM


def test_un_item_guardado_con_el_aiu_incluido_del_invias_se_rehidrata():
    # `aiu_incluido_pct` existió en la rama de INVÍAS fase A antes del 2026-12-09
    # (el Rutinario entraba CON AIU); planes e ítems guardados así se siguen leyendo.
    assert licitacion_item_desde_dict({**asdict(ITEM), "aiu_incluido_pct": 0.1}) == ITEM


def test_el_helper_sigue_exigiendo_los_campos_sin_default():
    d = asdict(ITEM)
    del d["descripcion"]
    with pytest.raises(TypeError):
        licitacion_item_desde_dict(d)


def test_plan_de_tolera_claves_desconocidas(tmp_path):
    alm = Almacen(precios_path=tmp_path / "p.db", apus_path=tmp_path / "a.db",
                  corridas_path=tmp_path / "c.db")
    alm.init_schema()
    cid = alm.corridas.crear_corrida(CorridaMeta(
        id=None, creada_en="2026-12-07T10:00:00", archivo="x.xlsx", turno_def="DIURNO",
        use_ai=None, estado="en_revision", cuadro_path=None, nombre="x"))
    alm.corridas.set_plan(cid, json.dumps([{**asdict(ITEM), "campo_del_futuro": 1}]))
    assert svc.plan_de(alm, cid) == [ITEM]
