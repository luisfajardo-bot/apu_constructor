"""La única regla de asignación directa: código del presupuesto (IDU) o equivalencia
INVÍAS confirmada. La usan el armado y volver a buscar."""
from apu_tool.datos.almacen import Almacen
from apu_tool.dominio.assemble import Assembler
from apu_tool.nucleo.models import Apu, ApuComponent, Insumo, LicitacionItem
from apu_tool.servicio import corridas


def _alm(tmp_path):
    alm = Almacen(tmp_path / "p.db", tmp_path / "a.db", tmp_path / "c.db")
    alm.init_schema()
    alm.precios.insert_insumos([Insumo("100", "Material granular", "M3", "GRAN",
                                       50000.0, "COSTO INTERNO")])
    alm.apus.insert_apus([Apu("4556", "BASE ESTABILIZADA SBG_A", "M3",
                              "DIURNO", "VIAS")])
    alm.apus.insert_components([ApuComponent("4556", "DIURNO", "100",
                                             "Material granular", "M3", 1.3, 50000.0)])
    return alm


def _item(**kw):
    base = dict(item="1", descripcion="SUBBASE GRANULAR CLASE A", unidad="m3",
                cantidad=10.0, precio_contractual=100000.0, shift="DIURNO",
                item_pago_original="320.1.1")
    return LicitacionItem(**{**base, **kw})


def _equivalencia(alm, **kw):
    base = {"item_pago": "320.1.1", "descripcion_norm": "SUBBASE GRANULAR CLASE A",
            "unidad_norm": "M3", "descripcion": "SUBBASE GRANULAR CLASE A",
            "unidad": "m3", "apu_codigo": "4556", "sin_equivalente": False,
            "confirmado_por": "yo@test.co", "confirmado_en": "2026-12-10T10:00:00"}
    alm.equivalencias.guardar_apu({**base, **kw})


def test_equivalencia_con_triple_exacto(tmp_path):
    alm = _alm(tmp_path)
    _equivalencia(alm)
    cod, expl = Assembler(alm).codigo_directo(_item())
    assert cod == "4556" and "Equivalencia INVÍAS 320.1.1 → 4556" in expl


def test_triple_distinto_no_aplica(tmp_path):
    alm = _alm(tmp_path)
    _equivalencia(alm)
    a = Assembler(alm)
    assert a.codigo_directo(_item(descripcion="SUBBASE GRANULAR PARA BACHEO")) is None
    assert a.codigo_directo(_item(unidad="m2")) is None
    assert a.codigo_directo(_item(item_pago_original="")) is None


def test_sin_equivalente_y_apu_borrado_no_aplican(tmp_path):
    alm = _alm(tmp_path)
    _equivalencia(alm, apu_codigo=None, sin_equivalente=True)
    assert Assembler(alm).codigo_directo(_item()) is None
    _equivalencia(alm, apu_codigo="NO-EXISTE", sin_equivalente=False)
    assert Assembler(alm).codigo_directo(_item()) is None


def test_el_codigo_del_presupuesto_gana(tmp_path):
    alm = _alm(tmp_path)
    alm.apus.insert_apus([Apu("9999", "OTRO", "M3", "DIURNO", "VIAS")])
    _equivalencia(alm)
    cod, expl = Assembler(alm).codigo_directo(_item(codigo_sugerido="9999"))
    assert cod == "9999" and "código del presupuesto" in expl


def test_el_armado_la_usa(tmp_path):
    alm = _alm(tmp_path)
    _equivalencia(alm)
    cid = corridas.construir_corrida(alm, "lic.xlsx", [_item()], "DIURNO",
                                     use_ai=False)
    [fila] = corridas.vista_corrida(alm, cid)["items"]
    assert (fila["apu_codigo"], fila["status"]) == ("4556", "auto")


def test_volver_a_buscar_la_usa(tmp_path):
    alm = _alm(tmp_path)
    cid = corridas.construir_corrida(alm, "lic.xlsx", [_item()], "DIURNO",
                                     use_ai=False)
    assert corridas.vista_corrida(alm, cid)["items"][0]["apu_codigo"] is None
    _equivalencia(alm)
    previa = corridas.rebuscar(alm, cid)
    assert [p["apu_propuesto"]["codigo"] for p in previa["propuestas"]] == ["4556"]
