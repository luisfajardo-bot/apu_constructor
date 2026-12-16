import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/api/client", () => ({
  authHeader: vi.fn(), apiGet: vi.fn(), apiPost: vi.fn(), apiDelete: vi.fn(),
  descargarArchivo: vi.fn(),
}));

import { apiGet, apiPost } from "@/api/client";
import { confirmarEquivalencias, getEquivalencias } from "@/api/corridas";

describe("api equivalencias", () => {
  beforeEach(() => {
    vi.mocked(apiGet).mockResolvedValue({} as never);
    vi.mocked(apiPost).mockResolvedValue({} as never);
  });

  it("pide la previa y confirma con el cuerpo esperado", async () => {
    await getEquivalencias(7);
    expect(apiGet).toHaveBeenCalledWith("/corridas/7/equivalencias-invias");
    const eq = { item_pago: "320.1.1", descripcion: "SBG A", unidad: "m3",
                 apu_codigo: "4556", sin_equivalente: false };
    await confirmarEquivalencias(7, [eq], true);
    expect(apiPost).toHaveBeenCalledWith("/corridas/7/equivalencias-invias/apu",
                                         { equivalencias: [eq], masivo: true });
  });
});
