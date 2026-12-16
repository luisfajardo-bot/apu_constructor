// Tipos de dominio — shapes exactos que devuelve el backend

// La lista 1 es SIEMPRE 'Principal' (el catálogo). Gemelo de config.LISTA_PRINCIPAL_ID.
export const LISTA_PRINCIPAL_ID = 1;

export interface ListaPrecios {
  id: number;
  nombre: string;
  creada_en: string;
}

/** Respuesta de crear una corrida: se ENCOLÓ, no se armó. Armar 1900 líneas lleva
 *  horas y la petición vuelve en el acto; el progreso sale del poll de la corrida. */
export interface CorridaEncolada {
  id: number;
  total: number;
  estado: string;
}

/** Cómo va el armado que corre en el servidor. `null` cuando la corrida ya terminó
 *  de armarse: un progreso al 100 % que no se apaga es peor que nada. */
export interface ProgresoArmado {
  hechos: number;
  total: number;
  /** 0 = le toca ahora (o ya está armándose); > 0 = está esperando su turno. */
  posicion_en_cola: number;
  intentos: number;
  /** Motivo por el que se rindió. Puede traer pegada la cola técnica del error real. */
  ultimo_error: string | null;
}

export interface Totales {
  contractual: number;
  costo: number;
  margen: number;
  margen_pct: number;
  n_items: number;
  n_revision: number;
}

// ─── Revisión con IA ────────────────────────────────────────────────────────

export type DictamenIA = "ok" | "dudoso" | "cambiar" | "sin_apu";

export interface VeredictoIA {
  seq: number;
  dictamen: DictamenIA;
  apu_sugerido: string | null;
  turno_sugerido: string | null;
  confianza: number; // 0..1
  justificacion: string;
  // barrido = triaje sin objeción (nunca miró la composición completa);
  // profundo = la IA sí vio la composición del asignado y de cada candidato.
  nivel: "barrido" | "profundo";
}

/** Progreso del stream de revisión. 'started' llega una vez con el total de filas;
 *  'barriendo' llega una vez POR LOTE del barrido (así el stream no se queda mudo
 *  en corridas grandes, donde el triaje son varias llamadas seguidas a la IA);
 *  'barrido' llega una vez, al terminar el triaje completo. */
export type ProgresoRevision =
  // `lotes` viaja en el mismo 'started' (el backend lo calcula ANTES del primer
  // yield justo para esto): así el triaje se puede pintar "0 de N" desde el
  // arranque y no como un indeterminado de varios minutos. Opcional porque el
  // dato es del contador, no del contrato mínimo del evento.
  | { evento: "started"; total: number; lotes?: number }
  | { evento: "barriendo"; lote: number; lotes: number }
  | { evento: "barrido"; revisar: number; sin_respuesta: number[] };

/** Resumen final ('done') de la revisión: conteo de filas por dictamen más las
 *  que quedaron sin veredicto porque el barrido no las contestó. */
export interface ResumenRevision {
  total: number;
  ok: number;
  dudoso: number;
  cambiar: number;
  sin_apu: number;
  sin_veredicto: number;
}

/** Un componente propuesto, con todo lo que lo explica. Espejo del contrato de
 *  `apu_tool/dominio/composicion.py`. Ningún campo es monetario, a propósito. */
export interface ComponentePropuesto {
  codigo: string;
  tipo: "insumo" | "apu";
  funcion: string;              // "" = la IA no dijo un rol legible
  rendimiento: number;
  origen: string;
  referencias: { apu_codigo: string; turno: string }[];
  hipotesis: Record<string, unknown>;
  calculo: {
    operacion: string; numerador: number; denominador: number; resultado: number;
  } | null;
  justificacion: string;
  nivel_evidencia: "alto" | "medio" | "bajo";
  ref_shift: string;
  /** Nombre del insumo en el catálogo: un código puede ser de dos insumos. Ausente
   *  o "" en las versiones viejas del expediente. */
  nombre?: string;
}

export interface Hallazgo {
  codigo: string;
  mensaje: string;
  componente: string;           // "" = hallazgo del conjunto, no de una fila
}

export interface ValidacionComposicion {
  valido: boolean;
  errores: Hallazgo[];
  advertencias: Hallazgo[];
  metricas: { superadas: number; totales: number };
}

/** El nivel lo calcula la plataforma. `incertidumbre_declarada` (lo que el modelo
 *  dice de sí mismo) va aparte y NO influye: se muestra rotulada como dato suyo. */
export type NivelConfianza = "alta" | "media" | "baja" | "insuficiente";

export interface MotivoConfianza {
  senal: string;
  /** `detalle` y no `valor`: "valor" está en la denylist de privacidad del backend
   *  (por valor_unitario / valor_total) y el guardián mira nombres de clave. */
  detalle: string;
  aporte: number;
}

export type EstadoComposicion =
  | "generando" | "propuesta" | "editada" | "aprobada" | "rechazada" | "error";

export interface ComposicionVersion {
  corrida_id: number;
  seq: number;
  version: number;
  estado: EstadoComposicion;
  actividad: {
    item: string; descripcion: string; unidad: string; cantidad: number;
    shift: string;
    /** Código IDU que manda el presupuesto. Si la línea quedó sin APU es porque ese
     *  código no existe en la biblioteca, así que es el que debería llevar el APU
     *  nuevo. Opcional: los expedientes creados antes de este cambio no lo traen. */
    codigo_sugerido?: string;
  };
  ficha: null;                  // fase 2
  propuesta: {
    componentes: ComponentePropuesto[];
    supuestos: { campo: string; supuesto: string; impacto: string }[];
    incertidumbre_declarada: number;
    justificacion: string;
  } | null;
  validacion: ValidacionComposicion | null;
  confianza: NivelConfianza | null;
  confianza_motivos: MotivoConfianza[] | null;
  antecedentes: {
    codigos_permitidos: string[];
    apus_referencia: { codigo: string; turno: string }[];
  } | null;
  modelo: string | null;
  prompt_version: string | null;
  apu_codigo: string | null;
  apu_turno: string | null;
  autor: string | null;
  creada_en: string;
  motivo: string | null;
}

/** Una de las filas de un código compartido. Sin precio a propósito. */
export interface OpcionInsumo {
  nombre: string;
  unidad: string;
  oculto: boolean;
}

export interface EntradaCatalogo {
  nombre: string;          // "" si el código es compartido y el nombre no dice cuál
  unidad: string;
  grupo: string;
  /** Solo si el código es de dos o más insumos: para que el ingeniero escoja. */
  opciones?: OpcionInsumo[];
}

export interface VistaComposicion {
  vigente: ComposicionVersion | null;
  historial: ComposicionVersion[];
  /** Nombre y unidad de cada código de la propuesta vigente. Viene de la respuesta
   *  y no de la fila persistida: la propuesta guarda lo que dijo el modelo (solo el
   *  código) y el nombre se lee fresco del catálogo. Un código que no está en el
   *  catálogo NO aparece acá — y eso es correcto, el validador ya emitió
   *  CODIGO_INEXISTENTE y el usuario tiene que verlo. */
  catalogo: Record<string, EntradaCatalogo>;
  /** Modo de la corrida al momento de cargar el expediente. `congelada` = foto
   *  inmutable: la mesa se apaga entera. Es una foto, no un estado en vivo — si la
   *  congelan con la mesa abierta, el 409 de la primera escritura sigue siendo la
   *  red (cubrir eso pedía un poll, que este repo no hace). */
  corrida_modo: "activa" | "congelada";
  /** Esta línea tiene un costo puesto a mano (igualado al contractual, ver
   *  "Costo puesto a mano" en CLAUDE.md). Aprobar un APU lo reemplaza por el costo
   *  calculado — `actualizar_eleccion` lo borra solo — así que la mesa avisa antes
   *  de que desaparezca en silencio. Mismo criterio que `seqs_sin_apu`: > 0, no
   *  `!= null`. */
  costo_a_mano: boolean;
  /** ¿Hay ANTHROPIC_API_KEY en el servidor? Apaga el panel del agente antes del
   *  primer mensaje. Opcional: los expedientes de tests viejos no lo traen. */
  ia_disponible?: boolean;
}

/** Un mensaje del chat con el agente. El historial vive en el navegador (el chat es
 *  efímero); el servidor lo revisa entero contra montos antes de mandarlo a la IA. */
export interface MensajeChat {
  rol: "usuario" | "agente";
  texto: string;
}

/** Respuesta del chat de consulta. `crudo` lleva MARCADORES ({{costo:corrida:12}}) y
 *  es lo ÚNICO que vuelve como historial: la IA nunca ve cifras. `texto` trae las
 *  cifras que puso el servidor y solo se muestra. */
export interface RespuestaConsulta {
  texto: string;
  crudo: string;
  modelo: string;
  prompt_version: string;
}

export type OpCambioAgente = "agregar" | "modificar" | "quitar";

/** Un cambio propuesto por el agente. `componente` es null solo en `quitar`. */
export interface CambioAgente {
  op: OpCambioAgente;
  codigo: string;
  componente: ComponentePropuesto | null;
}

/** El evento `respuesta` del chat. `descartados` son cambios que la plataforma no
 *  dejó pasar (código inexistente u oculto): se muestran, nunca se pierden callados. */
export interface RespuestaAgente {
  texto: string;
  cambios: CambioAgente[];
  descartados: { codigo: string; motivo: string }[];
  catalogo: Record<string, EntradaCatalogo>;
  modelo: string;
  prompt_version: string;
}

/** Un APU distinto por fila para aplicar sugerencias de la IA en un solo recosteo. */
export interface AsignacionIA {
  seq: number;
  apu_codigo: string;
  shift?: string;
}

export interface ItemCuadro {
  seq: number;
  item: string;
  descripcion: string;
  unidad: string;
  cantidad: number;
  apu_codigo: string;
  apu_nombre: string;
  status: string;
  confianza: number;
  precio_contractual: number;
  costo_unitario: number;
  margen_unitario: number;
  margen_pct: number;
  contractual_total: number;
  costo_total: number;
  margen_total: number;
  /** El costo lo puso una persona (igualado al contractual), no lo calculó el motor. */
  costo_manual: boolean;
  // Veredicto de la última revisión con IA, o null si esta fila no se revisó.
  revision: VeredictoIA | null;
  // --- ruta IDU: vacíos/0 en una corrida plana, y ahí la columna no se muestra ---
  /** "2" — la referencia estable del capítulo, no su nombre. */
  capitulo_codigo: string;
  capitulo_nombre: string;
  /** El ítem de pago tal como venía en el Formulario 1 ("2,001-N"). */
  item_pago_original: string;
  /** Valor unitario básico SIN AIU. En una corrida IDU nueva (lector idu-f1/2) es igual a
   *  `precio_contractual`; en una vieja (idu-f1/1), `precio_contractual` es el CON AIU. */
  precio_contractual_sin_aiu: number;
  contractual_total_sin_aiu: number;
  // --- INVÍAS: opcionales (los fixtures de pruebas no los traen) ---
  /** "2.1"; vacío en IDU/plana o antes del primer subtítulo del capítulo. */
  subcapitulo_codigo?: string;
  subcapitulo_nombre?: string;
  /** INVÍAS: el pliego no trae APU de esta actividad (se pinta «GLOBAL»). */
  sin_apu_pliego?: boolean;
}

/** Una línea tal como la leyó el Excel, antes de armarse. */
export interface LineaPreview {
  item: string;
  descripcion: string;
  unidad: string;
  cantidad: number;
  precio_contractual: number;
  shift: string;
  /** Presente solo en `duplicadas`: el seq de la línea que ya está en la corrida. */
  seq_existente?: number;
}

export interface PreviewLineas {
  total: number;
  nuevas: LineaPreview[];
  duplicadas: LineaPreview[];
  modo: string;
  tope: number;
}

/** Línea cargada a mano. `shift` vacío = el turno por defecto de la corrida. */
export interface LineaNueva {
  descripcion: string;
  unidad?: string;
  cantidad?: number;
  precio_contractual?: number;
  shift?: string;
  item?: string;
}

export interface Candidato {
  apu_codigo: string;
  apu_nombre: string;
  score: number;
  motivo: string;
}

export interface LineaComposicion {
  insumo_codigo: string;
  insumo_nombre: string;
  unidad: string;
  rendimiento: number;
  precio_unitario: number;
  fuente_precio: string;
  costo: number;
  calidad_cruce: string;
  tipo?: string;
  ref_shift?: string;
}

export interface DetalleItem {
  seq: number;
  descripcion: string;
  apu_codigo: string;
  apu_turno: string;
  apu_nombre: string;
  /** Código IDU que pedía el presupuesto (ruta IDU); "" en una corrida plana. */
  codigo_sugerido: string;
  /** Unidad del ítem de licitación. */
  unidad: string;
  status: string;
  explicacion: string;
  candidatos: Candidato[];
  composicion: LineaComposicion[];
  costo_unitario: number;
  costo_manual: boolean;
}

export interface Insumo {
  id: number;
  codigo: string;
  nombre: string;
  unidad: string;
  grupo: string;
  precio: number;
  fuente: string;
  clasificacion: string;
  // true = no hay tarifa en la lista consultada. Distinto de un $0 genuino, que
  // la regla de negocio prohíbe y hay que seguir mostrando como $0.
  sin_precio: boolean;
  // Notas humanas de la fila (ver components/notas). Opcionales: otros endpoints
  // devuelven este tipo sin ellos.
  tiene_notas?: boolean;
  ultima_nota?: string;
}

export interface HistorialPrecio {
  precio: number;
  fuente: string;
  clasificacion: string;
  fecha: string;
  vigente: boolean;
}

export interface InsumoDetalle {
  insumo: Insumo;
  historial: HistorialPrecio[];
}

export interface CambioPreview {
  insumo_id: number;
  codigo: string;
  nombre: string;
  precio_actual: number;
  precio_nuevo: number;
  fuente_actual: string;
  fuente_nueva: string;
}

export interface Carpeta {
  id: number;
  nombre: string;
  parent_id: number | null;
}

export interface CarpetaNodo {
  id: number;
  nombre: string;
  parent_id: number | null;
  n_corridas: number;
  hijas: CarpetaNodo[];
}

export interface CorridaResumen {
  id: number;
  nombre: string;
  archivo: string;
  creada_en: string;
  estado: string;
  modo: string;
  n_items: number;
  n_revision: number;
  duracion_ms: number | null;
  contractual: number | null;
  costo: number | null;
  margen: number | null;
  margen_pct: number | null;
  carpeta_id: number | null;
  lista_precios_id: number | null;
  lista_nombre: string;
}

// Wrappers de respuesta

export interface StatusResponse {
  insumos: number;
  apus: number;
  ia: boolean;
}

export interface UsuarioEnLinea {
  email: string;
  nombre: string;
}

export interface PresenciaResponse {
  en_linea: UsuarioEnLinea[];
  menciones_sin_leer?: number | null;
}

export interface CorridaCreada {
  id: number;
  resumen: Totales;
}

export interface TransporteCorrida {
  km_botadero: number | null;
  km_mezclas: number | null;
  km_granulares: number | null;
  peaje_botadero_aplica: boolean | null;
  peaje_botadero_valor: number | null;
  peaje_mezclas_aplica: boolean | null;
  peaje_mezclas_valor: number | null;
  peaje_granulares_aplica: boolean | null;
  peaje_granulares_valor: number | null;
  ajustes: number;
}

export interface CorridaDetalle {
  id: number;
  nombre: string;
  archivo: string;
  estado: string;
  modo: string;
  items: ItemCuadro[];
  totales: Totales;
  duracion_ms: number | null;
  carpeta_id: number | null;
  // Con qué distancias se está costeando; null = sin proyecto/sin desviaciones.
  transporte: TransporteCorrida | null;
  lista_precios_id: number | null;
  lista_nombre: string;
  // Apaga el botón "Revisar con IA" cuando el servidor no tiene ANTHROPIC_API_KEY.
  ia_disponible: boolean;
  /** Solo con estado 'armando' o 'armado_detenido'; `null` si ya terminó de armarse. */
  armado: ProgresoArmado | null;
  /** Resumen por capítulo, ya sumado por el backend. `[]` si la corrida no tiene
   *  capítulos. El frontend NO suma dinero: solo pinta lo que llega. */
  capitulos: CapituloCorrida[];
  /** De dónde salió el presupuesto. `null` en corridas anteriores a la ruta IDU. */
  origen: OrigenCorrida | null;
  /** Solo en la respuesta de `igualarCostoAlContractual`. */
  igualadas?: number[];
  /** Seqs con contractual ≤ 0: no se tocan (regla "nada en $0"). */
  rechazadas?: number[];
  /** Solo en la respuesta de aplicar una re-búsqueda. */
  rebusqueda?: { aplicadas: number[]; salteadas: number[] };
  /** Solo al igualar por umbral: los seq pedidos que ya no eran candidatos (les
   *  asignaron un APU, o cambiaron, entre la previa y el aplicar). */
  salteadas?: number[];
  /** Solo en la respuesta de `quitarCostoManual`. */
  quitadas?: number[];
}

/** Una línea de la vista previa de "volver a buscar APU". El costo y el margen
 *  vienen calculados del backend: el frontend no suma plata. */
export interface PropuestaRebusqueda {
  seq: number;
  item: string;
  descripcion: string;
  unidad: string;
  cantidad: number;
  apu_actual: { codigo: string; nombre: string } | null;
  apu_propuesto: { codigo: string; nombre: string; turno: string };
  score: number;
  status: string;
  explicacion: string;
  precio_contractual: number;
  costo_unitario: number;
  margen_unitario: number;
  margen_pct: number;
  /** Si se marca sola en la previa. Lo decide el backend: hoy está en $0, salvo que
   *  tenga una composición a medias (ahí aplicar dejaría el borrador huérfano). */
  marcar_por_defecto: boolean;
  /** Esta fila tiene un expediente de composición sin aprobar ni rechazar. */
  composicion_pendiente: boolean;
}

export interface RebusquedaPrevia {
  corrida_id: number;
  escaneadas: number;
  propuestas: PropuestaRebusqueda[];
}

export interface ListaInsumos {
  items: Insumo[];
  total: number;
  limit: number;
  offset: number;
}

export interface CambiosAplicados {
  aplicados: number;
  errores: { insumo_id: number; error: string }[];
}

export interface ImportAmbiguo {
  codigo: string;
  candidatos: { id: number; nombre: string }[];
}

export interface ImportConflicto {
  codigo: string;
  nombre: string;
  turno?: string;   // solo en el import de APUs
  motivo: string;
  // Solo en los conflictos de CÓDIGO del import de insumos: el insumo contra el que se
  // ofrece actualizar, para poder aplicarlo igual desde el preview.
  campo?: "codigo" | "nombre";
  insumo_id?: number;
  nombre_actual?: string;
  precio_actual?: number;
  fuente_actual?: string;
  parecido?: number;
  // El precio que trae el archivo para esa fila. El backend arma la entrada con
  // `{**f, ...}`, así que los campos de la fila parseada viajan también.
  precio?: number;
  // Señal, NO decisión: los números del nombre del archivo y del de la base coinciden.
  // Se pinta como aviso en la fila; ninguna casilla viene marcada por el servidor.
  numeros_coinciden?: boolean;
  // `precio_actual` es 0.0 por el LEFT JOIN cuando no hay tarifa en la lista consultada.
  sin_precio_actual?: boolean;
}

export interface ImportInsumosUpsertPreview {
  crear: InsumoImportFila[];
  actualizar: CambioPreview[];
  ambigua: ImportAmbiguo[];
  no_encontrada: { codigo: string }[];
  invalida: InsumoImportFila[];
  conflicto?: ImportConflicto[];
  // Filas que una importación pública NO pisa por tener hoy un precio interno.
  protegida?: ImportProtegida[];
  // Cómo clasificó el backend la fuente declarada. Se pinta para que se vea que
  // "PRECIO IDU 2026" clasifica interno y por lo tanto NO protege nada.
  clasificacion_import?: "publico" | "interno";
}

export interface ImportProtegida {
  codigo: string;
  nombre: string;
  fuente_actual: string;
  precio_actual: number;
  precio_archivo: number | null;
}

export interface ImportUpsertResultado {
  creados: number;
  actualizados: number;
  protegidos?: number;
  // Filas que `preview_importar_insumos` descartó (ni precio en el archivo ni tarifa
  // en la lista destino): no se escriben y sin esto desaparecían sin contar en nada.
  invalidos?: number;
  errores: { codigo: string; error: string }[];
}

// ─── Autoría de la base — agregar insumos y APUs ───────────────────────────────

// Chequeo en vivo (mientras se escribe) del alta de insumo/APU: el mismo motivo
// que devolvería el 400 al guardar, la MISMA regla expuesta en dos formas.
export interface ConflictoAlta {
  campo: "codigo" | "nombre" | null;
  motivo: string | null;
}

export interface InsumoNuevo {
  codigo: string;
  nombre: string;
  unidad: string;
  grupo: string;
  precio: number;
  fuente: string;
  lista_id?: number | null;
}

export interface ComponenteNuevo {
  insumo_codigo: string;
  rendimiento: number;
  insumo_nombre?: string;
  unidad?: string;
  tipo?: string;
  ref_shift?: string;
}

export interface ApuNuevo {
  codigo: string;
  turno: string;
  nombre: string;
  unidad: string;
  grupo: string;
  componentes: ComponenteNuevo[];
  // Presente solo cuando el alta es una copia de otro APU: el backend hereda de
  // ahí el precio histórico de respaldo y las marcas de sub-APU.
  duplicado_de?: { codigo: string; turno: string };
}

export interface ApuEditar {
  nombre: string;
  unidad: string;
  grupo: string;
  componentes: ComponenteNuevo[];
}

export interface ApuResumen {
  codigo: string;
  turno: string;
  nombre: string;
  unidad: string;
  grupo: string;
  n_componentes: number;
  costo_unitario: number;
  // Notas humanas de la fila (ver components/notas). Opcionales: otros endpoints
  // devuelven este tipo sin ellos.
  tiene_notas?: boolean;
  ultima_nota?: string;
}

export interface ApuDetalle {
  codigo: string;
  turno: string;
  nombre: string;
  unidad: string;
  grupo: string;
  costo_unitario: number;
  composicion: LineaComposicion[];
  n_corridas?: number;
}

export interface ListaApus {
  items: ApuResumen[];
  total: number;
  limit: number;
  offset: number;
}

// Fila candidata a crear / ya existente en una importación de insumos.
// `motivo`: solo presente en filas de `invalida` cuando el backend puede explicar
// por qué (p.ej. sin precio en el archivo y sin tarifa previa en la lista destino);
// ausente cuando la fila es inválida por no traer código.
export interface InsumoImportFila {
  codigo: string;
  nombre: string;
  unidad: string;
  grupo: string;
  precio: number;
  fuente: string;
  motivo?: string;
}

export interface VinculoSubApu {
  apu_codigo: string;
  apu_turno: string;
  sub_codigo: string;
  sub_turno: string;
  sub_nombre: string;
  origen: "lote" | "biblioteca";
}

export interface ImportApusPreview {
  crear: ApuResumen[];
  ya_existe: ApuResumen[];
  conflicto?: ImportConflicto[];
  subapus: VinculoSubApu[];
}

export interface ImportResultado {
  creados: number;
  subapus_marcados?: number;
  errores: { codigo: string; turno?: string; error: string }[];
}

export type CategoriaTransporte = "botadero" | "mezclas" | "granulares";

export interface ParametrosTransporte {
  carpeta_id?: number;
  km_botadero: number | null;
  km_mezclas: number | null;
  km_granulares: number | null;
  /** Peaje POR CATEGORIA: cada caseta se paga o no, con su propio valor. */
  peaje_botadero_aplica: boolean | null;
  peaje_botadero_valor: number | null;
  peaje_mezclas_aplica: boolean | null;
  peaje_mezclas_valor: number | null;
  peaje_granulares_aplica: boolean | null;
  peaje_granulares_valor: number | null;
  actualizado_en?: string;
  actualizado_por?: string | null;
}

export interface FilaImpacto {
  apu_codigo: string;
  shift: string;
  insumo_codigo: string;
  insumo_nombre: string;
  unidad: string;
  rendimiento_actual: number;
  categoria: CategoriaTransporte | null;
  volumen: number | null;
  rendimiento_nuevo: number | null;
  quitado: boolean;
  origen: "biblioteca" | "distancia";
  sin_clasificar: boolean;
}

export interface VistaTransporte {
  // Qué proyecto (carpeta raíz) es dueño de estos parámetros. Entrando desde una
  // subcarpeta, el backend devuelve el padre: es lo que la pantalla debe nombrar.
  proyecto: { id: number; nombre: string };
  parametros: ParametrosTransporte;
  impacto: FilaImpacto[];
  sin_clasificar: number;
}

export interface FilaClasificacion {
  apu_codigo: string;
  shift: string;
  apu_nombre: string;
  insumo_codigo: string;
  insumo_nombre: string;
  unidad: string;
  rendimiento: number;
  categoria: CategoriaTransporte | null;
  categoria_sugerida: CategoriaTransporte | null;
  volumen: number;
  km_base: number;
  km_implicito: number | null;
}

export interface ListaClasificacion {
  items: FilaClasificacion[];
  total: number;
  categorias: CategoriaTransporte[];
  km_base_defecto: number;
}

export interface ClaseTransporteIn {
  apu_codigo: string;
  shift: string;
  insumo_codigo: string;
  insumo_nombre: string;
  categoria: CategoriaTransporte;
  volumen: number;
  km_base?: number | null;
}

export type AccionAjuste = "rendimiento" | "agregar" | "quitar" | "reemplazar";

export interface AjusteProyecto {
  id?: number;
  apu_codigo: string;
  shift: string;
  accion: AccionAjuste;
  insumo_codigo: string;
  insumo_nombre: string;
  unidad?: string;
  rendimiento?: number | null;
  insumo_nuevo_codigo?: string;
  insumo_nuevo_nombre?: string;
  tipo?: string;
  ref_shift?: string;
  nota?: string;
  creado_en?: string;
  creado_por?: string | null;
}

// ─── Ruta IDU (Formulario 1 de Presupuesto Oficial) ──────────────────────────

/** De dónde salió el presupuesto. Espejo de `EntidadOrigen` del backend: valor
 *  estable, no texto libre. IDU e INVÍAS tienen lector especializado; las demás usan
 *  el importador genérico a propósito.
 *
 *  `previa` es espejo de `entrada.requiere_confirmacion` del backend: esas entidades
 *  confirman la estructura antes de crear la corrida (y el servidor lo exige igual). */
export const ENTIDADES = [
  { valor: "NO_IDENTIFICADA", etiqueta: "No identificada", previa: false, ayuda: "" },
  { valor: "IDU", etiqueta: "IDU", previa: true,
    ayuda: "Se lee el Formulario 1 de Presupuesto Oficial y se confirma la estructura "
      + "antes de armar." },
  { valor: "METRO_BOGOTA", etiqueta: "Metro de Bogotá", previa: false, ayuda: "" },
  { valor: "INVIAS", etiqueta: "INVÍAS", previa: true,
    ayuda: "Se lee la hoja PO de la licitación con sus APUs y se confirma la estructura "
      + "antes de armar." },
  { valor: "OTRA_PUBLICA", etiqueta: "Otra entidad pública", previa: false, ayuda: "" },
  { valor: "PRIVADA", etiqueta: "Cliente privado", previa: false, ayuda: "" },
] as const;

export type Entidad = (typeof ENTIDADES)[number]["valor"];

/** ¿Esta entidad pasa por la previsualización antes de crear la corrida? */
export function requierePrevia(e: Entidad): boolean {
  return ENTIDADES.find((x) => x.valor === e)?.previa ?? false;
}

export interface AdvertenciaPresupuesto {
  tipo: string;
  /** Fila del Excel, 1-based. 0 = no aplica a una fila puntual. */
  fila: number;
  detalle: string;
}

export interface SubcapituloPrevia {
  codigo: string;
  nombre: string;
  actividades: number;
  contractual: number;
}

export interface CapituloPrevia {
  codigo: string;
  nombre: string;
  orden: number;
  fila_origen: number;
  actividades: number;
  /** Contractual SIN AIU: desde el lector idu-f1/2 es el único que hay. */
  contractual: number;
  /** INVÍAS: `[]` si el capítulo no tiene subtítulos. Ausente en respuestas viejas. */
  subcapitulos?: SubcapituloPrevia[];
}

/** Un renglón del Excel citado tal cual en la verificación (valores con AIU/IVA). */
export interface RenglonCierre {
  rotulo: string;
  valor: number;
}

/** INVÍAS: la línea básica de un capítulo contra la suma de sus actividades. */
export interface CapituloConciliado {
  codigo: string;
  nombre: string;
  basico: number | null;
  suma_po: number;
  posteriores: RenglonCierre[];
}

/** Lo que se detectó en el archivo, ANTES de crear nada. */
export interface PreviaPresupuesto {
  entidad: Entidad;
  formato: string;
  archivo: string;
  hoja: string;
  fila_encabezado: number;
  parser_version: string;
  capitulos: CapituloPrevia[];
  actividades: number;
  filas_ignoradas: number;
  totales: { contractual: number };
  /** Verificación contra el Excel. Ningún total con AIU: el contractual sin AIU, si
   *  los subtotales cuadraron y la diferencia en pesos si no. */
  conciliacion: {
    contractual?: number;
    diferencia?: number;
    subtotales_ok?: boolean;
    /** INVÍAS: líneas básicas por capítulo, subtotal de obras y cierre del Excel. */
    capitulos?: CapituloConciliado[];
    subtotal_obras?: number | null;
    cierre?: RenglonCierre[];
  };
  errores: string[];
  advertencias: AdvertenciaPresupuesto[];
  /** Hasta 50 advertencias que apuntan a una fila concreta. */
  filas_senaladas: AdvertenciaPresupuesto[];
  /** Lo decide el SERVIDOR. El botón solo obedece; `POST /corridas` lo revalida. */
  puede_aprobar: boolean;
  requiere_confirmacion: boolean;
  /** Cuántos APUs de referencia trae el archivo (INVÍAS). Solo el conteo. */
  referencias?: number;
}

/** Una fila del resumen por capítulo de una corrida ya armada. Lo calcula el backend
 *  (`dominio/report_categorizado.resumen_por_capitulo`): acá NO se suma dinero. */
export interface CapituloCorrida {
  codigo: string;
  nombre: string;
  orden: number;
  actividades: number;
  con_apu: number;
  sin_apu: number;
  contractual: number;
  contractual_sin_aiu: number;
  costo: number;
  diferencia: number;
  margen_pct: number;
  /** Actividades con costo válido / actividades totales. */
  cobertura: number;
  /** Lo mismo, pero ponderado por contractual: un capítulo puede estar al 95 % por
   *  conteo y a la mitad por plata si lo que falta son las actividades caras. */
  cobertura_valor: number;
  /** false = hay actividades sin costear; el margen NO es definitivo. */
  completo: boolean;
  /** INVÍAS: mismas métricas por subcapítulo; `[]` si el capítulo no tiene subtítulos. */
  subcapitulos?: SubcapituloCorrida[];
}

/** Un subcapítulo: las mismas métricas del capítulo, calculadas por el backend. */
export type SubcapituloCorrida = Omit<CapituloCorrida, "subcapitulos">;

/** Metadatos de importación de la corrida. */
export interface OrigenCorrida {
  entidad?: string;
  formato?: string;
  archivo?: string;
  hoja?: string;
  fila_encabezado?: number;
  parser_version?: string;
  importada_en?: string;
  confirmada_por?: string;
  capitulos?: number;
  actividades?: number;
  /** INVÍAS: fuente de la biblioteca de referencias de esta corrida (sin FK). */
  referencia_fuente_id?: number;
}

/** Un componente del APU de referencia del INVÍAS, con los campos de su grupo. */
export interface ComponenteReferencia {
  grupo: "equipo" | "material" | "transporte" | "mano_obra";
  descripcion: string;
  codigo_insumo: string;
  valor: number;
  tarifa_hora?: number;
  rendimiento?: number;
  es_porcentaje_mo?: boolean;
  unidad?: string;
  cantidad?: number;
  precio?: number;
  distancia?: number;
  tarifa?: number;
  trabajadores?: number;
  jornal?: number;
  prestaciones?: number;
  jornal_total?: number;
}

/** APU de referencia de la licitación INVÍAS para una fila (lleva dinero: pantalla). */
export interface ApuReferencia {
  item: string;
  descripcion: string;
  unidad: string;
  grupo_ajuste: string;
  costo_directo: number;
  aiu: { a: number; i: number; u: number };
  precio_unitario: number;
  componentes_ref: ComponenteReferencia[];
}


export interface DuenoNota {
  entidad: "insumo" | "apu";
  codigo: string;
  nombre: string;   // insumo: parte de la identidad
  turno: string;    // apu: parte de la identidad
}

export interface Nota {
  id: number;
  entidad: "insumo" | "apu";
  etiqueta: string;
  texto: string;
  autor_email: string;
  creada_en: string;
  editada_en: string | null;
  es_mia: boolean;
  puede_editar: boolean;
  puede_borrar: boolean;
  dueno: DuenoNota;
  menciones: MencionNota[];
  responde_a: number | null;
  borrada: boolean;
}

export interface MencionNota {
  user_id: string;
  nombre: string;
}

export interface Mencionable {
  user_id: string;
  nombre: string;
  email: string;
}

export interface Mencion {
  nota_id: number;
  etiqueta: string;
  autor_email: string;
  creada_en: string;
  texto: string;
  leida: boolean;
  dueno: DuenoNota;
}

export interface NotasPagina {
  items: Nota[];
  total: number;
  limit: number;
  offset: number;
}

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

/** Las dos composiciones lado a lado para revisar una equivalencia. Sin precios. */
export interface ComparacionEquivalencia {
  item_pago: string;
  apu_codigo: string;
  turno: string | null;                 // null: el APU no existe
  invias: { grupo: string; nombre: string; unidad: string; cantidad: number;
            coincide: boolean }[];
  apu: { codigo: string; nombre: string; unidad: string; rendimiento: number;
         coincide: boolean }[];
}
