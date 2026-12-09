import { describe, expect, it, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import PanelReferencia from "@/components/corrida/PanelReferencia";

const getReferencia = vi.fn();
let falla = false;
vi.mock("@/api/corridas", () => ({
  // Función plana: en vitest 4 un vi.fn que rechaza/lanza marca el test como fallado
  // aunque el componente atrape el error.
  getReferencia: (...a: unknown[]) =>
    falla ? Promise.reject(new Error("404")) : Promise.resolve(getReferencia(...a)),
}));

const REF = {
  item: "232.1.1", descripcion: "MEZCLA DENSA EN CALIENTE MDC-19", unidad: "M3",
  grupo_ajuste: "GRUPO 3", costo_directo: 9077.99, aiu: { a: 0.2, i: 0.05, u: 0.05 },
  precio_unitario: 11801,
  componentes_ref: [
    { grupo: "equipo", descripcion: "VIBROCOMPACTADOR", codigo_insumo: "",
      tarifa_hora: 120000, rendimiento: 0.01, valor: 1200, es_porcentaje_mo: false },
    { grupo: "material", descripcion: "MATERIAL DE SUBBASE", codigo_insumo: "",
      unidad: "M3", cantidad: 1.2, precio: 50000, valor: 60000 },
  ],
};

describe("PanelReferencia", () => {
  beforeEach(() => { getReferencia.mockReset(); falla = false; });

  it("pinta las secciones, el costo directo, el AIU y el precio", async () => {
    getReferencia.mockResolvedValue(REF);
    render(<PanelReferencia corridaId={7} seq={1} />);
    expect(await screen.findByText("VIBROCOMPACTADOR")).toBeTruthy();
    expect(getReferencia).toHaveBeenCalledWith(7, 1);
    expect(screen.getByRole("table", { name: "Equipo" })).toBeTruthy();
    expect(screen.getByRole("table", { name: "Materiales" })).toBeTruthy();
    expect(screen.queryByRole("table", { name: "Mano de obra" })).toBeNull();
    expect(screen.getByText("$120.000")).toBeTruthy();
    expect(screen.getByText(
      "Costo directo $9.078 · AIU 20.0% / 5.0% / 5.0% · Precio $11.801")).toBeTruthy();
  });

  it("sin referencia lo dice en vez de quedarse cargando", async () => {
    falla = true;
    render(<PanelReferencia corridaId={7} seq={0} />);
    expect(await screen.findByText("Sin APU INVÍAS para esta fila.")).toBeTruthy();
  });
});
