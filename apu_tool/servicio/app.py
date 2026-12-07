"""App FastAPI: monta /api y, si existe el build, sirve el frontend (web/dist)."""
from __future__ import annotations

import logging
import math
from typing import Optional

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware

from apu_tool import config
from apu_tool.datos.almacen import Almacen
from apu_tool.servicio import armador
from apu_tool.servicio import limites
from apu_tool.servicio import rutas
from apu_tool.servicio.limites import LimiteSubida
from apu_tool.servicio.seguridad_headers import CabecerasSeguridad

logger = logging.getLogger("apu_tool")

WEB_DIST = config.PROJECT_ROOT / "web" / "dist"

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


def _crear_almacen() -> Almacen:
    alm = Almacen()
    alm.init_schema()
    return alm


def create_app(almacen: Optional[Almacen] = None) -> FastAPI:
    from contextlib import asynccontextmanager

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        # `app.state.almacen` ya está asignado (ver abajo) antes de que esto corra.
        app.state.armador_hilo, app.state.armador_parar = armador.arrancar(app.state.almacen)
        yield
        app.state.armador_parar.set()
        # El worker puede estar dormido hasta ARMADO_POLL_S (30 s) esperando este mismo
        # Event de módulo (compartido por TODAS las apps del proceso): sin levantarlo
        # acá, el apagado tarda hasta 30 s de más en que el hilo se entere.
        armador.hay_trabajo.set()
        # SIN join(): el hilo puede estar a mitad de un armado de tres horas. Bloquear
        # el apagado a esperarlo solo logra que Render lo mate igual, más tarde y en un
        # punto peor. Es daemon (muere con el proceso) y lo que quede a medias lo
        # retoma la instancia siguiente cuando venza la reclama (TTL) — para eso existe
        # la reclama. Si algún día esto lleva un `hilo.join()`, es el error, no el arreglo.
        app.state.almacen.cerrar()  # cierra el pool Postgres (no-op en SQLite)

    _docs = config.docs_enabled()
    app = FastAPI(title="Armador de APUs", lifespan=lifespan,
                  docs_url="/docs" if _docs else None,
                  redoc_url="/redoc" if _docs else None,
                  openapi_url="/openapi.json" if _docs else None)
    app.state.almacen = almacen or _crear_almacen()
    app.include_router(rutas.router, prefix="/api")
    # add_middleware PREPENDE: el último agregado queda MÁS AFUERA. Por eso
    # CabecerasSeguridad se registra AL FINAL, para envolver a LimiteSubida y
    # SlowAPIMiddleware y así poner cabeceras en TODA respuesta (incl. 413/429
    # y estáticos). Excepción: un 500 desde el handler de Exception sale por
    # ServerErrorMiddleware de Starlette, que está por fuera de TODO middleware
    # de usuario — ninguna cabecera de usuario puede alcanzarlo (límite de Starlette).
    app.add_middleware(LimiteSubida, max_bytes=config.max_upload_mb() * 1024 * 1024)
    limites.limiter.enabled = config.ratelimit_enabled()
    app.state.limiter = limites.limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
    app.add_middleware(SlowAPIMiddleware)
    app.add_middleware(CabecerasSeguridad)

    @app.exception_handler(RequestValidationError)
    async def _manejar_validacion(request: Request, exc: RequestValidationError):
        # Casi el handler por defecto de FastAPI. La excepción: un campo
        # `allow_inf_nan=False` (p.ej. `IgualarUmbralIn.umbral_contractual`) que
        # rechaza un Infinity/NaN del cliente ecoa ese mismo valor crudo en el error
        # (`input`). Starlette renderiza la respuesta con `allow_nan=False`, así que
        # el propio 422 revienta al serializarse — cae al handler genérico de
        # ValueError de más abajo y el cliente ve un 400 sin detalle en su lugar.
        # Acá se sanea SOLO ese valor (a texto), no se le saca `input` a nadie más.
        errores = []
        for e in exc.errors():
            e = dict(e)
            v = e.get("input")
            if isinstance(v, float) and not math.isfinite(v):
                e["input"] = repr(v)
            errores.append(e)
        return JSONResponse(status_code=422,
                            content={"detail": jsonable_encoder(errores)})

    @app.exception_handler(ValueError)
    async def _manejar_valor(request: Request, exc: ValueError):
        logger.warning("ValueError no controlado en %s %s", request.method, request.url.path)
        return JSONResponse(status_code=400, content={"detail": "Solicitud inválida."})

    @app.exception_handler(Exception)
    async def _manejar_error(request: Request, exc: Exception):
        # Traza completa SOLO al log server-side; al cliente, mensaje genérico.
        logger.exception("Error no controlado en %s %s", request.method, request.url.path)
        return JSONResponse(status_code=500, content={"detail": "Error interno."})

    if WEB_DIST.exists():
        app.mount("/assets", _AssetsInmutables(directory=WEB_DIST / "assets"), name="assets")

        # IMPORTANTE: esta ruta DEBE ser la ULTIMA registrada. Al ser greedy
        # ({full_path:path}), cualquier ruta /api/* o de FastAPI (/docs,
        # /openapi.json) añadida DESPUES de este decorador quedaría ensombrecida
        # y devolvería index.html en lugar de su handler real.
        raiz_dist = WEB_DIST.resolve()

        @app.get("/{full_path:path}")
        def spa(full_path: str):
            # Los archivos reales de la raíz de dist (favicon.ico, favicon-32.png,
            # apple-touch-icon.png…) se sirven tal cual: antes salía index.html y el
            # navegador mostraba el ícono por defecto. Todo lo demás es una ruta de la
            # app y recibe index.html. `is_relative_to` impide salirse de dist con "../".
            # index.html va con no-cache: apunta a los hashes del deploy de turno, así
            # que el navegador tiene que revalidarlo para no quedarse en una versión vieja.
            archivo = (raiz_dist / full_path).resolve()
            if full_path and archivo.is_file() and archivo.is_relative_to(raiz_dist):
                if archivo.name == "index.html":
                    return FileResponse(archivo, headers=_NO_CACHE)
                return FileResponse(archivo)
            return FileResponse(raiz_dist / "index.html", headers=_NO_CACHE)
    return app


app = create_app()
