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
