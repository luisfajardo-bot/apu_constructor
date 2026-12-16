> Espejo automático — no editar aquí. Fuente: `docs/superpowers/plans/2026-12-10-invias-equivalencias-entrega-1.md`

# Equivalencias INVÍAS — Entrega 1 (equivalencias de APU) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Que una corrida INVÍAS asigne APUs por ítem de pago: la persona confirma una equivalencia «ítem de pago → APU nuestro» en un diálogo de la corrida, se aplica a sus filas, y en licitaciones futuras el armado y «Volver a buscar APU» la usan directo.

**Architecture:** Tabla nueva `equivalencia_apu` (sin dinero) en `corridas.db` / schema `corridas`, en un repo propio (`datos/equivalencias_db.py` + `datos/pg/equivalencias_pg.py`, `alm.equivalencias`). Un módulo de dominio (`dominio/equivalencias_invias.py`) calcula las propuestas sobre la vista sin dinero de las referencias (`presupuesto_invias.vista_sin_dinero`). Un servicio (`servicio/equivalencias.py`) arma la previa y confirma (filtra filas y llama `confirmar_items`). `Assembler.codigo_directo` es la única regla de asignación directa (código IDU o equivalencia) y la usan `assemble_item` y `rebuscar`. Web: `DialogoEquivalencias.tsx` presentacional, montado desde `pages/Corrida.tsx`.

**Tech Stack:** Python 3.14, FastAPI, SQLite + Postgres (psycopg), pytest; React + TypeScript + Vite, vitest + Testing Library.

**Spec:** `docs/superpowers/specs/2026-12-09-invias-equivalencias-design.md` (entrega 1 de 3; la 2 —insumos y crear APU— y la 3 —IA— tienen su propio plan después de probar esta en el navegador).

## Global Constraints

- Invariante #1: la IA nunca ve dinero. Esta entrega **no llama a la IA**; aun así la vista sin dinero y la previa no llevan `precio`, `tarifa`, `tarifa_hora`, `jornal`, `jornal_total`, `valor`, `costo_directo`, `prestaciones` ni `componentes_ref`.
- Toda la persistencia en `apu_tool/datos/`, espejo 1:1 SQLite ↔ Postgres. El backend Postgres no importa de su gemelo `*_db.py`.
- Clave de `equivalencia_apu`: `UNIQUE(item_pago, descripcion_norm, unidad_norm)`, upsert; `descripcion_norm = nucleo.texto.normalizar(descripcion)`, `unidad_norm = nucleo.texto.normalizar(unidad)`. Sin turno: el turno es siempre el del ítem, con caída al gemelo.
- Una equivalencia se aplica solo con el triple exacto.
- `confirmar_items` no filtra nada: los filtros (`costo_manual`, `confirmed` con otro APU salvo reemplazo, composición en curso en masivo) van ANTES de llamarlo.
- Fórmula de propuesta: `0,45 × nombre + 0,40 × composición + 0,15 × unidad`; `nombre = 0,5 × similarity + 0,5 × jaccard(tokens)`; composición = fracción de materiales/equipos INVÍAS (sin la herramienta menor, unidad `%MO`) con un componente del APU de jaccard ≥ 0,5.
- Tokens: `nucleo.relevancia.normalize(texto).split()`, sin tokens de 1 carácter y sin `PALABRAS_VACIAS` (en MAYÚSCULAS: `normalize` devuelve mayúsculas).
- Rol: GET `consulta`, POST `editor`.
- Español colombiano en mensajes, de tú; `title` de JSX nunca partido en dos líneas (va como expresión).
- Tests de Postgres: SOLO contra el Postgres local desechable (`TEST_DATABASE_URL=postgresql://postgres@127.0.0.1:55433/apu_test`), nunca `DATABASE_URL`.
- Verificar el frontend con `npx tsc -b` y `npx vitest run`; **no** correr `npm run build` sobre `web/dist` si hay un servidor local sirviéndolo (usar `npx vite build --outDir <scratchpad>/dist-check --emptyOutDir`).
- Commits: agregar archivos por ruta (nunca `git add -A`), nunca `git stash`; terminar el mensaje con `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

## File Structure

| Archivo | Qué |
|---|---|
| `db/corridas.sql`, `db/pg/corridas.sql` | tabla `equivalencia_apu` |
| `apu_tool/datos/repositorio.py` | `RepositorioEquivalencias`; `RepositorioReferencias.apus_de_fuente` |
| `apu_tool/datos/equivalencias_db.py` (nuevo) | repo SQLite |
| `apu_tool/datos/pg/equivalencias_pg.py` (nuevo) | repo Postgres |
| `apu_tool/datos/referencias_db.py`, `pg/referencias_pg.py` | `apus_de_fuente` |
| `apu_tool/datos/almacen.py` | `alm.equivalencias` |
| `apu_tool/dominio/presupuesto_invias.py` | `vista_sin_dinero(ref)` |
| `apu_tool/dominio/privacy.py` | `prestaciones` en `_FORBIDDEN_KEYS` |
| `apu_tool/dominio/equivalencias_invias.py` (nuevo) | tokens, unidades, `triple`, `IndiceBiblioteca` |
| `apu_tool/dominio/assemble.py` | `codigo_directo`, `equivalencias` perezoso |
| `apu_tool/servicio/corridas.py` | `rebuscar` usa `codigo_directo` |
| `apu_tool/servicio/equivalencias.py` (nuevo) | `previa`, `confirmar` |
| `apu_tool/servicio/esquemas.py`, `rutas.py` | 2 endpoints |
| `web/src/lib/tipos.ts`, `web/src/api/corridas.ts` | tipos y llamadas |
| `web/src/components/corrida/DialogoEquivalencias.tsx` (nuevo) | diálogo |
| `web/src/pages/Corrida.tsx` | botón + montaje |
| `supabase/migrations/0010_equivalencias_rls.sql` (nuevo) | RLS manual |
| `CLAUDE.md` | documentación |
| Tests nuevos | `tests/test_equivalencias_db.py`, `tests/test_equivalencias_paridad.py`, `tests/test_vista_sin_dinero.py`, `tests/test_equivalencias_invias.py`, `tests/test_equivalencias_regresion.py`, `tests/test_codigo_directo.py`, `tests/test_servicio_equivalencias.py`, `tests/test_api_equivalencias.py`, `web/src/components/corrida/DialogoEquivalencias.test.tsx`, `web/src/api/corridas.equivalencias.test.ts` |

---

### Task 1: Repo de equivalencias + `apus_de_fuente`

**Files:**
- Modify: `db/corridas.sql` (al final), `db/pg/corridas.sql` (después de `corridas.referencia_apu`)
- Modify: `apu_tool/datos/repositorio.py`, `apu_tool/datos/referencias_db.py`, `apu_tool/datos/pg/referencias_pg.py`, `apu_tool/datos/almacen.py`
- Create: `apu_tool/datos/equivalencias_db.py`, `apu_tool/datos/pg/equivalencias_pg.py`
- Test: `tests/test_equivalencias_db.py`, `tests/test_equivalencias_paridad.py`, `tests/test_referencias_db.py` (un caso más)

**Interfaces:**
- Produces: `alm.equivalencias.listar_apu() -> list[dict]` y `alm.equivalencias.guardar_apu(eq: dict, conn=None) -> dict`. Cada dict: `{id, item_pago, descripcion_norm, unidad_norm, descripcion, unidad, apu_codigo (str|None), sin_equivalente (bool), confirmado_por, confirmado_en}`. `alm.referencias.apus_de_fuente(fuente_id: int) -> list[dict]` (mismo formato que `apu()`, ordenado por `id`).

- [ ] **Step 1: Escribir los casos (fallan)**

`tests/test_equivalencias_db.py`:

```python
"""Equivalencias INVÍAS (ítem de pago -> APU): upsert por triple, sin dinero.

Este archivo prueba SQLite; `tests/test_equivalencias_paridad.py` corre LOS MISMOS
`CASOS` contra Postgres.
"""
import pytest

from apu_tool.datos.almacen import Almacen
from apu_tool.datos.repositorio import RepositorioEquivalencias


def eq(**kw) -> dict:
    base = {"item_pago": "320.1.1", "descripcion_norm": "SUBBASE GRANULAR CLASE A",
            "unidad_norm": "M3", "descripcion": "SUBBASE GRANULAR CLASE A",
            "unidad": "m3", "apu_codigo": "4556", "sin_equivalente": False,
            "confirmado_por": "yo@test.co", "confirmado_en": "2026-12-10T10:00:00"}
    return {**base, **kw}


def caso_guarda_y_lista(repo):
    g = repo.guardar_apu(eq())
    assert g["id"] and g["apu_codigo"] == "4556" and g["sin_equivalente"] is False
    assert [(e["item_pago"], e["apu_codigo"]) for e in repo.listar_apu()] == [
        ("320.1.1", "4556")]


def caso_mismo_triple_reemplaza(repo):
    a = repo.guardar_apu(eq())
    b = repo.guardar_apu(eq(apu_codigo="4489", confirmado_por="otra@test.co"))
    assert a["id"] == b["id"]                       # upsert: conserva el id
    [unica] = repo.listar_apu()
    assert (unica["apu_codigo"], unica["confirmado_por"]) == ("4489", "otra@test.co")


def caso_otro_triple_convive(repo):
    repo.guardar_apu(eq())
    repo.guardar_apu(eq(descripcion_norm="SUBBASE GRANULAR PARA BACHEO",
                        apu_codigo="4489"))
    assert len(repo.listar_apu()) == 2


def caso_sin_equivalente(repo):
    g = repo.guardar_apu(eq(apu_codigo=None, sin_equivalente=True))
    assert g["apu_codigo"] is None and g["sin_equivalente"] is True


def caso_incoherente_falla(repo):
    # `Exception` y no el tipo concreto: lo corren los dos backends.
    with pytest.raises(Exception):
        repo.guardar_apu(eq(apu_codigo=None, sin_equivalente=False))


CASOS = [caso_guarda_y_lista, caso_mismo_triple_reemplaza, caso_otro_triple_convive,
         caso_sin_equivalente, caso_incoherente_falla]


@pytest.fixture()
def repo(tmp_path):
    alm = Almacen(tmp_path / "p.db", tmp_path / "a.db", tmp_path / "c.db")
    alm.init_schema()
    return alm.equivalencias


@pytest.mark.parametrize("caso", CASOS, ids=lambda c: c.__name__)
def test_sqlite(repo, caso):
    caso(repo)


def test_el_almacen_cumple_el_contrato(repo):
    assert isinstance(repo, RepositorioEquivalencias)


def test_guarda_dentro_de_una_transaccion_externa(tmp_path):
    alm = Almacen(tmp_path / "p.db", tmp_path / "a.db", tmp_path / "c.db")
    alm.init_schema()
    with alm.transaccion("corridas") as conn:
        alm.equivalencias.guardar_apu(eq(), conn=conn)
    assert len(alm.equivalencias.listar_apu()) == 1
```

`tests/test_equivalencias_paridad.py`:

```python
"""Paridad SQLite ↔ Postgres de las equivalencias: los mismos `CASOS`.

Se saltan sin TEST_DATABASE_URL. OJO: hacen DROP SCHEMA — solo contra el Postgres
local desechable (127.0.0.1:55433), nunca contra producción.
"""
import os

import pytest

from tests.test_equivalencias_db import CASOS

pytest.importorskip("psycopg", reason="psycopg no instalado")
URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="sin TEST_DATABASE_URL")


@pytest.fixture()
def repo_pg():
    from apu_tool.datos.pg.conexion import Conexion
    from apu_tool.datos.pg.corridas_pg import CorridasPg
    from apu_tool.datos.pg.equivalencias_pg import EquivalenciasPg
    cx = Conexion(URL)
    CorridasPg(cx).reset()          # la tabla vive en el schema corridas
    yield EquivalenciasPg(cx)
    cx.cerrar()


@pytest.mark.parametrize("caso", CASOS, ids=lambda c: c.__name__)
def test_postgres(repo_pg, caso):
    caso(repo_pg)
```

(Copiar el fixture de `tests/test_referencias_paridad.py` si el import de `Conexion` o el cierre (`cerrar`/`close`) se llaman distinto allá: ese archivo es la referencia.)

En `tests/test_referencias_db.py`, agregar antes de `CASOS` y sumarlo a la lista:

```python
def caso_apus_de_fuente(repo):
    fid = repo.guardar_fuente(fuente(), [apu(), apu("700.1", descripcion="LÍNEAS")])
    otra = repo.guardar_fuente(fuente(huella="c" * 64), [apu("999.1")])
    assert [a["item"] for a in repo.apus_de_fuente(fid)] == ["232.1.1", "700.1"]
    assert [a["item"] for a in repo.apus_de_fuente(otra)] == ["999.1"]
    assert repo.apus_de_fuente(fid + otra + 1000) == []
```

Agregar `caso_apus_de_fuente` al final de la lista `CASOS` existente (no reescribir los demás nombres).

- [ ] **Step 2: Correr y ver que fallan**

Run: `python -m pytest tests/test_equivalencias_db.py tests/test_referencias_db.py -q`
Expected: FAIL (`ImportError: cannot import name 'RepositorioEquivalencias'` y `AttributeError: ... 'apus_de_fuente'`).

- [ ] **Step 3: Esquema**

Al final de `db/corridas.sql`:

```sql
-- Equivalencias INVÍAS: ítem de pago -> APU nuestro, confirmadas por una persona.
-- Compartidas por todas las licitaciones INVÍAS. SIN dinero. La clave lleva
-- descripción y unidad normalizadas: un ítem particular («450.1P») puede significar
-- otra cosa en otro pliego, y los dos significados conviven. Sin turno: el turno es el
-- del ítem. Confirmar el mismo triple lo reemplaza (upsert, conserva el id).
CREATE TABLE IF NOT EXISTS equivalencia_apu (
  id               INTEGER PRIMARY KEY AUTOINCREMENT,
  item_pago        TEXT NOT NULL,
  descripcion_norm TEXT NOT NULL,
  unidad_norm      TEXT NOT NULL,
  descripcion      TEXT NOT NULL DEFAULT '',
  unidad           TEXT NOT NULL DEFAULT '',
  apu_codigo       TEXT,
  sin_equivalente  INTEGER NOT NULL DEFAULT 0,
  confirmado_por   TEXT NOT NULL DEFAULT '',
  confirmado_en    TEXT NOT NULL,
  UNIQUE (item_pago, descripcion_norm, unidad_norm),
  CHECK ((sin_equivalente = 1 AND apu_codigo IS NULL)
         OR (sin_equivalente = 0 AND apu_codigo IS NOT NULL))
);
```

En `db/pg/corridas.sql`, después del `CREATE TABLE ... corridas.referencia_apu (...);`:

```sql
-- Equivalencias INVÍAS. Equivalente a la tabla de db/corridas.sql. SIN dinero.
CREATE TABLE IF NOT EXISTS corridas.equivalencia_apu (
    id               BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    item_pago        TEXT NOT NULL,
    descripcion_norm TEXT NOT NULL,
    unidad_norm      TEXT NOT NULL,
    descripcion      TEXT NOT NULL DEFAULT '',
    unidad           TEXT NOT NULL DEFAULT '',
    apu_codigo       TEXT,
    sin_equivalente  BOOLEAN NOT NULL DEFAULT FALSE,
    confirmado_por   TEXT NOT NULL DEFAULT '',
    confirmado_en    TEXT NOT NULL,
    UNIQUE (item_pago, descripcion_norm, unidad_norm),
    CHECK ((sin_equivalente AND apu_codigo IS NULL)
           OR (NOT sin_equivalente AND apu_codigo IS NOT NULL))
);
```

- [ ] **Step 4: Protocol**

En `apu_tool/datos/repositorio.py`, dentro de `RepositorioReferencias` (después de `apu`):

```python
    def apus_de_fuente(self, fuente_id: int) -> list[dict]:
        """Todos los APUs de la fuente (mismo formato que `apu`), por orden de alta.
        Lista vacía si la fuente no existe."""
        ...
```

Al final del archivo:

```python
class RepositorioEquivalencias(Protocol):
    """Equivalencias INVÍAS confirmadas por personas (ítem de pago -> APU). SIN dinero."""

    def listar_apu(self) -> list[dict]:
        """Todas las equivalencias de APU, ordenadas por ítem de pago e id."""
        ...

    def guardar_apu(self, eq: dict, conn=None) -> dict:
        """Upsert por (item_pago, descripcion_norm, unidad_norm); devuelve la fila
        guardada. Con `conn`, escribe en esa transacción (para la auditoría)."""
        ...
```

(Si `RepositorioReferencias` está decorado con `@runtime_checkable`, decorar igual el nuevo: el test usa `isinstance`.)

- [ ] **Step 5: `apus_de_fuente` en los dos backends**

En `ReferenciasDB` (`apu_tool/datos/referencias_db.py`), después de `apu`:

```python
    def apus_de_fuente(self, fuente_id: int) -> list[dict]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM referencia_apu WHERE fuente_id=? ORDER BY id",
                (int(fuente_id),)).fetchall()
        return [_apu(r) for r in rows]
```

En `ReferenciasPg` (`apu_tool/datos/pg/referencias_pg.py`), después de `apu`:

```python
    def apus_de_fuente(self, fuente_id: int) -> list[dict]:
        with self.cx.connection() as conn:
            rows = conn.execute(
                "SELECT * FROM corridas.referencia_apu WHERE fuente_id=%s ORDER BY id",
                (int(fuente_id),)).fetchall()
        return [_apu(r) for r in rows]
```

(`_apu` es el helper que ya usa `apu()` en cada archivo para convertir la fila; si se llama distinto, usar ese.)

- [ ] **Step 6: Repo SQLite**

`apu_tool/datos/equivalencias_db.py`:

```python
"""Equivalencias INVÍAS confirmadas por personas (vive en corridas.db). Implementa
RepositorioEquivalencias.

Repo aparte por dominio, como ComposicionesDB y ReferenciasDB: comparte el archivo
corridas.db y no tiene init_schema propio (la tabla se crea con `db/corridas.sql`,
cargado por CorridasDB). SIN dinero: es lo único de INVÍAS que podría viajar a la IA.
"""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from apu_tool import config

_EQ = ("item_pago", "descripcion_norm", "unidad_norm", "descripcion", "unidad",
       "apu_codigo", "sin_equivalente", "confirmado_por", "confirmado_en")

_UPSERT = (
    f"INSERT INTO equivalencia_apu ({', '.join(_EQ)}) "
    f"VALUES ({', '.join('?' * len(_EQ))}) "
    "ON CONFLICT (item_pago, descripcion_norm, unidad_norm) DO UPDATE SET "
    "descripcion=excluded.descripcion, unidad=excluded.unidad, "
    "apu_codigo=excluded.apu_codigo, sin_equivalente=excluded.sin_equivalente, "
    "confirmado_por=excluded.confirmado_por, confirmado_en=excluded.confirmado_en "
    "RETURNING *")


def _eq(r) -> dict:
    return {"id": int(r["id"]), **{k: r[k] for k in _EQ},
            "sin_equivalente": bool(r["sin_equivalente"])}


def _params(eq: dict) -> tuple:
    return tuple(int(bool(eq[k])) if k == "sin_equivalente" else eq[k] for k in _EQ)


class EquivalenciasDB:
    """Backend SQLite de las equivalencias INVÍAS."""

    def __init__(self, path: Path | str = config.CORRIDAS_DB_PATH):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()      # si algo levantó, se cierra sin commit: rollback
        finally:
            conn.close()

    def listar_apu(self) -> list[dict]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM equivalencia_apu ORDER BY item_pago, id").fetchall()
        return [_eq(r) for r in rows]

    def guardar_apu(self, eq: dict, conn=None) -> dict:
        if conn is not None:
            return _eq(conn.execute(_UPSERT, _params(eq)).fetchone())
        with self.connect() as c:
            return _eq(c.execute(_UPSERT, _params(eq)).fetchone())
```

(Si la conexión de `alm.transaccion("corridas")` no tiene `row_factory = sqlite3.Row`, `_eq` con `r["id"]` falla: el test `test_guarda_dentro_de_una_transaccion_externa` lo detecta. En ese caso, en la rama `conn is not None`, hacer el upsert y leer con un `SELECT * ... WHERE item_pago=? AND descripcion_norm=? AND unidad_norm=?` usando `cursor.description` para armar el dict.)

- [ ] **Step 7: Repo Postgres**

`apu_tool/datos/pg/equivalencias_pg.py`:

```python
"""Backend Postgres de las equivalencias INVÍAS. Implementa RepositorioEquivalencias.
Port de equivalencias_db.py; duplica (no importa) sus constantes, como
referencias_pg.py.
"""
from __future__ import annotations

from apu_tool.datos.pg.conexion import Conexion

_EQ = ("item_pago", "descripcion_norm", "unidad_norm", "descripcion", "unidad",
       "apu_codigo", "sin_equivalente", "confirmado_por", "confirmado_en")

_UPSERT = (
    f"INSERT INTO corridas.equivalencia_apu ({', '.join(_EQ)}) "
    f"VALUES ({', '.join(['%s'] * len(_EQ))}) "
    "ON CONFLICT (item_pago, descripcion_norm, unidad_norm) DO UPDATE SET "
    "descripcion=EXCLUDED.descripcion, unidad=EXCLUDED.unidad, "
    "apu_codigo=EXCLUDED.apu_codigo, sin_equivalente=EXCLUDED.sin_equivalente, "
    "confirmado_por=EXCLUDED.confirmado_por, confirmado_en=EXCLUDED.confirmado_en "
    "RETURNING *")


def _eq(r) -> dict:
    return {"id": int(r["id"]), **{k: r[k] for k in _EQ},
            "sin_equivalente": bool(r["sin_equivalente"])}


def _params(eq: dict) -> tuple:
    return tuple(bool(eq[k]) if k == "sin_equivalente" else eq[k] for k in _EQ)


class EquivalenciasPg:
    def __init__(self, cx: Conexion):
        self.cx = cx

    def listar_apu(self) -> list[dict]:
        with self.cx.connection() as conn:
            rows = conn.execute(
                "SELECT * FROM corridas.equivalencia_apu ORDER BY item_pago, id"
            ).fetchall()
        return [_eq(r) for r in rows]

    def guardar_apu(self, eq: dict, conn=None) -> dict:
        if conn is not None:
            return _eq(conn.execute(_UPSERT, _params(eq)).fetchone())
        with self.cx.connection() as c:
            return _eq(c.execute(_UPSERT, _params(eq)).fetchone())
```

- [ ] **Step 8: Almacen**

En `apu_tool/datos/almacen.py`: importar arriba `from apu_tool.datos.equivalencias_db import EquivalenciasDB`; en la rama Postgres agregar `from apu_tool.datos.pg.equivalencias_pg import EquivalenciasPg` junto a los otros imports y `self.equivalencias = EquivalenciasPg(self._cx)` después de `self.referencias = ReferenciasPg(self._cx)`; en la rama SQLite, `self.equivalencias = EquivalenciasDB(corridas_path)` después de `self.referencias = ReferenciasDB(corridas_path)`. (Usar los nombres reales de las variables que use cada rama para `referencias`.)

- [ ] **Step 9: Correr SQLite y Postgres**

Run: `python -m pytest tests/test_equivalencias_db.py tests/test_referencias_db.py -q`
Expected: PASS.

Postgres (desde PowerShell; arrancar el servidor en su propia llamada, SIN pipe, o se cuelga):
```powershell
$s = "C:\Users\luis.fajardo\AppData\Local\Temp\claude\s\395372056199\scratchpad\pg"
Start-Process -Wait -NoNewWindow -FilePath "$s\pgsql\bin\pg_ctl.exe" -ArgumentList @("-D", "$s\data", "-o", "`"-p 55433 -h 127.0.0.1`"", "-l", "$s\pg.log", "start")
```
Luego, en otra llamada:
```powershell
Remove-Item Env:DATABASE_URL -ErrorAction SilentlyContinue; $env:TEST_DATABASE_URL = "postgresql://postgres@127.0.0.1:55433/apu_test"; python -m pytest tests/test_equivalencias_paridad.py tests/test_referencias_paridad.py -q
```
Expected: PASS. Si el directorio del Postgres local ya no existe, reportarlo (status DONE_WITH_CONCERNS) y dejar la paridad para la suite final; NUNCA apuntar a otra base.

- [ ] **Step 10: Commit**

```bash
git add db/corridas.sql db/pg/corridas.sql apu_tool/datos/repositorio.py apu_tool/datos/equivalencias_db.py apu_tool/datos/pg/equivalencias_pg.py apu_tool/datos/referencias_db.py apu_tool/datos/pg/referencias_pg.py apu_tool/datos/almacen.py tests/test_equivalencias_db.py tests/test_equivalencias_paridad.py tests/test_referencias_db.py
git commit -m "feat(datos): equivalencias INVIAS de APU y apus_de_fuente en los dos backends

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 2: Vista sin dinero de un APU de referencia

**Files:**
- Modify: `apu_tool/dominio/presupuesto_invias.py` (función nueva después de `leer_hoja_apu`), `apu_tool/dominio/privacy.py` (`_FORBIDDEN_KEYS`)
- Test: `tests/test_vista_sin_dinero.py`; se crea `tests/test_equivalencias_regresion.py`

**Interfaces:**
- Produces: `vista_sin_dinero(ref: dict) -> list[dict]` con `{grupo, nombre, unidad, cantidad (float|None)}`; `grupo` ∈ `material|equipo|mano_obra|transporte`; la herramienta menor sale con grupo `equipo` y unidad `%MO`.

- [ ] **Step 1: Test unitario (falla)**

Antes de escribirlo, confirmar los nombres de las claves de `componentes_ref` que produce `leer_hoja_apu` (`grep -n "\"grupo\"\|es_porcentaje_mo\|trabajadores\|distancia\|tarifa_hora" apu_tool/dominio/presupuesto_invias.py`). Si alguna clave se llama distinto, usar la real en el test y en la implementación, y anotarlo en el reporte.

`tests/test_vista_sin_dinero.py`:

```python
"""Vista sin dinero de un APU de referencia INVÍAS: cantidades por unidad de
actividad sacadas de columnas que no son dinero."""
import pytest

from apu_tool.dominio.presupuesto_invias import vista_sin_dinero
from apu_tool.dominio.privacy import assert_no_money


def ref(*comps) -> dict:
    return {"item": "320.1.1", "descripcion": "SUBBASE", "unidad": "m3",
            "costo_directo": 1.0, "componentes_ref": list(comps)}


MAT = {"grupo": "material", "descripcion": " Agua ", "codigo_insumo": "",
       "unidad": "m3", "cantidad": 0.05, "precio": 1000.0, "valor": 50.0}
EQ = {"grupo": "equipo", "descripcion": "Motoniveladora", "codigo_insumo": "",
      "tarifa_hora": 100000.0, "rendimiento": 0.03, "valor": 3000.0,
      "es_porcentaje_mo": False}
HM = {"grupo": "equipo", "descripcion": "HERRAMIENTA MENOR (%MO)", "codigo_insumo": "",
      "tarifa_hora": 5000.0, "rendimiento": 0.05, "valor": 250.0,
      "es_porcentaje_mo": True}
MO = {"grupo": "mano_obra", "descripcion": "Obrero", "codigo_insumo": "",
      "trabajadores": 4.0, "jornal": 247460.0, "prestaciones": 2.03,
      "jornal_total": 502343.8, "rendimiento": 200.0, "valor": 2511.72}
TR = {"grupo": "transporte", "descripcion": "Transporte de agregados",
      "codigo_insumo": "", "unidad": "m3-km", "cantidad": 1.3, "distancia": 20.0,
      "tarifa": 900.0, "valor": 23400.0}


def test_cantidades_por_seccion():
    v = vista_sin_dinero(ref(MAT, EQ, HM, MO, TR))
    assert v == [
        {"grupo": "material", "nombre": "Agua", "unidad": "m3", "cantidad": 0.05},
        {"grupo": "equipo", "nombre": "Motoniveladora", "unidad": "HR",
         "cantidad": 0.03},
        {"grupo": "equipo", "nombre": "HERRAMIENTA MENOR (%MO)", "unidad": "%MO",
         "cantidad": 0.05},
        # jornal de cuadrilla: 4 obreros / 200 unidades por día = jornales de UNA persona
        {"grupo": "mano_obra", "nombre": "Obrero", "unidad": "JR", "cantidad": 0.02},
        {"grupo": "transporte", "nombre": "Transporte de agregados",
         "unidad": "m3-km", "cantidad": pytest.approx(26.0)},
    ]


def test_fila_en_cero_no_sale_y_sin_rendimiento_queda_sin_cantidad():
    cero = {**HM, "tarifa_hora": 0.0, "valor": 0.0}
    sin_rend = {**MO, "rendimiento": 0.0, "valor": 10.0}
    v = vista_sin_dinero(ref(cero, sin_rend))
    assert v == [{"grupo": "mano_obra", "nombre": "Obrero", "unidad": "JR",
                  "cantidad": None}]


def test_no_lleva_dinero():
    assert_no_money(vista_sin_dinero(ref(MAT, EQ, HM, MO, TR)))
```

- [ ] **Step 2: Correr y ver que falla**

Run: `python -m pytest tests/test_vista_sin_dinero.py -q`
Expected: FAIL con `ImportError: cannot import name 'vista_sin_dinero'`.

- [ ] **Step 3: Implementar**

En `apu_tool/dominio/presupuesto_invias.py`, justo después de `leer_hoja_apu`:

```python
def vista_sin_dinero(ref: dict) -> list[dict]:
    """La composición de un APU de referencia SIN dinero: `{grupo, nombre, unidad,
    cantidad}` por unidad de actividad. Es lo único de la referencia que consumen las
    equivalencias, el borrador y la IA: nunca `componentes_ref`.

    Sale de columnas que no son dinero (medido en 062 y 064): material `cantidad`;
    equipo `rendimiento` (horas); mano de obra `trabajadores ÷ rendimiento` —`jornal`
    y `jornal_total` son de la cuadrilla entera, así que esto da jornales de UNA
    persona—; transporte `cantidad × distancia`; herramienta menor su porcentaje, con
    unidad `%MO`. Una fila con `valor` 0 no sale; sin trabajadores o rendimiento la
    cantidad queda en None (el consumidor avisa)."""
    out: list[dict] = []
    for c in ref.get("componentes_ref") or []:
        if not c.get("valor"):
            continue
        grupo = c.get("grupo")
        if grupo == "material":
            cantidad, unidad = c.get("cantidad"), c.get("unidad") or ""
        elif grupo == "equipo":
            cantidad = c.get("rendimiento")
            unidad = "%MO" if c.get("es_porcentaje_mo") else "HR"
        elif grupo == "mano_obra":
            t, r = c.get("trabajadores") or 0.0, c.get("rendimiento") or 0.0
            cantidad, unidad = (t / r if t and r else None), "JR"
        elif grupo == "transporte":
            cantidad = (c.get("cantidad") or 0.0) * (c.get("distancia") or 0.0)
            unidad = c.get("unidad") or ""
        else:
            continue
        out.append({"grupo": grupo, "nombre": (c.get("descripcion") or "").strip(),
                    "unidad": unidad, "cantidad": cantidad or None})
    return out
```

En `apu_tool/dominio/privacy.py`, agregar `"prestaciones"` al conjunto `_FORBIDDEN_KEYS` (junto a `jornal`/`jornal_total`), con el comentario `# columna de la hoja de APU INVÍAS (porcentaje sobre el jornal)`.

- [ ] **Step 4: Correr**

Run: `python -m pytest tests/test_vista_sin_dinero.py -q; python -m pytest tests/ -q -k privac`
Expected: PASS.

- [ ] **Step 5: Regresión contra los pliegos reales**

`tests/test_equivalencias_regresion.py` (este archivo crece en la Task 3):

```python
"""Regresión de las equivalencias INVÍAS contra los dos pliegos reales.

Los pliegos NO se versionan: se salta si `APU_INVIAS_062_XLSX` / `APU_INVIAS_064_XLSX`
no apuntan al archivo. Las propuestas además necesitan la biblioteca local
(`data/apus.db`, no versionada).
"""
import os
from pathlib import Path

import pytest

from apu_tool.dominio.presupuesto_invias import leer_licitacion_invias, vista_sin_dinero


def _lectura(clave: str):
    ruta = os.environ.get(f"APU_INVIAS_{clave}_XLSX", "")
    if not ruta or not Path(ruta).is_file():
        pytest.skip(f"sin APU_INVIAS_{clave}_XLSX")
    return leer_licitacion_invias(ruta)


def _precio(c: dict) -> float:
    """Precio de UNA unidad de lo que cuenta la vista, sacado de la hoja."""
    g = c["grupo"]
    if g == "material":
        return c["precio"]
    if g == "equipo":
        return c["tarifa_hora"]
    if g == "mano_obra":
        return c["jornal_total"] / c["trabajadores"]       # jornal de una persona
    return c["tarifa"]                                       # transporte


@pytest.mark.parametrize("clave", ["062", "064"])
def test_la_vista_reconstruye_el_costo_directo(clave):
    """Σ(cantidad × precio de la hoja) = costo directo. Detecta el error de contar
    días de cuadrilla como jornales de una persona."""
    lectura = _lectura(clave)
    assert len(lectura.referencias) == 54
    for ref in lectura.referencias:
        filas = [c for c in ref["componentes_ref"] if c.get("valor")]
        vista = vista_sin_dinero(ref)
        assert len(vista) == len(filas), ref["item"]
        total = 0.0
        for c, v in zip(filas, vista):
            if v["unidad"] == "%MO":
                total += c["valor"]                          # herramienta menor
            else:
                total += v["cantidad"] * _precio(c)
        assert total == pytest.approx(ref["costo_directo"], abs=0.05), ref["item"]
```

(Confirmar en `tests/test_presupuesto_invias_regresion.py` el nombre real de la función lectora y del atributo de referencias —`leer_licitacion_invias`/`lectura.referencias`— y usar los reales.)

Run (PowerShell): `$env:APU_INVIAS_062_XLSX = "C:\Users\luis.fajardo\Downloads\Formulario 1 - Presupuesto Oficial LP-DEO-SGI-062-2026 Proyecto de Pliego..xlsx"; $env:APU_INVIAS_064_XLSX = "C:\Users\luis.fajardo\Downloads\Formulario 1 - Presupuesto Oficial - LP-DEO-SGI-064-2026 - Proyecto de Pliego.xlsx"; python -I -m pytest tests/test_equivalencias_regresion.py -q`
(Si los nombres exactos no coinciden, buscarlos con `Get-ChildItem C:\Users\luis.fajardo\Downloads -Filter "*SGI-06*"`.)
Expected: 2 passed. Si alguna fila no cuadra, NO ajustar la tolerancia: reportar ítem, fila y diferencia.

- [ ] **Step 6: Commit**

```bash
git add apu_tool/dominio/presupuesto_invias.py apu_tool/dominio/privacy.py tests/test_vista_sin_dinero.py tests/test_equivalencias_regresion.py
git commit -m "feat(invias): vista sin dinero de un APU de referencia (jornales de una persona)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 3: Propuestas determinísticas (`dominio/equivalencias_invias.py`)

**Files:**
- Create: `apu_tool/dominio/equivalencias_invias.py`
- Test: `tests/test_equivalencias_invias.py`; casos nuevos en `tests/test_equivalencias_regresion.py`

**Interfaces:**
- Consumes: `vista_sin_dinero` (Task 2).
- Produces:
  - `PALABRAS_VACIAS: frozenset[str]`, `tokens(texto) -> frozenset[str]`, `unidad_norm(u) -> str`, `jaccard(a, b) -> float`.
  - `triple(item: LicitacionItem) -> Optional[tuple[str, str, str]]` = `(item_pago_original, normalizar(descripcion), normalizar(unidad))`, None sin ítem de pago.
  - `ApuBiblioteca(codigo, shift, nombre, unidad, componentes: tuple[str, ...])` (dataclass frozen).
  - `IndiceBiblioteca(apus: list[ApuBiblioteca])` con `.candidatos(descripcion: str, unidad: str, componentes: list[dict], shift: str, top: int = 3) -> list[dict]`; cada dict: `{apu_codigo, apu_nombre, unidad, turno, puntaje, por_que, unidad_igual}`.
  - `indice_de_biblioteca(alm) -> tuple[IndiceBiblioteca, dict[str, str]]` (índice + `{codigo: nombre}`), que lee la biblioteca en dos llamadas.

- [ ] **Step 1: Tests unitarios (fallan)**

`tests/test_equivalencias_invias.py`:

```python
"""Propuestas determinísticas ítem de pago INVÍAS -> APU nuestro."""
from apu_tool.dominio.equivalencias_invias import (
    ApuBiblioteca, IndiceBiblioteca, tokens, triple, unidad_norm,
)
from apu_tool.nucleo.models import LicitacionItem


def test_tokens_quita_vacias_y_cortas():
    assert tokens("Riego de liga con emulsión tipo CRR") == frozenset(
        {"RIEGO", "LIGA", "EMULSION", "CRR"})


def test_unidades_equivalentes():
    assert unidad_norm("ML") == unidad_norm("m") == unidad_norm("Mt") == "M"
    assert unidad_norm("UN") == unidad_norm("u") == unidad_norm("und") == "U"
    assert unidad_norm("m3") == unidad_norm("MT3") == "M3"
    assert unidad_norm("m2") == "M2"


def _li(**kw):
    base = dict(item="7", descripcion="Subbase granular clase A", unidad="m3",
                cantidad=1.0, precio_contractual=1.0, shift="DIURNO")
    return LicitacionItem(**{**base, **kw})


def test_triple():
    assert triple(_li(item_pago_original="320.1.1")) == (
        "320.1.1", "SUBBASE GRANULAR CLASE A", "M3")
    assert triple(_li()) is None


BIB = [
    ApuBiblioteca("4556", "DIURNO", "SUBBASE GRANULAR CLASE A (SBG_A) SUMINISTRO",
                  "M3", ("SUBBASE GRANULAR CLASE A", "AGUA", "VIBROCOMPACTADOR")),
    ApuBiblioteca("4489", "DIURNO", "SUBBASE GRANULAR CLASE B (SBG_B) SUMINISTRO",
                  "M3", ("SUBBASE GRANULAR CLASE B", "AGUA")),
    ApuBiblioteca("6507", "DIURNO", "VIDRIO TEMPLADO DE 10 MM", "M2", ("VIDRIO",)),
    ApuBiblioteca("4556", "NOCTURNO", "SUBBASE GRANULAR CLASE A (SBG_A) SUMINISTRO",
                  "M3", ("SUBBASE GRANULAR CLASE A",)),
]
COMPS = [
    {"grupo": "material", "nombre": "Material de subbase granular clase A",
     "unidad": "m3", "cantidad": 1.3},
    {"grupo": "material", "nombre": "Agua", "unidad": "m3", "cantidad": 0.05},
    {"grupo": "equipo", "nombre": "HERRAMIENTA MENOR (%MO)", "unidad": "%MO",
     "cantidad": 0.05},
]


def test_el_mejor_sale_primero_con_su_desglose():
    cands = IndiceBiblioteca(BIB).candidatos("SUBBASE GRANULAR CLASE A", "m3",
                                             COMPS, "DIURNO")
    assert [c["apu_codigo"] for c in cands] == ["4556", "4489"]   # sin vidrio
    top = cands[0]
    assert top["turno"] == "DIURNO" and top["unidad_igual"] is True
    assert "materiales 2 de 2" in top["por_que"] and "unidad igual" in top["por_que"]
    assert cands[0]["puntaje"] > cands[1]["puntaje"]


def test_solo_el_turno_pedido():
    cands = IndiceBiblioteca(BIB).candidatos("SUBBASE GRANULAR CLASE A", "m3",
                                             COMPS, "NOCTURNO")
    assert [(c["apu_codigo"], c["turno"]) for c in cands] == [("4556", "NOCTURNO")]


def test_sin_tokens_en_comun_no_hay_candidatos():
    assert IndiceBiblioteca(BIB).candidatos("CAPTAFAROS", "u", [], "DIURNO") == []


def test_unidad_distinta_se_marca():
    [c] = IndiceBiblioteca(BIB).candidatos("VIDRIO TEMPLADO", "m", [], "DIURNO")
    assert c["unidad_igual"] is False and "unidad distinta" in c["por_que"]


def test_la_poda_no_cambia_el_resultado():
    """El top con poda es el mismo que comparando contra todos."""
    bib = BIB + [ApuBiblioteca(str(9000 + i), "DIURNO", f"SUBBASE GRANULAR {i}",
                               "M3", ("AGUA",)) for i in range(40)]
    ind = IndiceBiblioteca(bib)
    podado = ind.candidatos("SUBBASE GRANULAR CLASE A", "m3", COMPS, "DIURNO", top=3)
    completo = ind.candidatos("SUBBASE GRANULAR CLASE A", "m3", COMPS, "DIURNO",
                              top=len(bib))[:3]
    assert podado == completo
```

- [ ] **Step 2: Correr y ver que fallan**

Run: `python -m pytest tests/test_equivalencias_invias.py -q`
Expected: FAIL con `ModuleNotFoundError: No module named 'apu_tool.dominio.equivalencias_invias'`.

- [ ] **Step 3: Implementar**

`apu_tool/dominio/equivalencias_invias.py`:

```python
"""Equivalencias INVÍAS: ítem de pago -> APU nuestro. Propuestas determinísticas.

SIN dinero: trabaja sobre la vista sin dinero de las referencias
(`presupuesto_invias.vista_sin_dinero`) y sobre nombres y unidades de la biblioteca.
La fórmula y las listas son las que se midieron sobre el 062 (spec
2026-12-09-invias-equivalencias-design.md); la regresión con los pliegos reales
depende de ellas, así que no se tocan sin volver a medir.

Propone; no asigna. Asignar es de la persona (servicio/equivalencias.py).
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import Optional

from apu_tool.nucleo.models import LicitacionItem
from apu_tool.nucleo.relevancia import normalize, similarity
from apu_tool.nucleo.texto import normalizar

PALABRAS_VACIAS = frozenset(p.upper() for p in (
    "de", "la", "el", "en", "y", "para", "con", "del", "por", "a", "los", "las",
    "tipo", "incluye", "un", "una", "o", "e", "x", "m", "m3", "m2", "kg", "und"))

# Unidad normalizada (sin espacios) -> forma canónica. Solo para COMPARAR unidades;
# la clave guardada usa `normalizar` a secas, que no cambia si esta tabla crece.
_UNIDADES = {"ML": "M", "MT": "M", "MT3": "M3", "MT2": "M2", "UN": "U", "UND": "U"}


def tokens(texto: str) -> frozenset[str]:
    return frozenset(t for t in normalize(texto or "").split()
                     if len(t) > 1 and t not in PALABRAS_VACIAS)


def unidad_norm(unidad: str) -> str:
    u = normalizar(unidad or "").replace(" ", "")
    return _UNIDADES.get(u, u)


def jaccard(a: frozenset, b: frozenset) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0


def triple(item: LicitacionItem) -> Optional[tuple[str, str, str]]:
    """La clave de una equivalencia para la fila: ítem de pago + descripción y unidad
    normalizadas. None sin ítem de pago (el Rutinario)."""
    if not item.item_pago_original:
        return None
    return (item.item_pago_original, normalizar(item.descripcion),
            normalizar(item.unidad))


@dataclass(frozen=True)
class ApuBiblioteca:
    codigo: str
    shift: str
    nombre: str
    unidad: str
    componentes: tuple[str, ...]          # nombres de los insumos del APU


def _composicion_ref(componentes: list[dict]) -> list[frozenset]:
    """Tokens de los materiales y equipos INVÍAS, sin la herramienta menor: la mano de
    obra y el transporte son genéricos y no distinguen un APU de otro."""
    return [t for t in (tokens(c["nombre"]) for c in componentes
                        if c["grupo"] in ("material", "equipo")
                        and c["unidad"] != "%MO") if t]


def _por_que(nombre: float, hits: int, total: int, unidad_igual: bool) -> str:
    partes = [f"nombre {nombre:.2f}".replace(".", ",")]
    if total:
        partes.append(f"materiales {hits} de {total}")
    partes.append("unidad igual" if unidad_igual else "unidad distinta")
    return " · ".join(partes)


class IndiceBiblioteca:
    """La biblioteca leída una vez, con un índice invertido de tokens (de nombres y de
    componentes) para no comparar contra los ~2000 APUs en cada renglón."""

    def __init__(self, apus: list[ApuBiblioteca]):
        self.apus = apus
        self._tok_nombre = [tokens(a.nombre) for a in apus]
        self._tok_comp = [[tokens(n) for n in a.componentes] for a in apus]
        self._por_token: dict[str, set[int]] = defaultdict(set)
        for i, (tn, tcs) in enumerate(zip(self._tok_nombre, self._tok_comp)):
            for t in tn.union(*tcs):
                self._por_token[t].add(i)

    def candidatos(self, descripcion: str, unidad: str, componentes: list[dict],
                   shift: str, top: int = 3) -> list[dict]:
        rt = tokens(descripcion)
        rc = _composicion_ref(componentes)
        ru = unidad_norm(unidad)
        pre: set[int] = set()
        for t in rt.union(*rc):
            pre |= self._por_token.get(t, set())
        # Primero lo barato (jaccard, composición, unidad) con una cota superior del
        # puntaje (similarity ≤ 1); `similarity` (difflib, lo caro) solo mientras la
        # cota todavía pueda entrar al top. Mismo resultado que el escaneo completo.
        baratos = []
        for i in pre:
            a = self.apus[i]
            if a.shift != shift:
                continue
            jac = jaccard(rt, self._tok_nombre[i])
            hits = sum(1 for c in rc if any(jaccard(c, x) >= 0.5
                                            for x in self._tok_comp[i]))
            comp = hits / len(rc) if rc else 0.0
            und = 1.0 if unidad_norm(a.unidad) == ru else 0.0
            cota = 0.45 * (0.5 + 0.5 * jac) + 0.40 * comp + 0.15 * und
            baratos.append((cota, i, jac, hits, comp, und))
        baratos.sort(key=lambda b: -b[0])
        mejores: list[tuple] = []
        for cota, i, jac, hits, comp, und in baratos:
            if len(mejores) >= top and cota < mejores[-1][0]:
                break
            a = self.apus[i]
            nombre = 0.5 * similarity(descripcion, a.nombre) + 0.5 * jac
            puntaje = 0.45 * nombre + 0.40 * comp + 0.15 * und
            mejores.append((puntaje, a.codigo, nombre, hits, und, a))
            mejores.sort(key=lambda m: (-m[0], m[1]))
            del mejores[top:]
        return [{"apu_codigo": a.codigo, "apu_nombre": a.nombre, "unidad": a.unidad,
                 "turno": a.shift, "puntaje": round(p, 4),
                 "por_que": _por_que(n, h, len(rc), u == 1.0),
                 "unidad_igual": u == 1.0}
                for p, _cod, n, h, u, a in mejores]


def indice_de_biblioteca(alm) -> tuple[IndiceBiblioteca, dict[str, str]]:
    """La biblioteca entera en dos llamadas (APUs + componentes en lote): el índice y
    `{codigo: nombre}`. Lo usan el servicio y la regresión."""
    apus = alm.apus.all_apus()
    comps = alm.apus.get_components_bulk([(a.codigo, a.shift) for a in apus])
    indice = IndiceBiblioteca([
        ApuBiblioteca(a.codigo, a.shift, a.nombre, a.unidad,
                      tuple(c.insumo_nombre for c in comps.get((a.codigo, a.shift), [])))
        for a in apus])
    return indice, {a.codigo: a.nombre for a in apus}
```

(Verificar con `grep -n "def all_apus\|def get_components_bulk" apu_tool/datos/apus_db.py` la firma real: qué recibe `get_components_bulk`, qué devuelve —dict por `(codigo, shift)`— y cómo se llama el nombre del insumo en el componente (`insumo_nombre`). Ajustar `indice_de_biblioteca` a la real y anotarlo.)

- [ ] **Step 4: Correr**

Run: `python -m pytest tests/test_equivalencias_invias.py -q`
Expected: PASS.

- [ ] **Step 5: Regresión de propuestas (pliegos + biblioteca local)**

Agregar a `tests/test_equivalencias_regresion.py`:

```python
import time

from apu_tool import config
from apu_tool.dominio.equivalencias_invias import indice_de_biblioteca

PARES = {"320.1.1": "4556", "330.1.1": "4487", "460.1P": "7751", "661.1.3": "3978",
         "701.1.1": "5241", "700.1P": "5225"}


def _almacen_local():
    if not Path(config.APUS_DB_PATH).is_file():
        pytest.skip("sin data/apus.db local")
    from apu_tool.datos.almacen import Almacen
    return Almacen(config.PRECIOS_DB_PATH, config.APUS_DB_PATH, config.CORRIDAS_DB_PATH)


def test_los_pares_medidos_salen_de_primeros_y_rapido():
    lectura = _lectura("062")
    alm = _almacen_local()
    t0 = time.perf_counter()
    indice, _nombres = indice_de_biblioteca(alm)
    tops = {ref["item"]: indice.candidatos(ref["descripcion"], ref["unidad"],
                                           vista_sin_dinero(ref), "DIURNO")
            for ref in lectura.referencias}
    dt = time.perf_counter() - t0
    for item, codigo in PARES.items():
        assert tops[item] and tops[item][0]["apu_codigo"] == codigo, (item, tops[item])
    assert dt < 2.0, f"propuestas del 062 en {dt:.2f} s"
```

(Ojo: este test solo LEE la base local. Confirmar con `grep -n "def __init__" apu_tool/datos/almacen.py` cómo se construye un Almacen SQLite sin `DATABASE_URL`; el `conftest.py` ya trae un guard contra `DATABASE_URL`.)

Run: el mismo comando del Step 5 de la Task 2.
Expected: 3 passed. Reportar el tiempo medido. Si un par no sale de primero, NO tocar la fórmula: reportar ítem y top-3.

- [ ] **Step 6: Commit**

```bash
git add apu_tool/dominio/equivalencias_invias.py tests/test_equivalencias_invias.py tests/test_equivalencias_regresion.py
git commit -m "feat(invias): propuestas de equivalencia de APU por nombre, composicion y unidad

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 4: `Assembler.codigo_directo` en armado y volver a buscar

**Files:**
- Modify: `apu_tool/dominio/assemble.py`, `apu_tool/servicio/corridas.py` (fase 1 de `rebuscar`: la línea `codigos = {c for c, _n, _s in indice}` y el `if r.item.codigo_sugerido and ... in codigos`)
- Test: `tests/test_codigo_directo.py`

**Interfaces:**
- Consumes: `triple` (Task 3), `alm.equivalencias.listar_apu` (Task 1).
- Produces: `Assembler.codigo_directo(item) -> Optional[tuple[str, str]]` = `(codigo, explicacion)`; `Assembler.equivalencias -> dict[tuple[str, str, str], str]` (perezoso, solo las que no son «sin equivalente»).

- [ ] **Step 1: Tests (fallan)**

Antes, mirar `tests/test_servicio_rebuscar.py::_almacen` y copiar de ahí la forma exacta de crear `Insumo`, `Apu` y `ApuComponent` (argumentos posicionales y métodos `insert_*`). Lo de abajo sigue esa forma; si difiere, usar la de ese archivo.

`tests/test_codigo_directo.py`:

```python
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
    _equivalencia(alm, apu_codigo="NO-EXISTE")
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
```

(El nombre del APU de la biblioteca, «BASE ESTABILIZADA SBG_A», está elegido para que el matcher fuzzy NO lo asigne solo. Los nombres de las claves de la vista y de la previa de `rebuscar` —`items`, `apu_codigo`, `status`, `propuestas`, `apu_propuesto.codigo`— salen de `tests/test_servicio_rebuscar.py`; si difieren, usar los reales.)

- [ ] **Step 2: Correr y ver que fallan**

Run: `python -m pytest tests/test_codigo_directo.py -q`
Expected: FAIL (`AttributeError: 'Assembler' object has no attribute 'codigo_directo'`). `test_el_armado_la_usa` y `test_volver_a_buscar_la_usa` deben fallar porque hoy la fila sale sin APU; si alguno pasa sin el cambio, cambiar el nombre del APU de la biblioteca hasta que falle y anotarlo.

- [ ] **Step 3: Implementar en el `Assembler`**

En `apu_tool/dominio/assemble.py`:
- Importar: `from apu_tool.dominio.equivalencias_invias import triple`.
- En la docstring del módulo, el paso 1 pasa a: `1. si el ítem trae código del presupuesto, o una equivalencia INVÍAS confirmada, y ese APU existe -> AUTO, directo.`
- En `__init__`, después de `self._codigos_apu_cache: Optional[set] = None`:

```python
        # Equivalencias INVÍAS (triple -> código), perezosas como el matcher: el
        # Assembler también se construye para confirmar, y ahí no se usan.
        self._equivalencias: Optional[dict] = None
```

- Después de la propiedad `_codigos_apu`:

```python
    @property
    def equivalencias(self) -> dict:
        if self._equivalencias is None:
            self._equivalencias = {
                (e["item_pago"], e["descripcion_norm"], e["unidad_norm"]):
                    e["apu_codigo"]
                for e in self.alm.equivalencias.listar_apu()
                if not e["sin_equivalente"]}
        return self._equivalencias

    def codigo_directo(self, item: LicitacionItem) -> Optional[tuple[str, str]]:
        """La ÚNICA regla de asignación directa, sin fuzzy ni IA: el código del
        presupuesto (IDU) y, si no, la equivalencia INVÍAS confirmada con el triple
        exacto. La usan `assemble_item` y `servicio/corridas.py::rebuscar`; dos copias
        de la regla se separan con el tiempo. (código, explicación) o None."""
        if item.codigo_sugerido and item.codigo_sugerido in self._codigos_apu:
            return (item.codigo_sugerido,
                    f"Armado por código del presupuesto ({item.codigo_sugerido}).")
        clave = triple(item)
        codigo = self.equivalencias.get(clave) if clave else None
        if codigo and codigo in self._codigos_apu:
            return (codigo,
                    f"Equivalencia INVÍAS {item.item_pago_original} → {codigo}.")
        return None
```

(Usar el nombre real del atributo del almacén dentro del Assembler —`self.alm` o el que tenga— revisando `__init__`.)

- En `assemble_item`, reemplazar el bloque `if item.codigo_sugerido and item.codigo_sugerido in self._codigos_apu: return self._build(...)` por:

```python
        # Asignación directa (código del presupuesto o equivalencia INVÍAS): el código
        # es autoritativo, sin fuzzy/IA. Si el APU no existe en el turno del ítem,
        # `_build` cae al gemelo.
        directo = self.codigo_directo(item)
        if directo:
            return self._build(item, directo[0], item.shift, MatchStatus.AUTO, 1.0,
                               directo[1])
```

- [ ] **Step 4: `rebuscar` usa la misma regla**

En `apu_tool/servicio/corridas.py`, en la fase 1 de `rebuscar` (donde está `codigos = {c for c, _n, _s in indice}`):
- Reemplazar:

```python
        if r.item.codigo_sugerido and r.item.codigo_sugerido in codigos:
            propuesto = r.item.codigo_sugerido
```

por:

```python
        # La misma regla que `assemble_item` (código del presupuesto o equivalencia
        # INVÍAS): vive en un solo lugar, `Assembler.codigo_directo`.
        directo = assembler.codigo_directo(r.item)
        if directo:
            propuesto = directo[0]
```

(y el comentario que tenía encima, que hablaba de «la misma regla que `assemble_item`», queda reemplazado por este).
- Borrar `codigos = {c for c, _n, _s in indice}` si ya nadie lo usa en esa función (`grep -n "codigos" apu_tool/servicio/corridas.py`). Si el `Assembler` de esa fase se llama distinto de `assembler`, usar el nombre real; si la fase 1 no tiene uno a mano, usar el que se construye para la fase 2 (construirlo antes del bucle).

- [ ] **Step 5: Correr**

Run: `python -m pytest tests/test_codigo_directo.py tests/test_servicio_rebuscar.py tests/test_api_rebuscar.py -q; python -m pytest tests/ -q -k "assembl or armado or armador"`
Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add apu_tool/dominio/assemble.py apu_tool/servicio/corridas.py tests/test_codigo_directo.py
git commit -m "feat(armado): codigo_directo unico (codigo IDU o equivalencia INVIAS) en armado y volver a buscar

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 5: Servicio `servicio/equivalencias.py` (previa y confirmar)

**Files:**
- Create: `apu_tool/servicio/equivalencias.py`
- Test: `tests/test_servicio_equivalencias.py`

**Interfaces:**
- Consumes: Tasks 1-4; de `servicio/corridas.py`: `_exigir_editable`, `confirmar_items`, `vista_corrida`, `COMPOSICION_EN_CURSO`, `_plan_a_medias`, `CorridaCongelada`; `servicio/auditoria.registrar_auditoria`.
- Produces:
  - `class SinReferencias(Exception)` — la corrida no tiene `referencia_fuente_id`.
  - `previa(alm, corrida_id) -> Optional[dict]` = `{corrida_id, editable: bool, renglones: [renglon]}`; None si la corrida no existe.
  - renglon = `{item_pago, descripcion, unidad, capitulo_codigo, capitulo_nombre, subcapitulo_codigo, subcapitulo_nombre, seqs: [int], estado, guardada: dict|None, anterior: dict|None, candidatos: [cand]}`; `estado` ∈ `guardada|propuesta|sin_equivalente|cambio|apu_borrado`; `guardada`/`anterior` = `{apu_codigo, apu_nombre, sin_equivalente, descripcion, unidad, confirmado_por, confirmado_en}`.
  - `confirmar(alm, corrida_id, equivalencias: list[dict], masivo: bool, actor) -> Optional[dict]` = `{guardadas: [{item_pago, descripcion, unidad, estado, guardada}], aplicadas: [int], salteadas: [{seq, motivo}], corrida: vista}`; cada entrada: `{item_pago, descripcion, unidad, apu_codigo: str|None, sin_equivalente: bool}`. Motivos: `"costo_manual"`, `"confirmada_con_otro_apu"`, `"composicion_en_curso"`.

- [ ] **Step 1: Tests (fallan)**

Antes, confirmar firmas reales con grep y ajustar el TEST (no el plan) si difieren: `grep -n "^def congelar\|^def igualar_costo_al_contractual\|^def construir_corrida\|^def confirmar_items\|^def _exigir_editable\|^def _plan_a_medias\|^COMPOSICION_EN_CURSO" apu_tool/servicio/corridas.py`, `grep -n "def listar\|def agregar" apu_tool/datos/auditoria_db.py apu_tool/datos/composiciones_db.py`, y los campos de `ComposicionRow` en `apu_tool/nucleo/models.py`. `tests/test_servicio_rebuscar.py::_componer` ya construye una `ComposicionRow` válida: copiarla.

`tests/test_servicio_equivalencias.py`:

```python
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
    alm.composiciones.agregar(_componer(cid, seq=0, estado="propuesta"))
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
```

(Ajustes permitidos al TEST si las firmas reales difieren: la llamada a `_componer`, la forma de `alm.auditoria.listar`, `congelar`, `igualar_costo_al_contractual`. No relajar ninguna aserción de comportamiento.)

- [ ] **Step 2: Correr y ver que fallan**

Run: `python -m pytest tests/test_servicio_equivalencias.py -q`
Expected: FAIL con `ImportError: cannot import name 'equivalencias' from 'apu_tool.servicio'`.

- [ ] **Step 3: Implementar**

`apu_tool/servicio/equivalencias.py`:

```python
"""Equivalencias INVÍAS (ítem de pago -> APU nuestro): la previa del diálogo de la
corrida y confirmar (guardar la equivalencia + aplicarla a las filas de esta corrida).

SIN dinero en lo que guarda y en la previa: las referencias (que sí llevan dinero) se
leen acá solo para pasarlas por `vista_sin_dinero` antes de proponer. El cliente dice
ítem de pago y APU; qué filas se tocan lo decide el servidor, con una lectura fresca.
"""
from __future__ import annotations

import datetime as dt
from typing import Optional

from apu_tool.datos.almacen import Almacen
from apu_tool.dominio.equivalencias_invias import indice_de_biblioteca, triple
from apu_tool.dominio.presupuesto_invias import vista_sin_dinero
from apu_tool.nucleo.models import MatchStatus
from apu_tool.nucleo.texto import normalizar
from apu_tool.servicio import corridas
from apu_tool.servicio.auditoria import registrar_auditoria


class SinReferencias(Exception):
    """La corrida no guardó APUs de referencia (no es INVÍAS, o es anterior)."""


def _fuente(meta) -> int:
    fid = (meta.origen or {}).get("referencia_fuente_id")
    if not fid:
        raise SinReferencias(meta.id)
    return int(fid)


def _editable(meta) -> bool:
    return meta.modo != "congelada" and not corridas._plan_a_medias(meta)


def _grupos(filas) -> dict[tuple, list]:
    """Filas por triple, en el orden de la corrida. La fila sin ítem de pago (el
    Rutinario) no entra: no puede tener equivalencia."""
    grupos: dict[tuple, list] = {}
    for f in filas:
        clave = triple(f.item)
        if clave:
            grupos.setdefault(clave, []).append(f)
    return grupos


def _vista_guardada(e: dict, nombres: dict) -> dict:
    return {"apu_codigo": e["apu_codigo"],
            "apu_nombre": nombres.get(e["apu_codigo"]) if e["apu_codigo"] else None,
            "sin_equivalente": e["sin_equivalente"], "descripcion": e["descripcion"],
            "unidad": e["unidad"], "confirmado_por": e["confirmado_por"],
            "confirmado_en": e["confirmado_en"]}


def _estado(clave: tuple, por_triple: dict, por_item: dict, nombres: dict):
    """(estado, guardada, anterior) de un renglón."""
    e = por_triple.get(clave)
    if e is not None:
        g = _vista_guardada(e, nombres)
        if e["sin_equivalente"]:
            return "sin_equivalente", g, None
        if e["apu_codigo"] not in nombres:
            return "apu_borrado", g, None
        return "guardada", g, None
    otras = por_item.get(clave[0]) or []
    if otras:
        return "cambio", None, _vista_guardada(otras[-1], nombres)
    return "propuesta", None, None


def previa(alm: Almacen, corrida_id: int) -> Optional[dict]:
    meta = alm.corridas.get_corrida(corrida_id)
    if meta is None:
        return None
    fid = _fuente(meta)
    refs = {r["item"]: r for r in alm.referencias.apus_de_fuente(fid)}
    guardadas = alm.equivalencias.listar_apu()
    por_triple = {(e["item_pago"], e["descripcion_norm"], e["unidad_norm"]): e
                  for e in guardadas}
    por_item: dict[str, list] = {}
    for e in guardadas:
        por_item.setdefault(e["item_pago"], []).append(e)
    indice, nombres = indice_de_biblioteca(alm)
    renglones = []
    for clave, filas in _grupos(alm.corridas.get_items(corrida_id)).items():
        it = filas[0].item
        ref = refs.get(clave[0])
        componentes = vista_sin_dinero(ref) if ref else []
        estado, guardada, anterior = _estado(clave, por_triple, por_item, nombres)
        renglones.append({
            "item_pago": clave[0], "descripcion": it.descripcion, "unidad": it.unidad,
            "capitulo_codigo": it.capitulo_codigo, "capitulo_nombre": it.capitulo_nombre,
            "subcapitulo_codigo": it.subcapitulo_codigo,
            "subcapitulo_nombre": it.subcapitulo_nombre,
            "seqs": [f.seq for f in filas], "estado": estado, "guardada": guardada,
            "anterior": anterior,
            "candidatos": indice.candidatos(it.descripcion, it.unidad, componentes,
                                            it.shift)})
    return {"corrida_id": corrida_id, "editable": _editable(meta),
            "renglones": renglones}


def _turno(codigo: str, pedido: str, pares: set) -> Optional[str]:
    """El turno con que se asigna: el del ítem si el APU existe en él; si no, el
    gemelo (la misma caída de `Assembler._build`)."""
    if (codigo, pedido) in pares:
        return pedido
    return next((s for c, s in sorted(pares) if c == codigo), None)


def _destino(f, codigo: str, reemplazado: Optional[str], en_curso: set):
    """Qué pasa con una fila al aplicar `codigo`: None = se asigna; "igual" = ya está
    así; o el motivo para saltearla. `confirmar_items` no filtra nada, así que los
    filtros viven acá."""
    confirmada = f.status == MatchStatus.CONFIRMED.value
    if f.costo_manual is not None:
        return "costo_manual"
    if confirmada and f.apu_codigo == codigo:
        return "igual"          # re-confirmarla solo le borraría la revisión
    if confirmada and f.apu_codigo and f.apu_codigo != reemplazado:
        return "confirmada_con_otro_apu"
    if f.seq in en_curso:
        return "composicion_en_curso"
    return None


def confirmar(alm: Almacen, corrida_id: int, equivalencias: list[dict], masivo: bool,
              actor=None) -> Optional[dict]:
    meta = corridas._exigir_editable(alm, corrida_id, "confirmar equivalencias en")
    if meta is None:
        return None
    _fuente(meta)
    grupos = _grupos(alm.corridas.get_items(corrida_id))
    indice_apus = alm.apus.apu_index()
    pares = {(c, s) for c, _n, s in indice_apus}
    nombres = {c: n for c, n, _s in indice_apus}
    previas = {(e["item_pago"], e["descripcion_norm"], e["unidad_norm"]): e
               for e in alm.equivalencias.listar_apu()}
    en_curso = ({seq for seq, estado in alm.composiciones.estados_vigentes(corrida_id)
                 .items() if estado in corridas.COMPOSICION_EN_CURSO}
                if masivo else set())
    # Validar TODO antes de escribir nada: un APU inexistente no deja la tanda a medias.
    trabajo = []
    for eq in equivalencias:
        clave = (str(eq["item_pago"]), normalizar(eq["descripcion"]),
                 normalizar(eq["unidad"]))
        if clave not in grupos:
            raise ValueError(f"El ítem de pago {clave[0]} con esa descripción y unidad "
                             "no está en esta corrida.")
        codigo = None if eq.get("sin_equivalente") else (eq.get("apu_codigo") or None)
        if not eq.get("sin_equivalente") and not codigo:
            raise ValueError(f"Falta el APU del ítem de pago {clave[0]}.")
        if codigo and codigo not in nombres:
            raise ValueError(f"No existe el APU {codigo}.")
        trabajo.append((clave, eq, codigo))

    ahora = dt.datetime.now().isoformat(timespec="seconds")
    autor = (getattr(actor, "email", None) or "") if actor else ""
    guardadas = []
    with alm.transaccion("corridas") as conn:
        for clave, eq, codigo in trabajo:
            anterior = previas.get(clave)
            g = alm.equivalencias.guardar_apu({
                "item_pago": clave[0], "descripcion_norm": clave[1],
                "unidad_norm": clave[2], "descripcion": eq["descripcion"],
                "unidad": eq["unidad"], "apu_codigo": codigo,
                "sin_equivalente": codigo is None, "confirmado_por": autor,
                "confirmado_en": ahora}, conn=conn)
            registrar_auditoria(alm, conn, actor, "equivalencia_invias.confirmar",
                                "equivalencia_apu", str(g["id"]), antes=anterior,
                                despues=g, contexto={"corrida_id": corrida_id,
                                                     "masivo": masivo})
            guardadas.append((clave, g))

    asignaciones: dict[int, tuple[str, Optional[str]]] = {}
    salteadas = []
    for clave, g in guardadas:
        codigo = g["apu_codigo"]
        if codigo is None:
            continue
        reemplazado = (previas.get(clave) or {}).get("apu_codigo")
        for f in grupos[clave]:
            destino = _destino(f, codigo, reemplazado, en_curso)
            if destino is None:
                asignaciones[f.seq] = (codigo, _turno(codigo, f.item.shift, pares))
            elif destino != "igual":
                salteadas.append({"seq": f.seq, "motivo": destino})
    vista = (corridas.confirmar_items(alm, corrida_id, sorted(asignaciones),
                                      asignaciones=asignaciones)
             if asignaciones else corridas.vista_corrida(alm, corrida_id))
    return {
        "guardadas": [{"item_pago": c[0], "descripcion": g["descripcion"],
                       "unidad": g["unidad"],
                       "estado": "sin_equivalente" if g["sin_equivalente"] else "guardada",
                       "guardada": _vista_guardada(g, nombres)}
                      for c, g in guardadas],
        "aplicadas": sorted(asignaciones),
        "salteadas": sorted(salteadas, key=lambda s: s["seq"]),
        "corrida": vista}
```

Verificaciones que el implementador hace contra el código real antes de dar la tarea por terminada (y anota en el reporte):
- `alm.apus.apu_index()` devuelve tuplas `(codigo, nombre, shift)` (es lo que desempaqueta `rebuscar`).
- Cómo `confirmar_items` usa `seqs` cuando viene `asignaciones` (aquí se pasa `sorted(asignaciones)` como `seqs`; si la función exige `seqs` vacío con `asignaciones`, pasar `[]`).
- Los nombres de los campos de la metadata de la corrida (`meta.origen`, `meta.modo`, `meta.id`) y de `CorridaItemRow` (`seq`, `item`, `status`, `apu_codigo`, `costo_manual`).
- La firma de `registrar_auditoria` (`entidad_id` str o int) y que `_exigir_editable` acepta ese texto de acción.

- [ ] **Step 4: Correr**

Run: `python -m pytest tests/test_servicio_equivalencias.py tests/test_servicio_privacidad.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add apu_tool/servicio/equivalencias.py tests/test_servicio_equivalencias.py
git commit -m "feat(servicio): previa y confirmar equivalencias INVIAS con filtros propios

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 6: Endpoints

**Files:**
- Modify: `apu_tool/servicio/esquemas.py`, `apu_tool/servicio/rutas.py`
- Test: `tests/test_api_equivalencias.py`

**Interfaces:**
- Consumes: `servicio/equivalencias.py` (Task 5).
- Produces: `GET /api/corridas/{cid}/equivalencias-invias` (consulta) y `POST /api/corridas/{cid}/equivalencias-invias/apu` (editor), body `{equivalencias: [{item_pago, descripcion, unidad, apu_codigo, sin_equivalente}], masivo}`.

- [ ] **Step 1: Tests (fallan)**

`tests/test_api_equivalencias.py`:

```python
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
```

(Confirmar en `tests/test_api_rebuscar.py` cómo se llama `cliente` y su parámetro `rol`; usar lo mismo.)

- [ ] **Step 2: Correr y ver que fallan**

Run: `python -m pytest tests/test_api_equivalencias.py -q`
Expected: FAIL con 404/405 en las rutas nuevas.

- [ ] **Step 3: Esquemas**

En `apu_tool/servicio/esquemas.py`, junto a `RebuscarAplicarIn`:

```python
class EquivalenciaApuIn(BaseModel):
    """Una equivalencia ítem de pago -> APU que confirma la persona. La descripción y la
    unidad son las de la fila: con el ítem de pago forman la clave."""
    item_pago: str
    descripcion: str
    unidad: str
    apu_codigo: Optional[str] = None
    sin_equivalente: bool = False


class ConfirmarEquivalenciasIn(BaseModel):
    """`masivo`: viene de «Confirmar marcadas»; ahí se saltean las filas con
    composición en curso, como en volver a buscar APU."""
    equivalencias: list[EquivalenciaApuIn]
    masivo: bool = False
```

(Verificar que `Optional` ya esté importado en `esquemas.py`; si no, `from typing import Optional`.)

- [ ] **Step 4: Rutas**

En `apu_tool/servicio/rutas.py`: importar `from apu_tool.servicio import equivalencias as equivalencias_svc` junto a `referencias_svc`, y `EquivalenciaApuIn, ConfirmarEquivalenciasIn` en el import de esquemas. Después de la ruta `rebuscar/aplicar`:

```python
_SIN_REFERENCIAS = "Esta corrida no tiene APUs de referencia INVÍAS."


@router.get("/corridas/{cid}/equivalencias-invias")
def get_equivalencias(cid: int, alm: Almacen = Depends(get_almacen),
                      _: object = Depends(requiere_rol("consulta"))):
    """Propuestas de equivalencia ítem de pago -> APU para el diálogo de la corrida.
    No escribe. Sin dinero."""
    try:
        v = equivalencias_svc.previa(alm, cid)
    except equivalencias_svc.SinReferencias:
        raise HTTPException(status_code=404, detail=_SIN_REFERENCIAS)
    if v is None:
        raise HTTPException(status_code=404, detail="Corrida no encontrada.")
    return v


@router.post("/corridas/{cid}/equivalencias-invias/apu")
def confirmar_equivalencias(cid: int, body: ConfirmarEquivalenciasIn,
                            alm: Almacen = Depends(get_almacen),
                            actor=Depends(requiere_rol("editor"))):
    """Guarda las equivalencias y las aplica a las filas de esta corrida. Rol `editor`,
    más estricto que volver a buscar: la equivalencia es de la biblioteca compartida y
    decide cómo se arman las licitaciones que vengan."""
    try:
        v = equivalencias_svc.confirmar(
            alm, cid, [e.model_dump() for e in body.equivalencias], body.masivo, actor)
    except equivalencias_svc.SinReferencias:
        raise HTTPException(status_code=404, detail=_SIN_REFERENCIAS)
    except svc.CorridaCongelada:
        raise HTTPException(status_code=409,
                            detail="La corrida está congelada; actívala para modificar.")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    if v is None:
        raise HTTPException(status_code=404, detail="Corrida no encontrada.")
    return _json(v)
```

(`svc` es el alias con que `rutas.py` importa `servicio/corridas.py`; usar el real. Si el proyecto usa `.dict()` en vez de `.model_dump()`, seguir lo que usen las otras rutas: `grep -n "model_dump\|\.dict()" apu_tool/servicio/rutas.py`. Si `_json` espera solo una vista de corrida, devolver `v` sin `_json`.)

- [ ] **Step 5: Correr**

Run: `python -m pytest tests/test_api_equivalencias.py tests/test_servicio_privacidad.py -q`
Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add apu_tool/servicio/esquemas.py apu_tool/servicio/rutas.py tests/test_api_equivalencias.py
git commit -m "feat(api): endpoints de equivalencias INVIAS (previa y confirmar)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 7: Web — diálogo «Equivalencias INVÍAS»

**Files:**
- Modify: `web/src/lib/tipos.ts`, `web/src/api/corridas.ts`, `web/src/pages/Corrida.tsx`
- Create: `web/src/components/corrida/DialogoEquivalencias.tsx`
- Test: `web/src/components/corrida/DialogoEquivalencias.test.tsx`, `web/src/api/corridas.equivalencias.test.ts`

**Interfaces:**
- Consumes: los dos endpoints (Task 6), `BuscadorApu` (`onElegir(apu: ApuResumen)`, con `codigo`, `turno`, `nombre`, `unidad`).
- Produces: `getEquivalencias(id)`, `confirmarEquivalencias(id, equivalencias, masivo)`; componente `DialogoEquivalencias` presentacional.

- [ ] **Step 1: Tipos**

Al final de `web/src/lib/tipos.ts`:

```ts
// ── Equivalencias INVÍAS (ítem de pago -> APU nuestro). Sin dinero. ──
export interface CandidatoEquivalencia {
  apu_codigo: string;
  apu_nombre: string;
  unidad: string;
  turno: string;
  puntaje: number;
  por_que: string;
  unidad_igual: boolean;
}

export interface EquivalenciaGuardada {
  apu_codigo: string | null;
  apu_nombre: string | null;
  sin_equivalente: boolean;
  descripcion: string;
  unidad: string;
  confirmado_por: string;
  confirmado_en: string;
}

export type EstadoEquivalencia =
  "guardada" | "propuesta" | "sin_equivalente" | "cambio" | "apu_borrado";

export interface RenglonEquivalencia {
  item_pago: string;
  descripcion: string;
  unidad: string;
  capitulo_codigo: string;
  capitulo_nombre: string;
  subcapitulo_codigo: string;
  subcapitulo_nombre: string;
  seqs: number[];
  estado: EstadoEquivalencia;
  guardada: EquivalenciaGuardada | null;
  anterior: EquivalenciaGuardada | null;
  candidatos: CandidatoEquivalencia[];
}

export interface PreviaEquivalencias {
  corrida_id: number;
  editable: boolean;
  renglones: RenglonEquivalencia[];
}

export interface EquivalenciaIn {
  item_pago: string;
  descripcion: string;
  unidad: string;
  apu_codigo: string | null;
  sin_equivalente: boolean;
}

export interface ResultadoEquivalencias {
  guardadas: {
    item_pago: string; descripcion: string; unidad: string;
    estado: EstadoEquivalencia; guardada: EquivalenciaGuardada;
  }[];
  aplicadas: number[];
  salteadas: { seq: number; motivo: string }[];
  corrida: CorridaDetalle;
}
```

(`CorridaDetalle` es el tipo de la vista de corrida que ya usa `pages/Corrida.tsx`; si se llama distinto, usar el real.)

- [ ] **Step 2: API + test**

En `web/src/api/corridas.ts`, después de la función que aplica la rebúsqueda (y sumar los tipos al `import type`):

```ts
/** Propuestas de equivalencia ítem de pago -> APU (INVÍAS). 404 si la corrida no
 *  tiene APUs de referencia. */
export function getEquivalencias(id: number): Promise<PreviaEquivalencias> {
  return apiGet<PreviaEquivalencias>(`/corridas/${id}/equivalencias-invias`);
}

/** Guarda las equivalencias y las aplica a las filas de esta corrida. */
export function confirmarEquivalencias(
  id: number, equivalencias: EquivalenciaIn[], masivo: boolean,
): Promise<ResultadoEquivalencias> {
  return apiPost<ResultadoEquivalencias>(
    `/corridas/${id}/equivalencias-invias/apu`, { equivalencias, masivo });
}
```

`web/src/api/corridas.equivalencias.test.ts` — usar la MISMA técnica de interceptar `apiGet`/`apiPost` que use el test de API de corridas existente (buscar con `grep -rln "apiPost" web/src/api/*.test.ts`). Con `vi.mock`:

```ts
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/api/client", () => ({ apiGet: vi.fn(), apiPost: vi.fn() }));

import { apiGet, apiPost } from "@/api/client";
import { confirmarEquivalencias, getEquivalencias } from "@/api/corridas";

describe("api equivalencias", () => {
  beforeEach(() => {
    vi.mocked(apiGet).mockResolvedValue({} as never);
    vi.mocked(apiPost).mockResolvedValue({} as never);
  });

  it("pide la previa y confirma con el cuerpo esperado", async () => {
    await getEquivalencias(7);
    expect(apiGet).toHaveBeenCalledWith("/corridas/7/equivalencias-invias");
    const eq = { item_pago: "320.1.1", descripcion: "SBG A", unidad: "m3",
                 apu_codigo: "4556", sin_equivalente: false };
    await confirmarEquivalencias(7, [eq], true);
    expect(apiPost).toHaveBeenCalledWith("/corridas/7/equivalencias-invias/apu",
                                         { equivalencias: [eq], masivo: true });
  });
});
```

(Si `api/corridas.ts` importa más cosas de `@/api/client` que `apiGet`/`apiPost`, agregarlas al mock como `vi.fn()`.)

- [ ] **Step 3: Test del diálogo (falla)**

`web/src/components/corrida/DialogoEquivalencias.test.tsx`:

```tsx
import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, within } from "@testing-library/react";
import DialogoEquivalencias from "./DialogoEquivalencias";
import type { PreviaEquivalencias, RenglonEquivalencia } from "@/lib/tipos";

function renglon(over: Partial<RenglonEquivalencia> = {}): RenglonEquivalencia {
  return {
    item_pago: "320.1.1", descripcion: "SUBBASE GRANULAR CLASE A", unidad: "m3",
    capitulo_codigo: "3", capitulo_nombre: "PAVIMENTOS",
    subcapitulo_codigo: "", subcapitulo_nombre: "", seqs: [0, 1],
    estado: "propuesta", guardada: null, anterior: null,
    candidatos: [{ apu_codigo: "4556", apu_nombre: "SUBBASE GRANULAR CLASE A SBG_A",
                   unidad: "M3", turno: "DIURNO", puntaje: 0.44,
                   por_que: "nombre 0,35 · materiales 2 de 6 · unidad igual",
                   unidad_igual: true }],
    ...over,
  };
}

const previa = (rs: RenglonEquivalencia[], editable = true): PreviaEquivalencias =>
  ({ corrida_id: 1, editable, renglones: rs });

function montar(p: PreviaEquivalencias, puedeEditar = true) {
  const onConfirmar = vi.fn();
  render(<DialogoEquivalencias abierto previa={p} puedeEditar={puedeEditar}
    confirmando={false} onConfirmar={onConfirmar} onCerrar={vi.fn()} />);
  return onConfirmar;
}

describe("DialogoEquivalencias", () => {
  it("muestra la propuesta, el porqué y el título del capítulo", () => {
    montar(previa([renglon()]));
    expect(screen.getByText("3 PAVIMENTOS")).toBeTruthy();
    expect(screen.getByText(/4556/)).toBeTruthy();
    expect(screen.getByText(/materiales 2 de 6/)).toBeTruthy();
  });

  it("Confirmar manda la propuesta del renglón, no masivo", () => {
    const onConfirmar = montar(previa([renglon()]));
    fireEvent.click(screen.getByRole("button", { name: "Confirmar 320.1.1" }));
    expect(onConfirmar).toHaveBeenCalledWith([{
      item_pago: "320.1.1", descripcion: "SUBBASE GRANULAR CLASE A", unidad: "m3",
      apu_codigo: "4556", sin_equivalente: false }], false);
  });

  it("Sin equivalente manda apu_codigo null", () => {
    const onConfirmar = montar(previa([renglon()]));
    fireEvent.click(screen.getByRole("button", { name: "Sin equivalente 320.1.1" }));
    expect(onConfirmar.mock.calls[0][0][0]).toMatchObject(
      { apu_codigo: null, sin_equivalente: true });
  });

  it("Confirmar marcadas es masivo y ningún renglón viene marcado", () => {
    const onConfirmar = montar(previa([renglon(), renglon({ item_pago: "330.1.1" })]));
    const boton = screen.getByRole("button", { name: /Confirmar marcadas/ });
    expect((boton as HTMLButtonElement).disabled).toBe(true);
    fireEvent.click(screen.getByLabelText("Marcar 330.1.1"));
    fireEvent.click(boton);
    expect(onConfirmar).toHaveBeenCalledWith(
      [expect.objectContaining({ item_pago: "330.1.1" })], true);
  });

  it("unidad distinta sale en ámbar con aviso", () => {
    montar(previa([renglon({ candidatos: [{ ...renglon().candidatos[0],
      unidad: "M2", unidad_igual: false, por_que: "nombre 0,2 · unidad distinta" }] })]));
    expect(screen.getByTitle(/unidad distinta/i)).toBeTruthy();
  });

  it("estados guardada y cambio", () => {
    montar(previa([
      renglon({ estado: "guardada", guardada: {
        apu_codigo: "4556", apu_nombre: "SBG A", sin_equivalente: false,
        descripcion: "SUBBASE GRANULAR CLASE A", unidad: "m3",
        confirmado_por: "ana@x.co", confirmado_en: "2026-12-10T10:00:00" } }),
      renglon({ item_pago: "330.1.1", estado: "cambio", anterior: {
        apu_codigo: "4487", apu_nombre: "BG A", sin_equivalente: false,
        descripcion: "BASE VIEJA", unidad: "m3", confirmado_por: "x",
        confirmado_en: "2026-12-01T10:00:00" } }),
    ]));
    expect(screen.getByText("guardada")).toBeTruthy();
    expect(screen.getByText("cambió desde que se guardó")).toBeTruthy();
  });

  it("solo lectura: sin botones de confirmar ni casillas", () => {
    montar(previa([renglon()], false));
    expect(screen.queryByRole("button", { name: "Confirmar 320.1.1" })).toBeNull();
    const fila = screen.getByText("SUBBASE GRANULAR CLASE A").closest("tr")!;
    expect(within(fila).queryByRole("checkbox")).toBeNull();
  });
});
```

Run: `cd web; npx vitest run src/components/corrida/DialogoEquivalencias.test.tsx`
Expected: FAIL (no existe el componente).

- [ ] **Step 4: Componente**

`web/src/components/corrida/DialogoEquivalencias.tsx` (revisar antes cómo exporta `BuscadorApu` —default o nombrado— y sus props obligatorias, y ajustar el import y el uso):

```tsx
import { Fragment, useEffect, useState } from "react";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import BuscadorApu from "@/components/corrida/BuscadorApu";
import type {
  CandidatoEquivalencia, EquivalenciaIn, EstadoEquivalencia, PreviaEquivalencias,
  RenglonEquivalencia,
} from "@/lib/tipos";

interface Props {
  abierto: boolean;
  previa: PreviaEquivalencias;
  puedeEditar: boolean;
  confirmando: boolean;
  onConfirmar: (equivalencias: EquivalenciaIn[], masivo: boolean) => void;
  onCerrar: () => void;
}

const ESTADO: Record<EstadoEquivalencia, string> = {
  guardada: "guardada",
  propuesta: "propuesta",
  sin_equivalente: "sin equivalente",
  cambio: "cambió desde que se guardó",
  apu_borrado: "el APU ya no existe",
};

const clave = (r: RenglonEquivalencia) => `${r.item_pago}|${r.descripcion}|${r.unidad}`;

/** El APU que se confirmaría hoy: el guardado, o la primera propuesta. */
function elegidoPorDefecto(r: RenglonEquivalencia): CandidatoEquivalencia | null {
  const g = r.guardada;
  if (r.estado === "guardada" && g?.apu_codigo) {
    return r.candidatos.find((x) => x.apu_codigo === g.apu_codigo)
      ?? { apu_codigo: g.apu_codigo, apu_nombre: g.apu_nombre ?? "", unidad: "",
           turno: "", puntaje: 0, por_que: "guardada", unidad_igual: true };
  }
  return r.candidatos[0] ?? null;
}

/** Equivalencias INVÍAS de la corrida: un renglón por ítem de pago con la propuesta
 *  determinística. Propone; confirmar es de la persona y la guarda para las
 *  licitaciones que vengan. */
export default function DialogoEquivalencias({
  abierto, previa, puedeEditar, confirmando, onConfirmar, onCerrar,
}: Props) {
  const editable = puedeEditar && previa.editable;
  const [elegidos, setElegidos] = useState<Map<string, CandidatoEquivalencia | null>>(
    () => new Map(previa.renglones.map((r) => [clave(r), elegidoPorDefecto(r)])));
  const [marcadas, setMarcadas] = useState<Set<string>>(new Set());
  const [buscando, setBuscando] = useState<string | null>(null);
  // Tras confirmar, la previa vuelve con estados nuevos: se recalculan los elegidos
  // de los renglones guardados y se limpian las marcas.
  useEffect(() => {
    setElegidos(new Map(previa.renglones.map((r) => [clave(r), elegidoPorDefecto(r)])));
    setMarcadas(new Set());
  }, [previa]);

  const entrada = (r: RenglonEquivalencia, sinEquivalente = false): EquivalenciaIn => ({
    item_pago: r.item_pago, descripcion: r.descripcion, unidad: r.unidad,
    apu_codigo: sinEquivalente ? null : (elegidos.get(clave(r))?.apu_codigo ?? null),
    sin_equivalente: sinEquivalente,
  });

  function alternar(k: string) {
    setMarcadas((prev) => {
      const s = new Set(prev);
      if (s.has(k)) s.delete(k); else s.add(k);
      return s;
    });
  }

  const marcadasConApu = previa.renglones.filter(
    (r) => marcadas.has(clave(r)) && elegidos.get(clave(r)));
  const columnas = editable ? 7 : 5;
  const th = "px-2 py-1 text-left font-semibold text-muted-foreground";
  const td = "px-2 py-1 align-top";

  return (
    <Dialog open={abierto} onOpenChange={(v) => { if (!v) onCerrar(); }}>
      <DialogContent className="max-w-6xl">
        <DialogHeader>
          <DialogTitle>Equivalencias INVÍAS</DialogTitle>
        </DialogHeader>
        <div className="flex items-center gap-2 -mt-2">
          <p className="text-xs text-muted-foreground flex-1">
            {previa.renglones.length} ítems de pago. Confirmar guarda la equivalencia
            para las licitaciones que vengan y asigna el APU a las filas de esta corrida
            (las confirmadas con otro APU y las de costo a mano no se tocan).
            {!editable && " Solo lectura."}
          </p>
          {editable && (
            <Button size="sm" disabled={confirmando || marcadasConApu.length === 0}
              onClick={() => onConfirmar(marcadasConApu.map((r) => entrada(r)), true)}>
              Confirmar marcadas ({marcadasConApu.length})
            </Button>
          )}
        </div>

        <div className="max-h-[65vh] overflow-auto rounded border border-border">
          <table className="w-full text-xs">
            <thead className="sticky top-0 bg-muted">
              <tr>
                {editable && <th className={th}><span className="sr-only">Marcar</span></th>}
                <th className={th}>Ítem de pago</th>
                <th className={th}>Actividad INVÍAS</th>
                <th className={th}>APU propuesto</th>
                <th className={th}>Por qué</th>
                <th className={th}>Estado</th>
                {editable && <th className={th}><span className="sr-only">Acciones</span></th>}
              </tr>
            </thead>
            <tbody>
              {previa.renglones.map((r, i) => {
                const k = clave(r);
                const el = elegidos.get(k) ?? null;
                const titulo = `${r.capitulo_codigo} ${r.capitulo_nombre}`.trim();
                const anterior = i > 0 ? previa.renglones[i - 1] : null;
                const tituloAnterior = anterior
                  ? `${anterior.capitulo_codigo} ${anterior.capitulo_nombre}`.trim() : "";
                return (
                  <Fragment key={k}>
                    {titulo && titulo !== tituloAnterior && (
                      <tr className="bg-muted/60">
                        <th colSpan={columnas} scope="colgroup"
                          className="px-2 py-1 text-left font-semibold">{titulo}</th>
                      </tr>
                    )}
                    <tr className="border-t border-border hover:bg-muted/40">
                      {editable && (
                        <td className={td}>
                          <input type="checkbox" className="cursor-pointer"
                            aria-label={`Marcar ${r.item_pago}`}
                            checked={marcadas.has(k)} onChange={() => alternar(k)} />
                        </td>
                      )}
                      <td className={`${td} font-mono`}>{r.item_pago}</td>
                      <td className={`${td} max-w-[20rem]`}>
                        <div>{r.descripcion}</div>
                        <div className="text-muted-foreground">
                          {r.unidad}{r.seqs.length > 1 && ` · ${r.seqs.length} filas`}
                        </div>
                      </td>
                      <td className={`${td} max-w-[22rem]`}>
                        {buscando === k ? (
                          <BuscadorApu onElegir={(a) => {
                            setElegidos((prev) => new Map(prev).set(k, {
                              apu_codigo: a.codigo, apu_nombre: a.nombre, unidad: a.unidad,
                              turno: a.turno, puntaje: 0, por_que: "elegido a mano",
                              unidad_igual: true }));
                            setBuscando(null);
                          }} />
                        ) : el ? (
                          <span className={el.unidad_igual ? "" : "text-amber-700"}
                            title={el.unidad_igual ? undefined
                              : "Unidad distinta a la de la actividad INVÍAS; revísala antes de confirmar."}>
                            {el.apu_codigo} — {el.apu_nombre}{el.unidad && ` [${el.unidad}]`}
                          </span>
                        ) : (
                          <span className="text-muted-foreground">— sin propuesta</span>
                        )}
                        {r.estado === "cambio" && r.anterior?.apu_codigo && (
                          <div className="text-muted-foreground">
                            Antes: {r.anterior.apu_codigo} para «{r.anterior.descripcion}»
                          </div>
                        )}
                      </td>
                      <td className={`${td} text-muted-foreground`}>{el?.por_que ?? ""}</td>
                      <td className={td}>{ESTADO[r.estado]}</td>
                      {editable && (
                        <td className={`${td} whitespace-nowrap`}>
                          <Button size="sm" variant="outline" className="h-6 px-2"
                            aria-label={`Confirmar ${r.item_pago}`}
                            disabled={confirmando || !el}
                            onClick={() => onConfirmar([entrada(r)], false)}>
                            Confirmar
                          </Button>{" "}
                          <Button size="sm" variant="ghost" className="h-6 px-2"
                            aria-label={`Cambiar ${r.item_pago}`}
                            onClick={() => setBuscando(buscando === k ? null : k)}>
                            Cambiar
                          </Button>{" "}
                          <Button size="sm" variant="ghost" className="h-6 px-2"
                            aria-label={`Sin equivalente ${r.item_pago}`}
                            disabled={confirmando}
                            onClick={() => onConfirmar([entrada(r, true)], false)}>
                            Sin equivalente
                          </Button>
                        </td>
                      )}
                    </tr>
                  </Fragment>
                );
              })}
            </tbody>
          </table>
        </div>
      </DialogContent>
    </Dialog>
  );
}
```

Run: `cd web; npx vitest run src/components/corrida/DialogoEquivalencias.test.tsx src/api/corridas.equivalencias.test.ts`
Expected: PASS. (El `title` de ámbar es UN string en una sola línea: regla del repo.)

- [ ] **Step 5: Montarlo en la corrida**

En `web/src/pages/Corrida.tsx` (revisar antes con `grep -n "previaRebusqueda\|volverABuscar\|montado\|setCorrida\|corridaId\|referencia_fuente_id" web/src/pages/Corrida.tsx` los nombres reales de esas variables y usarlos):
- Importar `DialogoEquivalencias`; `getEquivalencias, confirmarEquivalencias` en el import de `@/api/corridas`; los tipos `PreviaEquivalencias, EquivalenciaIn`.
- Estado, junto a `previaRebusqueda`:

```tsx
  const [previaEquivalencias, setPreviaEquivalencias] =
    useState<PreviaEquivalencias | null>(null);
  const [cargandoEquivalencias, setCargandoEquivalencias] = useState(false);
  const [confirmandoEquivalencias, setConfirmandoEquivalencias] = useState(false);
```

- Funciones, junto a `volverABuscar`:

```tsx
  /** Abre el diálogo de equivalencias INVÍAS con las propuestas de hoy. */
  async function abrirEquivalencias() {
    if (cargandoEquivalencias) return;          // cinturón contra el doble clic
    setCargandoEquivalencias(true);
    try {
      const p = await getEquivalencias(corridaId);
      if (montado.current) setPreviaEquivalencias(p);
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "No se pudieron cargar las equivalencias.");
    } finally {
      if (montado.current) setCargandoEquivalencias(false);
    }
  }

  /** Confirma y repinta la corrida con lo que devuelve el servidor; el diálogo se
   *  queda abierto con los estados actualizados. */
  async function confirmarEquivalenciasDialogo(eqs: EquivalenciaIn[], masivo: boolean) {
    if (confirmandoEquivalencias) return;
    setConfirmandoEquivalencias(true);
    try {
      const res = await confirmarEquivalencias(corridaId, eqs, masivo);
      if (!montado.current) return;
      setCorrida(res.corrida);
      setPreviaEquivalencias((prev) => prev && {
        ...prev,
        renglones: prev.renglones.map((r) => {
          const g = res.guardadas.find((x) => x.item_pago === r.item_pago
            && x.descripcion === r.descripcion && x.unidad === r.unidad);
          return g ? { ...r, estado: g.estado, guardada: g.guardada, anterior: null } : r;
        }),
      });
      const n = res.aplicadas.length;
      toast.success(n === 1 ? "Equivalencia guardada; 1 línea asignada"
        : `Equivalencia guardada; ${n} líneas asignadas`);
      if (res.salteadas.length > 0) {
        toast.warning(`${res.salteadas.length} `
          + (res.salteadas.length === 1 ? "línea no se tocó" : "líneas no se tocaron")
          + " (confirmadas con otro APU, costo a mano o composición en curso).");
      }
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "No se pudo confirmar.");
    } finally {
      if (montado.current) setConfirmandoEquivalencias(false);
    }
  }
```

(Si `Corrida.tsx` no tiene un `montado` ref, usar el patrón que use `volverABuscar` para no tocar estado tras desmontar.)

- Botón, junto al de «Volver a buscar APU» (visible para todos los roles: el diálogo se abre en solo lectura si no se puede editar):

```tsx
          {data.origen?.referencia_fuente_id && (
            <Button size="sm" variant="outline" disabled={cargandoEquivalencias}
              title={"Equivalencias ítem de pago INVÍAS → APU nuestro. Lo que confirmes "
                + "se asigna aquí y se usa al armar las licitaciones que vengan."}
              onClick={abrirEquivalencias}>
              {cargandoEquivalencias ? "Cargando…" : "Equivalencias INVÍAS"}
            </Button>
          )}
```

- Montaje, junto a `DialogoRebuscar`:

```tsx
      {previaEquivalencias && (
        <DialogoEquivalencias
          abierto
          previa={previaEquivalencias}
          puedeEditar={puedeEditar}
          confirmando={confirmandoEquivalencias}
          onConfirmar={confirmarEquivalenciasDialogo}
          onCerrar={() => setPreviaEquivalencias(null)}
        />
      )}
```

- [ ] **Step 6: Verificar frontend**

Run: `cd web; npx tsc -b; npx vitest run`
Expected: tsc sin errores; toda la suite verde.
Run: `cd web; npx vite build --outDir C:/Users/luis.fajardo/AppData/Local/Temp/claude/s/395372056199/scratchpad/dist-check --emptyOutDir`
Expected: build OK.

- [ ] **Step 7: Commit**

```bash
git add web/src/lib/tipos.ts web/src/api/corridas.ts web/src/api/corridas.equivalencias.test.ts web/src/components/corrida/DialogoEquivalencias.tsx web/src/components/corrida/DialogoEquivalencias.test.tsx web/src/pages/Corrida.tsx
git commit -m "feat(web): dialogo de equivalencias INVIAS en la corrida

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 8: Documentación, migración RLS y suite completa

**Files:**
- Create: `supabase/migrations/0010_equivalencias_rls.sql`
- Modify: `CLAUDE.md`

- [ ] **Step 1: Migración**

`supabase/migrations/0010_equivalencias_rls.sql`:

```sql
-- Defensa en profundidad: RLS SIN policies en las equivalencias INVÍAS, igual que el
-- resto (0003_rls.sql, 0009_referencias_rls.sql). Bloquea anon/authenticated; la
-- service_role (FastAPI) hace bypass y aplica el RBAC en la API. Requiere que la tabla
-- exista (db/pg/corridas.sql se aplica en el boot), por eso va aparte.
-- PASO MANUAL en producción: aplicarlo en el SQL editor de Supabase tras el deploy.
ALTER TABLE corridas.equivalencia_apu ENABLE ROW LEVEL SECURITY;
```

- [ ] **Step 2: CLAUDE.md**

- Tabla de `apu_tool/datos/`, después de `referencias_db.py`:
  `| \`equivalencias_db.py\` | SQLite de las equivalencias INVÍAS ítem de pago → APU (vive en \`corridas.db\`, repo aparte por dominio, SIN dinero) |`
- Tabla de `apu_tool/dominio/`, después de `presupuesto_invias.py`:
  `| \`equivalencias_invias.py\` | propuestas determinísticas de equivalencia ítem de pago INVÍAS → APU (nombre + composición + unidad, sobre la vista sin dinero) y \`triple\` |`
- Tabla de `apu_tool/servicio/`, después de `referencias.py`:
  `| \`equivalencias.py\` | previa y confirmar equivalencias INVÍAS: guarda, audita y aplica a las filas de la corrida con filtros propios (\`confirmar_items\` no filtra) |`
- Diagrama: el conteo «86 endpoints» pasa al valor real (`grep -c "@router\." apu_tool/servicio/rutas.py`).
- En la sección «Licitación INVÍAS (Fase A…)», al final, un párrafo nuevo:

```markdown
  **Equivalencias (entrega 1, 2026-12-10).** Tabla `equivalencia_apu` (schema
  corridas, repo `datos/equivalencias_db.py` + `datos/pg/equivalencias_pg.py`, SIN
  dinero) con clave `(item_pago, descripcion_norm, unidad_norm)` —`normalizar` a
  secas— y sin turno (el turno es el del ítem, con caída al gemelo).
  `Assembler.codigo_directo` es la ÚNICA regla de asignación directa (código IDU y, si
  no, equivalencia con el triple exacto) y la usan el armado y volver a buscar: en una
  corrida futura la equivalencia entra `auto`. El diálogo «Equivalencias INVÍAS» de la
  corrida (`GET/POST /api/corridas/{id}/equivalencias-invias[/apu]`, consulta/editor)
  propone con `dominio/equivalencias_invias.py` (0,45 nombre + 0,40 composición + 0,15
  unidad) y confirmar deja las filas `confirmed`, salteando `costo_manual`, `confirmed`
  con otro APU (salvo el APU de la equivalencia que se reemplaza) y, en «Confirmar
  marcadas», composición en curso. La propuesta lee las referencias por
  `presupuesto_invias.vista_sin_dinero`, que cuenta la mano de obra como
  `trabajadores ÷ rendimiento`: el jornal de la hoja es de la cuadrilla. Paso manual en
  producción: `supabase/migrations/0010_equivalencias_rls.sql`. `seed --force` en
  Postgres se lleva las equivalencias (`DROP SCHEMA corridas`); en SQLite no.
  Spec: `docs/superpowers/specs/2026-12-09-invias-equivalencias-design.md`.
```

- En «No hacer», tres viñetas nuevas:

```markdown
- No uses `componentes_ref` de una referencia INVÍAS fuera del lector y del panel: las
  equivalencias, el borrador y la IA consumen `presupuesto_invias.vista_sin_dinero`. Y
  no cuentes el jornal de la hoja como de una persona: es de la cuadrilla.
- No apliques una equivalencia INVÍAS sin el triple exacto (ítem de pago + descripción
  + unidad): un ítem particular («450.1P») puede ser otra actividad en otro pliego.
- No asumas que `confirmar_items` filtra: pisa filas `confirmed`, borra `costo_manual`
  y `revision_json`. Quien lo llama en lote filtra antes (`servicio/equivalencias.py`).
```

- [ ] **Step 3: Suites completas**

Run: `python -m pytest tests/ -q`
Expected: todo verde (los de Postgres y pliegos reales se saltan sin sus variables).

Postgres local (servidor arrancado como en la Task 1, Step 9):
```powershell
Remove-Item Env:DATABASE_URL -ErrorAction SilentlyContinue; $env:TEST_DATABASE_URL = "postgresql://postgres@127.0.0.1:55433/apu_test"; python -m pytest tests/ -q -p no:cacheprovider
```
Expected: todo verde. Después detener el servidor: `& "$s\pgsql\bin\pg_ctl.exe" -D "$s\data" -m fast stop`.

Pliegos reales: el comando del Step 5 de la Task 2 sobre `tests/test_equivalencias_regresion.py tests/test_presupuesto_invias_regresion.py`.
Expected: verde.

Web: `cd web; npx tsc -b; npx vitest run`.

- [ ] **Step 4: Commit**

```bash
git add supabase/migrations/0010_equivalencias_rls.sql CLAUDE.md
git commit -m "docs: equivalencias INVIAS (entrega 1) y RLS 0010

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

- [ ] **Step 5: Prueba en navegador (la hace el usuario)**

Levantar el servidor local (`python scripts/servidor_local.py`), abrir una corrida INVÍAS del 062, abrir «Equivalencias INVÍAS», confirmar SBG A → `4556`, ver que las filas de `320.1.1` quedan con el APU, y crear otra corrida con el 064: `320.1.1` debe entrar directo (`auto`, motivo «Equivalencia INVÍAS…»).
