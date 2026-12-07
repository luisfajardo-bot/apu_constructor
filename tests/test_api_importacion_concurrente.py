"""Las 8 importaciones de Excel corren en el threadpool (no bloquean el event loop del
único worker) y, entre ellas, siguen sin solaparse como antes (spec, punto 6)."""
import inspect
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from apu_tool.datos.almacen import Almacen
from apu_tool.servicio import autoria, rutas
from apu_tool.servicio.app import create_app
from tests.conftest import cliente

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
IMPORTADORES = ("previsualizar_corrida", "crear_corrida", "preview_lineas",
                "importar_lineas", "insumos_importar_preview", "insumos_importar",
                "apus_importar_preview", "apus_importar")


def test_las_importaciones_no_son_corrutinas():
    """Un `async def` que parsea con openpyxl congela a todo el servidor mientras dura.
    Un `def` lo corre FastAPI en su threadpool."""
    for nombre in IMPORTADORES:
        assert not inspect.iscoroutinefunction(getattr(rutas, nombre)), nombre


def test_dos_importaciones_no_se_solapan(tmp_path, monkeypatch):
    alm = Almacen(precios_path=tmp_path / "p.db", apus_path=tmp_path / "a.db",
                  corridas_path=tmp_path / "c.db")
    alm.init_schema()
    cli = cliente(create_app(almacen=alm), rol="admin")
    dentro, soltar = threading.Event(), threading.Event()
    activos, maximo = [0], [0]
    guarda = threading.Lock()

    def lento(_alm, _contenido):
        with guarda:
            activos[0] += 1
            maximo[0] = max(maximo[0], activos[0])
        dentro.set()
        soltar.wait(timeout=10)
        with guarda:
            activos[0] -= 1
        return {"filas": []}

    monkeypatch.setattr(autoria, "preview_importar_apus", lento)

    def postear():
        return cli.post("/api/apus/importar/preview",
                        files={"archivo": ("a.xlsx", b"x", XLSX)})

    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(postear)
        assert dentro.wait(timeout=10)
        f2 = pool.submit(postear)
        time.sleep(0.5)              # tiempo de sobra para que la segunda entre si puede
        # Mientras una importación corre, el resto de la app responde.
        assert cli.get("/api/status").status_code == 200
        soltar.set()
        r1, r2 = f1.result(timeout=20), f2.result(timeout=20)

    assert r1.status_code == r2.status_code == 200
    assert maximo[0] == 1
