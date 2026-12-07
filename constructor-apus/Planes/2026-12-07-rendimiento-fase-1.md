> Espejo automático — no editar aquí. Fuente: `docs/superpowers/plans/2026-12-07-rendimiento-fase-1.md`

# Rendimiento, Fase 1 (ganancias seguras): plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** que la lista de APUs, las carpetas, la lista de corridas, abrir una corrida, el
detalle de una fila y congelar hagan muchas menos consultas y menos trabajo de Python, sin
cambiar ningún costo, total ni alerta.

**Architecture:** son cambios puntuales en cuatro capas. En el repositorio (`datos/`,
SQLite y Postgres) entran tres métodos en lote nuevos y `get_items` deja de traer la foto.
Los servicios (`servicio/apus.py`, `carpetas.py`, `corridas.py`) los usan y precargan solo
lo que se costea en vivo. En las rutas (`servicio/rutas.py`), las vistas salen como
`JSONResponse` directo y las importaciones pasan a correr fuera del event loop. Al final van
los encabezados de caché (`servicio/app.py`) y un poll más calmado (`web/src/pages/Corrida.tsx`).

**Tech Stack:** Python 3.12, FastAPI/Starlette, SQLite (stdlib), psycopg 3 (Postgres),
pytest, React + Vite + vitest.

**Spec:** `docs/superpowers/specs/2026-12-07-rendimiento-fase-1-design.md`

## Global Constraints

- **Ningún costo, total, alerta ni dato visible cambia.** La única excepción es el poll del
  armado: 15 s en vez de 5 s.
- **Invariante #1 (CLAUDE.md):** nada de esto toca payloads hacia la IA. No le pases
  dinero a la IA.
- **Persistencia aislada en `apu_tool/datos/`:** no metas SQL crudo en `servicio/`. Excepción:
  las pruebas pueden usar `alm.corridas.connect()` para preparar datos.
- **Cada método nuevo del repositorio va en los dos backends** (`datos/*_db.py` y
  `datos/pg/*_pg.py`) y en el `Protocol` de `datos/repositorio.py`, con su prueba de contrato.
- **Español** en nombres de dominio, comentarios y mensajes. Hablar de tú, sin voseo.
- **Nunca uses `DATABASE_URL` ni `TEST_DATABASE_URL`.** Pueden apuntar a producción. Las
  pruebas de Postgres se saltan solas en local y corren en el CI.
- **Rama:** `perf/fase-1-ganancias-seguras` (ya existe, ya estás en ella). Nada va a
  master sin OK explícito del usuario.
- **Frontend:** verifica con `npm run build` (corre `tsc -b`), no con `tsc --noEmit`.
- **Commits:** terminan con `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- **No agregues archivos que no son tuyos** (`git status` muestra varios sin seguimiento
  que son del usuario): agrega siempre por ruta, nunca `git add -A` ni `git add .`.

---

### Task 1: Script de medición y línea base

**Files:**
- Create: `scripts/medir_rendimiento.py`

**Interfaces:**
- Consumes: `Almacen`, `create_app`, `usuario_actual`, `tests.conftest.perfil_de_prueba`,
  `servicio.corridas.congelar` (todos existentes).
- Produces: `python scripts/medir_rendimiento.py [N]` imprime una tabla markdown con
  llamadas al repositorio, conexiones, ms y KB por pantalla. La Task 10 lo vuelve a correr.

- [ ] **Step 1: Escribir el script**

```python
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
```

- [ ] **Step 2: Probarlo rápido con pocas filas**

Run: `python scripts/medir_rendimiento.py 50`
Expected: una tabla de 7 filas sin excepción. Si `alm.carpetas.crear` no acepta
`parent_id=` por nombre, revisa su firma en `apu_tool/datos/carpetas_db.py` y ajusta.

- [ ] **Step 3: Tomar la línea base completa**

Run: `python scripts/medir_rendimiento.py > "C:/Users/LUIS~1.FAJ/AppData/Local/Temp/claude/s/395372056199/scratchpad/medicion_antes.md"`
Expected: el archivo tiene la tabla. Tarda (congelar 1939 filas son unos 18 s). No lo
agregues al repo: la Task 10 lo pega en el reporte.

- [ ] **Step 4: Commit**

```bash
git add scripts/medir_rendimiento.py
git commit -m "chore(perf): script de medicion por pantalla (llamadas, conexiones, ms)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 2: Repositorio: lecturas sin foto, foto por fila, fotos en lote, conteo por carpeta

**Files:**
- Modify: `apu_tool/datos/repositorio.py` (Protocols `RepositorioCorridas` ~línea 211 y `RepositorioCarpetas` ~línea 407)
- Modify: `apu_tool/datos/corridas_db.py` (`set_snapshot`/`get_snapshots` ~línea 325, `get_items`/`get_item` ~línea 568)
- Modify: `apu_tool/datos/pg/corridas_pg.py` (`set_snapshot`/`get_snapshots` ~línea 227, `get_items`/`get_item` ~línea 476)
- Modify: `apu_tool/datos/carpetas_db.py` (después de `contar_corridas`, ~línea 98)
- Modify: `apu_tool/datos/pg/carpetas_pg.py` (después de `contar_corridas`, ~línea 73)
- Test: `tests/test_corridas_contrato.py`

**Interfaces:**
- Produces:
  - `RepositorioCorridas.get_snapshot(corrida_id: int, seq: int) -> Optional[dict]`. Da
    `None` si la fila no existe o no tiene foto.
  - `RepositorioCorridas.set_snapshots(corrida_id: int, fotos: dict[int, dict]) -> None`:
    todas en una conexión y una transacción. Con `{}` no hace nada.
  - `RepositorioCarpetas.contar_corridas_por_carpeta() -> dict[int, int]`: solo trae las
    carpetas con al menos una corrida.
  - `get_items` / `get_item` devuelven exactamente lo mismo, pero sin leer `snapshot_json`.

- [ ] **Step 1: Escribir las pruebas de contrato que fallan**

Agrega al final de `tests/test_corridas_contrato.py`:

```python
# ---- rendimiento, fase 1 -------------------------------------------------------------

@pytest.fixture(params=_BACKENDS)
def repo_y_carpetas(request, tmp_path):
    """(corridas, carpetas) sobre la MISMA base: el conteo por carpeta cruza los dos."""
    if request.param == "sqlite":
        from apu_tool.datos.carpetas_db import CarpetasDB
        r, cx = _corridas_sqlite(tmp_path)
        c = CarpetasDB(tmp_path / "corridas.db")
    else:
        from apu_tool.datos.pg.carpetas_pg import CarpetasPg
        r, cx = _corridas_postgres(tmp_path)
        c = CarpetasPg(cx)
    yield r, c
    if cx is not None:
        cx.cerrar()


def test_get_items_sin_foto_devuelve_lo_mismo(repo):
    cid = _corrida_con(repo, _item(0, 1000.0), _item(1, 2000.0))
    antes = repo.get_items(cid)
    repo.set_snapshot(cid, 0, {"costo_unitario": 5.0, "composicion": []})
    assert repo.get_items(cid) == antes
    assert repo.get_item(cid, 0) == antes[0]


def test_get_snapshot_de_una_fila(repo):
    cid = _corrida_con(repo, _item(0, 1000.0), _item(1, 2000.0))
    repo.set_snapshot(cid, 1, {"costo_unitario": 7.0})
    assert repo.get_snapshot(cid, 1) == {"costo_unitario": 7.0}
    assert repo.get_snapshot(cid, 0) is None      # fila sin foto
    assert repo.get_snapshot(cid, 99) is None     # fila que no existe


def test_set_snapshots_escribe_todas(repo):
    cid = _corrida_con(repo, _item(0, 1000.0), _item(1, 2000.0), _item(2, 3000.0))
    fotos = {0: {"costo_unitario": 1.0}, 2: {"costo_unitario": 3.0, "nombre": "ñandú"}}
    repo.set_snapshots(cid, fotos)
    assert repo.get_snapshots(cid) == fotos


def test_set_snapshots_vacio_no_hace_nada(repo):
    cid = _corrida_con(repo, _item(0, 1000.0))
    repo.set_snapshots(cid, {})
    assert repo.get_snapshots(cid) == {}


def test_set_snapshots_igual_a_set_snapshot_fila_por_fila(repo):
    a = _corrida_con(repo, _item(0, 1.0), _item(1, 2.0))
    b = _corrida_con(repo, _item(0, 1.0), _item(1, 2.0))
    fotos = {0: {"x": [1, 2], "y": None}, 1: {"x": "texto"}}
    for s, p in fotos.items():
        repo.set_snapshot(a, s, p)
    repo.set_snapshots(b, fotos)
    assert repo.get_snapshots(a) == repo.get_snapshots(b)


def test_contar_corridas_por_carpeta(repo_y_carpetas):
    repo, carpetas = repo_y_carpetas
    obra = carpetas.crear("Obra")
    vacia = carpetas.crear("Vacía")
    otra = carpetas.crear("Otra")
    for archivo, carpeta in (("a.xlsx", obra), ("b.xlsx", obra), ("c.xlsx", otra)):
        repo.crear_corrida(CorridaMeta(
            id=None, creada_en="2026-12-07T10:00:00", archivo=archivo, turno_def="DIURNO",
            use_ai=None, estado="en_revision", nombre=archivo, carpeta_id=carpeta))
    conteo = carpetas.contar_corridas_por_carpeta()
    assert conteo == {obra: 2, otra: 1}
    assert vacia not in conteo
    assert all(conteo[c] == carpetas.contar_corridas(c) for c in conteo)
```

- [ ] **Step 2: Correrlas y ver que fallan**

Run: `python -m pytest tests/test_corridas_contrato.py -q -k "snapshot or sin_foto or por_carpeta"`
Expected: FAIL con `AttributeError` por `get_snapshot`, `set_snapshots` y
`contar_corridas_por_carpeta`. `test_get_items_sin_foto_devuelve_lo_mismo` puede pasar ya
desde ahora: es una red para el paso 4.

- [ ] **Step 3: Implementar en el Protocol**

En `apu_tool/datos/repositorio.py`, dentro de `class RepositorioCorridas(Protocol)`, debajo de
`def get_snapshots(...)`:

```python
    def get_snapshot(self, corrida_id: int, seq: int) -> Optional[dict]:
        """La foto de UNA fila (None si la fila no existe o no tiene foto). Para el
        detalle de una fila congelada: leer las de toda la corrida para mostrar una
        traía megas por nada."""
        ...

    def set_snapshots(self, corrida_id: int, fotos: dict[int, dict]) -> None:
        """Escribe las fotos {seq: payload} en UNA conexión y UNA transacción: o quedan
        todas, o ninguna. Con `{}` no hace nada. Mismo UPDATE que `set_snapshot`."""
        ...
```

Dentro de `class RepositorioCarpetas(Protocol)`, debajo de `def contar_corridas(...)`:

```python
    def contar_corridas_por_carpeta(self) -> dict[int, int]:
        """{carpeta_id: n_corridas} en UNA consulta, para el árbol de carpetas. Una
        carpeta sin corridas NO aparece (el llamador usa `.get(id, 0)`)."""
        ...
```

Si `Optional` no está importado en ese archivo, agrégalo a `from typing import ...`.

- [ ] **Step 4: Implementar en SQLite**

En `apu_tool/datos/corridas_db.py`, a nivel de módulo, junto a `_COLS_META` (busca
`_COLS_META =`):

```python
# Columnas de `corrida_item` que lee `_row_to_item`, y NO `SELECT *`: `snapshot_json` es
# la foto congelada (megas en una corrida de 1939 filas) y `CorridaItemRow` no la usa. La
# foto se lee aparte con `get_snapshots` / `get_snapshot`. Si `_row_to_item` empieza a
# leer otra columna, va acá también (si no, `get_items` revienta con IndexError).
_COLS_ITEM = ("seq, item_json, status, apu_codigo, apu_nombre, unidad, shift, origen, "
              "confianza, explicacion, componentes_json, candidatos_json, revision_json, "
              "costo_manual")
```

Antes de escribirla, confirma con `_row_to_item` (~línea 506) que esas 14 columnas son
exactamente las que lee.

Reemplaza `get_items` y `get_item`:

```python
    def get_items(self, corrida_id: int) -> list[CorridaItemRow]:
        with self.connect() as conn:
            rows = conn.execute(
                f"SELECT {_COLS_ITEM} FROM corrida_item WHERE corrida_id=? ORDER BY seq",
                (corrida_id,)).fetchall()
        return [self._row_to_item(r) for r in rows]

    def get_item(self, corrida_id: int, seq: int) -> Optional[CorridaItemRow]:
        with self.connect() as conn:
            r = conn.execute(
                f"SELECT {_COLS_ITEM} FROM corrida_item WHERE corrida_id=? AND seq=?",
                (corrida_id, seq)).fetchone()
        return self._row_to_item(r) if r else None
```

Debajo de `get_snapshots`:

```python
    def get_snapshot(self, corrida_id: int, seq: int) -> Optional[dict]:
        """Ver el contrato en repositorio.py."""
        with self.connect() as conn:
            r = conn.execute(
                "SELECT snapshot_json FROM corrida_item WHERE corrida_id=? AND seq=?",
                (int(corrida_id), int(seq))).fetchone()
        return json.loads(r["snapshot_json"]) if r and r["snapshot_json"] else None

    def set_snapshots(self, corrida_id: int, fotos: dict[int, dict]) -> None:
        """Ver el contrato en repositorio.py."""
        if not fotos:
            return
        filas = [(json.dumps(p, ensure_ascii=False), int(corrida_id), int(s))
                 for s, p in fotos.items()]
        with self.connect() as conn:          # commit al salir; si falla, no queda nada
            conn.executemany(
                "UPDATE corrida_item SET snapshot_json=? WHERE corrida_id=? AND seq=?",
                filas)
```

En `apu_tool/datos/carpetas_db.py`, debajo de `contar_corridas`:

```python
    def contar_corridas_por_carpeta(self) -> dict[int, int]:
        """Ver el contrato en repositorio.py."""
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT carpeta_id, COUNT(*) AS n FROM corrida "
                "WHERE carpeta_id IS NOT NULL GROUP BY carpeta_id").fetchall()
        return {r["carpeta_id"]: r["n"] for r in rows}
```

Si `CarpetasDB.connect` no usa `sqlite3.Row` como `row_factory`, usa `r[0]` y `r[1]`.

- [ ] **Step 5: Implementar en Postgres**

En `apu_tool/datos/pg/corridas_pg.py`, a nivel de módulo, junto a su `_COLS_META`:

```python
# Ver `_COLS_ITEM` en datos/corridas_db.py: mismas columnas, sin `snapshot_json`.
_COLS_ITEM = ("seq, item_json, status, apu_codigo, apu_nombre, unidad, shift, origen, "
              "confianza, explicacion, componentes_json, candidatos_json, revision_json, "
              "costo_manual")
```

Confirma contra el `_row_to_item` de este archivo (~línea 418).

```python
    def get_items(self, corrida_id: int) -> list[CorridaItemRow]:
        with self.cx.connection() as conn:
            rows = conn.execute(
                f"SELECT {_COLS_ITEM} FROM corridas.corrida_item "
                "WHERE corrida_id=%s ORDER BY seq", (corrida_id,)).fetchall()
        return [self._row_to_item(r) for r in rows]

    def get_item(self, corrida_id: int, seq: int) -> Optional[CorridaItemRow]:
        with self.cx.connection() as conn:
            r = conn.execute(
                f"SELECT {_COLS_ITEM} FROM corridas.corrida_item "
                "WHERE corrida_id=%s AND seq=%s", (corrida_id, seq)).fetchone()
        return self._row_to_item(r) if r else None
```

Debajo de `get_snapshots`:

```python
    def get_snapshot(self, corrida_id: int, seq: int) -> Optional[dict]:
        """Ver el contrato en repositorio.py."""
        with self.cx.connection() as conn:
            r = conn.execute(
                "SELECT snapshot_json FROM corridas.corrida_item "
                "WHERE corrida_id=%s AND seq=%s", (int(corrida_id), int(seq))).fetchone()
        return json.loads(r["snapshot_json"]) if r and r["snapshot_json"] else None

    def set_snapshots(self, corrida_id: int, fotos: dict[int, dict]) -> None:
        """Ver el contrato en repositorio.py. Mismo patrón que `set_candidatos`."""
        if not fotos:
            return
        filas = [(json.dumps(p, ensure_ascii=False), int(corrida_id), int(s))
                 for s, p in fotos.items()]
        with self.cx.connection() as c, c.cursor() as cur:
            cur.executemany(
                "UPDATE corridas.corrida_item SET snapshot_json=%s "
                "WHERE corrida_id=%s AND seq=%s", filas)
```

En `apu_tool/datos/pg/carpetas_pg.py`, debajo de `contar_corridas`:

```python
    def contar_corridas_por_carpeta(self) -> dict[int, int]:
        """Ver el contrato en repositorio.py."""
        with self.cx.connection() as conn:
            rows = conn.execute(
                "SELECT carpeta_id, COUNT(*) AS n FROM corridas.corrida "
                "WHERE carpeta_id IS NOT NULL GROUP BY carpeta_id").fetchall()
        return {r["carpeta_id"]: r["n"] for r in rows}
```

- [ ] **Step 6: Correr las pruebas**

Run: `python -m pytest tests/test_corridas_contrato.py tests/test_corridas_db.py tests/test_carpetas_db.py tests/test_repositorios_contrato.py -q`
Expected: PASS. Las de Postgres salen `skipped` en local, y es lo esperado: corren en el CI.

- [ ] **Step 7: Commit**

```bash
git add apu_tool/datos/repositorio.py apu_tool/datos/corridas_db.py apu_tool/datos/pg/corridas_pg.py apu_tool/datos/carpetas_db.py apu_tool/datos/pg/carpetas_pg.py tests/test_corridas_contrato.py
git commit -m "perf(datos): get_items sin la foto, foto por fila, fotos en lote y conteo por carpeta

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 3: Árbol de carpetas con una sola consulta de conteo

**Files:**
- Modify: `apu_tool/servicio/carpetas.py:70-80` (`listar_arbol`)
- Test: `tests/test_api_carpetas.py`

**Interfaces:**
- Consumes: `alm.carpetas.contar_corridas_por_carpeta() -> dict[int, int]` (Task 2).
- Produces: `GET /api/carpetas` responde lo mismo de siempre.

- [ ] **Step 1: Escribir la prueba que falla**

Agrega a `tests/test_api_carpetas.py` (con `from apu_tool.nucleo.models import CorridaMeta`
arriba):

```python
def test_arbol_cuenta_corridas_sin_una_consulta_por_carpeta(tmp_path, monkeypatch):
    cli, alm = _cli(tmp_path)
    obra = alm.carpetas.crear("Obra")
    sub = alm.carpetas.crear("Sub", parent_id=obra)
    alm.carpetas.crear("Vacía")
    for archivo, carpeta in (("a.xlsx", sub), ("b.xlsx", sub), ("c.xlsx", obra)):
        alm.corridas.crear_corrida(CorridaMeta(
            id=None, creada_en="2026-12-07T10:00:00", archivo=archivo,
            turno_def="DIURNO", use_ai=None, estado="en_revision",
            nombre=archivo, carpeta_id=carpeta))
    llamadas = []
    original = alm.carpetas.contar_corridas
    monkeypatch.setattr(alm.carpetas, "contar_corridas",
                        lambda cid: llamadas.append(cid) or original(cid))

    arbol = {n["nombre"]: n for n in cli.get("/api/carpetas").json()}

    assert arbol["Obra"]["n_corridas"] == 1
    assert arbol["Obra"]["hijas"][0]["n_corridas"] == 2
    assert arbol["Vacía"]["n_corridas"] == 0
    assert llamadas == []          # ninguna consulta por carpeta
```

- [ ] **Step 2: Correrla y ver que falla**

Run: `python -m pytest tests/test_api_carpetas.py::test_arbol_cuenta_corridas_sin_una_consulta_por_carpeta -q`
Expected: FAIL en `assert llamadas == []` (hoy hay una llamada por carpeta).

- [ ] **Step 3: Implementar**

En `apu_tool/servicio/carpetas.py`, `listar_arbol` queda así (el resto de la función no cambia):

```python
    todas = alm.carpetas.listar()
    # UNA consulta para todo el árbol. Antes iba un COUNT por carpeta: N+1 idas y vueltas
    # a Supabase en cada apertura de la pantalla.
    conteo = alm.carpetas.contar_corridas_por_carpeta()
    por_padre: dict[Optional[int], list[Carpeta]] = {}
    for c in todas:
        por_padre.setdefault(c.parent_id, []).append(c)

    def nodo(c: Carpeta) -> dict:
        hijas = [nodo(h) for h in por_padre.get(c.id, [])]
        return {"id": c.id, "nombre": c.nombre, "parent_id": c.parent_id,
                "n_corridas": conteo.get(c.id, 0), "hijas": hijas}

    return [nodo(c) for c in por_padre.get(None, [])]
```

No toques el `contar_corridas` de la línea ~138: es el candado de borrar carpeta.

- [ ] **Step 4: Correr las pruebas**

Run: `python -m pytest tests/test_api_carpetas.py tests/test_carpetas_db.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add apu_tool/servicio/carpetas.py tests/test_api_carpetas.py
git commit -m "perf(carpetas): el arbol cuenta las corridas en una sola consulta

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 4: Lista de APUs con precarga en lote

**Files:**
- Modify: `apu_tool/servicio/apus.py:19-41` (`listar`)
- Test: `tests/test_servicio_apus_lista.py`

**Interfaces:**
- Consumes: `PricingEngine.precargar(claves_top)` (existente, fail-safe).
- Produces: `apus_svc.listar(...)` devuelve exactamente lo mismo.

- [ ] **Step 1: Escribir las pruebas que fallan**

Agrega a `tests/test_servicio_apus_lista.py` (con `from apu_tool.dominio.pricing import
PricingEngine` arriba):

```python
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
```

- [ ] **Step 2: Correrlas y ver cuál falla**

Run: `python -m pytest tests/test_servicio_apus_lista.py -q`
Expected: `test_listar_no_consulta_fila_por_fila` FAIL (los conteos de 5 y 40 difieren).
`test_listar_costea_igual_con_y_sin_precarga` pasa: es la red de que el costo no cambia.

- [ ] **Step 3: Implementar**

En `apu_tool/servicio/apus.py::listar`, justo después de `eng = PricingEngine(alm, lista_id=lista_id)`:

```python
    # Composición y precios de TODA la página en lote (~3 consultas) en vez de dos por
    # APU: contra Supabase eran ~800 idas y vueltas por página. Mismo mecanismo que
    # vista_corrida, y fail-safe: si el lote falla, cost_apu cae al camino individual.
    eng.precargar((a.codigo, a.shift) for a in items)
```

- [ ] **Step 4: Correr las pruebas**

Run: `python -m pytest tests/test_servicio_apus_lista.py tests/test_apus_db.py tests/test_apus_detalle_subapu.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add apu_tool/servicio/apus.py tests/test_servicio_apus_lista.py
git commit -m "perf(apus): la lista precarga composicion y precios de la pagina en lote

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 5: Corridas: no precargar lo congelado, detalle con su foto, congelar en lote

**Files:**
- Modify: `apu_tool/servicio/corridas.py`:
  - `vista_corrida` (~línea 882, la línea de `precargar`);
  - `detalle_item` (~líneas 931-935);
  - `congelar` (~líneas 999-1021);
  - `listar_corridas` (~líneas 1611-1616);
  - el comentario de `_TOTAL_PLAN` (~línea 827).
- Create: `tests/test_servicio_corridas_rendimiento.py`

**Interfaces:**
- Consumes: `get_snapshot`, `set_snapshots` (Task 2); `PricingEngine.precargar` (existente).
- Produces: `vista_corrida`, `listar_corridas`, `detalle_item` y `congelar` devuelven lo
  mismo que hoy.

- [ ] **Step 1: Escribir las pruebas que fallan**

Crea `tests/test_servicio_corridas_rendimiento.py`:

```python
"""Rendimiento, fase 1: lo congelado no se precarga, el detalle lee SU foto y congelar
escribe en una sola transacción. Todo sin cambiar un solo número."""
import pytest

from apu_tool.datos.almacen import Almacen
from apu_tool.dominio.pricing import PricingEngine
from apu_tool.nucleo.models import (
    Apu, ApuComponent, CorridaItemRow, CorridaMeta, Insumo, LicitacionItem)
from apu_tool.servicio import corridas as svc


def _alm(tmp_path):
    alm = Almacen(precios_path=tmp_path / "p.db", apus_path=tmp_path / "a.db",
                  corridas_path=tmp_path / "c.db")
    alm.init_schema()
    alm.precios.insert_insumos([
        Insumo("100", "Concreto 3000 PSI", "M3", "CONCRETOS", 350000.0, "COSTO INTERNO"),
        Insumo("200", "Acero 60000", "KG", "ACEROS", 4000.0, "COSTO INTERNO")])
    alm.apus.insert_apus([Apu("A1", "Concreto clase D", "M3", "DIURNO", "ESTR"),
                          Apu("A2", "Acero de refuerzo", "KG", "DIURNO", "ESTR")])
    alm.apus.insert_components([
        ApuComponent("A1", "DIURNO", "100", "Concreto 3000 PSI", "M3", 1.05, 350000.0),
        ApuComponent("A2", "DIURNO", "200", "Acero 60000", "KG", 1.1, 4000.0)])
    return alm


def _fila(seq, apu):
    return CorridaItemRow(
        seq=seq, item=LicitacionItem(item=str(seq), descripcion=f"ACT {seq}", unidad="M3",
                                     cantidad=10.0, precio_contractual=500000.0,
                                     shift="DIURNO"),
        status="auto", apu_codigo=apu, apu_nombre=apu, unidad="M3", shift="DIURNO",
        origen="historico", confianza=0.9, explicacion="", componentes=[], candidatos=[])


def _corrida(alm, archivo="x.xlsx", n=6):
    """Filas pares con A2, impares con A1."""
    carpeta = alm.carpetas.crear(f"Obra {archivo}")
    cid = alm.corridas.crear_corrida(CorridaMeta(
        id=None, creada_en="2026-12-07T10:00:00", archivo=archivo, turno_def="DIURNO",
        use_ai=False, estado="en_revision", carpeta_id=carpeta, nombre=archivo))
    alm.corridas.guardar_items(cid, [_fila(s, "A1" if s % 2 else "A2") for s in range(n)])
    return cid


def _sin_foto(alm, cid, seq):
    with alm.corridas.connect() as conn:
        conn.execute("UPDATE corrida_item SET snapshot_json=NULL "
                     "WHERE corrida_id=? AND seq=?", (cid, seq))


def _espiar_precarga(monkeypatch):
    vistas = []
    original = PricingEngine.precargar

    def espia(self, claves):
        claves = list(claves)
        vistas.append(claves)
        return original(self, claves)

    monkeypatch.setattr(PricingEngine, "precargar", espia)
    return vistas


# ---- vista_corrida ---------------------------------------------------------------------

def test_vista_activa_precarga_todas_las_filas(tmp_path, monkeypatch):
    alm = _alm(tmp_path)
    cid = _corrida(alm)
    vistas = _espiar_precarga(monkeypatch)
    svc.vista_corrida(alm, cid)
    assert len(vistas) == 1 and len(vistas[0]) == 6


def test_vista_congelada_no_precarga_filas_con_foto(tmp_path, monkeypatch):
    alm = _alm(tmp_path)
    cid = _corrida(alm)
    svc.congelar(alm, cid)
    vistas = _espiar_precarga(monkeypatch)
    svc.vista_corrida(alm, cid)
    assert vistas == [[]]


def test_vista_congelada_precarga_solo_la_fila_sin_foto(tmp_path, monkeypatch):
    alm = _alm(tmp_path)
    cid = _corrida(alm)
    svc.congelar(alm, cid)
    _sin_foto(alm, cid, 3)                       # la 3 es impar: A1
    vistas = _espiar_precarga(monkeypatch)
    svc.vista_corrida(alm, cid)
    assert vistas == [[("A1", "DIURNO")]]


def test_vista_congelada_identica_con_y_sin_precarga(tmp_path, monkeypatch):
    alm = _alm(tmp_path)
    cid = _corrida(alm)
    svc.congelar(alm, cid)
    _sin_foto(alm, cid, 3)                       # una fila cae a costeo en vivo
    con = svc.vista_corrida(alm, cid)
    monkeypatch.setattr(PricingEngine, "precargar", lambda self, claves: None)
    assert svc.vista_corrida(alm, cid) == con


# ---- listar_corridas -------------------------------------------------------------------

def test_lista_no_precarga_corridas_congeladas(tmp_path, monkeypatch):
    alm = _alm(tmp_path)
    _corrida(alm, "activa.xlsx")
    congelada = _corrida(alm, "congelada.xlsx")
    svc.congelar(alm, congelada)
    vistas = _espiar_precarga(monkeypatch)
    svc.listar_corridas(alm)
    assert sorted(len(v) for v in vistas) == [0, 6]


def test_lista_identica_con_y_sin_precarga(tmp_path, monkeypatch):
    alm = _alm(tmp_path)
    _corrida(alm, "activa.xlsx")
    congelada = _corrida(alm, "congelada.xlsx")
    svc.congelar(alm, congelada)
    _sin_foto(alm, congelada, 3)
    con = svc.listar_corridas(alm)
    monkeypatch.setattr(PricingEngine, "precargar", lambda self, claves: None)
    assert svc.listar_corridas(alm) == con


# ---- detalle_item ----------------------------------------------------------------------

def test_detalle_congelado_lee_solo_su_foto(tmp_path, monkeypatch):
    alm = _alm(tmp_path)
    cid = _corrida(alm)
    svc.congelar(alm, cid)
    antes = svc.detalle_item(alm, cid, 2)

    def no_todas(*_a, **_k):
        raise AssertionError("leyó las fotos de toda la corrida para mostrar una fila")

    monkeypatch.setattr(alm.corridas, "get_snapshots", no_todas)
    assert svc.detalle_item(alm, cid, 2) == antes


def test_detalle_congelado_sin_foto_costea_en_vivo(tmp_path):
    alm = _alm(tmp_path)
    cid = _corrida(alm)
    svc.congelar(alm, cid)
    con_foto = svc.detalle_item(alm, cid, 3)
    _sin_foto(alm, cid, 3)
    assert svc.detalle_item(alm, cid, 3)["costo_unitario"] == con_foto["costo_unitario"]


# ---- congelar --------------------------------------------------------------------------

def test_congelar_escribe_las_fotos_en_una_sola_llamada(tmp_path, monkeypatch):
    alm = _alm(tmp_path)
    cid = _corrida(alm)
    escritas = []
    original = alm.corridas.set_snapshots

    def fila_por_fila(*_a, **_k):
        raise AssertionError("escribió las fotos fila por fila")

    def espia(corrida_id, fotos):
        escritas.append(sorted(fotos))
        return original(corrida_id, fotos)

    monkeypatch.setattr(alm.corridas, "set_snapshot", fila_por_fila)
    monkeypatch.setattr(alm.corridas, "set_snapshots", espia)
    svc.congelar(alm, cid)
    assert escritas == [list(range(6))]
    assert alm.corridas.get_corrida(cid).modo == "congelada"


def test_congelar_deja_las_mismas_fotos_que_fila_por_fila(tmp_path, monkeypatch):
    alm = _alm(tmp_path)
    a = _corrida(alm, "a.xlsx")
    svc.congelar(alm, a)
    nuevas = alm.corridas.get_snapshots(a)

    b = _corrida(alm, "b.xlsx")
    monkeypatch.setattr(
        alm.corridas, "set_snapshots",
        lambda cid, fotos: [alm.corridas.set_snapshot(cid, s, p) for s, p in fotos.items()])
    svc.congelar(alm, b)
    assert alm.corridas.get_snapshots(b) == nuevas


def test_congelar_que_falla_al_escribir_no_cambia_el_modo(tmp_path, monkeypatch):
    alm = _alm(tmp_path)
    cid = _corrida(alm)

    def cae(*_a, **_k):
        raise RuntimeError("se cayó la base")

    monkeypatch.setattr(alm.corridas, "set_snapshots", cae)
    with pytest.raises(RuntimeError):
        svc.congelar(alm, cid)
    assert alm.corridas.get_corrida(cid).modo == "activa"
    assert alm.corridas.get_snapshots(cid) == {}
```

- [ ] **Step 2: Correrlas y ver cuáles fallan**

Run: `python -m pytest tests/test_servicio_corridas_rendimiento.py -q`
Expected: FAIL en estas, que prueban lo nuevo:
- `test_vista_congelada_no_precarga_filas_con_foto`
- `test_vista_congelada_precarga_solo_la_fila_sin_foto`
- `test_lista_no_precarga_corridas_congeladas`
- `test_detalle_congelado_lee_solo_su_foto`
- `test_congelar_escribe_las_fotos_en_una_sola_llamada`
- `test_congelar_que_falla_al_escribir_no_cambia_el_modo`

Las demás pasan ya: son las redes de que nada cambia.

- [ ] **Step 3: `vista_corrida`**

En `apu_tool/servicio/corridas.py::vista_corrida`, reemplaza la línea de `precargar`:

```python
    # Solo lo que se costea EN VIVO: las filas con foto salen de `_assembled_desde_snapshot`
    # y no tocan el motor. Una corrida congelada precargaba toda su composición para nada
    # (y era más lenta que una activa). `snaps` es {} en una activa: precarga todas.
    pricing.precargar((r.apu_codigo, r.shift) for r in rows
                      if r.apu_codigo and r.seq not in snaps)
```

- [ ] **Step 4: `listar_corridas`**

Dentro del `try:` de `listar_corridas`, el bloque queda así (no toques `_contexto(alm, meta,
ctx_cache)`: la lista usa el contexto vivo a propósito; ver spec, punto 4):

```python
        try:                                           # fail-safe: si una corrida no
            snaps = (alm.corridas.get_snapshots(meta.id)          # costea, su fila
                     if meta.modo == "congelada" else {})         # queda con None
            pricing = PricingEngine(alm, lista_id=meta.lista_precios_id,
                                    contexto=_contexto(alm, meta, ctx_cache))
            # Solo lo que se costea en vivo (ver vista_corrida). Las fotos se leen UNA vez
            # y se pasan: `_ensamblar_corrida` no las vuelve a pedir.
            pricing.precargar((r.apu_codigo, r.shift) for r in rows
                              if r.apu_codigo and r.seq not in snaps)
            tot = _totales(_ensamblar_corrida(alm, meta, rows, pricing, snaps), rows)
            fila.update(contractual=tot["contractual"], costo=tot["costo"],
                        margen=tot["margen"], margen_pct=tot["margen_pct"])
        except Exception:
            pass
```

`_ensamblar_corrida` ignora `snaps` cuando la corrida está activa, así que pasar `{}` ahí
no cambia nada.

- [ ] **Step 5: `detalle_item`**

Reemplaza el bloque `if meta.modo == "congelada":` de `detalle_item`:

```python
    if meta.modo == "congelada":
        # La foto de ESTA fila, no las de toda la corrida (megas para mostrar una).
        snap = alm.corridas.get_snapshot(corrida_id, seq)
        ens = (_assembled_desde_snapshot(row, snap) if snap is not None
               else _costear_row(alm, row, None, meta.lista_precios_id, _contexto(alm, meta)))
    else:
        ens = _costear_row(alm, row, None, meta.lista_precios_id, _contexto(alm, meta))
```

- [ ] **Step 6: `congelar`**

En `congelar`, el bucle deja de escribir fila por fila. El `payload` de cada fila es
**exactamente** el de hoy; solo cambia a dónde va:

```python
    fotos: dict[int, dict] = {}
    for r in _rows:
        ens = _costear_row(alm, r, pricing)
        fotos[r.seq] = {"composicion": [{
            "insumo_codigo": c.insumo_codigo, "insumo_nombre": c.insumo_nombre,
            "unidad": c.unidad, "rendimiento": c.rendimiento,
            "precio_unitario": c.precio_unitario, "fuente_precio": c.fuente_precio,
            "costo": c.costo, "calidad_cruce": c.calidad_cruce} for c in ens.componentes],
            "costo_unitario": ens.costo_unitario,
            # Se guardan CON la foto: sin esto, `generar_cuadro` (que congela antes de
            # armar el cuadro) perdería la alerta justo en el entregable — el snapshot
            # solo tenía composición+costo, y la re-lectura desde ahí no traía de
            # vuelta los pendientes calculados arriba.
            "sin_distancia": ens.sin_distancia, "en_subapus": ens.en_subapus,
            # Mismo motivo: sin esto el peaje sin categoría y lo que falla dentro de
            # un sub-APU alertaban en la corrida activa y desaparecían del cuadro.
            "peaje_sin_categoria": ens.peaje_sin_categoria,
            "costeo_en_subapus": ens.costeo_en_subapus,
            "peaje_en_subapus": ens.peaje_en_subapus,
            **ctx_congelado}
    # Todas las fotos en UNA transacción (antes: una escritura con conexión propia por
    # fila, 1939 en una licitación real). Si falla, no queda ninguna y el modo no cambia.
    alm.corridas.set_snapshots(corrida_id, fotos)
    alm.corridas.set_modo(corrida_id, "congelada")
    return vista_corrida(alm, corrida_id)
```

Antes de reemplazar, compara contra el bucle actual (`git diff` al terminar): las claves y
los comentarios del `payload` tienen que quedar iguales.

- [ ] **Step 7: Comentario del poll**

En el comentario de `_TOTAL_PLAN`, cambia `` `vista_corrida` se llama en cada poll de la
pantalla (cada 5 s) `` por `` `vista_corrida` se llama en cada poll de la pantalla (cada 15 s) ``.

- [ ] **Step 8: Correr las pruebas**

Run: `python -m pytest tests/test_servicio_corridas_rendimiento.py tests/test_servicio_corridas.py tests/test_servicio_corridas_lista.py tests/test_candado_sin_apu.py tests/test_alertas_subapu_corrida.py tests/test_corrida_alertas_costeo.py tests/test_costo_manual.py tests/test_api_corridas.py -q`
Expected: PASS.

- [ ] **Step 9: Commit**

```bash
git add apu_tool/servicio/corridas.py tests/test_servicio_corridas_rendimiento.py
git commit -m "perf(corridas): no precargar lo congelado, detalle con su foto y congelar en una transaccion

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 6: Las vistas de corrida salen como `JSONResponse` directo

**Files:**
- Modify: `apu_tool/servicio/rutas.py`:
  - el import de `fastapi.responses` (línea 15);
  - un helper nuevo `_json`;
  - las 14 rutas de la tabla del spec, punto 7.
- Create: `tests/test_api_vista_json.py`

**Interfaces:**
- Produces: `_json(v) -> JSONResponse`, privado de `rutas.py`. Mismo cuerpo, mismo
  código HTTP y mismo manejo de `None` que hoy.

- [ ] **Step 1: Escribir las pruebas que fallan**

Crea `tests/test_api_vista_json.py`:

```python
"""Las vistas de corrida salen como JSONResponse directo, sin jsonable_encoder (spec,
punto 7). La conversión de hoy no cambia nada en estas vistas, y saltársela ahorra
~1 s de CPU por corrida grande en Render."""
import json

import fastapi.routing as fastapi_routing
from fastapi.encoders import jsonable_encoder

from apu_tool.datos.almacen import Almacen
from apu_tool.nucleo.models import (
    Apu, ApuComponent, CorridaItemRow, CorridaMeta, Insumo, LicitacionItem)
from apu_tool.servicio import corridas as svc
from apu_tool.servicio.app import create_app
from tests.conftest import cliente


def _alm(tmp_path):
    alm = Almacen(precios_path=tmp_path / "p.db", apus_path=tmp_path / "a.db",
                  corridas_path=tmp_path / "c.db")
    alm.init_schema()
    alm.precios.insert_insumos([Insumo("100", "Concreto 3000 PSI", "M3", "CONCRETOS",
                                       350000.0, "COSTO INTERNO")])
    alm.apus.insert_apus([Apu("A1", "Concreto clase D", "M3", "DIURNO", "ESTR")])
    alm.apus.insert_components([ApuComponent("A1", "DIURNO", "100", "Concreto 3000 PSI",
                                             "M3", 1.05, 350000.0)])
    return alm


def _item(seq, capitulo=""):
    return LicitacionItem(item=str(seq), descripcion=f"ACT {seq}", unidad="M3",
                          cantidad=10.0, precio_contractual=500000.0, shift="DIURNO",
                          capitulo_codigo=capitulo,
                          capitulo_nombre="PRELIMINARES" if capitulo else "")


def _fila(seq, capitulo=""):
    return CorridaItemRow(seq=seq, item=_item(seq, capitulo), status="auto",
                          apu_codigo="A1", apu_nombre="Concreto clase D", unidad="M3",
                          shift="DIURNO", origen="historico", confianza=0.9,
                          explicacion="", componentes=[], candidatos=[])


def _corrida(alm, archivo, estado="en_revision", capitulo=""):
    carpeta = alm.carpetas.crear(f"Obra {archivo}")
    cid = alm.corridas.crear_corrida(CorridaMeta(
        id=None, creada_en="2026-12-07T10:00:00", archivo=archivo, turno_def="DIURNO",
        use_ai=False, estado=estado, carpeta_id=carpeta, nombre=archivo))
    alm.corridas.guardar_items(cid, [_fila(s, capitulo) for s in range(3)])
    return cid


def _casos(alm):
    activa = _corrida(alm, "activa.xlsx")
    congelada = _corrida(alm, "congelada.xlsx")
    svc.congelar(alm, congelada)
    idu = _corrida(alm, "idu.xlsx", capitulo="1")
    alm.corridas.set_origen(idu, json.dumps({
        "entidad": "IDU", "parser_version": "idu-f1/2",
        "conciliacion": {"contractual": 4500000.0, "subtotales_ok": True}}))
    a_medias = _corrida(alm, "medias.xlsx", estado="armando")
    alm.corridas.set_plan(a_medias, json.dumps(
        [{"item": str(s), "descripcion": f"ACT {s}"} for s in range(10)]))
    return {"activa": activa, "congelada": congelada, "idu": idu, "a_medias": a_medias}


def _vigilar_encoder(monkeypatch):
    original = fastapi_routing.jsonable_encoder

    def vigilado(obj, *a, **kw):
        if isinstance(obj, dict) and "totales" in obj:
            raise AssertionError("la vista pasó por jsonable_encoder")
        return original(obj, *a, **kw)

    monkeypatch.setattr(fastapi_routing, "jsonable_encoder", vigilado)


def test_la_conversion_de_hoy_no_cambia_ninguna_vista(tmp_path):
    alm = _alm(tmp_path)
    for nombre, cid in _casos(alm).items():
        v = svc.vista_corrida(alm, cid)
        hoy = json.dumps(jsonable_encoder(v), allow_nan=False, sort_keys=True)
        directo = json.dumps(v, allow_nan=False, sort_keys=True)
        assert hoy == directo, nombre


def test_get_corrida_no_pasa_por_jsonable_encoder(tmp_path, monkeypatch):
    alm = _alm(tmp_path)
    cid = _casos(alm)["activa"]
    cli = cliente(create_app(almacen=alm), rol="admin")
    esperado = json.loads(json.dumps(svc.vista_corrida(alm, cid)))
    _vigilar_encoder(monkeypatch)
    r = cli.get(f"/api/corridas/{cid}")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("application/json")
    assert r.json() == esperado


def test_congelar_y_activar_tampoco_pasan_por_jsonable_encoder(tmp_path, monkeypatch):
    alm = _alm(tmp_path)
    cid = _casos(alm)["activa"]
    cli = cliente(create_app(almacen=alm), rol="admin")
    _vigilar_encoder(monkeypatch)
    assert cli.post(f"/api/corridas/{cid}/congelar").json()["modo"] == "congelada"
    assert cli.post(f"/api/corridas/{cid}/activar").json()["modo"] == "activa"
```

Si `set_origen`/`set_plan` tienen otra firma, revísala en `apu_tool/datos/corridas_db.py`
(~líneas 381 y 395) y ajusta. Si la vista "a medias" pide más datos del plan (por ejemplo,
un `LicitacionItem` completo), usa `dataclasses.asdict(_item(s))` en vez del dict corto.

- [ ] **Step 2: Correrlas y ver cuáles fallan**

Run: `python -m pytest tests/test_api_vista_json.py -q`
Expected: `test_la_conversion_de_hoy_no_cambia_ninguna_vista` PASS (es la red). Las otras
dos FAIL con el `AssertionError` de `vigilado`, o con un 500.

- [ ] **Step 3: Implementar el helper**

En `apu_tool/servicio/rutas.py`, cambia el import de la línea 15:

```python
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
```

Y agrega, cerca de los otros helpers privados (por ejemplo, encima de `_meta_o_404`):

```python
def _json(v) -> JSONResponse:
    """Devuelve la vista de una corrida sin pasar por `jsonable_encoder`.

    Esas rutas no tienen `response_model`, y la vista ya es JSON nativo (dicts, listas,
    str, números, None; `origen` y `revision` salen de `json.loads`). Recorrerla con
    `jsonable_encoder` en una corrida de 1939 filas costaba ~180 ms en un portátil, ~1 s
    en Render. NO cambia el manejo de None: cada ruta conserva su chequeo, y donde hoy
    sale `200 null`, sigue saliendo. Lo fija tests/test_api_vista_json.py."""
    return JSONResponse(content=v)
```

- [ ] **Step 4: Envolver las 14 rutas**

En cada una de estas funciones de `rutas.py`, el `return` final cambia como se indica.
Busca por el nombre de la función; los números de línea son los del 2026-12-07.

| Función (línea aprox.) | Antes | Después |
|---|---|---|
| `get_corrida` (375) | `return v` | `return _json(v)` |
| `confirmar` (534) | `return v` | `return _json(v)` |
| `confirmar_lote` (555) | `return v` | `return _json(v)` |
| `rebuscar_aplicar` (592) | `return v` | `return _json(v)` |
| `igualar_costo` (614) | `return v` | `return _json(v)` |
| `igualar_umbral` (632) | `return v` | `return _json(v)` |
| `quitar_costo_manual` (649) | `return v` | `return _json(v)` |
| `_agregar_o_error` (677) | `return v` | `return _json(v)` |
| `borrar_lineas` (748) | `return v` | `return _json(v)` |
| `congelar` (765) | `return v` | `return _json(v)` |
| `activar` (786) | `return v` | `return _json(v)` |
| `reanudar` (816) | `return svc.vista_corrida(alm, cid)` | `return _json(svc.vista_corrida(alm, cid))` |
| `renombrar` (824) | `return v` | `return _json(v)` |
| la ruta de mover corrida (1242) | `return svc.vista_corrida(alm, cid)` | `return _json(svc.vista_corrida(alm, cid))` |

**No** toques `rebuscar` (575): devuelve una propuesta, no la vista. Tampoco toques los
chequeos de `None` ni los `except` de cada ruta. `_agregar_o_error` también lo usan
`agregar_lineas` e `importar_lineas`, y está bien: las dos devuelven la vista.

- [ ] **Step 5: Correr las pruebas**

Run: `python -m pytest tests/test_api_vista_json.py tests/test_api_corridas.py tests/test_api_rebuscar.py tests/test_costo_manual.py tests/test_corridas_agregar_lineas.py tests/test_corridas_confirmar_lote.py tests/test_nombre_corridas.py tests/test_endurecimiento_errores.py -q`
Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add apu_tool/servicio/rutas.py tests/test_api_vista_json.py
git commit -m "perf(rutas): las vistas de corrida salen como JSONResponse directo

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 7: Las importaciones de Excel corren fuera del event loop

**Files:**
- Modify: `apu_tool/servicio/rutas.py`: las 8 funciones `async def` (líneas ~294, 309, 696,
  710, 974, 993, 1076, 1089) y un candado de módulo nuevo.
- Modify: `docs/superpowers/specs/2026-12-07-rendimiento-fase-1-design.md` (punto 6: el
  alcance del candado en `crear_corrida`).
- Create: `tests/test_api_importacion_concurrente.py`

**Interfaces:**
- Produces: `rutas._IMPORTACION: threading.Lock` (privado). Los 8 endpoints pasan a `def`,
  con la misma firma, los mismos errores y las mismas respuestas.

- [ ] **Step 1: Escribir las pruebas que fallan**

Crea `tests/test_api_importacion_concurrente.py`:

```python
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
```

- [ ] **Step 2: Correrlas y ver que fallan**

Run: `python -m pytest tests/test_api_importacion_concurrente.py -q`
Expected: `test_las_importaciones_no_son_corrutinas` FAIL (son `async def`).
`test_dos_importaciones_no_se_solapan` FAIL con `maximo[0] == 2`: TestClient corre cada
petición en su propio loop, así que hoy se solapan.

- [ ] **Step 3: El candado**

En `apu_tool/servicio/rutas.py`, agrega `import threading` junto a los imports de stdlib, y
debajo de la creación del `router`:

```python
# Los 8 endpoints que leen un Excel subido son `def`: FastAPI los corre en su threadpool
# y ya no congelan el event loop del único worker mientras openpyxl parsea. Este candado
# conserva lo que antes daba el loop por accidente: que entre ellos no se solapen. Sin él,
# dos importaciones podrían intercalar escrituras (SQLite "database is locked", upserts
# cruzados en Postgres) y varios openpyxl a la vez llenarían los 512 MB de la instancia.
# El resto de la app ya no espera. En `crear_corrida` cubre SOLO la lectura del archivo:
# el encolado lo protege el índice único `ux_corrida_armando_archivo` (y lo prueba
# test_api_corridas, con dos POST simultáneos que DEBEN llegar juntos a crear_corrida).
_IMPORTACION = threading.Lock()
```

- [ ] **Step 4: Los 8 endpoints**

Cada uno pasa de `async def` a `def`, `await archivo.read()` pasa a `archivo.file.read()`
(Starlette ya dejó el archivo guardado y rebobinado), y el trabajo pesado va bajo
`with _IMPORTACION:`. Los cuerpos quedan así, sin otros cambios:

```python
@router.post("/corridas/previsualizar")
def previsualizar_corrida(entidad: str = Form(...),
                          archivo: UploadFile = File(...),
                          _: object = Depends(requiere_rol("consulta"))):
    """(docstring sin cambios)"""
    ent = _entidad_o_400(entidad)
    with _IMPORTACION:
        return svc.previsualizar(ent, archivo.file.read(),
                                 archivo.filename or "archivo.xlsx")
```

En `crear_corrida`, cambia solo la firma (`def`) y la línea de `lectura`:

```python
    with _IMPORTACION:
        lectura = _leer_o_400(ent, nombre_archivo, archivo.file.read())
```

Todo lo demás de `crear_corrida` (validaciones previas, `origen`, `_encolar`) se queda
igual y **fuera** del candado.

```python
@router.post("/corridas/{cid}/items/preview")
def preview_lineas(cid: int, archivo: UploadFile = File(...),
                   alm: Almacen = Depends(get_almacen),
                   _: object = Depends(requiere_rol("consulta"))):
    """Qué se agregaría con este Excel y qué ya está en la corrida. No escribe nada."""
    meta = _meta_o_404(alm, cid)
    # (comentario existente sin cambios)
    with _IMPORTACION:
        items = _leer_o_400(EntidadOrigen.NO_IDENTIFICADA, archivo.filename or "lineas.xlsx",
                            archivo.file.read(), meta.turno_def).items
        return svc.preview_agregar(alm, cid, items)


@router.post("/corridas/{cid}/items/importar")
def importar_lineas(cid: int, archivo: UploadFile = File(...),
                    alm: Almacen = Depends(get_almacen),
                    _: object = Depends(requiere_rol("consulta"))):
    """Agrega a la corrida las líneas del Excel (solo las que faltaron)."""
    meta = _meta_o_404(alm, cid)
    # (comentario existente sin cambios)
    with _IMPORTACION:
        items = _leer_o_400(EntidadOrigen.NO_IDENTIFICADA, archivo.filename or "lineas.xlsx",
                            archivo.file.read(), meta.turno_def).items
        return _agregar_o_error(alm, cid, items)
```

En `insumos_importar_preview`, `insumos_importar`, `apus_importar_preview` y `apus_importar`:
`async def` pasa a `def`, `contenido = await archivo.read()` pasa a
`contenido = archivo.file.read()`, y el `try:/except` entero va dentro de `with _IMPORTACION:`.
Por ejemplo:

```python
@router.post("/apus/importar")
def apus_importar(archivo: UploadFile = File(...),
                  alm: Almacen = Depends(get_almacen),
                  actor=Depends(requiere_rol("editor"))):
    with _IMPORTACION:
        contenido = archivo.file.read()
        try:
            return autoria.aplicar_importar_apus(alm, contenido, actor=actor)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
        except (zipfile.BadZipFile, InvalidFileException):
            raise HTTPException(status_code=400,
                                detail="El archivo no es un Excel válido o está corrupto.")
```

En los dos de insumos, `_validar_lista(alm, lista_id)` queda antes del `with`, como hoy.

- [ ] **Step 5: Ajustar el spec**

En `docs/superpowers/specs/2026-12-07-rendimiento-fase-1-design.md`, punto 6, al final de
la viñeta **"Se conserva la exclusión mutua de hoy."**, agrega:

```markdown
  En `crear_corrida` el candado cubre **solo la lectura del archivo**: el encolado ya lo
  protege el índice único `ux_corrida_armando_archivo`, y `test_api_corridas.py` lanza
  dos `POST /api/corridas` simultáneos que tienen que llegar juntos a `crear_corrida`
  (si el candado envolviera el encolado, esa prueba se trabaría en su barrera).
```

- [ ] **Step 6: Correr las pruebas**

Run: `python -m pytest tests/test_api_importacion_concurrente.py tests/test_api_corridas.py tests/test_api_idu.py tests/test_corridas_agregar_lineas.py tests/test_api_insumos.py tests/test_api_autoria.py tests/test_endurecimiento_subida.py tests/test_endurecimiento_excel.py tests/test_fuente_xlsx.py -q`
Expected: PASS, incluida la prueba del doble clic de `test_api_corridas.py` (~línea 878).

- [ ] **Step 7: Commit**

```bash
git add apu_tool/servicio/rutas.py tests/test_api_importacion_concurrente.py docs/superpowers/specs/2026-12-07-rendimiento-fase-1-design.md
git commit -m "perf(rutas): las importaciones de Excel corren en el threadpool, con un candado entre ellas

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 8: Caché de los archivos de la app

**Files:**
- Modify: `apu_tool/servicio/app.py:106-123`
- Test: `tests/test_spa_archivos_raiz.py`

**Interfaces:**
- Produces: `/assets/*` lleva `Cache-Control: public, max-age=31536000, immutable` en 200
  y 304, nunca en 404. `index.html` lleva `Cache-Control: no-cache`. Los demás archivos de
  la raíz de `dist` no cambian.

- [ ] **Step 1: Escribir las pruebas que fallan**

Agrega a `tests/test_spa_archivos_raiz.py` (reusa su `_cliente`):

```python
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
```

- [ ] **Step 2: Correrlas y ver que fallan**

Run: `python -m pytest tests/test_spa_archivos_raiz.py -q`
Expected: FAIL en `test_assets_con_hash_se_cachean_para_siempre` y en
`test_index_no_se_cachea` (`KeyError: 'cache-control'`). Las otras dos pasan.

- [ ] **Step 3: Implementar**

En `apu_tool/servicio/app.py`, a nivel de módulo (debajo de `WEB_DIST = ...`):

```python
_INMUTABLE = "public, max-age=31536000, immutable"
_NO_CACHE = {"Cache-Control": "no-cache"}


class _AssetsInmutables(StaticFiles):
    """/assets: nombres con hash de Vite. Un deploy cambia el nombre, así que el
    navegador (y el borde de Render) pueden guardarlos para siempre: sin esto, cada
    visita volvía a pedir los ~840 KB a la instancia de 0,15 CPU. Va en 200 y 304; un
    404 nunca se cachea (un asset que falta tras un deploy tiene que poder aparecer)."""

    def file_response(self, *args, **kwargs):
        resp = super().file_response(*args, **kwargs)
        if resp.status_code in (200, 304):
            resp.headers["Cache-Control"] = _INMUTABLE
        return resp
```

Dentro de `create_app`, el bloque `if WEB_DIST.exists():` queda así:

```python
    if WEB_DIST.exists():
        app.mount("/assets", _AssetsInmutables(directory=WEB_DIST / "assets"), name="assets")

        # (comentario IMPORTANTE existente, sin cambios)
        raiz_dist = WEB_DIST.resolve()

        @app.get("/{full_path:path}")
        def spa(full_path: str):
            # (comentario existente sin cambios)
            #
            # index.html va con no-cache: apunta a los hashes del deploy de turno, así
            # que el navegador tiene que revalidarlo para no quedarse en una versión vieja.
            archivo = (raiz_dist / full_path).resolve()
            if full_path and archivo.is_file() and archivo.is_relative_to(raiz_dist):
                if archivo.name == "index.html":
                    return FileResponse(archivo, headers=_NO_CACHE)
                return FileResponse(archivo)
            return FileResponse(raiz_dist / "index.html", headers=_NO_CACHE)
```

- [ ] **Step 4: Correr las pruebas**

Run: `python -m pytest tests/test_spa_archivos_raiz.py tests/test_endurecimiento_headers.py tests/test_docs_toggle.py tests/test_endurecimiento_errores.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add apu_tool/servicio/app.py tests/test_spa_archivos_raiz.py
git commit -m "perf(app): assets con hash inmutables en cache, index.html sin cache

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 9: El poll del armado: cada 15 s y en pausa con la pestaña oculta

**Files:**
- Modify: `web/src/pages/Corrida.tsx:27-30` (constante y su comentario) y el `useEffect` del poll (~líneas 148-175)
- Test: `web/src/pages/Corrida.armado.test.tsx`

**Interfaces:**
- Produces: mismo comportamiento de pantalla, salvo el intervalo (15 s) y la pausa con la
  pestaña oculta.

- [ ] **Step 1: Ajustar las pruebas existentes y escribir las nuevas**

En `web/src/pages/Corrida.armado.test.tsx`:

1. Debajo de `const MOTIVO = ...`, agrega el control de visibilidad:

```ts
/** `document.hidden` controlable: jsdom lo deja siempre en false. */
let oculto = false;
Object.defineProperty(document, "hidden", { configurable: true, get: () => oculto });
const cambiarVisibilidad = (ocultar: boolean) => {
  oculto = ocultar;
  document.dispatchEvent(new Event("visibilitychange"));
};
```

2. En el `beforeEach` existente, agrega `oculto = false;` como primera línea.

3. Reemplaza el test `"armándose, se relee sola cada 5 s"` por:

```ts
test("armándose, se relee sola cada 15 s", async () => {
  vi.mocked(getCorrida).mockResolvedValue(armando({ hechos: 1 }) as never);
  await montar();
  expect(vi.mocked(getCorrida)).toHaveBeenCalledTimes(1);

  // A los 14 s todavía no: cada poll recostea la corrida entera en el servidor.
  await act(async () => { await vi.advanceTimersByTimeAsync(14_000); });
  expect(vi.mocked(getCorrida)).toHaveBeenCalledTimes(1);

  await act(async () => { await vi.advanceTimersByTimeAsync(1_000); });
  expect(vi.mocked(getCorrida)).toHaveBeenCalledTimes(2);
});
```

4. En `"al terminar de armarse, el poll se apaga"`, cambia `advanceTimersByTimeAsync(5000)`
   por `advanceTimersByTimeAsync(15_000)`.

5. Agrega debajo de ese test:

```ts
test("con la pestaña oculta no pide, y al volver pide una sola vez", async () => {
  vi.mocked(getCorrida).mockResolvedValue(armando({ hechos: 1 }) as never);
  await montar();

  oculto = true;
  await act(async () => { await vi.advanceTimersByTimeAsync(60_000); });
  expect(vi.mocked(getCorrida)).toHaveBeenCalledTimes(1);

  await act(async () => {
    cambiarVisibilidad(false);
    cambiarVisibilidad(false);        // un segundo evento no dispara otra petición
    await vi.advanceTimersByTimeAsync(0);
  });
  expect(vi.mocked(getCorrida)).toHaveBeenCalledTimes(2);

  // Una sola cadena: a los 15 s llega UNA petición más, no dos.
  await act(async () => { await vi.advanceTimersByTimeAsync(15_000); });
  expect(vi.mocked(getCorrida)).toHaveBeenCalledTimes(3);
});

test("ocultar y volver antes de que toque no adelanta el poll", async () => {
  vi.mocked(getCorrida).mockResolvedValue(armando({ hechos: 1 }) as never);
  await montar();

  await act(async () => {
    await vi.advanceTimersByTimeAsync(5_000);
    cambiarVisibilidad(true);
    cambiarVisibilidad(false);
    await vi.advanceTimersByTimeAsync(0);
  });
  expect(vi.mocked(getCorrida)).toHaveBeenCalledTimes(1);

  await act(async () => { await vi.advanceTimersByTimeAsync(10_000); });
  expect(vi.mocked(getCorrida)).toHaveBeenCalledTimes(2);
});

test("al salir de la pantalla con la pestaña oculta, no queda escuchando", async () => {
  vi.mocked(getCorrida).mockResolvedValue(armando({ hechos: 1 }) as never);
  const { unmount } = render(<Corrida />);
  await act(async () => { await vi.advanceTimersByTimeAsync(0); });

  oculto = true;
  await act(async () => { await vi.advanceTimersByTimeAsync(15_000); });
  unmount();
  await act(async () => {
    cambiarVisibilidad(false);
    await vi.advanceTimersByTimeAsync(0);
  });
  expect(vi.mocked(getCorrida)).toHaveBeenCalledTimes(1);
});
```

- [ ] **Step 2: Correrlas y ver que fallan**

Run (en `web/`): `npx vitest run src/pages/Corrida.armado.test.tsx`
Expected: FAIL en `"cada 15 s"` (hoy pide a los 5 s) y en `"con la pestaña oculta no pide"`.

- [ ] **Step 3: Implementar**

En `web/src/pages/Corrida.tsx`, la constante y su comentario quedan así:

```ts
/** Cada cuánto se relee una corrida que se está armando. 15 s: el armado dura de una a
 *  tres horas, cada poll recostea en el servidor todas las filas armadas hasta ahí, y
 *  el servidor es de 0,15 CPU. Con la pestaña oculta no se pide (ver el efecto). */
const POLL_ARMANDO_MS = 15_000;
```

El `useEffect` del poll queda así (el `.catch` y lo demás, igual que hoy):

```ts
  useEffect(() => {
    let cancelado = false;
    // UN solo disparo pendiente a la vez: o el timer, o el listener de visibilidad
    // esperando que la pestaña vuelva. Nunca los dos, así no arrancan dos cadenas.
    let timer: ReturnType<typeof setTimeout> | undefined;
    let alVolver: (() => void) | undefined;
    setError(null);
    const dejarDeEsperar = () => {
      if (alVolver) document.removeEventListener("visibilitychange", alVolver);
      alVolver = undefined;
    };
    const programar = () => {
      timer = setTimeout(() => {
        timer = undefined;
        if (!document.hidden) {
          cargar();
          return;
        }
        // Pestaña oculta: nadie está mirando el progreso. Se pide apenas vuelva.
        alVolver = () => {
          if (document.hidden) return;
          dejarDeEsperar();
          cargar();
        };
        document.addEventListener("visibilitychange", alVolver);
      }, POLL_ARMANDO_MS);
    };
    const cargar = () => {
      getCorrida(corridaId)
        .then((c) => {
          if (cancelado) return;
          setCorrida(c);
          setCargando(false);
          // El armado corre en el servidor: la pantalla lo mira por el poll hasta que
          // deje de estar 'armando'. `armado_detenido` NO se pollea a propósito: ese
          // estado no cambia solo — solo lo mueve el botón "Reintentar armado", que ya
          // relanza este efecto. Pollearlo sería un request cada 15 s, para siempre,
          // sobre una pestaña olvidada, esperando algo que nadie va a hacer.
          if (c.estado === "armando") programar();
        })
        .catch((err: unknown) => {
          if (cancelado) return;
          setError(err instanceof Error ? err.message : "Error al cargar la corrida");
          setCargando(false);
        });
    };
    cargar();
    return () => {
      cancelado = true;
      if (timer) clearTimeout(timer);
      dejarDeEsperar();
    };
  }, [corridaId, recarga]);
```

Antes de reemplazarlo, compara con el `.catch` y el comentario actuales: si difieren de
lo de arriba, conserva los actuales y cambia solo la mecánica del poll.

- [ ] **Step 4: Correr las pruebas y el build**

Run (en `web/`): `npx vitest run src/pages/Corrida.armado.test.tsx src/pages/Corrida.test.tsx`
Expected: PASS.

Run (en `web/`): `npm run build`
Expected: termina sin errores de TypeScript.

- [ ] **Step 5: Commit**

```bash
git add web/src/pages/Corrida.tsx web/src/pages/Corrida.armado.test.tsx
git commit -m "perf(web): el poll del armado cada 15 s y en pausa con la pestaña oculta

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 10: Medición final, suite completa y documentación

**Files:**
- Modify: `CLAUDE.md` (sección "No hacer", el párrafo **Issue conocido, sin arreglar**)

**Interfaces:**
- Consumes: `scripts/medir_rendimiento.py` (Task 1) y la línea base guardada en el scratchpad.

- [ ] **Step 1: Medir después**

Run: `python scripts/medir_rendimiento.py > "C:/Users/LUIS~1.FAJ/AppData/Local/Temp/claude/s/395372056199/scratchpad/medicion_despues.md"`
Expected: la tabla, con menos llamadas y conexiones en lista de APUs, carpetas, corrida
congelada, detalle y congelar. Compara con `medicion_antes.md`. Si una pantalla **no**
mejoró, o empeoró, para y repórtalo antes de seguir.

- [ ] **Step 2: Actualizar CLAUDE.md**

En `CLAUDE.md`, sección "No hacer", el párrafo que empieza con
`- **Issue conocido, sin arreglar:** \`congelar\` y las escrituras de costo a mano pueden
cruzarse.` cambia su segunda oración. Reemplaza:

```markdown
`congelar` lee las filas una vez y escribe los snapshots de TODAS antes de marcar `modo='congelada'`; si una escritura entra a mitad de ese bucle, la foto queda mixta (unas filas en $0, las siguientes al contractual) y `generar_cuadro` la emite.
```

por:

```markdown
`congelar` lee las filas una vez, costea todas y escribe las fotos en UNA transacción (`set_snapshots`, 2026-12-07) antes de marcar `modo='congelada'`; si una escritura de costo a mano entra entre esa lectura y esa escritura, la foto no la ve (la fila queda congelada en $0 aunque la base ya tenga su costo) y `generar_cuadro` la emite. La ventana se achicó (antes eran 1939 escrituras sueltas y la foto podía quedar mixta o a medias), pero no se cerró.
```

El texto real del párrafo puede tener saltos de línea en otros lugares: haz el reemplazo
respetando el sentido. El resto del párrafo («`_exigir_editable` no lo puede ver…», «Si lo
arreglás, el punto de paso es `congelar`…») no cambia.

- [ ] **Step 3: Suite completa de Python**

Run: `python -m pytest tests/ -q`
Expected: todo PASS, y las de Postgres y la regresión IDU `skipped` como siempre en local.

- [ ] **Step 4: Suite completa del frontend y build**

Run (en `web/`): `npx vitest run`
Expected: todo PASS.

Run (en `web/`): `npm run build`
Expected: sin errores.

- [ ] **Step 5: Commit**

```bash
git add CLAUDE.md
git commit -m "docs: congelar escribe las fotos en una transaccion (issue conocido actualizado)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

- [ ] **Step 6: Reportar**

Reporta al usuario las tablas de antes y después (`medicion_antes.md` y
`medicion_despues.md`), los resultados de las suites y `git log --oneline master..HEAD`.
**No** hagas merge ni push: eso lo decide el usuario.
