import { Fragment, useEffect, useRef, useState } from "react";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import BuscadorApu from "@/components/corrida/BuscadorApu";
import ComparacionInsumos from "@/components/corrida/ComparacionInsumos";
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
  // «sin equivalente» es una decisión de la persona: no se propone nada encima.
  if (r.estado === "sin_equivalente") return null;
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
  // Renglones desplegados: las dos composiciones lado a lado, para revisar antes de confirmar.
  const [desplegados, setDesplegados] = useState<Set<string>>(new Set());
  // Tras confirmar, la previa vuelve con estados nuevos: solo se recalculan (y se
  // desmarcan) los renglones cuyo estado cambió; lo elegido a mano en los demás queda.
  const previaAnterior = useRef(previa);
  useEffect(() => {
    const antes = new Map(previaAnterior.current.renglones.map((r) => [clave(r), r.estado]));
    previaAnterior.current = previa;
    const cambiados = new Set(previa.renglones
      .filter((r) => antes.get(clave(r)) !== r.estado).map(clave));
    setElegidos((prev) => new Map(previa.renglones.map((r) => {
      const k = clave(r);
      return [k, cambiados.has(k) || !prev.has(k) ? elegidoPorDefecto(r) : prev.get(k) ?? null];
    })));
    setMarcadas((prev) => new Set([...prev].filter((k) => !cambiados.has(k))));
  }, [previa]);

  const entrada = (r: RenglonEquivalencia, sinEquivalente = false): EquivalenciaIn => ({
    item_pago: r.item_pago, descripcion: r.descripcion, unidad: r.unidad,
    apu_codigo: sinEquivalente ? null : (elegidos.get(clave(r))?.apu_codigo ?? null),
    sin_equivalente: sinEquivalente,
  });

  function desplegar(k: string) {
    setDesplegados((prev) => {
      const s = new Set(prev);
      if (s.has(k)) s.delete(k); else s.add(k);
      return s;
    });
  }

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
                      <td className={`${td} font-mono whitespace-nowrap`}>
                        <button type="button" className="mr-1 text-muted-foreground hover:text-foreground"
                          aria-expanded={desplegados.has(k)}
                          aria-label={`Ver insumos ${r.item_pago}`}
                          title="Ver lo que incluye cada APU"
                          onClick={() => desplegar(k)}>
                          {desplegados.has(k) ? "▾" : "▸"}
                        </button>
                        {r.item_pago}
                      </td>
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
                          <span className="text-muted-foreground">
                            {r.estado === "sin_equivalente" ? "— sin equivalente" : "— sin propuesta"}
                          </span>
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
                    {desplegados.has(k) && (
                      <tr className="bg-muted/20">
                        <td colSpan={columnas} className="px-2">
                          <ComparacionInsumos corridaId={previa.corrida_id}
                            itemPago={r.item_pago} apuCodigo={el?.apu_codigo ?? null}
                            turno={el?.turno ?? ""} />
                        </td>
                      </tr>
                    )}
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
