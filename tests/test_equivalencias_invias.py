"""Propuestas determinísticas ítem de pago INVÍAS -> APU nuestro."""
from apu_tool.dominio.equivalencias_invias import (
    ApuBiblioteca, IndiceBiblioteca, tokens, triple, unidad_norm,
)
from apu_tool.nucleo.models import LicitacionItem


def test_tokens_quita_vacias_y_cortas():
    assert tokens("Riego de liga con emulsión tipo CRR") == frozenset(
        {"RIEGO", "LIGA", "EMULSION", "CRR"})


def test_unidades_equivalentes():
    assert unidad_norm("ML") == unidad_norm("m") == unidad_norm("Mt") == "M"
    assert unidad_norm("UN") == unidad_norm("u") == unidad_norm("und") == "U"
    assert unidad_norm("m3") == unidad_norm("MT3") == "M3"
    assert unidad_norm("m2") == "M2"


def _li(**kw):
    base = dict(item="7", descripcion="Subbase granular clase A", unidad="m3",
                cantidad=1.0, precio_contractual=1.0, shift="DIURNO")
    return LicitacionItem(**{**base, **kw})


def test_triple():
    assert triple(_li(item_pago_original="320.1.1")) == (
        "320.1.1", "SUBBASE GRANULAR CLASE A", "M3")
    assert triple(_li()) is None


BIB = [
    ApuBiblioteca("4556", "DIURNO", "SUBBASE GRANULAR CLASE A (SBG_A) SUMINISTRO",
                  "M3", ("SUBBASE GRANULAR CLASE A", "AGUA", "VIBROCOMPACTADOR")),
    ApuBiblioteca("4489", "DIURNO", "SUBBASE GRANULAR CLASE B (SBG_B) SUMINISTRO",
                  "M3", ("SUBBASE GRANULAR CLASE B", "AGUA")),
    ApuBiblioteca("6507", "DIURNO", "VIDRIO TEMPLADO DE 10 MM", "M2", ("VIDRIO",)),
    ApuBiblioteca("4556", "NOCTURNO", "SUBBASE GRANULAR CLASE A (SBG_A) SUMINISTRO",
                  "M3", ("SUBBASE GRANULAR CLASE A",)),
]
COMPS = [
    {"grupo": "material", "nombre": "Material de subbase granular clase A",
     "unidad": "m3", "cantidad": 1.3},
    {"grupo": "material", "nombre": "Agua", "unidad": "m3", "cantidad": 0.05},
    {"grupo": "equipo", "nombre": "HERRAMIENTA MENOR (%MO)", "unidad": "%MO",
     "cantidad": 0.05},
]


def test_el_mejor_sale_primero_con_su_desglose():
    cands = IndiceBiblioteca(BIB).candidatos("SUBBASE GRANULAR CLASE A", "m3",
                                             COMPS, "DIURNO")
    assert [c["apu_codigo"] for c in cands] == ["4556", "4489"]   # sin vidrio
    top = cands[0]
    assert top["turno"] == "DIURNO" and top["unidad_igual"] is True
    assert "materiales 2 de 2" in top["por_que"] and "unidad igual" in top["por_que"]
    assert cands[0]["puntaje"] > cands[1]["puntaje"]


def test_solo_el_turno_pedido():
    cands = IndiceBiblioteca(BIB).candidatos("SUBBASE GRANULAR CLASE A", "m3",
                                             COMPS, "NOCTURNO")
    assert [(c["apu_codigo"], c["turno"]) for c in cands] == [("4556", "NOCTURNO")]


def test_sin_tokens_en_comun_no_hay_candidatos():
    assert IndiceBiblioteca(BIB).candidatos("CAPTAFAROS", "u", [], "DIURNO") == []


def test_unidad_distinta_se_marca():
    [c] = IndiceBiblioteca(BIB).candidatos("VIDRIO TEMPLADO", "m", [], "DIURNO")
    assert c["unidad_igual"] is False and "unidad distinta" in c["por_que"]


def test_la_poda_no_cambia_el_resultado():
    """El top con poda es el mismo que comparando contra todos."""
    bib = BIB + [ApuBiblioteca(str(9000 + i), "DIURNO", f"SUBBASE GRANULAR {i}",
                               "M3", ("AGUA",)) for i in range(40)]
    ind = IndiceBiblioteca(bib)
    podado = ind.candidatos("SUBBASE GRANULAR CLASE A", "m3", COMPS, "DIURNO", top=3)
    completo = ind.candidatos("SUBBASE GRANULAR CLASE A", "m3", COMPS, "DIURNO",
                              top=len(bib))[:3]
    assert podado == completo
