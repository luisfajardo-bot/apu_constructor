export const cop = (n: number) =>
  "$" + Math.round(n ?? 0).toLocaleString("es-CO");
export const pct = (x: number) => ((x ?? 0) * 100).toFixed(1) + "%";
/** « (con AIU 10 %)» para un capítulo o fila cuyo contractual ya trae AIU; "" si no.
 *  Espejo de `report.rotulo_con_aiu` del backend (`f"{pct * 100:g}"`). */
export const conAiu = (p?: number) =>
  p && p > 0 ? ` (con AIU ${+(p * 100).toFixed(4)} %)` : "";
