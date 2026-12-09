"""Lector de la licitación INVÍAS (hoja PO + hojas de APU) con Excel sintéticos."""
import openpyxl

from apu_tool.dominio.presupuesto_invias import huella, leer_licitacion_invias
from tests.fixtures_invias import capitulos_base, escribir_licitacion


def _leer(tmp_path, **kw):
    return leer_licitacion_invias(escribir_licitacion(tmp_path / "l.xlsx", **kw))


def _por_item(lec):
    return {i.item: i for i in lec.items}


def test_lee_la_po_con_sus_cuatro_capitulos(tmp_path):
    lec = _leer(tmp_path)
    assert lec.errores == []
    assert lec.hoja == "PO"
    assert lec.fila_encabezado == 19
    assert lec.parser_version == "invias-po/1"
    assert [(c.codigo, c.nombre) for c in lec.capitulos] == [
        ("1", "MANTENIMIENTO RUTINARIO"), ("2", "MANTENIMIENTO PERIÓDICO"),
        ("3", "SEÑALIZACIÓN Y SEGURIDAD VIAL"), ("4", "REHABILITACIÓN")]
    assert [i.item for i in lec.items] == ["1", "2", "3", "4", "5"]
    assert all(i.shift == "DIURNO" and i.codigo_sugerido == "" for i in lec.items)
    assert _por_item(lec)["2"].categoria == "MANTENIMIENTO PERIÓDICO"


def test_el_contractual_es_el_costo_directo_redondeado_al_peso(tmp_path):
    items = _por_item(_leer(tmp_path))
    # 9077,99 -> 9078; 163334,6 -> 163335; 2351,5 -> 2352 (medio hacia arriba).
    assert [items[k].precio_contractual for k in "2345"] == [9078, 163335, 2352, 163335]
    assert all(items[k].precio_contractual_sin_aiu == items[k].precio_contractual
               for k in "2345")
    assert items["2"].item_pago_original == "232.1.1"


def test_el_contractual_total_de_la_corrida(tmp_path):
    # Antes 10.334.913.197 con el Rutinario CON AIU: baja (247377166 - 224888333) x 41.
    assert _leer(tmp_path).conciliacion["contractual"] == 9412871044


def test_rutinario_sin_hoja_entra_sin_su_aiu(tmp_path):
    lec = _leer(tmp_path)
    rut = _por_item(lec)["1"]
    # 247377166 / 1,10 = 224888332,73 -> 224888333 (al peso).
    assert rut.precio_contractual == 224888333
    assert rut.precio_contractual_sin_aiu == 224888333
    assert not hasattr(rut, "aiu_incluido_pct")
    assert rut.item_pago_original == ""
    assert [(a.tipo, a.fila) for a in lec.advertencias] == [("aiu_descontado", 20)]
    assert lec.advertencias[0].detalle == (
        "Consecutivo 1 (MANTENIMIENTO RUTINARIO): no tiene hoja de APU y su valor en "
        "el pliego incluye AIU 10 %. Entra sin AIU (valor ÷ 1,10); revísalo, no sale "
        "de un APU.")


def test_solo_el_rutinario_sin_hoja_es_sin_apu_pliego(tmp_path):
    items = _por_item(_leer(tmp_path))
    assert {k: i.sin_apu_pliego for k, i in items.items()} == {
        "1": True, "2": False, "3": False, "4": False, "5": False}


def test_rutinario_con_hoja_usa_la_regla_normal(tmp_path):
    caps = capitulos_base()
    caps[0]["filas"] = [("act", 1, "700.1", None, None, 41, None)]
    lec = _leer(tmp_path, capitulos=caps)
    rut = _por_item(lec)["1"]
    assert rut.precio_contractual == 2352
    assert not any(a.tipo == "aiu_descontado" for a in lec.advertencias)


def test_subcapitulos_en_dos_niveles(tmp_path):
    items = _por_item(_leer(tmp_path))
    sub = {k: (items[k].subcapitulo_codigo, items[k].subcapitulo_nombre) for k in items}
    assert sub == {
        "1": ("", ""),                                    # capítulo sin subtítulos
        "2": ("", ""),                                    # antes del primer subtítulo
        "3": ("2.1", "BASES, SUBBASES Y AFIRMADOS"),
        "4": ("", ""),
        "5": ("4.1", "AFIRMADOS, SUBBASES Y BASES"),
    }


def test_el_titulo_suelto_obras_no_es_capitulo_ni_subcapitulo(tmp_path):
    lec = _leer(tmp_path)
    assert "OBRAS" not in [c.nombre for c in lec.capitulos]
    assert "OBRAS" not in [i.subcapitulo_nombre for i in lec.items]


def test_un_item_de_pago_repetido_en_dos_capitulos(tmp_path):
    items = _por_item(_leer(tmp_path))
    assert items["3"].item_pago_original == items["5"].item_pago_original == "320.1.1"
    assert (items["3"].capitulo_codigo, items["5"].capitulo_codigo) == ("2", "4")


def test_hoja_de_apu_faltante_bloquea_la_corrida(tmp_path):
    lec = _leer(tmp_path, sin_hoja=("700.1",))
    assert len(lec.errores) == 1
    assert lec.errores[0].startswith("apu_referencia_faltante:")
    assert "700.1" in lec.errores[0]


def test_sin_item_de_pago_y_sin_aiu_incluido_es_faltante(tmp_path):
    caps = capitulos_base()
    caps[2]["filas"] = [("act", 4, None, "ACTIVIDAD SIN ÍTEM", "GLB", 1, 1000)]
    lec = _leer(tmp_path, capitulos=caps)
    assert lec.errores[0].startswith("apu_referencia_faltante:")
    assert "consecutivo 4" in lec.errores[0]


def test_la_po_que_no_cuadra_con_la_hoja_advierte(tmp_path):
    lec = _leer(tmp_path, costos={"700.1": 2000.0})
    assert lec.errores == []
    assert _por_item(lec)["4"].precio_contractual == 2000
    assert [a.tipo for a in lec.advertencias
            if "700.1" in a.detalle] == ["total_fila_no_concilia"]


def test_solo_el_formulario_del_oferente_sin_precios_es_error(tmp_path):
    lec = _leer(tmp_path, con_po=False)
    assert lec.items == []
    assert len(lec.errores) == 1
    assert lec.errores[0].startswith("formulario_sin_precios:")


def test_cierre_del_rutinario_con_iva_y_total(tmp_path):
    cap1 = _leer(tmp_path).conciliacion["capitulos"][0]
    assert cap1["posteriores"] == [
        {"rotulo": "VALOR IVA 19 %  MANTENIMIENTO RUTINARIO", "valor": 1927068123.0},
        {"rotulo": "TOTAL MANTENIMIENTO RUTINARIO", "valor": 12069531929.0}]


def test_lineas_basicas_y_subtotal_de_obras(tmp_path):
    con = _leer(tmp_path).conciliacion
    assert [c["basico"] for c in con["capitulos"]] == [10142463806, 243500257, 305700,
                                                       6370050]
    assert [c["suma_po"] for c in con["capitulos"]] == [10142463806, 243500257, 305700,
                                                        6370050]
    assert con["subtotal_obras"] == 250176007
    assert con["subtotales_ok"] is True
    assert con["diferencia"] == 0


def test_el_cierre_va_hasta_el_valor_total_y_el_subtotal_no_cierra_capitulo(tmp_path):
    con = _leer(tmp_path).conciliacion
    assert con["cierre"] == [
        {"rotulo": "SUBTOTAL BÁSICO DE OBRAS (A)", "valor": 250176007.0},
        {"rotulo": "PROVISIÓN PARA AJUSTES (C)", "valor": 1000.0},
        {"rotulo": "GESTIÓN SOCIAL (INCLUYE IVA) (I)", "valor": 500.0},
        {"rotulo": "VALOR TOTAL  = MR + G + H + I", "valor": 999000000.0}]
    assert len(con["capitulos"]) == 4


def test_una_linea_basica_que_no_cuadra_advierte(tmp_path):
    lec = _leer(tmp_path, basicos={1: 243500000})
    assert [a.tipo for a in lec.advertencias].count("subtotal_no_concilia") == 1
    assert lec.conciliacion["subtotales_ok"] is False


def test_un_subtotal_de_obras_que_no_cuadra_advierte(tmp_path):
    lec = _leer(tmp_path, subtotal_obras=1)
    assert lec.conciliacion["diferencia"] == 1 - 250176007
    assert lec.conciliacion["subtotales_ok"] is False
    assert any(a.tipo == "subtotal_no_concilia" for a in lec.advertencias)


def test_una_actividad_sin_cantidad_no_entra_y_avisa(tmp_path):
    caps = capitulos_base()
    caps[2]["filas"].append(("act", 6, "700.1", None, None, 0, None))
    lec = _leer(tmp_path, capitulos=caps)
    assert [i.item for i in lec.items] == ["1", "2", "3", "4", "5"]
    assert any(a.tipo == "fila_relevante_ignorada" for a in lec.advertencias)


def test_identificacion_de_la_fuente(tmp_path):
    assert _leer(tmp_path).fuente_referencia == {
        "clave": "LP-DEO-SGI-999-2026",
        "objeto": "MANTENIMIENTO Y REHABILITACIÓN DEL CORREDOR DE PRUEBA",
        "region": "PRESUPUESTO OBRA CORREDOR PRUEBA - FICTICIO (9999)"}


def test_sin_clave_la_fuente_queda_vacia_y_se_lee_igual(tmp_path):
    lec = _leer(tmp_path, clave="")
    assert lec.errores == []
    assert lec.fuente_referencia["clave"] == ""
    assert lec.fuente_referencia["region"].startswith("PRESUPUESTO OBRA")


def test_las_referencias_se_parsean_con_el_costo_crudo(tmp_path):
    refs = {r["item"]: r for r in _leer(tmp_path).referencias}
    assert set(refs) == {"232.1.1", "320.1.1", "700.1"}
    assert refs["232.1.1"]["costo_directo"] == 9077.992297958439
    assert len(refs["232.1.1"]["componentes_ref"]) == 5


def test_la_huella_es_estable_y_cambia_si_cambian_los_apus(tmp_path):
    a = _leer(tmp_path).referencias
    assert huella(a) == huella(list(reversed(a)))
    b = leer_licitacion_invias(escribir_licitacion(tmp_path / "b.xlsx",
                                                   costos={"700.1": 2000.0})).referencias
    assert huella(a) != huella(b)


def test_un_archivo_que_no_es_excel(tmp_path):
    p = tmp_path / "x.xlsx"
    p.write_bytes(b"no soy un excel")
    lec = leer_licitacion_invias(p)
    assert lec.errores[0].startswith("archivo_invalido:")


def test_un_libro_sin_el_encabezado_de_la_po(tmp_path):
    p = tmp_path / "otro.xlsx"
    wb = openpyxl.Workbook()
    wb.active.append(["ITEM", "DESCRIPCION", "UNIDAD"])
    wb.save(p)
    assert leer_licitacion_invias(p).errores[0].startswith("sin_actividades:")


def _con_celda_costo_directo(tmp_path, valor):
    """Guarda la licitación y deja `valor` en la celda del TOTAL COSTO DIRECTO de una hoja."""
    p = escribir_licitacion(tmp_path / "l.xlsx")
    wb = openpyxl.load_workbook(p)
    ws = wb["700.1"]
    for fila in ws.iter_rows():
        for c in fila:
            if isinstance(c.value, str) and c.value.startswith("TOTAL COSTO DIRECTO"):
                ws.cell(c.row, c.column + 1).value = valor
    wb.save(p)
    return leer_licitacion_invias(p)


def test_un_costo_directo_en_blanco_es_referencia_faltante(tmp_path):
    assert _con_celda_costo_directo(tmp_path, None).errores[0].startswith(
        "apu_referencia_faltante:")


def test_un_costo_directo_en_cero_es_referencia_faltante(tmp_path):
    assert _con_celda_costo_directo(tmp_path, 0).errores[0].startswith(
        "apu_referencia_faltante:")


def test_un_inf_en_el_valor_unitario_de_la_po_no_levanta(tmp_path):
    p = escribir_licitacion(tmp_path / "l.xlsx")
    wb = openpyxl.load_workbook(p)
    ws = wb["PO"]
    for fila in ws.iter_rows():
        for c in fila:
            if c.column == 11 and isinstance(c.value, (int, float)) and c.value > 0:
                c.value = "inf"
                break
        else:
            continue
        break
    wb.save(p)
    leer_licitacion_invias(p)                      # basta con que no levante
