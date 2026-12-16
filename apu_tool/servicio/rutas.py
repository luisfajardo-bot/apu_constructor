"""Endpoints de la API. Delgados: validan y delegan en apu_tool.servicio.corridas."""
from __future__ import annotations

import json
import logging
import os
import tempfile
import threading
import zipfile
from pathlib import Path
from typing import Optional

import httpx
from fastapi import (APIRouter, Depends, File, Form, HTTPException, Query, Request,
                      UploadFile)
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from openpyxl.utils.exceptions import InvalidFileException

from apu_tool import config
from apu_tool.datos.almacen import Almacen
from apu_tool.datos.repositorio import VersionYaExiste
from apu_tool.dominio.licitacion import read_licitacion
from apu_tool.dominio.pipeline import BibliotecaVacia, ensure_seeded, generate_sample
from apu_tool.nucleo.models import LicitacionItem
from apu_tool.servicio import ajustes as ajustes_svc
from apu_tool.servicio import apus as apus_svc
from apu_tool.servicio import armador
from apu_tool.servicio import auditoria as auditoria_svc
from apu_tool.servicio import autoria
from apu_tool.servicio import carpetas as carpetas_svc
from apu_tool.servicio import composicion as composicion_svc
from apu_tool.servicio import consulta as consulta_svc
from apu_tool.dominio import entrada
from apu_tool.nucleo.models import EntidadOrigen
from apu_tool.servicio import corridas as svc
from apu_tool.servicio.carpetas import CarpetaInvalida, CarpetaNoVacia
from apu_tool.servicio import insumos as insumos_svc
from apu_tool.servicio import listas as listas_svc
from apu_tool.servicio import notas as notas_svc
from apu_tool.servicio import plantillas as plantillas_svc
from apu_tool.servicio import presencia as presencia_svc
from apu_tool.servicio import referencias as referencias_svc
from apu_tool.servicio import equivalencias as equivalencias_svc
from apu_tool.servicio import transporte as transporte_svc
from apu_tool.servicio import usuarios as usuarios_svc
from apu_tool.servicio.auth import requiere_rol
from apu_tool.servicio.dependencias import get_almacen
from apu_tool.servicio import limites
from pydantic import BaseModel
from apu_tool.servicio.esquemas import (
    AgregarLineasIn, AjusteProyectoIn, ApuEditIn, ApuNuevoIn, BorrarLineasIn,
    CambiosIn, ChatComposicionIn, ChatConsultaIn, ClasificarIn, ComposicionAprobarIn,
    ComposicionEditarIn,
    ComposicionRechazarIn, ConfirmarEquivalenciasIn, ConfirmarIn, ConfirmarLoteIn,
    EstadoIn, IgualarCostoIn,
    IgualarUmbralIn, InsumoNuevoIn, ListaPreciosIn, NotaEditarIn, NotaNuevaIn,
    QuitarCostoManualIn,
    RebuscarAplicarIn, RolIn, StatusOut,
    TransporteParamsIn, UsuarioInvitarIn)


class CarpetaIn(BaseModel):
    nombre: str
    parent_id: Optional[int] = None


class CarpetaPatchIn(BaseModel):
    nombre: Optional[str] = None
    parent_id: Optional[int] = None
    mover: bool = False          # True => interpretar parent_id como cambio de padre


class MoverCorridaIn(BaseModel):
    carpeta_id: int


class RenombrarCorridaIn(BaseModel):
    nombre: str
from apu_tool.servicio.supabase_admin import AdminSupabase, AdminSupabaseHTTP

router = APIRouter()

# Los 8 endpoints que leen un Excel subido son `def`: FastAPI los corre en su threadpool
# y ya no congelan el event loop del único worker mientras openpyxl parsea. Este candado
# conserva lo que antes daba el loop por accidente: que entre ellos no se solapen. Sin él,
# dos importaciones podrían intercalar escrituras (SQLite "database is locked", upserts
# cruzados en Postgres) y varios openpyxl a la vez llenarían los 512 MB de la instancia.
# El resto de la app ya no espera. En `crear_corrida` cubre SOLO la lectura del archivo:
# el encolado lo protege el índice único `ux_corrida_armando_archivo` (y lo prueba
# test_api_corridas, con dos POST simultáneos que DEBEN llegar juntos a crear_corrida).
# ponytail: candado global, serializa las importaciones de todos los usuarios; candados
# por recurso (lista/biblioteca) si la contención llega a importar.
_IMPORTACION = threading.Lock()

logger = logging.getLogger("apu_tool")


def get_admin_supabase() -> AdminSupabase:
    return AdminSupabaseHTTP()


@router.get("/yo")
def yo(usuario=Depends(requiere_rol("consulta"))):
    return {"email": usuario.email, "rol": usuario.rol, "nombre": usuario.nombre}


@router.get("/presencia")
def presencia(usuario=Depends(requiere_rol("consulta")),
              alm: Almacen = Depends(get_almacen)):
    """Quién está usando la app ahora, y cuántas menciones sin leer tiene el que
    pregunta. Pedirla te marca presente: el latido es el poll del frontend (cada 45 s),
    no hay endpoint de latido aparte.

    El conteo de menciones viaja aquí A PROPÓSITO: la barra ya late cada 45 s, y un
    sondeo aparte para la campanita costaría las mismas consultas y el doble de
    peticiones. Es un COUNT por latido; si falla, sale null y la presencia sigue."""
    presencia_svc.marcar(usuario)
    return {"en_linea": presencia_svc.en_linea(),
            "menciones_sin_leer": notas_svc.sin_leer(alm, usuario)}


@router.get("/health")
def health():
    """Sonda de salud pública (sin auth) para el health-check del PaaS."""
    return {"status": "ok"}


@router.get("/auditoria")
def auditoria_listar(user_id: Optional[str] = None, accion: Optional[str] = None,
                     entidad_tipo: Optional[str] = None, desde: Optional[str] = None,
                     hasta: Optional[str] = None, lote_id: Optional[str] = None,
                     limit: int = 100, offset: int = 0,
                     alm: Almacen = Depends(get_almacen),
                     _: object = Depends(requiere_rol("admin"))):
    return auditoria_svc.listar(alm, user_id=user_id, accion=accion, entidad_tipo=entidad_tipo,
                                desde=desde, hasta=hasta, lote_id=lote_id,
                                limit=limit, offset=offset)


# ---- notas de insumos y APUs ----
def _http_notas(fn):
    """Traduce los errores del servicio de notas a HTTP."""
    try:
        return fn()
    except notas_svc.NotaNoEncontrada:
        raise HTTPException(status_code=404, detail="Nota no encontrada.")
    except notas_svc.SinPermiso as e:
        raise HTTPException(status_code=403, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/notas/todas")
def notas_todas(entidad: Optional[str] = None, autor: Optional[str] = None,
                q: Optional[str] = None, limit: int = Query(100, ge=1, le=500),
                offset: int = Query(0, ge=0), alm: Almacen = Depends(get_almacen),
                actor=Depends(requiere_rol("admin"))):
    return notas_svc.todas(alm, actor, entidad, autor, q, limit, offset)


@router.get("/notas")
def notas_listar(entidad: str, codigo: str, nombre: str = "", turno: str = "",
                 alm: Almacen = Depends(get_almacen),
                 actor=Depends(requiere_rol("consulta"))):
    return _http_notas(lambda: notas_svc.listar(alm, actor, entidad, codigo, nombre, turno))


@router.post("/notas")
def notas_crear(body: NotaNuevaIn, alm: Almacen = Depends(get_almacen),
                actor=Depends(requiere_rol("editor"))):
    return _http_notas(lambda: notas_svc.crear(alm, actor, body.entidad, body.codigo,
                                               body.nombre, body.turno, body.texto,
                                               body.menciones, body.responde_a))


@router.patch("/notas/{nota_id}")
def notas_editar(nota_id: int, body: NotaEditarIn, alm: Almacen = Depends(get_almacen),
                 actor=Depends(requiere_rol("editor"))):
    return _http_notas(lambda: notas_svc.editar(alm, actor, nota_id, body.texto,
                                                body.menciones))


@router.delete("/notas/{nota_id}")
def notas_borrar(nota_id: int, alm: Almacen = Depends(get_almacen),
                 actor=Depends(requiere_rol("editor"))):
    _http_notas(lambda: notas_svc.borrar(alm, actor, nota_id))
    return {"borrada": nota_id}


@router.get("/usuarios/mencionables")
def usuarios_mencionables(alm: Almacen = Depends(get_almacen),
                          actor=Depends(requiere_rol("editor"))):
    return notas_svc.mencionables(alm, actor)


@router.get("/menciones")
def menciones_listar(alm: Almacen = Depends(get_almacen),
                     actor=Depends(requiere_rol("consulta"))):
    return notas_svc.bandeja(alm, actor)


@router.post("/menciones/leidas")
def menciones_todas_leidas(alm: Almacen = Depends(get_almacen),
                           actor=Depends(requiere_rol("consulta"))):
    notas_svc.marcar_todas_leidas(alm, actor)
    return {"leidas": True}


@router.post("/menciones/{nota_id}/leida")
def menciones_leida(nota_id: int, alm: Almacen = Depends(get_almacen),
                    actor=Depends(requiere_rol("consulta"))):
    notas_svc.marcar_leida(alm, actor, nota_id)
    return {"leida": nota_id}

_XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _descarga_xlsx(data: bytes, filename: str) -> Response:
    return Response(content=data, media_type=_XLSX,
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@router.get("/status", response_model=StatusOut)
def status(alm: Almacen = Depends(get_almacen),
          _: object = Depends(requiere_rol("consulta"))):
    c = alm.counts()
    # Los VISIBLES, para que el chip diga lo mismo que la tabla de Insumos (que filtra
    # los ocultos). El total sigue disponible en counts()["insumos"] para el seed.
    return StatusOut(insumos=c.get("insumos_visibles", c.get("insumos", 0)),
                     apus=c.get("apus", 0), ia=config.ai_available())


@router.get("/corridas")
def listar_corridas(alm: Almacen = Depends(get_almacen),
                    _: object = Depends(requiere_rol("consulta"))):
    return svc.listar_corridas(alm)


@router.get("/corridas/plantilla")
def corridas_plantilla(_: object = Depends(requiere_rol("consulta"))):
    """Plantilla .xlsx de la lista de licitación (entrada para armar una corrida)."""
    return _descarga_xlsx(plantillas_svc.plantilla_licitacion(), "plantilla_licitacion.xlsx")


@router.delete("/corridas/{cid}")
def eliminar_corrida(cid: int, alm: Almacen = Depends(get_almacen),
                     actor=Depends(requiere_rol("consulta"))):
    if not svc.eliminar_corrida(alm, cid, actor=actor):
        raise HTTPException(status_code=404, detail="Corrida no encontrada.")
    return {"eliminada": cid}


def _entidad_o_400(valor):
    """Texto -> EntidadOrigen. Una entidad inventada es un error de la petición, no
    una razón para adivinar el lector genérico."""
    try:
        return entrada.parse_entidad(valor)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


def _leer_o_400(entidad, nombre: str, contenido: bytes,
                default_shift: str = config.SHIFT_DIURNO):
    """Bytes subidos -> LecturaPresupuesto, con el lector de esa entidad.

    Traduce a 400 los errores BLOQUEANTES del lector (hoja incompatible, columna que
    falta, ítem sin turno, archivo que no es Excel). A diferencia de la previa —que los
    MUESTRA para que el usuario los lea— acá no hay nada que decidir: no se crea una
    corrida de un archivo que no se pudo leer.
    """
    lectura = svc.leer_para_corrida(entidad, contenido, nombre, default_shift)
    if lectura.errores:
        raise HTTPException(status_code=400, detail=" ".join(lectura.errores))
    return lectura


def _encolar(alm: Almacen, archivo: str, items: list[LicitacionItem], turno: str,
             use_ai: Optional[bool], **kw) -> dict:
    """Encola el armado y arma la respuesta, o rebota con 409 si ya hay uno igual.

    Los dos endpoints que crean corridas pasan por acá para que el doble clic se
    traduzca igual en los dos: el 409 lleva el id de la corrida que YA se está
    armando, y con eso el frontend te lleva ahí en vez de encolar otras tres horas
    de armado del mismo Excel."""
    try:
        cid = svc.crear_corrida_encolada(alm, archivo, items, turno, use_ai, **kw)
    except svc.ArmadoDuplicado as e:
        # detail estructurado (como el de FilasSinApu): `corrida_id` es lo que el
        # frontend necesita para navegar, y sacarlo de la prosa con un regex sería peor.
        raise HTTPException(status_code=409,
                            detail={"mensaje": str(e), "corrida_id": e.corrida_id})
    return _encolada(cid, len(items))


def _encolada(cid: int, total: int) -> dict:
    """La respuesta de crear una corrida: se encoló, no se armó.

    Armar 1900 líneas lleva de una a tres horas y las instancias de Render viven entre
    18 y 30 minutos, así que hacerlo DENTRO de la petición no terminaba nunca. Ahora la
    petición vuelve en el acto y el armado lo toma el worker desde la cola
    (`estado='armando'` ES la cola); el progreso sale por `GET /corridas/{id}`.

    El `set()` es solo para que el worker arranque YA en vez de esperar su poll de
    respaldo: si se perdiera, la corrida se arma igual, 30 segundos más tarde."""
    armador.hay_trabajo.set()
    return {"id": cid, "total": total, "estado": "armando"}


@router.post("/corridas/previsualizar")
def previsualizar_corrida(entidad: str = Form(...),
                          archivo: UploadFile = File(...),
                          _: object = Depends(requiere_rol("consulta"))):
    """Qué se detectó en el archivo. NO escribe nada: no hay borrador que limpiar.

    El navegador se queda con el archivo y lo reenvía al aprobar; el parser es
    determinístico, así que la segunda lectura da la misma estructura. Si diera otra,
    `POST /corridas` responde 400, que es la respuesta correcta.
    """
    ent = _entidad_o_400(entidad)
    with _IMPORTACION:
        return svc.previsualizar(ent, archivo.file.read(),
                                 archivo.filename or "archivo.xlsx")


@router.post("/corridas")
def crear_corrida(turno: str = Form(config.SHIFT_DIURNO),
                  use_ai: Optional[bool] = Form(None),
                  carpeta_id: int = Form(...),
                  nombre: Optional[str] = Form(None),
                  lista_id: Optional[int] = Form(None),
                  entidad: str = Form("NO_IDENTIFICADA"),
                  confirmada: bool = Form(False),
                  archivo: UploadFile = File(...),
                  alm: Almacen = Depends(get_almacen),
                  actor: object = Depends(requiere_rol("consulta"))):
    if alm.carpetas.get(carpeta_id) is None:
        raise HTTPException(status_code=400, detail="La carpeta indicada no existe.")
    _validar_lista(alm, lista_id)
    _asegurar_biblioteca(alm)
    ent = _entidad_o_400(entidad)
    if entrada.requiere_confirmacion(ent) and not confirmada:
        # La estructura tiene que pasar por la pantalla de previsualización. Sin esto,
        # un POST directo saltaría la única revisión humana de 14 capítulos y 1939 filas.
        raise HTTPException(
            status_code=400,
            detail="La estructura detectada debe confirmarse antes de crear la "
                   "corrida. Previsualiza el archivo y aprueba el resumen.")
    nombre_archivo = archivo.filename or "licitacion"
    # El servidor RELEE y revalida: `confirmada=true` es lo que dice el cliente, no una
    # prueba. Un archivo distinto al que se previsualizó rebota acá con 400.
    with _IMPORTACION:
        lectura = _leer_o_400(ent, nombre_archivo, archivo.file.read())
    origen = (svc.origen_de(ent, lectura, nombre_archivo, getattr(actor, "email", ""))
              if entrada.requiere_confirmacion(ent) else None)
    if origen is not None and lectura.referencias:
        # La biblioteca de referencias se alimenta acá y SOLO acá: después de releer y
        # revalidar, antes de encolar (nunca en la previsualización). Es idempotente
        # (misma huella, misma fuente): el doble clic o un armado que falla después no
        # duplican nada. El id va en el origen sin FK, como la lista.
        origen["referencia_fuente_id"] = referencias_svc.guardar_de_lectura(
            alm, lectura, ent, getattr(actor, "email", ""))
    return _encolar(alm, nombre_archivo, lectura.items, turno, use_ai,
                    carpeta_id=carpeta_id, nombre=nombre, lista_precios_id=lista_id,
                    origen=origen)


@router.post("/sample")
def crear_sample(alm: Almacen = Depends(get_almacen),
                 _: object = Depends(requiere_rol("consulta"))):
    _asegurar_biblioteca(alm)
    with tempfile.NamedTemporaryFile(delete=False, suffix=".xlsx") as tmp:
        sample_path = tmp.name
    try:
        generate_sample(out_path=Path(sample_path), alm=alm)
        items = read_licitacion(sample_path, default_shift=config.SHIFT_DIURNO)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    finally:
        os.unlink(sample_path)
    if not items:
        raise HTTPException(status_code=400, detail="El ejemplo generado no tiene ítems legibles.")
    sc = carpetas_svc.carpeta_sin_clasificar_id(alm)
    return _encolar(alm, "ejemplo.xlsx", items, config.SHIFT_DIURNO, False,
                    carpeta_id=sc, nombre="Ejemplo")


def _event_stream(gen):
    """Serializa los eventos del generador como SSE; cualquier fallo a mitad -> event: error genérico."""
    try:
        for evento, payload in gen:
            yield f"event: {evento}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"
    except Exception:  # nunca dejar el stream a medias sin avisar; detalle solo al log
        logger.exception("Error durante el streaming de la corrida")
        yield f"event: error\ndata: {json.dumps({'detail': 'Error interno.'}, ensure_ascii=False)}\n\n"


@router.get("/corridas/{cid}")
def get_corrida(cid: int, alm: Almacen = Depends(get_almacen),
                _: object = Depends(requiere_rol("consulta"))):
    v = svc.vista_corrida(alm, cid)
    if v is None:
        raise HTTPException(status_code=404, detail="Corrida no encontrada.")
    return _json(v)


@router.post("/corridas/{cid}/revision/stream")
def revisar_corrida(cid: int, alm: Almacen = Depends(get_almacen),
                    _: object = Depends(requiere_rol("editor"))):
    """Audita la corrida con IA. Propone; no aplica nada."""
    try:
        # Valida ANTES de devolver el generador: si no, el error saldría con el
        # stream ya abierto y el cliente vería un 200 que muere solo.
        gen = svc.revisar_corrida_stream(alm, cid)
    except svc.CorridaCongelada:
        raise HTTPException(status_code=409,
                            detail="La corrida está congelada; actívala para revisar.")
    except svc.IANoDisponible as e:
        # 503 y no 409: falta configuración del servidor, no es un conflicto con el
        # estado de la corrida (ese sí es el 409 de arriba).
        raise HTTPException(status_code=503, detail=str(e))
    if gen is None:
        raise HTTPException(status_code=404, detail="Corrida no encontrada.")
    return StreamingResponse(_event_stream(gen),
                             media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache"})


# ---- composición asistida (el expediente de una fila sin APU) ----
# Seis endpoints sobre la MISMA fila: leer el expediente, generar (SSE), conversar con
# el agente (SSE), guardar la edición humana, aprobar y rechazar. `consulta` lee; los
# que escriben o gastan IA piden `editor`, incluido aprobar: da de alta un APU en la
# biblioteca.
def _composicion_o_error(llamada):
    """Traduce al contrato HTTP lo que levanta `servicio/composicion.py`.

    `ValueError` es el de las reglas de `autoria.py` (código repetido, rendimiento en
    0): 422 y no 400, porque el cuerpo está bien formado y lo que el dominio rechaza
    es la entidad. Sin este `except`, lo atraparía el handler global de ValueError de
    `app.py` y saldría un 400 con "Solicitud inválida.", perdiendo el motivo.
    """
    try:
        v = llamada()
    except svc.CorridaCongelada:
        raise HTTPException(status_code=409,
                            detail="La corrida está congelada; actívala para modificar.")
    except VersionYaExiste as e:
        raise HTTPException(status_code=409, detail=str(e))
    except autoria.CodigoCompartido as e:
        raise _http_codigo_compartido(e)
    except (composicion_svc.ComposicionInvalida, ValueError) as e:
        raise HTTPException(status_code=422, detail=str(e))
    if v is None:
        raise HTTPException(status_code=404, detail="Fila no encontrada.")
    return v


@router.get("/corridas/{cid}/composicion/{seq}")
def get_composicion(cid: int, seq: int, alm: Almacen = Depends(get_almacen),
                    _: object = Depends(requiere_rol("consulta"))):
    v = composicion_svc.vista(alm, cid, seq)
    if v is None:
        raise HTTPException(status_code=404, detail="Fila no encontrada.")
    return v


@router.post("/corridas/{cid}/composicion/{seq}/stream")
def componer_composicion(cid: int, seq: int, alm: Almacen = Depends(get_almacen),
                         actor=Depends(requiere_rol("editor"))):
    """Compone un APU para esta fila con IA. Propone; aprobar es del usuario."""
    try:
        # Valida ANTES de devolver el generador, igual que la revisión: con el stream
        # ya abierto, el error saldría dentro de un 200 que muere solo.
        gen = composicion_svc.generar_stream(alm, cid, seq, actor)
    except svc.CorridaCongelada:
        raise HTTPException(status_code=409,
                            detail="La corrida está congelada; actívala para componer.")
    except svc.IANoDisponible as e:
        raise HTTPException(status_code=503, detail=str(e))
    if gen is None:
        raise HTTPException(status_code=404, detail="Fila no encontrada.")
    return StreamingResponse(_event_stream(gen),
                             media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache"})


@router.post("/corridas/{cid}/composicion/{seq}/chat")
def chat_composicion(cid: int, seq: int, body: ChatComposicionIn,
                     alm: Almacen = Depends(get_almacen),
                     actor=Depends(requiere_rol("editor"))):
    """Conversa con el agente sobre la composición de esta fila. Propone cambios;
    no escribe nada (aplicar es el PUT de la mesa)."""
    try:
        gen = composicion_svc.chat_stream(alm, cid, seq, body.model_dump(), actor)
    except svc.CorridaCongelada:
        raise HTTPException(status_code=409,
                            detail="La corrida está congelada; actívala para componer.")
    except svc.IANoDisponible as e:
        raise HTTPException(status_code=503, detail=str(e))
    if gen is None:
        raise HTTPException(status_code=404, detail="Fila no encontrada.")
    return StreamingResponse(_event_stream(gen),
                             media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache"})


@router.post("/consulta/chat")
def chat_consulta(body: ChatConsultaIn, alm: Almacen = Depends(get_almacen),
                  actor=Depends(requiere_rol("consulta"))):
    """Preguntas de precios y totales. La IA no ve cifras: escribe marcadores y el
    servidor los reemplaza (servicio/consulta.py). No persiste nada."""
    try:
        gen = consulta_svc.chat_stream(alm, body.model_dump())
    except svc.IANoDisponible as e:
        raise HTTPException(status_code=503, detail=str(e))
    return StreamingResponse(_event_stream(gen),
                             media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache"})


@router.put("/corridas/{cid}/composicion/{seq}")
def editar_composicion(cid: int, seq: int, body: ComposicionEditarIn,
                       alm: Almacen = Depends(get_almacen),
                       actor=Depends(requiere_rol("editor"))):
    return _composicion_o_error(
        lambda: composicion_svc.guardar_edicion(alm, cid, seq, body.model_dump(),
                                                actor))


@router.post("/corridas/{cid}/composicion/{seq}/aprobar")
def aprobar_composicion(cid: int, seq: int, body: ComposicionAprobarIn,
                        alm: Almacen = Depends(get_almacen),
                        actor=Depends(requiere_rol("editor"))):
    return _composicion_o_error(
        lambda: composicion_svc.aprobar(alm, cid, seq, body.model_dump(), actor))


@router.post("/corridas/{cid}/composicion/{seq}/rechazar")
def rechazar_composicion(cid: int, seq: int, body: ComposicionRechazarIn,
                         alm: Almacen = Depends(get_almacen),
                         actor=Depends(requiere_rol("editor"))):
    return _composicion_o_error(
        lambda: composicion_svc.rechazar(alm, cid, seq, body.model_dump(), actor))


@router.get("/corridas/{cid}/items/{seq}")
def get_item(cid: int, seq: int, alm: Almacen = Depends(get_almacen),
            _: object = Depends(requiere_rol("consulta"))):
    d = svc.detalle_item(alm, cid, seq)
    if d is None:
        raise HTTPException(status_code=404, detail="Ítem no encontrado.")
    return d


@router.get("/corridas/{cid}/items/{seq}/referencia")
def get_referencia_item(cid: int, seq: int, alm: Almacen = Depends(get_almacen),
                        _: object = Depends(requiere_rol("consulta"))):
    """El APU de referencia de la licitación para esta fila (INVÍAS). Lleva dinero: es
    para la pantalla, nunca para la IA. 404 si la corrida no guardó fuente (IDU, plana)
    o la fila no tiene ítem de pago con hoja de APU (el Rutinario)."""
    ref = referencias_svc.referencia_de_item(alm, cid, seq)
    if ref is None:
        raise HTTPException(status_code=404,
                            detail="Esta fila no tiene APU de referencia.")
    return ref


@router.post("/corridas/{cid}/items/{seq}/confirmar")
def confirmar(cid: int, seq: int, body: ConfirmarIn,
              alm: Almacen = Depends(get_almacen),
              _: object = Depends(requiere_rol("consulta"))):
    try:
        v = svc.confirmar_item(alm, cid, seq, body.apu_codigo, body.shift)
    except svc.CorridaCongelada:
        raise HTTPException(status_code=409,
                            detail="La corrida está congelada; actívala para modificar.")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    if v is None:
        raise HTTPException(status_code=404, detail="Ítem no encontrado.")
    return _json(v)


@router.post("/corridas/{cid}/items/confirmar-lote")
def confirmar_lote(cid: int, body: ConfirmarLoteIn,
                   alm: Almacen = Depends(get_almacen),
                   _: object = Depends(requiere_rol("consulta"))):
    # seq repetido: gana el último (dict por comprensión). Es una escritura idempotente
    # sobre la misma fila y el cliente arma la lista de filas distintas; rechazar el lote
    # entero por un duplicado costaría validación sin evitar ningún $0.
    mapa = ({a.seq: (a.apu_codigo, a.shift) for a in body.asignaciones}
            if body.asignaciones else None)
    try:
        v = svc.confirmar_items(alm, cid, body.seqs, body.apu_codigo, body.shift,
                                asignaciones=mapa)
    except svc.CorridaCongelada:
        raise HTTPException(status_code=409,
                            detail="La corrida está congelada; actívala para modificar.")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    if v is None:
        raise HTTPException(status_code=404, detail="Corrida no encontrada.")
    return _json(v)


@router.post("/corridas/{cid}/rebuscar")
def rebuscar(cid: int, alm: Almacen = Depends(get_almacen),
             _: object = Depends(requiere_rol("consulta"))):
    """Qué cambiaría si se volviera a matchear la corrida contra la biblioteca de hoy.
    NO escribe: propone. Rol `consulta`, el mismo que `confirmar-lote`, porque es la
    misma operación (asignar un APU que ya existe); no declara dinero de la nada como
    `igualar-costo`."""
    try:
        v = svc.rebuscar(alm, cid)
    except svc.CorridaCongelada:
        raise HTTPException(status_code=409,
                            detail="La corrida está congelada; actívala para volver "
                                   "a buscar APU.")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    if v is None:
        raise HTTPException(status_code=404, detail="Corrida no encontrada.")
    return v


@router.post("/corridas/{cid}/rebuscar/aplicar")
def rebuscar_aplicar(cid: int, body: RebuscarAplicarIn,
                     alm: Almacen = Depends(get_almacen),
                     _: object = Depends(requiere_rol("consulta"))):
    try:
        v = svc.aplicar_rebusqueda(alm, cid, body.seqs)
    except svc.CorridaCongelada:
        raise HTTPException(status_code=409,
                            detail="La corrida está congelada; actívala para volver "
                                   "a buscar APU.")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    if v is None:
        raise HTTPException(status_code=404, detail="Corrida no encontrada.")
    return _json(v)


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


@router.get("/corridas/{cid}/equivalencias-invias/comparar")
def comparar_equivalencia(cid: int, item_pago: str, apu_codigo: str,
                          turno: str = "DIURNO", alm: Almacen = Depends(get_almacen),
                          _: object = Depends(requiere_rol("consulta"))):
    """Composición del APU INVÍAS y del APU nuestro lado a lado, con lo que casa
    marcado, para revisar antes de confirmar. No escribe. Sin dinero."""
    try:
        v = equivalencias_svc.comparar(alm, cid, item_pago, apu_codigo, turno)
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


@router.post("/corridas/{cid}/igualar-costo")
def igualar_costo(cid: int, body: IgualarCostoIn,
                  alm: Almacen = Depends(get_almacen),
                  actor=Depends(requiere_rol("editor"))):
    # Rol `editor` a propósito, MÁS ESTRICTO que sus vecinos (confirmar-lote, congelar
    # y generar-cuadro piden "consulta", que es el hallazgo Alto "el rol consulta
    # escribe/borra" de la auditoría 2026-08-28, todavía sin arreglar). No se les
    # cambia el rol a esos —le sacaría el acceso a gente que hoy trabaja— pero un
    # endpoint nuevo que DECLARA DINERO no se le abre a un rol de solo lectura.
    try:
        v = svc.igualar_costo_al_contractual(alm, cid, body.seqs, actor)
    except svc.CorridaCongelada:
        raise HTTPException(status_code=409,
                            detail="La corrida está congelada; actívala para modificar.")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    if v is None:
        raise HTTPException(status_code=404, detail="Corrida no encontrada.")
    return _json(v)


@router.post("/corridas/{cid}/igualar-umbral")
def igualar_umbral(cid: int, body: IgualarUmbralIn,
                   alm: Almacen = Depends(get_almacen),
                   actor=Depends(requiere_rol("editor"))):
    # Rol `editor` por lo mismo que `igualar-costo`: declara dinero. Este además lo
    # declara de a cientos de filas de un clic.
    try:
        v = svc.igualar_por_umbral(alm, cid, body.umbral_contractual, body.seqs, actor)
    except svc.CorridaCongelada:
        raise HTTPException(status_code=409,
                            detail="La corrida está congelada; actívala para modificar.")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    if v is None:
        raise HTTPException(status_code=404, detail="Corrida no encontrada.")
    return _json(v)


@router.post("/corridas/{cid}/quitar-costo-manual")
def quitar_costo_manual(cid: int, body: QuitarCostoManualIn,
                        alm: Almacen = Depends(get_almacen),
                        actor=Depends(requiere_rol("editor"))):
    # Mismo rol que poner el costo a mano: quitarlo también mueve plata.
    try:
        v = svc.quitar_costo_manual(alm, cid, body.seqs, actor)
    except svc.CorridaCongelada:
        raise HTTPException(status_code=409,
                            detail="La corrida está congelada; actívala para modificar.")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    if v is None:
        raise HTTPException(status_code=404, detail="Corrida no encontrada.")
    return _json(v)


def _turno_valido(raw: Optional[str], default: str) -> str:
    """DIURNO/NOCTURNO explícito; vacío cae al turno por defecto de la corrida.
    El turno es parte de la clave del APU: un valor raro no se adivina, se rechaza."""
    if raw is None or not str(raw).strip():
        return default
    turno = str(raw).strip().upper()
    if turno not in (config.SHIFT_DIURNO, config.SHIFT_NOCTURNO):
        raise HTTPException(
            status_code=400,
            detail=f"Turno inválido: {raw}. Debe ser {config.SHIFT_DIURNO} "
                   f"o {config.SHIFT_NOCTURNO}.")
    return turno


def _agregar_o_error(alm: Almacen, cid: int, items) -> dict:
    """Traduce las excepciones de svc.agregar_items al contrato HTTP."""
    try:
        v = svc.agregar_items(alm, cid, items)
    except svc.CorridaCongelada:
        raise HTTPException(status_code=409,
                            detail="La corrida está congelada; actívala para modificar.")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    if v is None:
        raise HTTPException(status_code=404, detail="Corrida no encontrada.")
    return _json(v)


def _json(v) -> JSONResponse:
    """Devuelve la vista de una corrida sin pasar por `jsonable_encoder`.

    Esas rutas no tienen `response_model`, y la vista ya es JSON nativo (dicts, listas,
    str, números, None; `origen` y `revision` salen de `json.loads`). Recorrerla con
    `jsonable_encoder` en una corrida de 1939 filas costaba ~180 ms en un portátil, ~1 s
    en Render. NO cambia el manejo de None: cada ruta conserva su chequeo, y donde hoy
    sale `200 null`, sigue saliendo. Lo fija tests/test_api_vista_json.py."""
    return JSONResponse(content=v)


def _meta_o_404(alm: Almacen, cid: int):
    meta = alm.corridas.get_corrida(cid)
    if meta is None:
        raise HTTPException(status_code=404, detail="Corrida no encontrada.")
    return meta


@router.post("/corridas/{cid}/items/preview")
def preview_lineas(cid: int, archivo: UploadFile = File(...),
                   alm: Almacen = Depends(get_almacen),
                   _: object = Depends(requiere_rol("consulta"))):
    """Qué se agregaría con este Excel y qué ya está en la corrida. No escribe nada."""
    meta = _meta_o_404(alm, cid)
    # Importador genérico: estas son líneas sueltas para una corrida que ya existe, no
    # un presupuesto con estructura. Va por el mismo camino que el resto para que la
    # traducción de errores a 400 sea una sola.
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
    # Importador genérico: estas son líneas sueltas para una corrida que ya existe, no
    # un presupuesto con estructura. Va por el mismo camino que el resto para que la
    # traducción de errores a 400 sea una sola.
    with _IMPORTACION:
        items = _leer_o_400(EntidadOrigen.NO_IDENTIFICADA, archivo.filename or "lineas.xlsx",
                            archivo.file.read(), meta.turno_def).items
        return _agregar_o_error(alm, cid, items)


@router.post("/corridas/{cid}/items")
def agregar_lineas(cid: int, body: AgregarLineasIn,
                   alm: Almacen = Depends(get_almacen),
                   _: object = Depends(requiere_rol("consulta"))):
    """Agrega líneas cargadas a mano."""
    meta = _meta_o_404(alm, cid)
    items = []
    for linea in body.lineas:
        desc = (linea.descripcion or "").strip()
        if not desc:
            raise HTTPException(status_code=400, detail="La descripción es obligatoria.")
        items.append(LicitacionItem(
            item=(linea.item or "").strip(), descripcion=desc,
            unidad=(linea.unidad or "").strip(), cantidad=linea.cantidad or 1.0,
            precio_contractual=linea.precio_contractual or 0.0,
            shift=_turno_valido(linea.shift, meta.turno_def)))
    return _agregar_o_error(alm, cid, items)


@router.post("/corridas/{cid}/items/borrar")
def borrar_lineas(cid: int, body: BorrarLineasIn,
                  alm: Almacen = Depends(get_almacen),
                  actor=Depends(requiere_rol("consulta"))):
    """Borra las líneas indicadas. Los seq ajenos a la corrida se saltean."""
    try:
        v = svc.borrar_items(alm, cid, body.seqs, actor=actor)
    except svc.CorridaCongelada:
        raise HTTPException(status_code=409,
                            detail="La corrida está congelada; actívala para modificar.")
    except ValueError as e:
        # Mismo trato que en `_agregar_o_error`: hoy es "todavía se está armando",
        # que es accionable (esperar), no un error del servidor.
        raise HTTPException(status_code=400, detail=str(e))
    if v is None:
        raise HTTPException(status_code=404, detail="Corrida no encontrada.")
    return _json(v)


@router.post("/corridas/{cid}/congelar")
def congelar(cid: int, alm: Almacen = Depends(get_almacen),
             _: object = Depends(requiere_rol("consulta"))):
    try:
        v = svc.congelar(alm, cid)
    except svc.ArmadoIncompleto as e:
        # 409 con el progreso: la pantalla ya lo muestra, pero quien fuerce el POST
        # tiene que enterarse de que le faltan líneas, no de un error genérico.
        raise HTTPException(
            status_code=409,
            detail={"mensaje": str(e), "hechos": e.hechos, "total": e.total})
    except svc.FilasSinApu as e:
        # Único endpoint con detail estructurado (el resto de este archivo usa
        # string): `seqs` es lo que el frontend necesita para resaltar las filas
        # y sacarlo de la prosa a punta de regex sería peor que esto.
        raise HTTPException(status_code=409,
                            detail={"mensaje": str(e), "seqs": e.seqs})
    if v is None:
        raise HTTPException(status_code=404, detail="Corrida no encontrada.")
    return _json(v)


@router.post("/corridas/{cid}/activar")
def activar(cid: int, alm: Almacen = Depends(get_almacen),
            _: object = Depends(requiere_rol("consulta"))):
    v = svc.activar(alm, cid)
    if v is None:
        raise HTTPException(status_code=404, detail="Corrida no encontrada.")
    return _json(v)


@router.post("/corridas/{cid}/reanudar")
def reanudar(cid: int, alm: Almacen = Depends(get_almacen),
             _: object = Depends(requiere_rol("editor"))):
    """Devuelve a la cola una corrida que se rindió (`armado_detenido`), desde cero:
    `intentos` en 0 y sin error. Lo ya armado se conserva — el worker entra en
    `max_seq + 1`.

    Rol `editor` y no `consulta` como sus vecinos, por el mismo criterio que
    `igualar-costo`: relanza horas de trabajo del servidor.
    """
    meta = _meta_o_404(alm, cid)
    if meta.estado != "armado_detenido":
        # Solo se reanuda lo que se rindió. Reencolar una que YA está en la cola le
        # borraría los `intentos` (el tope no llegaría nunca); reencolar una terminada
        # la volvería de solo lectura hasta que el worker la retome —y una
        # 'finalizada' perdería ese estado— sin que nadie lo haya pedido.
        raise HTTPException(
            status_code=409,
            detail=("La corrida ya está en la cola de armado."
                    if meta.estado == "armando" else
                    "La corrida no está detenida: solo se reanuda un armado que se "
                    "interrumpió."))
    alm.corridas.reencolar_armado(cid)
    armador.hay_trabajo.set()      # que el worker la tome YA, no en el próximo poll
    return _json(svc.vista_corrida(alm, cid))


@router.post("/corridas/{cid}/renombrar")
def renombrar(cid: int, body: RenombrarCorridaIn,
              alm: Almacen = Depends(get_almacen),
              _: object = Depends(requiere_rol("editor"))):
    try:
        v = svc.renombrar_corrida(alm, cid, body.nombre)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    if v is None:
        raise HTTPException(status_code=404, detail="Corrida no encontrada.")
    return _json(v)


@router.get("/corridas/{cid}/cuadro")
def cuadro(cid: int, alm: Almacen = Depends(get_almacen),
          _: object = Depends(requiere_rol("consulta"))):
    try:
        out = svc.generar_cuadro(alm, cid)
    except svc.ArmadoIncompleto as e:
        # 409 con el progreso: la pantalla ya lo muestra, pero quien fuerce el POST
        # tiene que enterarse de que le faltan líneas, no de un error genérico.
        raise HTTPException(
            status_code=409,
            detail={"mensaje": str(e), "hechos": e.hechos, "total": e.total})
    except svc.FilasSinApu as e:
        raise HTTPException(
            status_code=409,
            detail={"mensaje": f"{e} Si está congelada, actívala, asígnalas y "
                               f"vuelve a congelar.",
                    "seqs": e.seqs})
    if out is None:
        raise HTTPException(status_code=404, detail="Corrida no encontrada.")
    return FileResponse(str(out), filename=out.name, media_type=_XLSX)


# ---- listas de precios (tarifas) ----
@router.get("/listas-precios")
def listar_listas_precios(alm: Almacen = Depends(get_almacen),
                          _: object = Depends(requiere_rol("consulta"))):
    return listas_svc.listar(alm)


@router.post("/listas-precios")
def crear_lista_precios(body: ListaPreciosIn, alm: Almacen = Depends(get_almacen),
                        actor=Depends(requiere_rol("editor"))):
    try:
        return listas_svc.crear(alm, body.nombre, actor=actor)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.patch("/listas-precios/{lista_id}")
def renombrar_lista_precios(lista_id: int, body: ListaPreciosIn,
                            alm: Almacen = Depends(get_almacen),
                            actor=Depends(requiere_rol("editor"))):
    try:
        return listas_svc.renombrar(alm, lista_id, body.nombre, actor=actor)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


def _validar_lista(alm: Almacen, lista_id: Optional[int]) -> None:
    """Un `lista_id` que no exista (o <=0) es un error del cliente, no un costeo
    silencioso en $0: sin este chequeo, `PricingEngine(alm, lista_id=999)` costea
    todo en $0 con alertas por componente, sin que nadie diga que esa lista no
    existe. `lista_id=None` (Principal) siempre es válido."""
    if lista_id is not None and (lista_id <= 0 or alm.precios.get_lista(lista_id) is None):
        raise HTTPException(status_code=400, detail="La lista de precios indicada no existe.")


def _asegurar_biblioteca(alm: Almacen) -> None:
    """Auto-seed sobre LA base del request, y 409 si no hay de dónde semillar.

    `ensure_seeded` sin argumentos se armaba su propio `Almacen()` con las rutas por
    defecto de config: el guard preguntaba por esta base y el seed escribía en otra. El
    409 (no 500) es porque no es un pedido mal formado ni un fallo del servidor: es que
    el estado del sistema todavía no permite la operación.

    Ojo: este guard solo mira `apus`, y `ensure_seeded` (pipeline.py) solo semilla
    cuando la base está vacía DEL TODO (`apus` **y** `insumos` en cero). Con insumos
    cargados y APUs ausentes (p. ej. una restauración a medias) este helper no
    semilla ni levanta 409: la corrida se arma igual, contra una biblioteca vacía, y
    responde 200 — el aviso queda en las alertas de costeo por ítem. Es el mismo
    comportamiento que `master`; no se tocó a propósito (ver Hallazgo 2 de la
    revisión de esta rama)."""
    if alm.counts().get("apus", 0) != 0:
        return
    try:
        ensure_seeded(alm)
    except BibliotecaVacia as e:
        raise HTTPException(status_code=409, detail=str(e))


@router.get("/insumos")
def listar_insumos(q: Optional[str] = None, grupo: Optional[str] = None,
                   fuente: Optional[str] = None, clasificacion: Optional[str] = None,
                   limit: int = Query(100, ge=1, le=500), offset: int = Query(0, ge=0),
                   lista: Optional[int] = None, sin_precio: bool = False,
                   alm: Almacen = Depends(get_almacen),
                   _: object = Depends(requiere_rol("consulta"))):
    _validar_lista(alm, lista)
    try:
        return insumos_svc.listar(alm, q, grupo, fuente, clasificacion, limit, offset,
                                  lista, sin_precio)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/insumos/grupos")
def insumos_grupos(alm: Almacen = Depends(get_almacen),
                   _: object = Depends(requiere_rol("consulta"))):
    return alm.precios.grupos()


@router.get("/insumos/fuentes")
def insumos_fuentes(lista: Optional[int] = None, alm: Almacen = Depends(get_almacen),
                    _: object = Depends(requiere_rol("consulta"))):
    _validar_lista(alm, lista)
    return alm.precios.fuentes(lista_id=lista)


@router.get("/insumos/conflicto")
def conflicto_insumo(codigo: str = "", nombre: str = "",
                     alm: Almacen = Depends(get_almacen),
                     _: object = Depends(requiere_rol("consulta"))):
    """Chequeo previo del alta: el MISMO motivo que devolvería el 400 al guardar.

    Existe para que el diálogo avise debajo del campo mientras se escribe, sin una
    segunda implementación de la regla que se pueda desincronizar. Declarado ANTES de
    `/insumos/{insumo_id}` (que parsea `id: int`): si no, `/insumos/conflicto`
    intentaría resolverse ahí y daría 422."""
    d = autoria.conflicto_insumo_detalle(alm, codigo, nombre) if codigo and nombre else None
    return {"campo": d[0] if d else None, "motivo": d[1] if d else None}


@router.get("/insumos/{insumo_id}")
def insumo_detalle(insumo_id: int, lista: Optional[int] = None,
                   alm: Almacen = Depends(get_almacen),
                   _: object = Depends(requiere_rol("consulta"))):
    _validar_lista(alm, lista)
    d = insumos_svc.detalle(alm, insumo_id, lista_id=lista)
    if d is None:
        raise HTTPException(status_code=404, detail="Insumo no encontrado.")
    return d


@router.post("/insumos/cambios")
def insumos_cambios(body: CambiosIn, alm: Almacen = Depends(get_almacen),
                    actor=Depends(requiere_rol("editor"))):
    _validar_lista(alm, body.lista_id)
    return insumos_svc.aplicar_cambios(alm, [c.model_dump() for c in body.cambios],
                                       actor=actor, lista_id=body.lista_id)


@router.post("/insumos/importar/preview")
def insumos_importar_preview(archivo: UploadFile = File(...),
                             fuente_import: str = Form(...),
                             lista_id: Optional[int] = Form(None),
                             forzar_ids: list[int] = Form([]),
                             alm: Almacen = Depends(get_almacen),
                             _: object = Depends(requiere_rol("editor"))):
    _validar_lista(alm, lista_id)
    with _IMPORTACION:
        contenido = archivo.file.read()
        try:
            return autoria.preview_importar_insumos(alm, contenido,
                                                    archivo.filename or "insumos.xlsx",
                                                    fuente_import, lista_id, set(forzar_ids))
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
        except (zipfile.BadZipFile, InvalidFileException):
            raise HTTPException(status_code=400, detail="El archivo no es un Excel válido o está corrupto.")


@router.post("/insumos/importar")
def insumos_importar(archivo: UploadFile = File(...),
                     fuente_import: str = Form(...),
                     lista_id: Optional[int] = Form(None),
                     forzar_ids: list[int] = Form([]),
                     alm: Almacen = Depends(get_almacen),
                     actor=Depends(requiere_rol("editor"))):
    _validar_lista(alm, lista_id)
    with _IMPORTACION:
        contenido = archivo.file.read()
        try:
            return autoria.aplicar_importar_insumos(alm, contenido,
                                                    archivo.filename or "insumos.xlsx",
                                                    fuente_import, actor=actor,
                                                    lista_id=lista_id,
                                                    forzar_ids=set(forzar_ids))
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
        except (zipfile.BadZipFile, InvalidFileException):
            raise HTTPException(status_code=400, detail="El archivo no es un Excel válido o está corrupto.")


@router.get("/insumos/importar/plantilla")
def insumos_plantilla(_: object = Depends(requiere_rol("editor"))):
    return _descarga_xlsx(plantillas_svc.plantilla_insumos(), "plantilla_insumos.xlsx")


# ---- autoría: crear / importar insumos y APUs ----
@router.post("/insumos/crear")
def crear_insumo(body: InsumoNuevoIn, alm: Almacen = Depends(get_almacen),
                 actor=Depends(requiere_rol("editor"))):
    datos = body.model_dump()
    lista_id = datos.pop("lista_id", None)
    _validar_lista(alm, lista_id)
    try:
        return autoria.crear_insumo(alm, datos, actor=actor, lista_id=lista_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/apus")
def listar_apus(q: Optional[str] = None, grupo: Optional[str] = None,
                turno: Optional[str] = None, limit: int = Query(100, ge=1, le=500),
                offset: int = Query(0, ge=0),
                lista: Optional[int] = None,
                alm: Almacen = Depends(get_almacen),
                _: object = Depends(requiere_rol("consulta"))):
    _validar_lista(alm, lista)
    return apus_svc.listar(alm, q, grupo, turno, limit, offset, lista)


@router.get("/apus/grupos")
def apus_grupos(alm: Almacen = Depends(get_almacen),
                _: object = Depends(requiere_rol("consulta"))):
    return apus_svc.grupos(alm)


@router.get("/apus/conflicto")
def conflicto_apu(codigo: str = "", turno: str = "", nombre: str = "",
                  alm: Almacen = Depends(get_almacen),
                  _: object = Depends(requiere_rol("consulta"))):
    """Chequeo previo del alta de APU: el MISMO motivo que devolvería el 400 al
    guardar (ver `conflicto_insumo` arriba: misma razón de ser)."""
    d = autoria.conflicto_apu_detalle(alm, codigo, turno, nombre) if codigo and nombre else None
    return {"campo": d[0] if d else None, "motivo": d[1] if d else None}


def _http_codigo_compartido(e: autoria.CodigoCompartido) -> HTTPException:
    """422 con las opciones: la web las muestra en la fila para que el ingeniero
    escoja. `detail.mensaje` es lo que ya lee `mensajeDeError` del cliente."""
    return HTTPException(status_code=422,
                         detail={"mensaje": str(e), "conflictos": e.conflictos})


@router.post("/apus/crear")
def crear_apu(body: ApuNuevoIn, alm: Almacen = Depends(get_almacen),
             actor=Depends(requiere_rol("editor"))):
    try:
        return autoria.crear_apu(alm, body.model_dump(), actor=actor)
    except autoria.CodigoCompartido as e:
        raise _http_codigo_compartido(e)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/apus/importar/preview")
def apus_importar_preview(archivo: UploadFile = File(...),
                          alm: Almacen = Depends(get_almacen),
                          _: object = Depends(requiere_rol("editor"))):
    with _IMPORTACION:
        contenido = archivo.file.read()
        try:
            return autoria.preview_importar_apus(alm, contenido)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
        except (zipfile.BadZipFile, InvalidFileException):
            raise HTTPException(status_code=400, detail="El archivo no es un Excel válido o está corrupto.")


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
            raise HTTPException(status_code=400, detail="El archivo no es un Excel válido o está corrupto.")


@router.get("/apus/importar/plantilla")
def apus_plantilla(_: object = Depends(requiere_rol("editor"))):
    return _descarga_xlsx(plantillas_svc.plantilla_apus(), "plantilla_apus.xlsx")


@router.get("/apus/{codigo}/{turno}")
def detalle_apu(codigo: str, turno: str, lista: Optional[int] = None,
                alm: Almacen = Depends(get_almacen),
                _: object = Depends(requiere_rol("consulta"))):
    _validar_lista(alm, lista)
    d = apus_svc.detalle(alm, codigo, turno, lista_id=lista)
    if d is None:
        raise HTTPException(status_code=404, detail="APU no encontrado.")
    return d


@router.put("/apus/{codigo}/{turno}")
def editar_apu(codigo: str, turno: str, body: ApuEditIn,
               alm: Almacen = Depends(get_almacen),
               actor=Depends(requiere_rol("editor"))):
    try:
        r = autoria.editar_apu(alm, codigo, turno, body.model_dump(), actor=actor)
    except autoria.CodigoCompartido as e:
        raise _http_codigo_compartido(e)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    if r is None:
        raise HTTPException(status_code=404, detail="APU no encontrado.")
    return r


@router.delete("/apus/{codigo}/{turno}")
def borrar_apu(codigo: str, turno: str, alm: Almacen = Depends(get_almacen),
               actor=Depends(requiere_rol("admin"))):
    r = autoria.borrar_apu(alm, codigo, turno, actor=actor)
    if r is None:
        raise HTTPException(status_code=404, detail="APU no encontrado.")
    return r


# ---- usuarios (solo Admin) ----
@router.get("/usuarios")
def usuarios_listar(alm: Almacen = Depends(get_almacen),
                    _: object = Depends(requiere_rol("admin"))):
    return usuarios_svc.listar(alm)


@router.post("/usuarios/invitar")
@limites.limiter.limit("3/minute")
def usuarios_invitar(request: Request, body: UsuarioInvitarIn, alm: Almacen = Depends(get_almacen),
                     admin=Depends(get_admin_supabase),
                     actor=Depends(requiere_rol("admin"))):
    try:
        return usuarios_svc.invitar(alm, admin, body.email, body.rol, body.nombre, actor=actor)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except httpx.HTTPStatusError:
        raise HTTPException(status_code=400,
                            detail="No se pudo invitar (¿el email ya existe?).")


@router.patch("/usuarios/{user_id}/rol")
def usuarios_cambiar_rol(user_id: str, body: RolIn,
                         alm: Almacen = Depends(get_almacen),
                         actor=Depends(requiere_rol("admin"))):
    try:
        return usuarios_svc.cambiar_rol(alm, actor, user_id, body.rol)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.patch("/usuarios/{user_id}/estado")
def usuarios_cambiar_estado(user_id: str, body: EstadoIn,
                            alm: Almacen = Depends(get_almacen),
                            actor=Depends(requiere_rol("admin"))):
    try:
        return usuarios_svc.cambiar_estado(alm, actor, user_id, body.estado)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


# ---- carpetas ----
@router.get("/carpetas")
def listar_carpetas(alm: Almacen = Depends(get_almacen),
                    _: object = Depends(requiere_rol("consulta"))):
    return carpetas_svc.listar_arbol(alm)


@router.post("/carpetas")
def crear_carpeta(body: CarpetaIn, alm: Almacen = Depends(get_almacen),
                  actor=Depends(requiere_rol("consulta"))):
    try:
        return carpetas_svc.crear_carpeta(alm, body.nombre, body.parent_id, actor=actor)
    except CarpetaInvalida as e:
        code = 409 if "Ya existe" in str(e) else 400
        raise HTTPException(status_code=code, detail=str(e))


@router.patch("/carpetas/{carpeta_id}")
def editar_carpeta(carpeta_id: int, body: CarpetaPatchIn,
                   alm: Almacen = Depends(get_almacen),
                   actor=Depends(requiere_rol("editor"))):
    try:
        if body.mover:
            return carpetas_svc.mover_carpeta(alm, carpeta_id, body.parent_id, actor=actor)
        if body.nombre is not None:
            return carpetas_svc.renombrar_carpeta(alm, carpeta_id, body.nombre, actor=actor)
        raise HTTPException(status_code=400, detail="Nada que actualizar.")
    except CarpetaInvalida as e:
        code = 409 if "Ya existe" in str(e) else 400
        raise HTTPException(status_code=code, detail=str(e))


@router.delete("/carpetas/{carpeta_id}")
def borrar_carpeta(carpeta_id: int, alm: Almacen = Depends(get_almacen),
                   actor=Depends(requiere_rol("editor"))):
    try:
        if not carpetas_svc.eliminar_carpeta(alm, carpeta_id, actor=actor):
            raise HTTPException(status_code=404, detail="Carpeta no encontrada.")
    except CarpetaNoVacia:
        raise HTTPException(status_code=409, detail="La carpeta no está vacía.")
    return {"eliminada": carpeta_id}


@router.post("/corridas/{cid}/mover")
def mover_corrida(cid: int, body: MoverCorridaIn, alm: Almacen = Depends(get_almacen),
                  actor=Depends(requiere_rol("editor"))):
    try:
        if not carpetas_svc.mover_corrida(alm, cid, body.carpeta_id, actor=actor):
            raise HTTPException(status_code=404, detail="Corrida no encontrada.")
    except CarpetaInvalida as e:
        raise HTTPException(status_code=400, detail=str(e))
    except svc.ArmadoDuplicado as e:
        # El mensaje de la excepción es el de crear una corrida ("te llevamos a esa");
        # moviendo, lo que hay que decir es por qué el destino está ocupado.
        raise HTTPException(
            status_code=409,
            detail={"mensaje": f"En la carpeta destino ya hay un armado en curso de "
                               f"«{e.archivo}» (corrida {e.corrida_id}). Esperá a que "
                               f"termine antes de mover esta.",
                    "corrida_id": e.corrida_id})
    return _json(svc.vista_corrida(alm, cid))


# ---- transporte por proyecto ----
@router.get("/carpetas/{carpeta_id}/transporte")
def ver_transporte(carpeta_id: int, alm: Almacen = Depends(get_almacen),
                   _: object = Depends(requiere_rol("consulta"))):
    try:
        return transporte_svc.ver(alm, carpeta_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.put("/carpetas/{carpeta_id}/transporte")
def guardar_transporte(carpeta_id: int, body: TransporteParamsIn,
                       alm: Almacen = Depends(get_almacen),
                       actor=Depends(requiere_rol("editor"))):
    try:
        return transporte_svc.guardar(alm, carpeta_id, body.model_dump(), actor=actor)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/transporte/componentes")
def listar_componentes_transporte(alm: Almacen = Depends(get_almacen),
                                  _: object = Depends(requiere_rol("consulta"))):
    return transporte_svc.listar_componentes(alm)


@router.put("/transporte/componentes")
def clasificar_transporte(body: ClasificarIn, alm: Almacen = Depends(get_almacen),
                          actor=Depends(requiere_rol("editor"))):
    try:
        return transporte_svc.clasificar(
            alm, [f.model_dump() for f in body.filas], actor=actor)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


# ---- ajustes puntuales por proyecto ----
@router.get("/carpetas/{carpeta_id}/ajustes")
def listar_ajustes(carpeta_id: int, alm: Almacen = Depends(get_almacen),
                   _: object = Depends(requiere_rol("consulta"))):
    try:
        return ajustes_svc.listar(alm, carpeta_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/carpetas/{carpeta_id}/ajustes")
def crear_ajuste(carpeta_id: int, body: AjusteProyectoIn,
                 alm: Almacen = Depends(get_almacen),
                 actor=Depends(requiere_rol("editor"))):
    try:
        return ajustes_svc.crear(alm, carpeta_id, body.model_dump(), actor=actor)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/carpetas/{carpeta_id}/ajustes/{ajuste_id}")
def borrar_ajuste(carpeta_id: int, ajuste_id: int,
                  alm: Almacen = Depends(get_almacen),
                  actor=Depends(requiere_rol("editor"))):
    if not ajustes_svc.borrar(alm, carpeta_id, ajuste_id, actor=actor):
        raise HTTPException(status_code=404, detail="Ajuste no encontrado.")
    return {"ok": True}
