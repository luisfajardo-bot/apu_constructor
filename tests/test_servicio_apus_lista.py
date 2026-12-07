"""El costo mostrado en la biblioteca de APUs depende de la lista consultada."""
import pytest

from apu_tool.datos.almacen import Almacen
from apu_tool.dominio.pricing import PricingEngine
from apu_tool.nucleo.models import Apu, ApuComponent, Insumo
from apu_tool.servicio import apus as apus_svc


@pytest.fixture()
def alm(tmp_path):
    a = Almacen(tmp_path / "p.db", tmp_path / "a.db", tmp_path / "c.db")
    a.reset()
    a.corridas.init_schema()
    a.precios.insert_insumos([
        Insumo("6140", "ACERO 60000 PSI", "KG", "MATERIAL", 3500.0, "PRECIO IDU")])
    a.apus.insert_apus([Apu("NP-3002", "DEMOLICION", "M3", "DIURNO")])
    a.apus.insert_components([
        ApuComponent("NP-3002", "DIURNO", "6140", "ACERO 60000 PSI", "KG", 2.0, 3000.0)])
    return a


@pytest.fixture()
def np(alm):
    lid = alm.precios.crear_lista("NP Calle 13")
    iid = alm.precios.get_candidatos("6140")[0].id
    alm.precios.set_precio_por_id(iid, 4200.0, "ACTA NP", lista_id=lid)
    return lid


def test_listar_costea_con_la_lista(alm, np):
    assert apus_svc.listar(alm)["items"][0]["costo_unitario"] == 7000
    assert apus_svc.listar(alm, lista_id=np)["items"][0]["costo_unitario"] == 8400


def test_detalle_costea_con_la_lista(alm, np):
    d = apus_svc.detalle(alm, "NP-3002", "DIURNO", lista_id=np)
    assert d["costo_unitario"] == 8400
    assert d["composicion"][0]["fuente_precio"] == "ACTA NP"


def _biblioteca(tmp_path, n):
    a = Almacen(tmp_path / "p.db", tmp_path / "a.db", tmp_path / "c.db")
    a.reset()
    a.corridas.init_schema()
    a.precios.insert_insumos([Insumo(f"I{k}", f"INSUMO {k}", "KG", "MATERIAL",
                                     100.0 + k, "PRECIO IDU") for k in range(n)])
    a.apus.insert_apus([Apu(f"A{k}", f"APU {k}", "M3", "DIURNO") for k in range(n)])
    a.apus.insert_components([ApuComponent(f"A{k}", "DIURNO", f"I{k}", f"INSUMO {k}",
                                           "KG", 2.0, 100.0 + k) for k in range(n)])
    return a


def _contar_individuales(monkeypatch, a):
    n = {"get_components": 0, "get_candidatos": 0}
    for repo, nombre in ((a.apus, "get_components"), (a.precios, "get_candidatos")):
        original = getattr(repo, nombre)

        def contada(*args, _o=original, _n=nombre, **kw):
            n[_n] += 1
            return _o(*args, **kw)

        monkeypatch.setattr(repo, nombre, contada)
    return n


def test_listar_no_consulta_fila_por_fila(tmp_path, monkeypatch):
    """Las consultas individuales no crecen con las filas de la página: la composición y
    los precios vienen en lote (antes eran ~265 llamadas por página de 100)."""
    conteos = []
    for filas in (5, 40):
        d = tmp_path / str(filas)
        d.mkdir()
        a = _biblioteca(d, filas)
        n = _contar_individuales(monkeypatch, a)
        assert len(apus_svc.listar(a, limit=100)["items"]) == filas
        conteos.append(dict(n))
    assert conteos[0] == conteos[1]


def test_listar_costea_igual_con_y_sin_precarga(tmp_path, monkeypatch):
    a = _biblioteca(tmp_path, 12)
    con = apus_svc.listar(a, limit=100)["items"]
    monkeypatch.setattr(PricingEngine, "precargar", lambda self, claves: None)
    sin = apus_svc.listar(a, limit=100)["items"]
    assert con == sin
