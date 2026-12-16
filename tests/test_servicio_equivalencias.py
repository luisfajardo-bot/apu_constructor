"""Servicio de equivalencias INVÍAS: previa del diálogo y confirmar (guardar + aplicar)."""
import pytest

from apu_tool.datos.almacen import Almacen
from apu_tool.nucleo.models import Apu, ApuComponent, Insumo, LicitacionItem
from apu_tool.servicio import corridas, equivalencias as svc
from tests.test_referencias_db import fuente
from tests.test_servicio_rebuscar import _componer

DESC = "SUBBASE GRANULAR CLASE A"


def _ref(item="320.1.1", desc=DESC, unidad="m3"):
    return {"item": item, "descripcion": desc, "unidad": unidad, "grupo_ajuste": "",
            "costo_directo": 1000.0, "aiu": None, "precio_unitario": 1300,
            "componentes_ref": [
                {"grupo": "material", "descripcion": "Material de subbase granular",
                 "codigo_insumo": "", "unidad": "m3", "cantidad": 1.3,
                 "precio": 500.0, "valor": 650.0}]}


def _item(n, item_pago="320.1.1", desc=DESC, unidad="m3"):
    return LicitacionItem(item=str(n), descripcion=desc, unidad=unidad, cantidad=10.0,
                          precio_contractual=1000.0, shift="DIURNO",
                          capitulo_codigo="3", capitulo_nombre="PAVIMENTOS",
                          item_pago_original=item_pago)


def _corrida(tmp_path, items=None, refs=None):
    alm = Almacen(tmp_path / "p.db", tmp_path / "a.db", tmp_path / "c.db")
    alm.init_schema()
    alm.precios.insert_insumos([Insumo("100", "Material granular", "M3", "GRAN",
                                       500.0, "COSTO INTERNO")])
    for cod, nom in (("4556", "SUBBASE GRANULAR CLASE A SBG_A"),
                     ("4489", "SUBBASE GRANULAR CLASE B SBG_B")):
        alm.apus.insert_apus([Apu(cod, nom, "M3", "DIURNO", "VIAS")])
        alm.apus.insert_components([ApuComponent(cod, "DIURNO", "100",
                                                 "Material granular", "M3", 1.3, 500.0)])
    fid = alm.referencias.guardar_fuente(fuente(), refs or [_ref()])
    cid = corridas.construir_corrida(
        alm, "lic.xlsx", items or [_item(1), _item(2)], "DIURNO", use_ai=False,
        origen={"referencia_fuente_id": fid})
    # Las filas quedan sin APU o con lo que diga el matcher; para los tests de filtros
    # se reasignan a mano. Se deja todo en `new` para que el punto de partida sea claro.
    return alm, cid


def _eq(apu="4556", **kw):
    return {"item_pago": "320.1.1", "descripcion": DESC, "unidad": "m3",
            "apu_codigo": apu, "sin_equivalente": apu is None, **kw}


def test_previa_un_renglon_por_triple_con_propuesta(tmp_path):
    alm, cid = _corrida(tmp_path)
    p = svc.previa(alm, cid)
    assert p["editable"] is True
    [r] = p["renglones"]
    assert (r["item_pago"], r["seqs"], r["estado"]) == ("320.1.1", [0, 1], "propuesta")
    assert r["capitulo_nombre"] == "PAVIMENTOS"
    assert r["candidatos"][0]["apu_codigo"] == "4556"


def test_previa_sin_referencias(tmp_path):
    alm = Almacen(tmp_path / "p.db", tmp_path / "a.db", tmp_path / "c.db")
    alm.init_schema()
    cid = corridas.construir_corrida(alm, "lic.xlsx", [_item(1)], "DIURNO",
                                     use_ai=False)
    with pytest.raises(svc.SinReferencias):
        svc.previa(alm, cid)
    assert svc.previa(alm, cid + 99) is None


def test_confirmar_guarda_aplica_y_audita(tmp_path):
    alm, cid = _corrida(tmp_path)
    res = svc.confirmar(alm, cid, [_eq()], masivo=False, actor=None)
    assert res["aplicadas"] == [0, 1] and res["salteadas"] == []
    assert res["guardadas"][0]["estado"] == "guardada"
    filas = res["corrida"]["items"]
    assert {(f["apu_codigo"], f["status"]) for f in filas} == {("4556", "confirmed")}
    [g] = alm.equivalencias.listar_apu()
    assert (g["descripcion_norm"], g["unidad_norm"]) == (DESC, "M3")
    assert svc.previa(alm, cid)["renglones"][0]["estado"] == "guardada"
    eventos, _total = alm.auditoria.listar(accion="equivalencia_invias.confirmar")
    assert len(eventos) == 1


def test_tanda_con_triple_repetido_se_rechaza_sin_guardar(tmp_path):
    alm, cid = _corrida(tmp_path)
    with pytest.raises(ValueError, match="repetido"):
        svc.confirmar(alm, cid, [_eq(), _eq(apu="4489")], masivo=False, actor=None)
    assert alm.equivalencias.listar_apu() == []


def test_sin_equivalente_no_toca_filas(tmp_path):
    alm, cid = _corrida(tmp_path)
    antes = {f["seq"]: f["apu_codigo"] for f in corridas.vista_corrida(alm, cid)["items"]}
    res = svc.confirmar(alm, cid, [_eq(apu=None)], masivo=False, actor=None)
    assert res["aplicadas"] == []
    assert {f["seq"]: f["apu_codigo"] for f in res["corrida"]["items"]} == antes
    assert svc.previa(alm, cid)["renglones"][0]["estado"] == "sin_equivalente"


def test_saltea_costo_manual_y_confirmada_con_otro_apu(tmp_path):
    alm, cid = _corrida(tmp_path, items=[_item(1), _item(2), _item(3)])
    corridas.confirmar_items(alm, cid, [1], apu_codigo="4489", shift="DIURNO")
    corridas.igualar_costo_al_contractual(alm, cid, [2])
    res = svc.confirmar(alm, cid, [_eq()], masivo=False, actor=None)
    assert res["aplicadas"] == [0]
    assert res["salteadas"] == [{"seq": 1, "motivo": "confirmada_con_otro_apu"},
                                {"seq": 2, "motivo": "costo_manual"}]


def test_reemplazar_una_equivalencia_corrige_sus_filas(tmp_path):
    alm, cid = _corrida(tmp_path)
    svc.confirmar(alm, cid, [_eq("4489")], masivo=False, actor=None)
    res = svc.confirmar(alm, cid, [_eq("4556")], masivo=False, actor=None)
    assert res["aplicadas"] == [0, 1] and res["salteadas"] == []
    assert {f["apu_codigo"] for f in res["corrida"]["items"]} == {"4556"}


def test_composicion_en_curso_solo_se_saltea_en_masivo(tmp_path):
    alm, cid = _corrida(tmp_path)
    _componer(alm, cid, 0, "propuesta")
    res = svc.confirmar(alm, cid, [_eq()], masivo=True, actor=None)
    assert res["salteadas"] == [{"seq": 0, "motivo": "composicion_en_curso"}]
    res = svc.confirmar(alm, cid, [_eq()], masivo=False, actor=None)
    assert 0 in res["aplicadas"]


def test_triple_que_no_esta_en_la_corrida_da_error(tmp_path):
    alm, cid = _corrida(tmp_path)
    with pytest.raises(ValueError):
        svc.confirmar(alm, cid, [_eq(descripcion="OTRA COSA")], masivo=False,
                      actor=None)


def test_apu_inexistente_da_error_y_no_guarda(tmp_path):
    alm, cid = _corrida(tmp_path)
    with pytest.raises(ValueError):
        svc.confirmar(alm, cid, [_eq("NO-EXISTE")], masivo=False, actor=None)
    assert alm.equivalencias.listar_apu() == []


def test_congelada_no_deja_confirmar_y_la_previa_no_es_editable(tmp_path):
    alm, cid = _corrida(tmp_path)
    corridas.confirmar_items(alm, cid, [0, 1], apu_codigo="4556", shift="DIURNO")
    corridas.congelar(alm, cid)
    assert svc.previa(alm, cid)["editable"] is False
    with pytest.raises(corridas.CorridaCongelada):
        svc.confirmar(alm, cid, [_eq()], masivo=False, actor=None)


def test_cambio_y_apu_borrado(tmp_path):
    alm, cid = _corrida(tmp_path)
    alm.equivalencias.guardar_apu({
        "item_pago": "320.1.1", "descripcion_norm": "OTRA DESCRIPCION",
        "unidad_norm": "M3", "descripcion": "OTRA DESCRIPCION", "unidad": "m3",
        "apu_codigo": "4489", "sin_equivalente": False, "confirmado_por": "x",
        "confirmado_en": "2026-12-01T10:00:00"})
    r = svc.previa(alm, cid)["renglones"][0]
    assert r["estado"] == "cambio" and r["anterior"]["apu_codigo"] == "4489"
    alm.equivalencias.guardar_apu({
        "item_pago": "320.1.1", "descripcion_norm": DESC, "unidad_norm": "M3",
        "descripcion": DESC, "unidad": "m3", "apu_codigo": "BORRADO",
        "sin_equivalente": False, "confirmado_por": "x",
        "confirmado_en": "2026-12-02T10:00:00"})
    assert svc.previa(alm, cid)["renglones"][0]["estado"] == "apu_borrado"


def test_comparar_trae_las_dos_composiciones_sin_dinero(tmp_path):
    from apu_tool.dominio.privacy import assert_no_money
    alm, cid = _corrida(tmp_path)
    c = svc.comparar(alm, cid, "320.1.1", "4556", "NOCTURNO")
    assert_no_money(c)
    assert c["turno"] == "DIURNO"          # 4556 no tiene nocturno: cae al gemelo
    [inv] = c["invias"]
    assert (inv["grupo"], inv["nombre"], inv["coincide"]) == (
        "material", "Material de subbase granular", True)
    assert c["apu"] == [{"codigo": "100", "nombre": "Material granular", "unidad": "M3",
                         "rendimiento": 1.3, "coincide": True}]


def test_comparar_casos_borde(tmp_path):
    alm, cid = _corrida(tmp_path)
    c = svc.comparar(alm, cid, "999.9", "NO-EXISTE", "DIURNO")
    assert (c["invias"], c["apu"], c["turno"]) == ([], [], None)
    assert svc.comparar(alm, cid + 99, "320.1.1", "4556", "DIURNO") is None
