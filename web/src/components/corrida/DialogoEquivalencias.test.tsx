import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, within } from "@testing-library/react";
import DialogoEquivalencias from "./DialogoEquivalencias";
import type { PreviaEquivalencias, RenglonEquivalencia } from "@/lib/tipos";

vi.mock("@/components/corrida/BuscadorApu", () => ({
  default: ({ onElegir }: { onElegir: (a: unknown) => void }) => (
    <button onClick={() => onElegir({ codigo: "9999", nombre: "APU A MANO", unidad: "M3",
      turno: "DIURNO" })}>stub-elegir</button>),
}));

vi.mock("@/components/corrida/ComparacionInsumos", () => ({
  default: (p: { itemPago: string; apuCodigo: string | null; turno: string }) => (
    <div>stub-comparacion {p.itemPago} {String(p.apuCodigo)} {p.turno}</div>),
}));

function renglon(over: Partial<RenglonEquivalencia> = {}): RenglonEquivalencia {
  return {
    item_pago: "320.1.1", descripcion: "SUBBASE GRANULAR CLASE A", unidad: "m3",
    capitulo_codigo: "3", capitulo_nombre: "PAVIMENTOS",
    subcapitulo_codigo: "", subcapitulo_nombre: "", seqs: [0, 1],
    estado: "propuesta", guardada: null, anterior: null,
    candidatos: [{ apu_codigo: "4556", apu_nombre: "SUBBASE GRANULAR CLASE A SBG_A",
                   unidad: "M3", turno: "DIURNO", puntaje: 0.44,
                   por_que: "nombre 0,35 · insumos 2 de 6 · unidad igual",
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
    expect(screen.getByText(/insumos 2 de 6/)).toBeTruthy();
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

  it("sin_equivalente muestra «— sin equivalente» y no se puede confirmar", () => {
    montar(previa([renglon({ estado: "sin_equivalente" })]));
    expect(screen.getByText("— sin equivalente")).toBeTruthy();
    expect((screen.getByRole("button", { name: "Confirmar 320.1.1" }) as HTMLButtonElement)
      .disabled).toBe(true);
  });

  describe("nueva previa tras confirmar otro renglón", () => {
    const dos = () => [renglon(), renglon({ item_pago: "330.1.1" })];
    function remontar(onConfirmar = vi.fn()) {
      const el = (p: PreviaEquivalencias) => (
        <DialogoEquivalencias abierto previa={p} puedeEditar confirmando={false}
          onConfirmar={onConfirmar} onCerrar={vi.fn()} />);
      const r = render(el(previa(dos())));
      return { r, el, onConfirmar };
    }

    it("conserva el APU elegido a mano en un renglón que no cambió", () => {
      const { r, el, onConfirmar } = remontar();
      fireEvent.click(screen.getByRole("button", { name: "Cambiar 320.1.1" }));
      fireEvent.click(screen.getByText("stub-elegir"));
      r.rerender(el(previa([renglon(), renglon({ item_pago: "330.1.1", estado: "guardada",
        guardada: { apu_codigo: "4556", apu_nombre: "X", sin_equivalente: false,
          descripcion: "SUBBASE GRANULAR CLASE A", unidad: "m3",
          confirmado_por: "a", confirmado_en: "2026-12-10T10:00:00" } })])));
      fireEvent.click(screen.getByRole("button", { name: "Confirmar 320.1.1" }));
      expect(onConfirmar.mock.calls[0][0][0].apu_codigo).toBe("9999");
    });

    it("conserva la marca de un renglón que no cambió", () => {
      const { r, el } = remontar();
      fireEvent.click(screen.getByLabelText("Marcar 320.1.1"));
      fireEvent.click(screen.getByLabelText("Marcar 330.1.1"));
      r.rerender(el(previa([renglon(), renglon({ item_pago: "330.1.1", estado: "guardada",
        guardada: { apu_codigo: "4556", apu_nombre: "X", sin_equivalente: false,
          descripcion: "SUBBASE GRANULAR CLASE A", unidad: "m3",
          confirmado_por: "a", confirmado_en: "2026-12-10T10:00:00" } })])));
      expect((screen.getByLabelText("Marcar 320.1.1") as HTMLInputElement).checked).toBe(true);
      expect((screen.getByLabelText("Marcar 330.1.1") as HTMLInputElement).checked).toBe(false);
    });
  });

  it("desplegar un renglón compara con el APU elegido, también uno a mano", () => {
    montar(previa([renglon()]));
    expect(screen.queryByText(/stub-comparacion/)).toBeNull();
    const ver = screen.getByRole("button", { name: "Ver insumos 320.1.1" });
    expect(ver.getAttribute("aria-expanded")).toBe("false");
    fireEvent.click(ver);
    expect(ver.getAttribute("aria-expanded")).toBe("true");
    expect(screen.getByText("stub-comparacion 320.1.1 4556 DIURNO")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Cambiar 320.1.1" }));
    fireEvent.click(screen.getByText("stub-elegir"));
    expect(screen.getByText("stub-comparacion 320.1.1 9999 DIURNO")).toBeTruthy();
    fireEvent.click(ver);
    expect(screen.queryByText(/stub-comparacion/)).toBeNull();
  });

  it("se puede desplegar en solo lectura", () => {
    montar(previa([renglon()], false));
    fireEvent.click(screen.getByRole("button", { name: "Ver insumos 320.1.1" }));
    expect(screen.getByText(/stub-comparacion/)).toBeTruthy();
  });
});
