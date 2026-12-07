"""La ruta comodín de la SPA sirve los archivos reales de la raíz de web/dist.

Antes devolvía index.html para TODO lo que no fuera /api ni /assets, incluido
/favicon.ico: el navegador recibía HTML en vez de la imagen y mostraba el ícono por
defecto. Ningún favicon se vio nunca en producción.
"""
from fastapi.testclient import TestClient

from apu_tool.datos.almacen import Almacen
from apu_tool.servicio import app as app_module


def _cliente(tmp_path, monkeypatch):
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<html>app</html>", encoding="utf-8")
    (dist / "favicon-32.png").write_bytes(b"\x89PNG\r\n\x1a\nfalso")
    (tmp_path / "secreto.txt").write_text("contenido secreto", encoding="utf-8")
    monkeypatch.setattr(app_module, "WEB_DIST", dist)
    alm = Almacen(precios_path=tmp_path / "p.db", apus_path=tmp_path / "a.db",
                  corridas_path=tmp_path / "c.db")
    alm.init_schema()
    return TestClient(app_module.create_app(almacen=alm))


def test_un_archivo_real_de_dist_se_sirve_como_archivo(tmp_path, monkeypatch):
    r = _cliente(tmp_path, monkeypatch).get("/favicon-32.png")
    assert r.status_code == 200
    assert r.headers["content-type"] == "image/png"
    assert r.content.startswith(b"\x89PNG")


def test_una_ruta_de_la_app_sigue_dando_index(tmp_path, monkeypatch):
    cli = _cliente(tmp_path, monkeypatch)
    for ruta in ("/", "/corridas", "/corridas/12", "/no-existe.png"):
        r = cli.get(ruta)
        assert r.status_code == 200 and r.text == "<html>app</html>", ruta


def test_no_se_sale_de_dist(tmp_path, monkeypatch):
    cli = _cliente(tmp_path, monkeypatch)
    for ruta in ("/../secreto.txt", "/%2e%2e/secreto.txt", "/..%2fsecreto.txt"):
        assert "secreto" not in cli.get(ruta).text, ruta


INMUTABLE = "public, max-age=31536000, immutable"


def test_assets_con_hash_se_cachean_para_siempre(tmp_path, monkeypatch):
    cli = _cliente(tmp_path, monkeypatch)
    (tmp_path / "dist" / "assets" / "index-abc123.js").write_text("console.log(1)",
                                                                   encoding="utf-8")
    r = cli.get("/assets/index-abc123.js")
    assert r.status_code == 200
    assert r.headers["cache-control"] == INMUTABLE
    r304 = cli.get("/assets/index-abc123.js", headers={"if-none-match": r.headers["etag"]})
    assert r304.status_code == 304
    assert r304.headers["cache-control"] == INMUTABLE


def test_asset_inexistente_da_404_sin_cache(tmp_path, monkeypatch):
    r = _cliente(tmp_path, monkeypatch).get("/assets/no-existe-zzz.js")
    assert r.status_code == 404
    assert "immutable" not in r.headers.get("cache-control", "")


def test_index_no_se_cachea(tmp_path, monkeypatch):
    cli = _cliente(tmp_path, monkeypatch)
    for ruta in ("/", "/corridas/12", "/index.html"):
        r = cli.get(ruta)
        assert r.text == "<html>app</html>", ruta
        assert r.headers["cache-control"] == "no-cache", ruta


def test_otros_archivos_de_la_raiz_sin_cambios(tmp_path, monkeypatch):
    r = _cliente(tmp_path, monkeypatch).get("/favicon-32.png")
    assert r.status_code == 200
    assert "cache-control" not in r.headers
