"""Contrato HTTP de las equivalencias INVÍAS."""
from apu_tool.datos.almacen import Almacen
from apu_tool.servicio import corridas
from apu_tool.servicio.app import create_app
from tests.conftest import cliente
from tests.test_servicio_equivalencias import DESC, _corrida, _item


def _body(apu="4556", masivo=False):
    return {"equivalencias": [{"item_pago": "320.1.1", "descripcion": DESC,
                               "unidad": "m3", "apu_codigo": apu,
                               "sin_equivalente": apu is None}],
            "masivo": masivo}


def test_get_devuelve_la_previa(tmp_path):
    alm, cid = _corrida(tmp_path)
    r = cliente(create_app(almacen=alm), rol="consulta").get(
        f"/api/corridas/{cid}/equivalencias-invias")
    assert r.status_code == 200
    assert r.json()["renglones"][0]["candidatos"][0]["apu_codigo"] == "4556"


def test_post_confirma_y_devuelve_la_corrida(tmp_path):
    alm, cid = _corrida(tmp_path)
    r = cliente(create_app(almacen=alm), rol="editor").post(
        f"/api/corridas/{cid}/equivalencias-invias/apu", json=_body())
    assert r.status_code == 200
    cuerpo = r.json()
    assert cuerpo["aplicadas"] == [0, 1]
    assert cuerpo["corrida"]["items"][0]["apu_codigo"] == "4556"


def test_post_exige_editor(tmp_path):
    alm, cid = _corrida(tmp_path)
    r = cliente(create_app(almacen=alm), rol="consulta").post(
        f"/api/corridas/{cid}/equivalencias-invias/apu", json=_body())
    assert r.status_code == 403


def test_errores(tmp_path):
    alm, cid = _corrida(tmp_path)
    cli = cliente(create_app(almacen=alm), rol="editor")
    assert cli.get(f"/api/corridas/{cid + 99}/equivalencias-invias").status_code == 404
    r = cli.post(f"/api/corridas/{cid}/equivalencias-invias/apu", json=_body("NO-EXISTE"))
    assert r.status_code == 400 and "NO-EXISTE" in r.json()["detail"]


def test_corrida_sin_referencias_da_404(tmp_path):
    alm = Almacen(tmp_path / "p.db", tmp_path / "a.db", tmp_path / "c.db")
    alm.init_schema()
    cid = corridas.construir_corrida(alm, "lic.xlsx", [_item(1)], "DIURNO",
                                     use_ai=False)
    r = cliente(create_app(almacen=alm), rol="consulta").get(
        f"/api/corridas/{cid}/equivalencias-invias")
    assert r.status_code == 404 and "referencia" in r.json()["detail"]


def test_get_comparar(tmp_path):
    alm, cid = _corrida(tmp_path)
    cli = cliente(create_app(almacen=alm), rol="consulta")
    url = f"/api/corridas/{cid}/equivalencias-invias/comparar"
    r = cli.get(url, params={"item_pago": "320.1.1", "apu_codigo": "4556",
                             "turno": "DIURNO"})
    assert r.status_code == 200
    assert r.json()["apu"][0]["coincide"] is True
    assert cli.get(f"/api/corridas/{cid + 99}/equivalencias-invias/comparar",
                   params={"item_pago": "x", "apu_codigo": "y"}).status_code == 404
