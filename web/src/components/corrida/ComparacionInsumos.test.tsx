import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import ComparacionInsumos from "./ComparacionInsumos";
import { getComparacionEquivalencia } from "@/api/corridas";

vi.mock("@/api/corridas", () => ({ getComparacionEquivalencia: vi.fn() }));

const DATOS = {
  item_pago: "320.1.1", apu_codigo: "4161", turno: "DIURNO",
  invias: [
    { grupo: "equipo", nombre: "Motoniveladora potencia 215 HP", unidad: "HR",
      cantidad: 0.0305287, coincide: true },
    { grupo: "mano_obra", nombre: "Obrero", unidad: "JR", cantidad: 0.0076, coincide: false },
  ],
  apu: [
    { codigo: "6013", nombre: "MOTONIVELADORA - MASA DE 16 A 18 TONELADAS", unidad: "HR",
      rendimiento: 0.03, coincide: true },
    { codigo: "INT3", nombre: "PEAJE", unidad: "GLB", rendimiento: 1, coincide: false },
  ],
};

describe("ComparacionInsumos", () => {
  it("pinta los dos lados y marca lo que casa", async () => {
    vi.mocked(getComparacionEquivalencia).mockResolvedValue(DATOS);
    render(<ComparacionInsumos corridaId={7} itemPago="320.1.1" apuCodigo="4161"
      turno="DIURNO" />);
    expect(await screen.findByText("Motoniveladora potencia 215 HP")).toBeTruthy();
    expect(getComparacionEquivalencia).toHaveBeenCalledWith(7, "320.1.1", "4161", "DIURNO");
    expect(screen.getByText("APU 4161 · DIURNO")).toBeTruthy();
    expect(screen.getByText("Mano de obra")).toBeTruthy();
    expect(screen.getByText("0,0305")).toBeTruthy();       // 4 decimales, coma
    expect(screen.getAllByLabelText("casa con el otro lado")).toHaveLength(2);
    expect(screen.getByText("PEAJE")).toBeTruthy();
  });

  it("avisa si el APU ya no existe o el pliego no trae hoja", async () => {
    vi.mocked(getComparacionEquivalencia).mockResolvedValue(
      { ...DATOS, turno: null, invias: [], apu: [] });
    render(<ComparacionInsumos corridaId={7} itemPago="1" apuCodigo="X" turno="" />);
    expect(await screen.findByText(/ya no existe/)).toBeTruthy();
    expect(screen.getByText(/no trae hoja de APU/)).toBeTruthy();
    expect(getComparacionEquivalencia).toHaveBeenLastCalledWith(7, "1", "X", "DIURNO");
  });
});
