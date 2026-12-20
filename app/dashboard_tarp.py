# -*- coding: utf-8 -*-
"""Tablero interactivo GISTM + PDCA para TSF Cerro Alto (Streamlit + Exportador HTML autocontenido)."""

from __future__ import annotations

import argparse
import html
import sys
from pathlib import Path
from typing import Any

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

RUTA_RAIZ = Path(__file__).resolve().parent.parent
RUTA_SRC = RUTA_RAIZ / "src"
if str(RUTA_SRC) not in sys.path:
    sys.path.insert(0, str(RUTA_SRC))

from pipeline_tarp import (  # noqa: E402
    calcular_balance_hidrico,
    calcular_perfil_playa,
    cargar_parametros,
    configurar_consola_utf8,
)


def cargar_excel_powerbi(cfg: dict[str, Any]) -> dict[str, pd.DataFrame]:
    """Lee todas las hojas desde output/TSF_TARP_PowerBI.xlsx."""
    ruta_excel = RUTA_RAIZ / cfg["rutas_relativas"]["excel_salida"]
    return pd.read_excel(ruta_excel, sheet_name=None)


def construir_figura_series_plotly(
    df_serie: pd.DataFrame,
    sensores_sel: list[str],
    cfg: dict[str, Any],
    mostrar_crudo: bool = True,
) -> go.Figure:
    """Construye gráfico Plotly multi-panel con bandas TARP y eventos de calidad por sensor."""
    vis = cfg["visualizacion"]
    est = vis["estilo_grafico"]
    col_tarp = vis["colores_tarp"]
    bg_tarp = vis["fondos_tarp"]
    pal = vis["paleta_ingenieria"]
    const = cfg["constantes_conversion"]

    n_panels = max(1, len(sensores_sel))
    subtitulos = [
        f"{sid} — {cfg['sensores_tarp'][sid]['variable']} ({cfg['sensores_tarp'][sid]['unidad']})"
        for sid in sensores_sel
    ]
    fig = make_subplots(rows=n_panels, cols=1, shared_xaxes=True, subplot_titles=subtitulos)

    for idx, sid in enumerate(sensores_sel, start=1):
        sub = df_serie[df_serie["sensor_id"] == sid].sort_values("hora_indice")
        s_cfg = cfg["sensores_tarp"][sid]
        u = s_cfg["umbrales"]
        unidad = s_cfg["unidad"]

        y_vals = pd.concat([sub["valor_limpio"], sub["valor_imputado"]], ignore_index=True)
        y_min = min(float(y_vals.min()) * est["factor_eje_y_inferior"], const["cero"])
        y_max = max(float(y_vals.max()), float(u["rojo"]), float(u["amarillo"])) * est["factor_eje_y_superior"]

        if s_cfg["logica"] == "directa":
            bandas = [
                (y_min, u["amarillo"], bg_tarp["Verde"]),
                (u["amarillo"], u["naranja"], bg_tarp["Amarillo"]),
                (u["naranja"], u["rojo"], bg_tarp["Naranja"]),
                (u["rojo"], y_max, bg_tarp["Rojo"]),
            ]
        else:
            bandas = [
                (u["amarillo"], y_max, bg_tarp["Verde"]),
                (u["naranja"], u["amarillo"], bg_tarp["Amarillo"]),
                (u["rojo"], u["naranja"], bg_tarp["Naranja"]),
                (const["cero"], u["rojo"], bg_tarp["Rojo"]),
            ]

        for y0, y1, color_bg in bandas:
            fig.add_hrect(
                y0=y0,
                y1=y1,
                fillcolor=color_bg,
                opacity=est["alpha_banda"],
                line_width=0,
                layer="below",
                row=idx,
                col=1,
            )

        for niv, u_val, c_key in [
            ("Amarillo", u["amarillo"], "Amarillo"),
            ("Naranja", u["naranja"], "Naranja"),
            ("Rojo", u["rojo"], "Rojo"),
        ]:
            fig.add_hline(
                y=u_val,
                line_dash="dash",
                line_color=col_tarp[c_key],
                line_width=est["grosor_umbral"],
                annotation_text=f"{niv} ({u_val} {unidad})",
                annotation_position="top left",
                row=idx,
                col=1,
            )

        if mostrar_crudo:
            fig.add_trace(
                go.Scatter(
                    x=sub["hora_indice"],
                    y=sub["valor_imputado"],
                    mode="lines",
                    name=f"{sid} pre-filtro",
                    line={"color": pal["gris_texto"], "width": 1, "dash": "dot"},
                    showlegend=(idx == 1),
                ),
                row=idx,
                col=1,
            )

        fig.add_trace(
            go.Scatter(
                x=sub["hora_indice"],
                y=sub["valor_limpio"],
                mode="lines+markers",
                name=f"{sid} limpio",
                line={"color": pal["primario"], "width": est["grosor_linea_principal"]},
                marker={"color": [col_tarp[e] for e in sub["estado_tarp"]]},
                customdata=sub[["estado_tarp", "tasa_cambio_hora", "flag_calidad"]].values,
                hovertemplate=(
                    f"<b>{sid}</b> | Hora: %{{x}} h<br>"
                    f"Valor limpio: %{{y:.3f}} {unidad}<br>"
                    "Estado TARP: %{customdata[0]}<br>"
                    f"Tasa cambio: %{{customdata[1]:.3f}} {unidad}/h<br>"
                    "Calidad: %{customdata[2]}<extra></extra>"
                ),
                showlegend=(idx == 1),
            ),
            row=idx,
            col=1,
        )

        nulos = sub[sub["es_nulo_crudo"]]
        if not nulos.empty:
            fig.add_trace(
                go.Scatter(
                    x=nulos["hora_indice"],
                    y=nulos["valor_limpio"],
                    mode="markers",
                    name="Nulo imputado",
                    marker={"color": pal["secundario"], "symbol": "circle-open", "size": est["fuente_eje"]},
                    showlegend=(idx == 1),
                ),
                row=idx,
                col=1,
            )

        spikes = sub[sub["es_spike_electrico"]]
        if not spikes.empty:
            fig.add_trace(
                go.Scatter(
                    x=spikes["hora_indice"],
                    y=spikes["valor_imputado"],
                    mode="markers",
                    name="Ruido eléctrico filtrado",
                    marker={"color": col_tarp["Rojo"], "symbol": "x", "size": est["fuente_eje"]},
                    showlegend=(idx == 1),
                ),
                row=idx,
                col=1,
            )

        fig.update_yaxes(title_text=unidad, range=[y_min, y_max], row=idx, col=1)

    fig.update_xaxes(title_text="Hora de monitoreo continuo (h)", row=n_panels, col=1)
    fig.update_layout(
        height=max(int(est["plotly_altura_px"]), int(est["plotly_altura_px"]) * n_panels // 2 + int(est["plotly_margen_px"])),
        template="plotly_white",
        title_text=f"{cfg['proyecto']['nombre']} — Series Horarias Limpias y Bandas TARP (72 h Simulado)",
        margin={"t": int(est["plotly_margen_px"]), "b": int(est["plotly_margen_px"])},
    )
    return fig


def construir_figura_playa_plotly(
    perfil: dict[str, Any],
    df_serie: pd.DataFrame,
    hora_sel: int,
    cfg: dict[str, Any],
) -> go.Figure:
    """Construye el perfil longitudinal interactivo y(x) con cota de laguna según hora seleccionada."""
    vis = cfg["visualizacion"]
    est = vis["estilo_grafico"]
    pal = vis["paleta_ingenieria"]
    col_tarp = vis["colores_tarp"]
    op = cfg["operacion_disposicion"]

    z_cor = perfil["cota_coronamiento_msnm"]
    sub_lim = df_serie[(df_serie["sensor_id"] == "LIM-V01") & (df_serie["hora_indice"] == hora_sel)]
    freeboard_actual = float(sub_lim["valor_limpio"].iloc[0])
    estado_actual = str(sub_lim["estado_tarp"].iloc[0])
    cota_laguna_actual = z_cor - freeboard_actual

    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=perfil["x_m"],
            y=perfil["y_msnm"],
            mode="lines",
            name=f"Playa y(x) — {op['pendiente_playa_pct']:.1f}% en {op['longitud_playa_estructural_m']:.0f} m",
            line={"color": pal["primario"], "width": est["grosor_linea_principal"]},
            fill="tozeroy",
            fillcolor="rgba(141,110,99,0.22)",
        )
    )

    for nombre_n, cota_n, col_n, dash_n in [
        (f"Freeboard Objetivo ({op['freeboard_objetivo_m']:.2f} m)", perfil["cota_laguna_objetivo_msnm"], col_tarp["Verde"], "solid"),
        (f"Freeboard Mínimo ({op['freeboard_minimo_m']:.2f} m)", perfil["cota_laguna_minima_msnm"], col_tarp["Naranja"], "dash"),
        (f"Freeboard Crítico ({op['freeboard_critico_m']:.2f} m)", perfil["cota_laguna_critica_msnm"], col_tarp["Rojo"], "dot"),
        (f"Laguna Hora {hora_sel} h (Revancha {freeboard_actual:.2f} m | {estado_actual})", cota_laguna_actual, col_tarp[estado_actual], "solid"),
    ]:
        fig.add_hline(y=cota_n, line_color=col_n, line_dash=dash_n, annotation_text=nombre_n, annotation_position="top left")

    fig.add_vline(x=op["longitud_playa_estructural_m"], line_dash="dot", line_color=pal["secundario"])
    fig.add_vline(x=op["distancia_laguna_m"], line_dash="dot", line_color=pal["acento_agua"])
    fig.update_layout(
        template="plotly_white",
        height=int(est["plotly_altura_px"]),
        title=f"Perfil de Playa y(x) y Revancha Operacional en Hora {hora_sel} h",
        xaxis_title="Distancia desde coronamiento (m)",
        yaxis_title="Elevación (m.s.n.m.)",
        yaxis_range=[perfil["cota_fondo_laguna_msnm"], z_cor + est["altura_muro_visual_m"]],
    )
    return fig


def construir_figura_balance_plotly(balance: dict[str, float], cfg: dict[str, Any]) -> go.Figure:
    """Construye tablero comparativo de flujos (m³/h) y cierre hídrico (%)."""
    vis = cfg["visualizacion"]
    est = vis["estilo_grafico"]
    pal = vis["paleta_ingenieria"]
    col_tarp = vis["colores_tarp"]
    op = cfg["operacion_disposicion"]

    fig = make_subplots(
        rows=1,
        cols=2,
        specs=[[{"type": "bar"}, {"type": "domain"}]],
        subplot_titles=["Caudales del Circuito (m³/h)", "Cierre Hídrico (%)"],
    )

    etiquetas = ["Alimentación", "Agua Proceso", "Overflow Esp.", "Descarga TSF", "Recup. TSF", "Agua Fresca"]
    vals = [
        balance["caudal_pulpa_alim_m3_h"],
        balance["agua_total_proceso_m3_h"],
        balance["agua_overflow_espesador_m3_h"],
        balance["caudal_pulpa_descarga_m3_h"],
        balance["agua_recup_tsf_m3_h"],
        balance["agua_fresca_m3_h"],
    ]
    fig.add_trace(
        go.Bar(
            x=etiquetas,
            y=vals,
            marker_color=[pal["primario"], pal["secundario"], pal["acento_agua"], pal["acento_relave"], col_tarp["Verde"], col_tarp["Naranja"]],
            text=[f"{v:.1f}" for v in vals],
            textposition="outside",
            name="m³/h",
        ),
        row=1,
        col=1,
    )
    fig.add_trace(
        go.Pie(
            labels=[f"Recirculación ({op['recirculacion_pct']:.1f}%)", f"Agua Fresca ({op['agua_fresca_pct']:.1f}%)"],
            values=[balance["agua_recirc_total_m3_h"], balance["agua_fresca_m3_h"]],
            hole=est["plotly_hole_dona"],
            marker={"colors": [col_tarp["Verde"], col_tarp["Naranja"]]},
        ),
        row=1,
        col=2,
    )
    fig.update_layout(template="plotly_white", height=int(est["plotly_altura_px"]), showlegend=True)
    return fig


def construir_figura_matriz_plotly(df_serie: pd.DataFrame, cfg: dict[str, Any]) -> go.Figure:
    """Construye mapa de calor discreto TARP 5 sensores x 72 horas."""
    vis = cfg["visualizacion"]
    est = vis["estilo_grafico"]
    col_tarp = vis["colores_tarp"]
    orden_sensores = [sid for sid, _ in sorted(cfg["sensores_tarp"].items(), key=lambda x: x[1]["orden"])]
    piv_num = df_serie.pivot(index="sensor_id", columns="hora_indice", values="nivel_tarp").loc[orden_sensores]
    piv_txt = df_serie.pivot(index="sensor_id", columns="hora_indice", values="estado_tarp").loc[orden_sensores]

    orden_est = cfg["tarp_niveles"]["orden_estados"]
    n_est = len(orden_est)
    colorscale = []
    for idx, nombre_e in enumerate(orden_est):
        colorscale.append([idx / n_est, col_tarp[nombre_e]])
        colorscale.append([(idx + 1) / n_est, col_tarp[nombre_e]])

    fig = go.Figure(
        data=go.Heatmap(
            z=piv_num.values,
            x=list(piv_num.columns),
            y=orden_sensores,
            text=piv_txt.values,
            colorscale=colorscale,
            zmin=float(cfg["tarp_niveles"]["codigo_numerico"]["Verde"]) - (1 / 2),
            zmax=float(cfg["tarp_niveles"]["codigo_numerico"]["Rojo"]) + (1 / 2),
            hovertemplate="Sensor: %{y}<br>Hora: %{x} h<br>Estado TARP: %{text}<extra></extra>",
            colorbar={
                "title": "Nivel TARP",
                "tickvals": [cfg["tarp_niveles"]["codigo_numerico"][e] for e in orden_est],
                "ticktext": orden_est,
            },
        )
    )
    fig.update_layout(
        template="plotly_white",
        height=int(est["plotly_altura_px"]),
        title="Matriz Horaria de Estados TARP (Verde / Amarillo / Naranja / Rojo)",
        xaxis_title="Hora de simulación (h)",
        yaxis_title="Sensor",
    )
    return fig


def _render_tabla_html(df: pd.DataFrame, colores_tarp: dict[str, str], fondos_tarp: dict[str, str]) -> str:
    """Convierte un DataFrame a tabla HTML limpia con resaltado semántico TARP."""
    encabezados = "".join(f"<th>{html.escape(str(c))}</th>" for c in df.columns)
    filas_html = []
    for row in df.itertuples(index=False, name=None):
        celdas = []
        for val in row:
            txt = html.escape(str(val))
            if isinstance(val, str) and val in colores_tarp:
                estilo = f"background:{fondos_tarp[val]};color:{colores_tarp[val]};font-weight:700;text-align:center;"
                celdas.append(f'<td style="{estilo}">{txt}</td>')
            else:
                celdas.append(f"<td>{txt}</td>")
        filas_html.append(f"<tr>{''.join(celdas)}</tr>")
    return f"<table><thead><tr>{encabezados}</tr></thead><tbody>{''.join(filas_html)}</tbody></table>"


def exportar_html_autocontenido() -> Path:
    """Genera app/dashboard_tarp_demo.html autocontenido conectado al SSOT y Excel."""
    configurar_consola_utf8()
    cfg = cargar_parametros()
    tablas = cargar_excel_powerbi(cfg)
    balance = calcular_balance_hidrico(cfg)
    perfil = calcular_perfil_playa(cfg)

    df_kpi = tablas["kpi_actual"]
    df_serie = tablas["serie_tiempo"]
    df_alertas = tablas["log_alertas"]
    df_umbrales = tablas["umbrales_tarp"]
    df_pdca = tablas["resumen_pdca"]

    vis = cfg["visualizacion"]
    col_tarp = vis["colores_tarp"]
    bg_tarp = vis["fondos_tarp"]
    op = cfg["operacion_disposicion"]

    orden_sensores = [sid for sid, _ in sorted(cfg["sensores_tarp"].items(), key=lambda x: x[1]["orden"])]
    fig_series = construir_figura_series_plotly(df_serie, orden_sensores, cfg, mostrar_crudo=True)
    hora_pico_lim = int(df_kpi.loc[df_kpi["sensor_id"] == "LIM-V01", "hora_extremo_72h"].iloc[0])
    fig_playa = construir_figura_playa_plotly(perfil, df_serie, hora_pico_lim, cfg)
    fig_balance = construir_figura_balance_plotly(balance, cfg)
    fig_matriz = construir_figura_matriz_plotly(df_serie, cfg)

    div_series = fig_series.to_html(full_html=False, include_plotlyjs=True)
    div_playa = fig_playa.to_html(full_html=False, include_plotlyjs=False)
    div_balance = fig_balance.to_html(full_html=False, include_plotlyjs=False)
    div_matriz = fig_matriz.to_html(full_html=False, include_plotlyjs=False)

    tarjetas_html = []
    for row in df_kpi.itertuples(index=False):
        est = str(row.estado_tarp_actual)
        tarjetas_html.append(
            f"""
            <div class="kpi-card" style="border-top:4px solid {col_tarp[est]};">
              <div class="kpi-id">{html.escape(str(row.sensor_id))} <span class="badge" style="background:{bg_tarp[est]};color:{col_tarp[est]};">{est}</span></div>
              <div class="kpi-val">{row.valor_actual} <small>{html.escape(str(row.unidad))}</small></div>
              <div class="kpi-meta">Extremo 72h: <b>{row.valor_extremo_72h} {html.escape(str(row.unidad))}</b> (h={row.hora_extremo_72h}, {html.escape(str(row.estado_tarp_extremo_72h))})</div>
              <div class="kpi-meta">Horas alerta: {row.horas_en_alerta_72h} | Nulos imp.: {row.nulos_imputados} | Spikes: {row.spikes_filtrados}</div>
            </div>
            """
        )

    tabla_alertas = _render_tabla_html(df_alertas, col_tarp, bg_tarp)
    tabla_umbrales = _render_tabla_html(df_umbrales, col_tarp, bg_tarp)
    tabla_pdca = _render_tabla_html(df_pdca, col_tarp, bg_tarp)

    html_completo = f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<title>{html.escape(cfg['proyecto']['nombre'])} — Dashboard TARP GISTM + PDCA</title>
<style>
  body {{ font-family: 'Segoe UI', Arial, sans-serif; margin: 0; background: #f4f7fa; color: #263238; }}
  header {{ background: #0F3D5E; color: #fff; padding: 20px 28px; }}
  header h1 {{ margin: 0 0 6px 0; font-size: 22px; }}
  header p {{ margin: 0; opacity: 0.9; font-size: 13px; }}
  .banner {{ background: #FFF8E1; border-left: 5px solid #F9A825; padding: 10px 18px; margin: 16px 28px 0 28px; font-size: 13px; }}
  .kpi-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 14px; padding: 16px 28px; }}
  .kpi-card {{ background: #fff; border-radius: 8px; padding: 14px 16px; box-shadow: 0 1px 4px rgba(0,0,0,0.08); }}
  .kpi-id {{ font-weight: 700; font-size: 14px; display: flex; justify-content: space-between; align-items: center; }}
  .kpi-val {{ font-size: 24px; font-weight: 700; color: #0F3D5E; margin: 6px 0; }}
  .kpi-meta {{ font-size: 12px; color: #546E7A; line-height: 1.45; }}
  .badge {{ padding: 2px 8px; border-radius: 12px; font-size: 11px; font-weight: 700; }}
  .tabs {{ display: flex; gap: 8px; padding: 0 28px; border-bottom: 1px solid #CFD8DC; }}
  .tab-btn {{ background: #e8eef3; border: none; padding: 10px 16px; cursor: pointer; border-radius: 6px 6px 0 0; font-weight: 600; color: #0F3D5E; }}
  .tab-btn.active {{ background: #0F3D5E; color: #fff; }}
  .tab-panel {{ display: none; padding: 18px 28px 32px 28px; }}
  .tab-panel.active {{ display: block; }}
  .card {{ background: #fff; border-radius: 8px; padding: 16px; margin-bottom: 18px; box-shadow: 0 1px 4px rgba(0,0,0,0.08); overflow-x: auto; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 12px; }}
  th {{ background: #0F3D5E; color: #fff; padding: 8px; text-align: left; }}
  td {{ border-bottom: 1px solid #ECEFF1; padding: 7px 8px; }}
</style>
</head>
<body>
<header>
  <h1>{html.escape(cfg['proyecto']['nombre'])} — Sistema TARP bajo GISTM (2020) y Ciclo PDCA</h1>
  <p>SSOT: {op['caudal_pulpa_m3_h']:.0f} m³/h | Sólidos {op['solidos_entrada_pct']:.1f}% → {op['solidos_descarga_pct']:.1f}% | Playa {op['pendiente_playa_pct']:.1f}% en {op['longitud_playa_estructural_m']:.0f} m | Laguna {op['distancia_laguna_m']:.0f} m | Recirculación {op['recirculacion_pct']:.1f}% / Agua fresca {op['agua_fresca_pct']:.1f}%</p>
</header>
<div class="banner">
  <b>Benchmark Sintético Reproducible (72 h horarias):</b> Datos simulados generados desde <code>config/parametros.json</code> y consolidados en <code>output/TSF_TARP_PowerBI.xlsx</code> para demostración técnica GISTM + PDCA.
</div>
<section class="kpi-grid">
  {''.join(tarjetas_html)}
</section>
<nav class="tabs">
  <button class="tab-btn active" onclick="openTab(event, 'tab-series')">Series TARP 72 h</button>
  <button class="tab-btn" onclick="openTab(event, 'tab-playa')">Perfil de Playa y(x)</button>
  <button class="tab-btn" onclick="openTab(event, 'tab-balance')">Balance Hídrico & Matriz</button>
  <button class="tab-btn" onclick="openTab(event, 'tab-pdca')">Log de Alertas, Umbrales & PDCA</button>
</nav>
<section id="tab-series" class="tab-panel active"><div class="card">{div_series}</div></section>
<section id="tab-playa" class="tab-panel"><div class="card">{div_playa}</div></section>
<section id="tab-balance" class="tab-panel"><div class="card">{div_balance}</div><div class="card">{div_matriz}</div></section>
<section id="tab-pdca" class="tab-panel">
  <div class="card"><h3>Log de Alertas TARP ({len(df_alertas)} episodios)</h3>{tabla_alertas}</div>
  <div class="card"><h3>Umbrales Independientes TARP</h3>{tabla_umbrales}</div>
  <div class="card"><h3>Gobernanza Ciclo PDCA (GISTM)</h3>{tabla_pdca}</div>
</section>
<script>
function openTab(evt, id) {{
  document.querySelectorAll('.tab-panel').forEach(p => p.classList.remove('active'));
  document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
  document.getElementById(id).classList.add('active');
  evt.currentTarget.classList.add('active');
  window.dispatchEvent(new Event('resize'));
}}
</script>
</body>
</html>
"""
    ruta_html = RUTA_RAIZ / cfg["rutas_relativas"]["dashboard_html"]
    ruta_html.parent.mkdir(parents=True, exist_ok=True)
    ruta_html.write_text(html_completo, encoding="utf-8")
    print(f"HTML autocontenido exportado: {ruta_html}")
    return ruta_html


def ejecutar_streamlit() -> None:
    """Ejecuta la aplicación interactiva en Streamlit conectada al SSOT y Excel."""
    import streamlit as st

    cfg = cargar_parametros()
    tablas = cargar_excel_powerbi(cfg)
    balance = calcular_balance_hidrico(cfg)
    perfil = calcular_perfil_playa(cfg)
    op = cfg["operacion_disposicion"]
    vis = cfg["visualizacion"]

    st.set_page_config(page_title=f"{cfg['proyecto']['nombre']} — TARP GISTM", layout="wide")
    st.title(f"{cfg['proyecto']['nombre']} — Tablero TARP (GISTM + PDCA)")
    st.caption(
        f"Única Fuente de Verdad: {op['caudal_pulpa_m3_h']:.0f} m³/h | "
        f"Sólidos {op['solidos_entrada_pct']:.1f}% → {op['solidos_descarga_pct']:.1f}% | "
        f"Playa {op['pendiente_playa_pct']:.1f}% en {op['longitud_playa_estructural_m']:.0f} m | "
        f"Recirculación {op['recirculacion_pct']:.1f}% / Agua fresca {op['agua_fresca_pct']:.1f}% (Datos Simulados Benchmark 72 h)"
    )

    df_kpi = tablas["kpi_actual"]
    df_serie = tablas["serie_tiempo"]
    orden_sensores = [sid for sid, _ in sorted(cfg["sensores_tarp"].items(), key=lambda x: x[1]["orden"])]

    st.sidebar.header("Filtros Operacionales")
    sensores_sel = st.sidebar.multiselect("Sensores TARP", orden_sensores, default=orden_sensores)
    h_min = int(df_serie["hora_indice"].min())
    h_max = int(df_serie["hora_indice"].max())
    rango_h = st.sidebar.slider("Ventana horaria (h)", h_min, h_max, (h_min, h_max))
    mostrar_crudo = st.sidebar.checkbox("Mostrar señal pre-filtro (spikes)", value=True)
    hora_playa = st.sidebar.slider("Hora para perfil de laguna", h_min, h_max, h_max)

    cols = st.columns(len(df_kpi))
    for col_st, row in zip(cols, df_kpi.itertuples(index=False)):
        col_st.metric(
            label=f"{row.sensor_id} ({row.estado_tarp_actual})",
            value=f"{row.valor_actual} {row.unidad}",
            delta=f"{row.tasa_cambio_actual_h:+} {row.unidad}/h",
        )

    df_filt = df_serie[
        (df_serie["sensor_id"].isin(sensores_sel))
        & (df_serie["hora_indice"] >= rango_h[0])
        & (df_serie["hora_indice"] <= rango_h[1])
    ]

    tab1, tab2, tab3, tab4 = st.tabs(
        ["Series TARP 72 h", "Perfil de Playa y(x)", "Balance Hídrico & Matriz", "Alertas, PDCA & Descarga"]
    )
    with tab1:
        if sensores_sel:
            st.plotly_chart(construir_figura_series_plotly(df_filt, sensores_sel, cfg, mostrar_crudo), use_container_width=True)
    with tab2:
        st.plotly_chart(construir_figura_playa_plotly(perfil, df_serie, hora_playa, cfg), use_container_width=True)
    with tab3:
        st.plotly_chart(construir_figura_balance_plotly(balance, cfg), use_container_width=True)
        st.plotly_chart(construir_figura_matriz_plotly(df_serie, cfg), use_container_width=True)
    with tab4:
        st.subheader("Log de Episodios TARP")
        st.dataframe(tablas["log_alertas"], use_container_width=True)
        st.subheader("Umbrales TARP Independientes")
        st.dataframe(tablas["umbrales_tarp"], use_container_width=True)
        st.subheader("Matriz de Gobernanza PDCA")
        st.dataframe(tablas["resumen_pdca"], use_container_width=True)
        ruta_excel = RUTA_RAIZ / cfg["rutas_relativas"]["excel_salida"]
        with ruta_excel.open("rb") as f_xl:
            st.download_button(
                label="Descargar TSF_TARP_PowerBI.xlsx",
                data=f_xl.read(),
                file_name=ruta_excel.name,
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )


def _en_entorno_streamlit() -> bool:
    """Detecta si el módulo está siendo ejecutado dentro de un runtime activo de Streamlit."""
    try:
        from streamlit.runtime.scriptrunner import get_script_run_ctx

        return get_script_run_ctx() is not None
    except Exception:
        return False


if __name__ == "__main__":
    if _en_entorno_streamlit():
        ejecutar_streamlit()
    else:
        parser = argparse.ArgumentParser(description="Tablero TARP Cerro Alto (Streamlit o HTML autocontenido)")
        parser.add_argument("--export-html", action="store_true", help="Exporta app/dashboard_tarp_demo.html autocontenido")
        args = parser.parse_args()
        if args.export_html:
            exportar_html_autocontenido()
        else:
            exportar_html_autocontenido()
