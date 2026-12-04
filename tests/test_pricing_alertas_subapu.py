"""El motor sabe qué se costeó DENTRO de los sub-APUs de un ítem (auditoría
2026-12-04, D-1): sin esto, un insumo sin precio adentro de un sub-APU no alertaba."""
import pytest

from apu_tool.datos.almacen import Almacen
from apu_tool.dominio.pricing import PricingEngine
from apu_tool.dominio.transporte import ContextoProyecto
from apu_tool.nucleo.models import Apu, ApuComponent, Insumo, ParametrosProyecto

D = "DIURNO"


def _sub(apu, cod, nombre, rend=1.0):
    return ApuComponent(apu, D, cod, nombre, "UN", rend, 999.0, tipo="apu", ref_shift=D)


@pytest.fixture()
def alm(tmp_path):
    a = Almacen(tmp_path / "p.db", tmp_path / "a.db", tmp_path / "c.db")
    a.reset()
    a.precios.insert_insumos([
        Insumo("6140", "ACERO 60000 PSI", "KG", "MATERIAL", 3500.0, "PRECIO IDU"),
        Insumo("9", "CEMENTO GRIS", "KG", "MATERIAL", 900.0, "COSTO INTERNO"),
    ])
    a.apus.insert_apus([Apu("A", "PADRE", "M3", D), Apu("B", "HIJO", "M3", D)])
    a.apus.insert_components([
        _sub("A", "B", "HIJO", 2.0),
        ApuComponent("B", D, "6140", "ACERO 60000 PSI", "KG", 1.0, 3000.0),
        ApuComponent("B", D, "9", "CEMENTO GRIS", "KG", 1.0, 800.0),
    ])
    return a


def _calidades(pares):
    return [(sub, c.insumo_codigo, c.calidad_cruce) for sub, c in pares]


def test_lista_np_insumo_sin_tarifa_dentro_del_subapu(alm):
    lid = alm.precios.crear_lista("NP Calle 13")
    iid = alm.precios.get_candidatos("6140")[0].id
    alm.precios.set_precio_por_id(iid, 4200.0, "ACTA NP", lista_id=lid)
    motor = PricingEngine(alm, lista_id=lid)
    costed, total = motor.cost_apu("A", D)
    assert total > 0 and costed[0].calidad_cruce == "apu"    # arriba se ve sano
    assert ("B", "9", "sin_precio_lista") in _calidades(
        motor.componentes_en_subapus(("A", D), costed))


def test_sub_sub_apu_huerfano_en_principal(alm):
    alm.apus.insert_apus([Apu("C", "ABUELO", "M3", D)])
    alm.apus.insert_components([
        _sub("C", "A", "PADRE"),
        ApuComponent("B", D, "0000", "INSUMO INEXISTENTE", "UN", 1.0, 700.0)])
    motor = PricingEngine(alm)
    costed, _ = motor.cost_apu("C", D)
    assert ("B", "0000", "huerfano") in _calidades(
        motor.componentes_en_subapus(("C", D), costed))


def test_subapu_usado_dos_veces_aparece_una_vez(alm):
    alm.apus.insert_components([_sub("A", "B", "HIJO", 5.0)])   # segunda línea con B
    motor = PricingEngine(alm)
    costed, _ = motor.cost_apu("A", D)
    pares = motor.componentes_en_subapus(("A", D), costed)
    assert [c.insumo_codigo for _s, c in pares] == ["6140", "9"]


def test_ciclo_no_cuelga_y_se_ve(alm):
    alm.apus.insert_components([_sub("B", "A", "PADRE")])      # A -> B -> A
    motor = PricingEngine(alm)
    costed, _ = motor.cost_apu("A", D)
    assert ("B", "A", "ciclo") in _calidades(motor.componentes_en_subapus(("A", D), costed))


def test_siembra_desde_lo_costeado_no_desde_la_biblioteca(alm):
    # El APU "X" no existe en la biblioteca: la fila se costea con su composición
    # guardada. El recorrido igual tiene que bajar a B.
    alm.apus.insert_components([
        ApuComponent("B", D, "0000", "INSUMO INEXISTENTE", "UN", 1.0, 700.0)])
    motor = PricingEngine(alm)
    costed, _ = motor.cost_components([_sub("X", "B", "HIJO")], (("X", D),), ("X", D))
    assert ("B", "0000", "huerfano") in _calidades(
        motor.componentes_en_subapus(("X", D), costed))


def test_sin_subapus_no_hay_nada(alm):
    motor = PricingEngine(alm)
    costed, _ = motor.cost_apu("B", D)
    assert motor.componentes_en_subapus(("B", D), costed) == ()
    assert motor.peaje_en_subapus(("B", D), costed) == ()


def test_peaje_sin_categoria_dentro_de_un_subapu(tmp_path):
    a = Almacen(tmp_path / "p.db", tmp_path / "a.db", tmp_path / "c.db")
    a.reset()
    a.precios.insert_insumos([
        Insumo("7462", "TRANSPORTE DE PETREOS", "M3-KM", "TRANSPORTES", 1000.0,
               "COSTO INTERNO"),
        Insumo("INT3", "PEAJE", "GLB", "", 8000.0, "COSTO INTERNO")])
    a.apus.insert_apus([Apu("P", "PADRE", "M3", D), Apu("S", "ACARREO", "M3", D)])
    a.apus.insert_components([
        _sub("P", "S", "ACARREO"),
        ApuComponent("S", D, "7462", "TRANSPORTE DE PETREOS", "M3-KM", 20.0, 1000.0),
        ApuComponent("S", D, "INT3", "PEAJE", "GLB", 1.0, 8000.0)])
    ctx = ContextoProyecto(
        params=ParametrosProyecto(km_granulares=32, peaje_granulares_aplica=True,
                                  peaje_granulares_valor=12400),
        clasificacion={})                                 # nada clasificado
    motor = PricingEngine(a, contexto=ctx)
    costed, _ = motor.cost_apu("P", D)
    assert motor.peaje_sin_categoria("P", D) is False     # P no tiene peaje propio
    assert motor.peaje_en_subapus(("P", D), costed) == ("S",)
