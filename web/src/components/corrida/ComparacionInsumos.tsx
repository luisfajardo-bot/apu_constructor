import { useEffect, useState } from "react";
import { getComparacionEquivalencia } from "@/api/corridas";
import type { ComparacionEquivalencia } from "@/lib/tipos";

interface Props {
  corridaId: number;
  itemPago: string;
  apuCodigo: string | null;       // null: sin APU elegido, solo el lado INVÍAS
  turno: string;
}

const GRUPO: Record<string, string> = {
  material: "Material", equipo: "Equipo", mano_obra: "Mano de obra",
  transporte: "Transporte",
};

const num = (n: number) => n.toLocaleString("es-CO", { maximumFractionDigits: 4 });

const th = "px-2 py-0.5 text-left font-semibold text-muted-foreground";
const td = "px-2 py-0.5 align-top";
const fila = (coincide: boolean) =>
  `border-t border-border ${coincide ? "bg-emerald-50 dark:bg-emerald-950/40" : ""}`;
const marca = (coincide: boolean) => (
  <td className={`${td} w-4 text-emerald-700`}>
    {coincide ? <span aria-label="casa con el otro lado">✓</span> : null}
  </td>
);

/** Lo que incluye el APU INVÍAS y lo que incluye el nuestro, lado a lado, con lo que
 *  casa marcado (la misma regla del puntaje). Sin precios: es para revisar qué trae
 *  cada uno antes de confirmar. */
export default function ComparacionInsumos({ corridaId, itemPago, apuCodigo, turno }: Props) {
  const [datos, setDatos] = useState<ComparacionEquivalencia | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let vivo = true;
    setDatos(null);
    setError(null);
    getComparacionEquivalencia(corridaId, itemPago, apuCodigo ?? "", turno || "DIURNO")
      .then((d) => { if (vivo) setDatos(d); })
      .catch((e: unknown) => {
        if (vivo) setError(e instanceof Error ? e.message : "No se pudieron cargar los insumos.");
      });
    return () => { vivo = false; };
  }, [corridaId, itemPago, apuCodigo, turno]);

  if (error) return <p className="px-2 py-1 text-xs text-destructive">{error}</p>;
  if (!datos) return <p className="px-2 py-1 text-xs text-muted-foreground">cargando insumos…</p>;

  return (
    <div className="space-y-1 py-1">
      <div className="grid grid-cols-2 gap-3">
        <table className="w-full text-xs">
          <caption className="px-2 text-left font-semibold">APU INVÍAS {itemPago}</caption>
          <thead>
            <tr>
              <th className={th}><span className="sr-only">Casa</span></th>
              <th className={th}>Grupo</th><th className={th}>Insumo</th>
              <th className={th}>Und</th><th className={`${th} text-right`}>Cantidad</th>
            </tr>
          </thead>
          <tbody>
            {datos.invias.length === 0 && (
              <tr><td colSpan={5} className={`${td} text-muted-foreground`}>
                El pliego no trae hoja de APU para este ítem.
              </td></tr>
            )}
            {datos.invias.map((c, i) => (
              <tr key={i} className={fila(c.coincide)}>
                {marca(c.coincide)}
                <td className={`${td} whitespace-nowrap text-muted-foreground`}>
                  {GRUPO[c.grupo] ?? c.grupo}
                </td>
                <td className={td}>{c.nombre}</td>
                <td className={`${td} whitespace-nowrap`}>{c.unidad}</td>
                <td className={`${td} text-right tabular-nums`}>{num(c.cantidad)}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <table className="w-full text-xs">
          <caption className="px-2 text-left font-semibold">
            {apuCodigo ? `APU ${apuCodigo}${datos.turno ? ` · ${datos.turno}` : ""}` : "Sin APU elegido"}
          </caption>
          <thead>
            <tr>
              <th className={th}><span className="sr-only">Casa</span></th>
              <th className={th}>Código</th><th className={th}>Insumo</th>
              <th className={th}>Und</th><th className={`${th} text-right`}>Rendimiento</th>
            </tr>
          </thead>
          <tbody>
            {apuCodigo && !datos.turno && (
              <tr><td colSpan={5} className={`${td} text-muted-foreground`}>
                El APU ya no existe en la biblioteca.
              </td></tr>
            )}
            {datos.apu.map((c, j) => (
              <tr key={j} className={fila(c.coincide)}>
                {marca(c.coincide)}
                <td className={`${td} font-mono whitespace-nowrap text-muted-foreground`}>{c.codigo}</td>
                <td className={td}>{c.nombre}</td>
                <td className={`${td} whitespace-nowrap`}>{c.unidad}</td>
                <td className={`${td} text-right tabular-nums`}>{num(c.rendimiento)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="px-2 text-[11px] text-muted-foreground">
        ✓ casa con un insumo del otro lado. Solo se comparan materiales y equipos (un
        equipo, por su tipo); la mano de obra y el transporte se revisan a ojo.
      </p>
    </div>
  );
}
