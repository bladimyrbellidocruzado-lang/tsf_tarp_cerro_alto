# -*- coding: utf-8 -*-
"""Auditoría cruzada integral SSOT: AST, Excel, cierre hídrico, esquema estrella FK/SHA-256, CAD y PDF."""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

import ezdxf
import pymupdf as fitz
import pandas as pd
from PIL import Image

RUTA_RAIZ = Path(__file__).resolve().parent.parent
RUTA_SRC = RUTA_RAIZ / "src"
if str(RUTA_SRC) not in sys.path:
    sys.path.insert(0, str(RUTA_SRC))

from pipeline_tarp import (  # noqa: E402
    _evaluar_fila_tarp,
    calcular_balance_hidrico,
    calcular_perfil_playa,
    cargar_parametros,
    configurar_consola_utf8,
)


def _sha256(ruta: Path) -> str:
    digest = hashlib.sha256()
    with ruta.open("rb") as f:
        for bloque in iter(lambda: f.read(hashlib.sha256().block_size), b""):
            digest.update(bloque)
    return digest.hexdigest()


def auditar_ast_sin_hardcodeo(cfg: dict[str, Any]) -> dict[str, Any]:
    """Verifica por AST que src/*.py y app/*.py no contengan literales numéricos de dominio."""
    const = cfg["constantes_conversion"]
    permitidos = {
        int(const["cero"]),
        int(const["uno"]),
        int(const["dos"]),
        -int(const["uno"]),
        float(const["cero"]),
        float(const["uno"]),
        float(const["dos"]),
        -float(const["uno"]),
    }

    archivos_py = sorted(list((RUTA_RAIZ / "src").glob("*.py")) + list((RUTA_RAIZ / "app").glob("*.py")))
    hallazgos: list[dict[str, Any]] = []

    for ruta in archivos_py:
        codigo = ruta.read_text(encoding="utf-8")
        arbol = ast.parse(codigo, filename=str(ruta))
        for nodo in ast.walk(arbol):
            if isinstance(nodo, ast.Constant) and isinstance(nodo.value, (int, float)) and not isinstance(nodo.value, bool):
                if nodo.value not in permitidos:
                    hallazgos.append(
                        {
                            "archivo": str(ruta.relative_to(RUTA_RAIZ)),
                            "linea": int(getattr(nodo, "lineno", 0)),
                            "valor": nodo.value,
                        }
                    )

    return {
        "archivos_revisados": [str(r.relative_to(RUTA_RAIZ)) for r in archivos_py],
        "hallazgos_hardcodeo": hallazgos,
        "aprobado": len(hallazgos) == 0,
    }


def auditar_excel_y_balance(
    cfg: dict[str, Any],
    balance: dict[str, float],
    tablas_memoria: dict[str, pd.DataFrame] | None = None,
) -> tuple[dict[str, Any], dict[str, pd.DataFrame]]:
    """Audita hojas Excel, cero nulos sin marcar, paridad memoria y cierre de masa/agua."""
    const = cfg["constantes_conversion"]
    op = cfg["operacion_disposicion"]
    tol = float(const["tolerancia_numerica"])
    factor_ls = float(const["litros_por_m3"]) / float(const["segundos_por_hora"])

    ruta_excel = RUTA_RAIZ / cfg["rutas_relativas"]["excel_salida"]
    tablas_disco = pd.read_excel(ruta_excel, sheet_name=None)

    hojas_esperadas = ["kpi_actual", "serie_tiempo", "log_alertas", "umbrales_tarp", "resumen_pdca"]
    faltantes = [h for h in hojas_esperadas if h not in tablas_disco]
    if faltantes:
        raise AssertionError(f"Hojas faltantes en Excel: {faltantes}")

    nulos_tablas_resumen = {
        h: int(tablas_disco[h].isna().sum().sum())
        for h in ["kpi_actual", "log_alertas", "umbrales_tarp", "resumen_pdca"]
    }

    df_st = tablas_disco["serie_tiempo"]
    cols_sin_nulos = [c for c in df_st.columns if c != "valor_crudo"]
    nulos_columnas_limpias = int(df_st[cols_sin_nulos].isna().sum().sum())

    es_na_crudo = df_st["valor_crudo"].isna()
    es_marcado = df_st["es_nulo_crudo"].astype(bool)
    es_flag_nulo = df_st["flag_calidad"] == "NULO_IMPUTADO"
    nulos_sin_marcar = int((es_na_crudo != es_marcado).sum() + (es_na_crudo & (~es_flag_nulo)).sum())

    # Reconciliación matemática del balance de masa y agua
    vol_solidos_ls = (balance["masa_solidos_th"] / float(op["gravedad_especifica_solidos"])) * factor_ls
    err_pulpa_ls = abs((vol_solidos_ls + balance["agua_total_proceso_ls"]) - balance["caudal_pulpa_alim_ls"])
    err_agua_ls = abs((balance["agua_recirc_total_ls"] + balance["agua_fresca_ls"]) - balance["agua_total_proceso_ls"])
    err_recirc_ls = abs(
        (balance["agua_overflow_espesador_ls"] + balance["agua_recup_tsf_ls"]) - balance["agua_recirc_total_ls"]
    )
    cierre_hidrico_ok = max(err_pulpa_ls, err_agua_ls, err_recirc_ls) <= tol

    discrepancias_memoria: list[str] = []
    if tablas_memoria is not None:
        for h in hojas_esperadas:
            df_m = tablas_memoria[h].reset_index(drop=True)
            df_d = tablas_disco[h].reset_index(drop=True)
            if len(df_m) != len(df_d) or list(df_m.columns) != list(df_d.columns):
                discrepancias_memoria.append(f"{h}: diferencia de forma o columnas")
                continue
            for col in df_m.columns:
                if pd.api.types.is_numeric_dtype(df_m[col]) and pd.api.types.is_numeric_dtype(df_d[col]):
                    s_m = df_m[col].fillna(const["cero"]).astype(float)
                    s_d = df_d[col].fillna(const["cero"]).astype(float)
                    max_diff = float((s_m - s_d).abs().max()) if len(s_m) > 0 else float(const["cero"])
                    if max_diff > tol:
                        discrepancias_memoria.append(f"{h}.{col}: diff={max_diff}")

    aprobado = (
        sum(nulos_tablas_resumen.values()) == 0
        and nulos_columnas_limpias == 0
        and nulos_sin_marcar == 0
        and cierre_hidrico_ok
        and len(discrepancias_memoria) == 0
    )
    return (
        {
            "ruta_excel": str(ruta_excel.relative_to(RUTA_RAIZ)),
            "nulos_tablas_resumen": nulos_tablas_resumen,
            "nulos_columnas_limpias_serie_tiempo": nulos_columnas_limpias,
            "nulos_crudos_marcados": int(es_na_crudo.sum()),
            "nulos_sin_marcar": nulos_sin_marcar,
            "spikes_emi_filtrados": int(df_st["es_spike_electrico"].sum()),
            "episodios_tarp": int(len(tablas_disco["log_alertas"])),
            "cierre_hidrico_ok": cierre_hidrico_ok,
            "error_max_cierre_ls": max(err_pulpa_ls, err_agua_ls, err_recirc_ls),
            "discrepancias_memoria_vs_excel": discrepancias_memoria,
            "aprobado": aprobado,
        },
        tablas_disco,
    )


def auditar_logica_tarp_y_lim_inversa(
    cfg: dict[str, Any],
    tablas_disco: dict[str, pd.DataFrame],
) -> dict[str, Any]:
    """Re-evalúa 360 filas contra config/parametros.json y valida fronteras de lógica inversa LIM-V01."""
    df_st = tablas_disco["serie_tiempo"]
    op = cfg["operacion_disposicion"]
    const = cfg["constantes_conversion"]
    eps = float(const["tolerancia_numerica"]) * float(const["litros_por_m3"])

    desajustes_filas: list[str] = []
    for row in df_st.itertuples(index=False):
        estado_esperado, _ = _evaluar_fila_tarp(str(row.sensor_id), float(row.valor_limpio), cfg)
        if estado_esperado != str(row.estado_tarp):
            desajustes_filas.append(f"{row.sensor_id}@h={row.hora_indice}: {row.estado_tarp} != {estado_esperado}")

    casos_frontera = [
        (float(op["freeboard_objetivo_m"]), "Verde"),
        (float(op["freeboard_objetivo_m"]) - eps, "Amarillo"),
        (float(op["freeboard_minimo_m"]), "Amarillo"),
        (float(op["freeboard_minimo_m"]) - eps, "Naranja"),
        (float(op["freeboard_critico_m"]) + eps, "Naranja"),
        (float(op["freeboard_critico_m"]), "Rojo"),
    ]
    fallos_frontera: list[str] = []
    for val_prueba, est_esp in casos_frontera:
        est_obs, _ = _evaluar_fila_tarp("LIM-V01", val_prueba, cfg)
        if est_obs != est_esp:
            fallos_frontera.append(f"LIM-V01({val_prueba})={est_obs}!={est_esp}")

    aprobado = (
        cfg["sensores_tarp"]["LIM-V01"]["logica"] == "inversa"
        and len(desajustes_filas) == 0
        and len(fallos_frontera) == 0
    )
    return {
        "filas_re_evaluadas": int(len(df_st)),
        "desajustes_tarp": desajustes_filas,
        "pruebas_frontera_lim_v01_ok": len(fallos_frontera) == 0,
        "fallos_frontera_lim_v01": fallos_frontera,
        "aprobado": aprobado,
    }


def auditar_esquema_estrella(
    cfg: dict[str, Any],
    tablas_excel: dict[str, pd.DataFrame],
) -> dict[str, Any]:
    """Valida integridad referencial (FKs), paridad Parquet/CSV/Excel y hashes SHA-256 reales."""
    rutas = cfg["esquema_estrella"]["rutas"]
    tol = float(cfg["constantes_conversion"]["tolerancia_numerica"])

    archivos_req = [
        "dim_sensor",
        "dim_calendario",
        "dim_umbral_tarp",
        "dim_fuente_ssot",
        "fact_telemetria_parquet",
        "fact_telemetria_csv",
        "fact_episodios_tarp",
        "fact_auditoria_qaqc",
        "fact_estado_del_arte_refs",
        "excel_estrella",
        "pbix_spec_json",
        "guia_powerbi_md",
    ]
    faltantes = [k for k in archivos_req if not (RUTA_RAIZ / rutas[k]).exists()]
    if faltantes:
        return {"aprobado": False, "archivos_faltantes": faltantes}

    dim_sensor = pd.read_csv(RUTA_RAIZ / rutas["dim_sensor"])
    dim_cal = pd.read_csv(RUTA_RAIZ / rutas["dim_calendario"])
    dim_umb = pd.read_csv(RUTA_RAIZ / rutas["dim_umbral_tarp"])
    dim_ssot = pd.read_csv(RUTA_RAIZ / rutas["dim_fuente_ssot"])
    fact_pq = pd.read_parquet(RUTA_RAIZ / rutas["fact_telemetria_parquet"])
    fact_csv = pd.read_csv(RUTA_RAIZ / rutas["fact_telemetria_csv"])
    fact_ep = pd.read_csv(RUTA_RAIZ / rutas["fact_episodios_tarp"])
    fact_qa = pd.read_csv(RUTA_RAIZ / rutas["fact_auditoria_qaqc"])

    ids_sensor_validos = set(dim_sensor["sensor_id"].astype(str))
    ts_validos = set(dim_cal["timestamp"].astype(str))

    fk_errores: list[str] = []
    for nombre_t, df_t in [("fact_telemetria", fact_pq), ("fact_episodios", fact_ep), ("dim_umbral_tarp", dim_umb)]:
        huerfanos = set(df_t["sensor_id"].astype(str)) - ids_sensor_validos
        if huerfanos:
            fk_errores.append(f"{nombre_t}.sensor_id huérfanos: {sorted(huerfanos)}")

    ts_huerfanos = set(fact_pq["timestamp"].astype(str)) - ts_validos
    if ts_huerfanos:
        fk_errores.append(f"fact_telemetria.timestamp huérfanos: {len(ts_huerfanos)}")

    # Verificar paridad Parquet <-> CSV <-> Excel base
    diff_pq_csv = float((fact_pq["valor_limpio"].astype(float) - fact_csv["valor_limpio"].astype(float)).abs().max())
    diff_pq_xl = float((fact_pq["valor_limpio"].astype(float) - tablas_excel["serie_tiempo"]["valor_limpio"].astype(float)).abs().max())
    paridad_ok = len(fact_pq) == len(fact_csv) == len(tablas_excel["serie_tiempo"]) and max(diff_pq_csv, diff_pq_xl) <= tol

    # Recalcular SHA-256 reales de todos los archivos registrados en dim_fuente_ssot
    hashes_malos: list[str] = []
    for r in dim_ssot.itertuples(index=False):
        ruta_obj = RUTA_RAIZ / str(r.origen_archivo)
        if not ruta_obj.exists():
            hashes_malos.append(f"{r.origen_archivo}: no existe")
            continue
        real_hash = _sha256(ruta_obj)
        if real_hash != str(r.hash_sha256):
            hashes_malos.append(f"{r.clave_ssot}: hash mismatch")

    aprobado = (
        len(fk_errores) == 0
        and paridad_ok
        and len(hashes_malos) == 0
        and int(fact_qa["nulos_sin_marcar"].iloc[0]) == 0
    )
    return {
        "tablas_verificadas": len(archivos_req),
        "fk_errores": fk_errores,
        "paridad_parquet_csv_excel_ok": paridad_ok,
        "diff_max_valor_limpio": max(diff_pq_csv, diff_pq_xl),
        "hashes_sha256_verificados": int(len(dim_ssot)),
        "hashes_invalidos": hashes_malos,
        "aprobado": aprobado,
    }


def _extraer_texto_svg(ruta_svg: Path) -> str:
    tree = ET.parse(ruta_svg)
    root = tree.getroot()
    textos: list[str] = []
    for elem in root.iter():
        if elem.tag.endswith("text") or elem.tag.endswith("tspan"):
            txt = "".join(elem.itertext()).strip()
            if txt:
                textos.append(txt)
    return " | ".join(textos)


def auditar_figuras_y_cad(cfg: dict[str, Any]) -> dict[str, Any]:
    """Verifica 4 pares PNG 300 DPI + SVG en figures/ y DXF/SCR + 4 vistas en cad/."""
    const = cfg["constantes_conversion"]
    op = cfg["operacion_disposicion"]
    tol = float(const["tolerancia_numerica"])
    dpi_esp = int(cfg["visualizacion"]["dpi_png"])

    carpeta_f = RUTA_RAIZ / cfg["rutas_relativas"]["carpeta_figuras"]
    textos_svg: list[str] = []
    fallos_f: list[str] = []
    for _, nombre_base in cfg["rutas_relativas"]["figuras"].items():
        r_png = carpeta_f / f"{nombre_base}.png"
        r_svg = carpeta_f / f"{nombre_base}.svg"
        if not r_png.exists() or not r_svg.exists():
            fallos_f.append(f"Falta par {nombre_base}")
            continue
        with Image.open(r_png) as img:
            dpi_real = img.info.get("dpi", (0, 0))
            if abs(float(dpi_real[0]) - dpi_esp) > tol * float(const["litros_por_m3"]):
                fallos_f.append(f"{r_png.name}: DPI={dpi_real}")
        textos_svg.append(_extraer_texto_svg(r_svg))

    corpus_svg = "\n".join(textos_svg)
    unidades_req = sorted({s["unidad"] for s in cfg["sensores_tarp"].values()})
    unidades_falt_svg = [u for u in unidades_req if u not in corpus_svg]

    # CAD DXF/SCR + 4 vistas
    cad_cfg = cfg["diseno_cad"]
    rutas_cad = cad_cfg["rutas"]
    doc_dxf = ezdxf.readfile(RUTA_RAIZ / rutas_cad["dxf"])
    capas_esp = list(cad_cfg["capas"].keys())
    conteo_capas = {c: 0 for c in capas_esp}
    textos_dxf: list[str] = []
    conteo_hatch = 0
    conteo_dim = 0
    for ent in doc_dxf.modelspace():
        c_nom = str(ent.dxf.layer)
        if c_nom in conteo_capas:
            conteo_capas[c_nom] += 1
        tipo_e = ent.dxftype()
        if tipo_e == "TEXT":
            textos_dxf.append(str(ent.dxf.text))
        elif tipo_e == "HATCH":
            conteo_hatch += 1
        elif tipo_e == "DIMENSION":
            conteo_dim += 1
    layout_nombre = str(cad_cfg["layout_papel"]["nombre"])
    layout_a1_ok = layout_nombre in doc_dxf.layouts.names()
    capas_vacias = [c for c, n in conteo_capas.items() if n == 0]
    corpus_dxf = "\n".join(textos_dxf)
    unidades_falt_dxf = [u for u in unidades_req if u not in corpus_dxf]

    txt_scr = (RUTA_RAIZ / rutas_cad["scr"]).read_text(encoding="utf-8")
    scr_ok = all(f"-LAYER N {c}" in txt_scr for c in capas_esp) and "ZOOM E" in txt_scr

    fallos_vistas: list[str] = []
    for kv in ["vista_planta", "vista_perfil", "vista_seccion", "vista_lamina_completa"]:
        r_png = RUTA_RAIZ / f"{rutas_cad[kv]}.png"
        r_svg = RUTA_RAIZ / f"{rutas_cad[kv]}.svg"
        if not r_png.exists() or not r_svg.exists():
            fallos_vistas.append(f"Falta vista {kv}")
            continue
        with Image.open(r_png) as img:
            dpi_real = img.info.get("dpi", (0, 0))
            if abs(float(dpi_real[0]) - dpi_esp) > tol * float(const["litros_por_m3"]):
                fallos_vistas.append(f"{r_png.name}: DPI={dpi_real}")

    tokens_ssot = [
        f"{op['caudal_pulpa_m3_h']:.0f}",
        f"{op['solidos_descarga_pct']:.1f}%",
        f"{op['pendiente_playa_pct']:.1f}%",
        f"{op['longitud_playa_estructural_m']:.0f}",
        f"{op['distancia_laguna_m']:.0f}",
        f"{op['freeboard_objetivo_m']:.2f}",
        f"{op['freeboard_minimo_m']:.2f}",
        f"{op['freeboard_critico_m']:.2f}",
        f"{op['recirculacion_pct']:.1f}%",
        f"{op['agua_fresca_pct']:.1f}%",
    ]
    tokens_falt_svg = [t for t in tokens_ssot if t not in corpus_svg]
    tokens_falt_dxf = [t for t in tokens_ssot if t not in corpus_dxf]

    # Auditoría de entregables CAD 3D (.STEP, .STL y láminas PNG)
    fallos_3d: list[str] = []
    solidos_falt_step: list[str] = []
    step_header_ok = False
    step_bytes = 0
    stl_bytes = 0
    if "modelo_3d" in cfg:
        m3d = cfg["modelo_3d"]
        rutas_3d = m3d["rutas"]
        r_step = RUTA_RAIZ / rutas_3d["step"]
        r_stl = RUTA_RAIZ / rutas_3d["stl"]
        r_vc = RUTA_RAIZ / rutas_3d["vista_contacto_png"]
        r_vx = RUTA_RAIZ / rutas_3d["vista_corte_xz_png"]
        for ruta_3d, etiqueta_3d in [
            (r_step, "step"),
            (r_stl, "stl"),
            (r_vc, "vista_contacto_png"),
            (r_vx, "vista_corte_xz_png"),
        ]:
            if not ruta_3d.exists() or ruta_3d.stat().st_size == 0:
                fallos_3d.append(f"Falta o vacío {etiqueta_3d}: {ruta_3d.name}")
        if r_step.exists() and r_step.stat().st_size > 0:
            step_bytes = int(r_step.stat().st_size)
            texto_step = r_step.read_text(encoding="utf-8", errors="ignore")
            step_header_ok = texto_step.lstrip().startswith("ISO-10303-21;")
            for nombre_sol in m3d["solidos_esperados"]:
                if nombre_sol not in texto_step:
                    solidos_falt_step.append(str(nombre_sol))
        if r_stl.exists() and r_stl.stat().st_size > 0:
            stl_bytes = int(r_stl.stat().st_size)
    else:
        fallos_3d.append("Sección modelo_3d ausente en parametros.json")

    aprobado = (
        len(fallos_f) == 0
        and len(unidades_falt_svg) == 0
        and len(tokens_falt_svg) == 0
        and len(capas_vacias) == 0
        and len(unidades_falt_dxf) == 0
        and len(tokens_falt_dxf) == 0
        and scr_ok
        and conteo_hatch > 0
        and conteo_dim > 0
        and layout_a1_ok
        and len(fallos_vistas) == 0
        and len(fallos_3d) == 0
        and step_header_ok
        and len(solidos_falt_step) == 0
    )
    return {
        "fallos_figuras": fallos_f,
        "unidades_faltantes_svg": unidades_falt_svg,
        "tokens_faltantes_svg": tokens_falt_svg,
        "entidades_por_capa_dxf": conteo_capas,
        "entidades_hatch_dxf": conteo_hatch,
        "entidades_dimension_dxf": conteo_dim,
        "layout_a1_presente": layout_a1_ok,
        "capas_vacias_dxf": capas_vacias,
        "unidades_faltantes_dxf": unidades_falt_dxf,
        "tokens_faltantes_dxf": tokens_falt_dxf,
        "scr_ok": scr_ok,
        "fallos_vistas_cad": fallos_vistas,
        "step_3d_bytes": step_bytes,
        "stl_3d_bytes": stl_bytes,
        "step_3d_header_ok": step_header_ok,
        "solidos_faltantes_step_3d": solidos_falt_step,
        "fallos_3d": fallos_3d,
        "aprobado": aprobado,
    }


def auditar_informe_pdf_y_html(
    cfg: dict[str, Any],
    tablas_excel: dict[str, pd.DataFrame],
    verificar_pdf: bool = True,
) -> dict[str, Any]:
    """Audita Markdown, PDF final (Bladimyr Sthefano Bellido Cruzado.pdf) y HTML demo."""
    fmt = cfg["formato_informe_pdf"]
    ruta_md = RUTA_RAIZ / fmt["ruta_informe_final"]
    ruta_borr = RUTA_RAIZ / cfg["rutas_relativas"]["informe_md"]
    ruta_pdf = RUTA_RAIZ / fmt["ruta_pdf_final"]
    ruta_html = RUTA_RAIZ / cfg["rutas_relativas"]["dashboard_html"]

    txt_md = ruta_md.read_text(encoding="utf-8") if ruta_md.exists() else ""
    txt_borr = ruta_borr.read_text(encoding="utf-8") if ruta_borr.exists() else ""
    txt_html = ruta_html.read_text(encoding="utf-8") if ruta_html.exists() else ""

    txt_pdf = ""
    n_paginas_pdf = 0
    if verificar_pdf and ruta_pdf.exists():
        with fitz.open(ruta_pdf) as doc_pdf:
            n_paginas_pdf = int(doc_pdf.page_count)
            txt_pdf = "\n".join(page.get_text("text") for page in doc_pdf)

    patrones_prohibidos = [
        "CAU-501",
        "3.50 n",
        "$y(x)",
        "\\text{",
        "1e- $",
        "Plantilla Reutilizable",
        "Apellido, N.",
        "<sub>",
        "<sup>",
        "\ufffd",
    ]
    prohibidos_md = [p for p in patrones_prohibidos if p in txt_md and p not in ("<sub>", "<sup>")]
    prohibidos_pdf = [p for p in patrones_prohibidos if p in txt_pdf]

    autor_nombre = "Bladimyr Sthefano Bellido Cruzado"
    autor_ok = autor_nombre in txt_md and (autor_nombre in txt_pdf if verificar_pdf else True)

    secciones = [
        "## Resumen Ejecutivo",
        "## 1. Introducción",
        "### 1.1 ",
        "### 1.2 ",
        "### 1.3 ",
        "## 2. Identificación y Análisis del Plan de Disposición",
        "### 2.1 ",
        "### 2.2 ",
        "### 2.3 ",
        "### 2.4 ",
        "## 3. Materiales y Métodos de Análisis Empleados",
        "### 3.1 ",
        "### 3.2 ",
        "## 4. Resultados",
        "### 4.1 ",
        "### 4.2 ",
        "## 5. Discusión",
        "### 5.1 ",
        "### 5.2 ",
        "### 5.3 ",
        "## 6. Conclusiones y Líneas Futuras de Mejora",
        "## 7. Bibliografía",
        "## 8. Anexo: Glosario Técnico Normalizado",
    ]
    secciones_faltantes = [s for s in secciones if s not in txt_md]

    unidades_req = sorted({s["unidad"] for s in cfg["sensores_tarp"].values()})
    unidades_falt_pdf = [u for u in unidades_req if u not in txt_pdf] if verificar_pdf else []
    unidades_falt_html = [u for u in unidades_req if u not in txt_html]

    faltantes_pdf: list[str] = []
    faltantes_html: list[str] = []
    for row in tablas_excel["kpi_actual"].itertuples(index=False):
        if verificar_pdf and (str(row.sensor_id) not in txt_pdf or str(row.valor_actual) not in txt_pdf):
            faltantes_pdf.append(f"{row.sensor_id}={row.valor_actual}")
        if str(row.sensor_id) not in txt_html or str(row.valor_actual) not in txt_html:
            faltantes_html.append(f"{row.sensor_id}={row.valor_actual}")
    for id_al in tablas_excel["log_alertas"]["id_alerta"]:
        if verificar_pdf and str(id_al) not in txt_pdf:
            faltantes_pdf.append(str(id_al))
        if str(id_al) not in txt_html:
            faltantes_html.append(str(id_al))

    max_pag = int(fmt["max_paginas"])
    paginas_ok = (0 < n_paginas_pdf <= max_pag) if verificar_pdf else True

    aprobado = (
        ruta_md.exists()
        and (ruta_pdf.exists() if verificar_pdf else True)
        and txt_md == txt_borr
        and len(prohibidos_md) == 0
        and len(prohibidos_pdf) == 0
        and autor_ok
        and len(secciones_faltantes) == 0
        and len(unidades_falt_pdf) == 0
        and len(unidades_falt_html) == 0
        and len(faltantes_pdf) == 0
        and len(faltantes_html) == 0
        and paginas_ok
    )
    return {
        "ruta_pdf": str(ruta_pdf.relative_to(RUTA_RAIZ)),
        "paginas_pdf": n_paginas_pdf,
        "max_paginas_pdf": max_pag,
        "paginas_ok": paginas_ok,
        "autor_verificado": autor_ok,
        "prohibidos_md": prohibidos_md,
        "prohibidos_pdf": prohibidos_pdf,
        "secciones_faltantes_md": secciones_faltantes,
        "unidades_faltantes_pdf": unidades_falt_pdf,
        "unidades_faltantes_html": unidades_falt_html,
        "faltantes_pdf": faltantes_pdf,
        "faltantes_html": faltantes_html,
        "aprobado": aprobado,
    }


def ejecutar_auditoria_completa(
    tablas_memoria: dict[str, pd.DataFrame] | None = None,
    verificar_pdf: bool = True,
) -> dict[str, Any]:
    """Ejecuta todos los controles SSOT, guarda output/auditoria_ssot.json y falla ante discrepancias."""
    configurar_consola_utf8()
    cfg = cargar_parametros()
    balance = calcular_balance_hidrico(cfg)
    perfil = calcular_perfil_playa(cfg)

    res_ast = auditar_ast_sin_hardcodeo(cfg)
    res_excel, tablas_disco = auditar_excel_y_balance(cfg, balance, tablas_memoria=tablas_memoria)
    res_tarp = auditar_logica_tarp_y_lim_inversa(cfg, tablas_disco)
    res_star = auditar_esquema_estrella(cfg, tablas_disco)
    res_fcad = auditar_figuras_y_cad(cfg)
    res_docs = auditar_informe_pdf_y_html(cfg, tablas_disco, verificar_pdf=verificar_pdf)

    aprobado_global = all(
        [
            res_ast["aprobado"],
            res_excel["aprobado"],
            res_tarp["aprobado"],
            res_star["aprobado"],
            res_fcad["aprobado"],
            res_docs["aprobado"],
        ]
    )

    reporte = {
        "proyecto": cfg["proyecto"]["codigo"],
        "autor": cfg["proyecto"]["autor_sistema"],
        "aprobado_global": aprobado_global,
        "balance_hidrico_ssot": balance,
        "perfil_playa_ssot": {
            "k_curvatura": perfil["k_curvatura"],
            "pendiente_200m_pct": perfil["pendiente_200m_pct"],
            "cota_playa_200m_msnm": perfil["cota_playa_200m_msnm"],
            "cota_laguna_objetivo_msnm": perfil["cota_laguna_objetivo_msnm"],
        },
        "control_ast_cero_hardcodeo": res_ast,
        "control_excel_y_balance": res_excel,
        "control_logica_tarp_y_lim_inversa": res_tarp,
        "control_esquema_estrella_bi": res_star,
        "control_figuras_y_cad": res_fcad,
        "control_informe_pdf_y_html": res_docs,
    }

    ruta_json = RUTA_RAIZ / cfg["rutas_relativas"]["auditoria_json"]
    ruta_json.write_text(json.dumps(reporte, ensure_ascii=False, indent=2), encoding="utf-8")

    print("\n=== AUDITORÍA INTEGRAL SSOT / TSOT (GISTM + PDCA + BI + CAD + PDF) ===")
    print(f"1. Cero números hardcodeados (AST)     : {'APROBADO' if res_ast['aprobado'] else 'FALLO'} (hallazgos={len(res_ast['hallazgos_hardcodeo'])})")
    print(f"2. Excel, nulos y cierre hídrico       : {'APROBADO' if res_excel['aprobado'] else 'FALLO'} (nulos={res_excel['nulos_crudos_marcados']}, sin_marcar={res_excel['nulos_sin_marcar']}, emi={res_excel['spikes_emi_filtrados']}, episodios={res_excel['episodios_tarp']}, cierre_ok={res_excel['cierre_hidrico_ok']})")
    print(f"3. Lógica TARP + Inversa LIM-V01       : {'APROBADO' if res_tarp['aprobado'] else 'FALLO'} (filas={res_tarp['filas_re_evaluadas']}, desajustes={len(res_tarp['desajustes_tarp'])}, frontera_ok={res_tarp['pruebas_frontera_lim_v01_ok']})")
    print(f"4. Esquema Estrella BI (FK + SHA-256)  : {'APROBADO' if res_star['aprobado'] else 'FALLO'} (tablas={res_star.get('tablas_verificadas', 0)}, fk_err={len(res_star.get('fk_errores', []))}, hashes={res_star.get('hashes_sha256_verificados', 0)}, bad_hash={len(res_star.get('hashes_invalidos', []))})")
    print(f"5. Figuras (300 DPI/SVG) + CAD DXF/SCR : {'APROBADO' if res_fcad['aprobado'] else 'FALLO'} (capas_vacias={res_fcad['capas_vacias_dxf']}, hatch={res_fcad['entidades_hatch_dxf']}, dim={res_fcad['entidades_dimension_dxf']}, A1={res_fcad['layout_a1_presente']})")
    print(f"6. Informe MD + PDF Final + HTML QA    : {'APROBADO' if res_docs['aprobado'] else 'FALLO'} (paginas_pdf={res_docs['paginas_pdf']}/{res_docs['max_paginas_pdf']}, prohibidos_pdf={res_docs['prohibidos_pdf']}, falt_pdf={len(res_docs['faltantes_pdf'])})")
    print(f"Evidencia JSON guardada en             : {ruta_json}")

    if not aprobado_global:
        print(json.dumps(reporte, ensure_ascii=False, indent=2))
        raise SystemExit(1)

    return reporte


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Auditoría integral SSOT / TSOT")
    parser.add_argument("--sin-pdf", action="store_true", help="Omite validación del PDF binario (útil en CI sin Chrome)")
    args = parser.parse_args()
    ejecutar_auditoria_completa(verificar_pdf=not args.sin_pdf)
