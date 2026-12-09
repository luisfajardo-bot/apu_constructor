import { useEffect, useState } from "react";
import { getReferencia } from "@/api/corridas";
import { cop, pct } from "@/lib/moneda";
import type { ApuReferencia, ComponenteReferencia } from "@/lib/tipos";

type Campo = keyof ComponenteReferencia;

/** Las cuatro secciones del APU INVÍAS, con las columnas de cada grupo. */
const SECCIONES: { grupo: ComponenteReferencia["grupo"]; titulo: string;
                   columnas: [string, Campo][] }[] = [
  { grupo: "equipo", titulo: "Equipo",
    columnas: [["Tarifa/hora", "tarifa_hora"], ["Rendimiento", "rendimiento"]] },
  { grupo: "material", titulo: "Materiales",
    columnas: [["Unidad", "unidad"], ["Cantidad", "cantidad"], ["Precio", "precio"]] },
  { grupo: "transporte", titulo: "Transporte",
    columnas: [["Unidad", "unidad"], ["Cantidad", "cantidad"],
               ["Distancia", "distancia"], ["Tarifa", "tarifa"]] },
  { grupo: "mano_obra", titulo: "Mano de obra",
    columnas: [["Trabajadores", "trabajadores"], ["Jornal", "jornal"],
               ["Prestaciones", "prestaciones"], ["Jornal total", "jornal_total"],
               ["Rendimiento", "rendimiento"]] },
];

const DINERO = new Set<Campo>(["tarifa_hora", "precio", "tarifa", "jornal",
                               "jornal_total"]);

function valorCelda(campo: Campo, v: unknown): string {
  if (typeof v !== "number") return String(v ?? "");
  return DINERO.has(campo) ? cop(v) : v.toLocaleString("es-CO");
}

/** «APU INVÍAS» de una fila: el APU de la licitación para su ítem de pago, con los
 *  valores regionales de ESA licitación. Solo pinta: no compara contra lo nuestro (el
 *  contractual de la fila YA es el costo directo INVÍAS; el desglose insumo por insumo
 *  es de la Fase C). Se monta solo cuando la corrida tiene fuente y la fila tiene ítem
 *  de pago, así una corrida IDU o plana no hace peticiones fallidas. */
export default function PanelReferencia({ corridaId, seq }:
                                        { corridaId: number; seq: number }) {
  const [ref, setRef] = useState<ApuReferencia | "cargando" | "sin">("cargando");

  useEffect(() => {
    let vivo = true;
    setRef("cargando");
    getReferencia(corridaId, seq).then(
      (r) => { if (vivo) setRef(r); },
      () => { if (vivo) setRef("sin"); },
    );
    return () => { vivo = false; };
  }, [corridaId, seq]);

  if (ref === "cargando") {
    return <p className="mt-3 text-xs text-muted-foreground">Cargando APU INVÍAS…</p>;
  }
  if (ref === "sin") {
    return (
      <p className="mt-3 text-xs text-muted-foreground">Sin APU INVÍAS para esta fila.</p>
    );
  }
  return (
    <section className="mt-3 border-t pt-2" aria-label="APU INVÍAS">
      <h4 className="text-xs font-semibold">
        APU INVÍAS {ref.item} · {ref.descripcion} ({ref.unidad})
      </h4>
      {SECCIONES.map(({ grupo, titulo, columnas }) => {
        const filas = ref.componentes_ref.filter((c) => c.grupo === grupo);
        if (!filas.length) return null;
        return (
          <table key={grupo} className="mt-2 w-full border-collapse text-[11px]">
            <caption className="text-left font-medium">{titulo}</caption>
            <thead>
              <tr>
                <th scope="col" className="p-1 text-left">Descripción</th>
                {columnas.map(([t]) => (
                  <th key={t} scope="col" className="p-1 text-right">{t}</th>
                ))}
                <th scope="col" className="p-1 text-right">Valor</th>
              </tr>
            </thead>
            <tbody>
              {filas.map((c, i) => (
                <tr key={`${grupo}-${i}`} className="border-t">
                  <td className="p-1">{c.descripcion}</td>
                  {columnas.map(([t, campo]) => (
                    <td key={t} className="p-1 text-right tabular-nums">
                      {valorCelda(campo, c[campo])}
                    </td>
                  ))}
                  <td className="p-1 text-right tabular-nums">{cop(c.valor)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        );
      })}
      <p className="mt-2 text-[11px]">
        {`Costo directo ${cop(ref.costo_directo)} · AIU ${pct(ref.aiu.a)} / `
          + `${pct(ref.aiu.i)} / ${pct(ref.aiu.u)} · Precio ${cop(ref.precio_unitario)}`}
      </p>
    </section>
  );
}
