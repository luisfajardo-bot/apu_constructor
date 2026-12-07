"""Mide, por pantalla, llamadas al repositorio, conexiones, tiempo y tamaño de respuesta.

Rendimiento, Fase 1 (docs/superpowers/specs/2026-12-07-rendimiento-fase-1-design.md).
Copia data/precios.db, data/apus.db y data/seguridad.db a un directorio temporal, arma
corridas sintéticas de N filas y pide cada pantalla por TestClient, con la autenticación
sustituida como en las pruebas. NO escribe en data/ y NO usa DATABASE_URL.

Uso: python scripts/medir_rendimiento.py [N_FILAS]   (por defecto 1939)
"""
from __future__ import annotations

import collections
import os
import random
import shutil
import sys
import tempfile
import time
from pathlib import Path

# Antes de importar apu_tool: con DATABASE_URL en el entorno, Almacen iría a Postgres
# (que en esta máquina puede ser producción) e ignoraría las rutas temporales.
for _var in ("DATABASE_URL", "TEST_DATABASE_URL", "APU_DB_BACKEND"):
    os.environ.pop(_var, None)

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from fastapi.testclient import TestClient  # noqa: E402

from apu_tool.datos.almacen import Almacen  # noqa: E402
from apu_tool.nucleo.models import CorridaItemRow, CorridaMeta, LicitacionItem  # noqa: E402
from apu_tool.servicio import corridas as svc  # noqa: E402
from apu_tool.servicio.app import create_app  # noqa: E402
from apu_tool.servicio.auth import usuario_actual  # noqa: E402
from tests.conftest import perfil_de_prueba  # noqa: E402

REPOS = ("precios", "apus", "corridas", "carpetas", "composiciones", "notas",
         "perfiles", "auditoria")
llamadas: collections.Counter = collections.Counter()

PANTALLAS = [
    ("Lista de APUs (pág. 1)", "GET", "/api/apus?limit=100"),
    ("Carpetas", "GET", "/api/carpetas"),
    ("Lista de corridas", "GET", "/api/corridas"),
    ("Abrir corrida activa", "GET", "/api/corridas/{activa}"),
    ("Abrir corrida congelada", "GET", "/api/corridas/{congelada}"),
    ("Detalle de fila congelada", "GET", "/api/corridas/{congelada}/items/7"),
    ("Congelar", "POST", "/api/corridas/{a_congelar}/congelar"),
]


def _envolver(alm: Almacen) -> None:
    """Cuenta cada método público de cada repo. `connect` cuenta conexiones: es lo más
    parecido a las idas y vueltas que se pagan contra Supabase."""
    for nombre in REPOS:
        repo = getattr(alm, nombre)
        for attr in dir(repo):
            if attr.startswith("_"):
                continue
            f = getattr(repo, attr)
            if not callable(f):
                continue

            def envuelta(*a, _f=f, _k=f"{nombre}.{attr}", **kw):
                llamadas[_k] += 1
                return _f(*a, **kw)

            setattr(repo, attr, envuelta)


def _preparar(destino: Path, n_filas: int) -> tuple[Almacen, dict[str, int]]:
    datos = RAIZ / "data"
    for nombre in ("precios.db", "apus.db", "seguridad.db"):
        shutil.copy2(datos / nombre, destino / nombre)
    alm = Almacen(destino / "precios.db", destino / "apus.db", destino / "corridas.db")
    alm.init_schema()
    raiz = alm.carpetas.crear("Medición", parent_id=None)
    for k in range(20):                       # que el N+1 de carpetas se vea
        alm.carpetas.crear(f"Sub {k}", parent_id=raiz)
    random.seed(1)                            # mismas corridas en master y en la rama
    indice = alm.apus.apu_index()
    ids: dict[str, int] = {}
    for etiqueta in ("activa", "congelada", "a_congelar"):
        cid = alm.corridas.crear_corrida(CorridaMeta(
            id=None, creada_en="2026-12-07T00:00:00", archivo=f"{etiqueta}.xlsx",
            turno_def="DIURNO", use_ai=False, estado="en_revision",
            carpeta_id=raiz, nombre=etiqueta))
        filas = []
        for s in range(n_filas):
            cod, nom, turno = random.choice(indice)
            filas.append(CorridaItemRow(
                seq=s,
                item=LicitacionItem(item=str(s), descripcion=nom, unidad="M2",
                                    cantidad=10.0, precio_contractual=100000.0,
                                    shift=turno),
                status="auto", apu_codigo=cod, apu_nombre=nom, unidad="M2", shift=turno,
                origen="historico", confianza=0.9, explicacion="", componentes=[],
                candidatos=[{"apu_codigo": cod, "apu_nombre": nom, "score": 0.9,
                             "motivo": "x"}] * 5))
        alm.corridas.guardar_items(cid, filas)
        ids[etiqueta] = cid
    svc.congelar(alm, ids["congelada"])
    return alm, ids


def main() -> None:
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 1939
    with tempfile.TemporaryDirectory() as tmp:
        alm, ids = _preparar(Path(tmp), n)
        app = create_app(almacen=alm)
        app.dependency_overrides[usuario_actual] = lambda: perfil_de_prueba("admin")
        cli = TestClient(app)              # sin `with`: no arranca el hilo del armador
        cli.get("/api/status")             # calentamiento: imports y primer acceso
        _envolver(alm)
        print(f"Corridas de {n} filas\n")
        print("| Pantalla | Llamadas al repo | Conexiones | Tiempo (ms) | Respuesta (KB) |")
        print("|---|---:|---:|---:|---:|")
        for etiqueta, metodo, ruta in PANTALLAS:
            llamadas.clear()
            t0 = time.perf_counter()
            r = cli.request(metodo, ruta.format(**ids))
            ms = (time.perf_counter() - t0) * 1000
            r.raise_for_status()
            conexiones = sum(v for k, v in llamadas.items() if k.endswith(".connect"))
            repo = sum(v for k, v in llamadas.items() if not k.endswith(".connect"))
            print(f"| {etiqueta} | {repo} | {conexiones} | {ms:.0f} "
                  f"| {len(r.content) / 1024:.0f} |")


if __name__ == "__main__":
    main()
