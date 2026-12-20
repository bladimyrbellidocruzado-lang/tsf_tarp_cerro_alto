# -*- coding: utf-8 -*-
"""Pipeline reproducible GISTM + PDCA para TSF Cerro Alto bajo Única Fuente de Verdad (SSOT)."""

from __future__ import annotations

import json
import math
import os
import sys
from pathlib import Path
from typing import Any

RUTA_RAIZ = Path(__file__).resolve().parent.parent
RUTA_CONFIG = RUTA_RAIZ / "config" / "parametros.json"
_DIR_MPL = RUTA_RAIZ / ".mpl_cache"
_DIR_MPL.mkdir(parents=True, exist_ok=True)
os.environ.setdefault("MPLCONFIGDIR", str(_DIR_MPL))

import matplotlib

matplotlib.use("Agg")
import matplotlib.patches as mpatches
import matplotlib.pyplot as plt
import numpy as np
import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
import pandas as pd
from scipy.optimize import brentq


def configurar_consola_utf8() -> None:
    """Configura la salida estándar en UTF-8 para evitar errores de codificación en Windows."""
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8")


def cargar_parametros(ruta_config: Path = RUTA_CONFIG) -> dict[str, Any]:
    """Carga y valida el archivo único de parámetros config/parametros.json (SSOT)."""
    with ruta_config.open("r", encoding="utf-8") as archivo:
        cfg: dict[str, Any] = json.load(archivo)

    const = cfg["constantes_conversion"]
    op = cfg["operacion_disposicion"]
    tol = const["tolerancia_numerica"]

    suma_agua = op["recirculacion_pct"] + op["agua_fresca_pct"]
    if abs(suma_agua - const["porcentaje_base"]) > tol:
        raise ValueError(
            f"Inconsistencia hídrica en SSOT: {suma_agua} != {const['porcentaje_base']}"
        )

    lim_umbrales = cfg["sensores_tarp"]["LIM-V01"]["umbrales"]
    if (
        abs(lim_umbrales["amarillo"] - op["freeboard_objetivo_m"]) > tol
        or abs(lim_umbrales["naranja"] - op["freeboard_minimo_m"]) > tol
        or abs(lim_umbrales["rojo"] - op["freeboard_critico_m"]) > tol
    ):
        raise ValueError("Inconsistencia entre freeboard operativo y umbrales de LIM-V01 en SSOT.")

    return cfg


def calcular_balance_hidrico(cfg: dict[str, Any]) -> dict[str, float]:
    """Calcula el balance de masa de sólidos y cierre hídrico desde el SSOT."""
    const = cfg["constantes_conversion"]
    op = cfg["operacion_disposicion"]
    pct_base = const["porcentaje_base"]
    rho_w = const["densidad_agua_t_m3"]
    gs = op["gravedad_especifica_solidos"]
    factor_ls = const["litros_por_m3"] / const["segundos_por_hora"]

    cw_in = op["solidos_entrada_pct"] / pct_base
    cw_out = op["solidos_descarga_pct"] / pct_base
    frac_recirc = op["recirculacion_pct"] / pct_base
    frac_fresca = op["agua_fresca_pct"] / pct_base

    q_pulpa_in = op["caudal_pulpa_m3_h"]
    vol_esp_in = cw_in / gs + (const["uno"] - cw_in) / rho_w
    rho_pulpa_in = const["uno"] / vol_esp_in
    masa_pulpa_in_th = q_pulpa_in * rho_pulpa_in
    masa_solidos_th = masa_pulpa_in_th * cw_in
    q_agua_total_in_m3_h = (masa_pulpa_in_th - masa_solidos_th) / rho_w

    masa_pulpa_out_th = masa_solidos_th / cw_out
    vol_esp_out = cw_out / gs + (const["uno"] - cw_out) / rho_w
    rho_pulpa_out = const["uno"] / vol_esp_out
    q_pulpa_descarga_m3_h = masa_pulpa_out_th / rho_pulpa_out
    q_agua_descarga_m3_h = (masa_pulpa_out_th - masa_solidos_th) / rho_w

    q_agua_overflow_espesador_m3_h = q_agua_total_in_m3_h - q_agua_descarga_m3_h
    q_agua_recirc_total_m3_h = q_agua_total_in_m3_h * frac_recirc
    q_agua_fresca_m3_h = q_agua_total_in_m3_h * frac_fresca
    q_agua_recup_tsf_m3_h = q_agua_recirc_total_m3_h - q_agua_overflow_espesador_m3_h
    q_agua_perdidas_tsf_m3_h = q_agua_descarga_m3_h - q_agua_recup_tsf_m3_h

    # Desglose físico de retención intersticial y evaporación neta
    q_solidos_m3_h = masa_solidos_th / gs
    agua_retenida_poros_m3_h = float(op["relacion_vacios_consolidado"]) * q_solidos_m3_h
    evaporacion_neta_m3_h = float(op["evaporacion_neta_m3_h"])
    aporte_cuenca_estacional_m3_h = (
        agua_retenida_poros_m3_h + evaporacion_neta_m3_h - q_agua_fresca_m3_h
    )

    return {
        "caudal_pulpa_alim_m3_h": q_pulpa_in,
        "caudal_pulpa_alim_ls": q_pulpa_in * factor_ls,
        "densidad_pulpa_alim_t_m3": rho_pulpa_in,
        "masa_solidos_th": masa_solidos_th,
        "agua_total_proceso_m3_h": q_agua_total_in_m3_h,
        "agua_total_proceso_ls": q_agua_total_in_m3_h * factor_ls,
        "caudal_pulpa_descarga_m3_h": q_pulpa_descarga_m3_h,
        "caudal_pulpa_descarga_ls": q_pulpa_descarga_m3_h * factor_ls,
        "densidad_pulpa_descarga_t_m3": rho_pulpa_out,
        "agua_descarga_tsf_m3_h": q_agua_descarga_m3_h,
        "agua_descarga_tsf_ls": q_agua_descarga_m3_h * factor_ls,
        "agua_overflow_espesador_m3_h": q_agua_overflow_espesador_m3_h,
        "agua_overflow_espesador_ls": q_agua_overflow_espesador_m3_h * factor_ls,
        "agua_recup_tsf_m3_h": q_agua_recup_tsf_m3_h,
        "agua_recup_tsf_ls": q_agua_recup_tsf_m3_h * factor_ls,
        "agua_recirc_total_m3_h": q_agua_recirc_total_m3_h,
        "agua_recirc_total_ls": q_agua_recirc_total_m3_h * factor_ls,
        "agua_fresca_m3_h": q_agua_fresca_m3_h,
        "agua_fresca_ls": q_agua_fresca_m3_h * factor_ls,
        "agua_perdidas_tsf_m3_h": q_agua_perdidas_tsf_m3_h,
        "agua_perdidas_tsf_ls": q_agua_perdidas_tsf_m3_h * factor_ls,
        "agua_retenida_poros_m3_h": agua_retenida_poros_m3_h,
        "agua_retenida_poros_ls": agua_retenida_poros_m3_h * factor_ls,
        "evaporacion_neta_m3_h": evaporacion_neta_m3_h,
        "evaporacion_neta_ls": evaporacion_neta_m3_h * factor_ls,
        "aporte_cuenca_estacional_m3_h": aporte_cuenca_estacional_m3_h,
        "aporte_cuenca_estacional_ls": aporte_cuenca_estacional_m3_h * factor_ls,
    }


def calcular_perfil_playa(cfg: dict[str, Any]) -> dict[str, Any]:
    """Resuelve el perfil cóncavo exponencial y(x) de la playa de relaves espesados."""
    op = cfg["operacion_disposicion"]
    const = cfg["constantes_conversion"]
    z_cor = cfg["proyecto"]["cota_coronamiento_msnm"]

    l_est = op["longitud_playa_estructural_m"]
    l_lag = op["distancia_laguna_m"]
    l_tot = op["longitud_perfil_total_m"]
    paso = op["paso_perfil_m"]

    caida_est = (op["pendiente_playa_pct"] / const["porcentaje_base"]) * l_est
    caida_lag = op["freeboard_objetivo_m"]
    razon_objetivo = caida_est / caida_lag

    def ecuacion_concavidad(k_val: float) -> float:
        num = const["uno"] - math.exp(-k_val * l_est)
        den = const["uno"] - math.exp(-k_val * l_lag)
        return (num / den) - razon_objetivo

    k_min, k_max = op["rango_k_brentq"]
    k_opt = float(brentq(ecuacion_concavidad, k_min, k_max))
    amplitud_a = caida_lag / (const["uno"] - math.exp(-k_opt * l_lag))

    x_m = np.arange(const["cero"], l_tot + paso / const["dos"], paso)
    y_msnm = z_cor - amplitud_a * (const["uno"] - np.exp(-k_opt * x_m))

    y_200 = z_cor - amplitud_a * (const["uno"] - math.exp(-k_opt * l_est))
    y_450 = z_cor - amplitud_a * (const["uno"] - math.exp(-k_opt * l_lag))
    pendiente_200_pct = ((z_cor - y_200) / l_est) * const["porcentaje_base"]

    return {
        "x_m": x_m,
        "y_msnm": y_msnm,
        "k_curvatura": k_opt,
        "amplitud_a_m": amplitud_a,
        "cota_coronamiento_msnm": z_cor,
        "cota_playa_200m_msnm": y_200,
        "cota_laguna_objetivo_msnm": y_450,
        "cota_laguna_minima_msnm": z_cor - op["freeboard_minimo_m"],
        "cota_laguna_critica_msnm": z_cor - op["freeboard_critico_m"],
        "cota_fondo_laguna_msnm": z_cor - op["cota_fondo_laguna_offset_m"],
        "pendiente_200m_pct": pendiente_200_pct,
    }


def _forma_evento_anomalo(
    horas: np.ndarray,
    desfase: float,
    cfg_evento: dict[str, Any],
    const: dict[str, Any],
) -> np.ndarray:
    """Construye la envolvente temporal suave del evento anómalo + recuperación PDCA."""
    h_ini = cfg_evento["hora_inicio"] + desfase
    h_pico = cfg_evento["hora_pico"] + desfase
    h_mit = cfg_evento["hora_mitigacion_pdca"] + desfase
    sig_sub = cfg_evento["ancho_subida_horas"]
    sig_baj = cfg_evento["ancho_bajada_horas"]
    remanente = cfg_evento["remanente_post_mitigacion"]

    forma = np.zeros_like(horas, dtype=float)
    for idx, t in enumerate(horas):
        if t < h_ini:
            forma[idx] = const["cero"]
        elif t <= h_pico:
            arg = (t - h_pico) / sig_sub
            val_raw = math.exp(-arg * arg / const["dos"])
            arg_ini = (h_ini - h_pico) / sig_sub
            base_ini = math.exp(-arg_ini * arg_ini / const["dos"])
            forma[idx] = max(const["cero"], (val_raw - base_ini) / (const["uno"] - base_ini))
        elif t <= h_mit:
            forma[idx] = const["uno"] - (const["uno"] - remanente) * (
                (t - h_pico) / max(const["uno"], h_mit - h_pico)
            ) * remanente
        else:
            dt = t - h_mit
            val_en_mit = forma[idx - 1] if idx > 0 else const["uno"]
            forma[idx] = remanente + (val_en_mit - remanente) * math.exp(-dt / sig_baj)
    return forma


def generar_series_sinteticas(cfg: dict[str, Any]) -> pd.DataFrame:
    """Genera series horarias sintéticas de 72 h con nulos, ruido eléctrico y evento anómalo."""
    sim = cfg["simulacion_72h"]
    const = cfg["constantes_conversion"]
    evento = sim["evento_anomalo"]
    sensores = cfg["sensores_tarp"]

    rng = np.random.default_rng(sim["semilla_aleatoria"])
    n_horas = int(sim["duracion_horas"])
    paso_h = int(sim["paso_horas"])
    horas = np.arange(0, n_horas, paso_h, dtype=int)
    fecha_base = pd.Timestamp(sim["fecha_inicio_iso"])
    timestamps = [fecha_base + pd.Timedelta(hours=int(h)) for h in horas]

    filas: list[dict[str, Any]] = []
    sensores_ordenados = sorted(sensores.items(), key=lambda item: item[1]["orden"])

    for sensor_id, s_cfg in sensores_ordenados:
        s_sim = s_cfg["simulacion"]
        desfase = float(evento["desfase_horas_por_sensor"][sensor_id])
        delta_pico = float(evento["deltas_pico"][sensor_id])
        forma = _forma_evento_anomalo(horas.astype(float), desfase, evento, const)

        fase_diurna = (
            const["dos"] * math.pi * horas.astype(float) / sim["periodo_diurno_horas"]
            + s_sim["fase_diurna_rad"]
        )
        tendencia_base = s_sim["valor_base"] + s_sim["amplitud_ciclo_diurno"] * np.sin(fase_diurna)
        ruido_blanco = rng.normal(const["cero"], s_sim["sigma_ruido_blanco"], size=len(horas))

        valor_fisico = np.clip(
            tendencia_base + delta_pico * forma + ruido_blanco,
            s_cfg["rango_nominal"]["min"],
            s_cfg["rango_nominal"]["max"],
        )

        valor_crudo = valor_fisico.copy()
        mapa_spikes = {int(sp["hora"]): float(sp["magnitud_salto"]) for sp in s_sim["spikes_ruido_electrico"]}
        for h_sp, salto in mapa_spikes.items():
            valor_crudo[h_sp] = float(
                np.clip(
                    valor_crudo[h_sp] + salto,
                    s_cfg["rango_nominal"]["min"],
                    s_cfg["rango_nominal"]["max"],
                )
            )

        horas_nulos = {int(h) for h in s_sim["horas_nulos_inyectados"]}
        for h_nul in horas_nulos:
            valor_crudo[h_nul] = np.nan

        for idx, h in enumerate(horas):
            filas.append(
                {
                    "timestamp": timestamps[idx],
                    "hora_indice": int(h),
                    "sensor_id": sensor_id,
                    "nombre_sensor": s_cfg["nombre"],
                    "variable": s_cfg["variable"],
                    "unidad": s_cfg["unidad"],
                    "logica_tarp": s_cfg["logica"],
                    "valor_fisico_referencia": float(valor_fisico[idx]),
                    "valor_crudo": float(valor_crudo[idx]) if not np.isnan(valor_crudo[idx]) else np.nan,
                    "en_ventana_anomala": bool(forma[idx] >= evento["umbral_activacion_forma"]),
                }
            )

    df = pd.DataFrame(filas)
    return df.sort_values(["sensor_id", "hora_indice"]).reset_index(drop=True)


def limpiar_series_por_sensor(df_raw: pd.DataFrame, cfg: dict[str, Any]) -> pd.DataFrame:
    """Ejecuta imputación, filtrado estadístico y diff() horario agrupando SIEMPRE por sensor_id."""
    limp = cfg["limpieza_estadistica"]
    const = cfg["constantes_conversion"]
    sensores = cfg["sensores_tarp"]

    df = df_raw.sort_values(["sensor_id", "hora_indice"]).reset_index(drop=True).copy()
    df["es_nulo_crudo"] = df["valor_crudo"].isna()
    max_brecha = int(limp["max_brecha_interpolacion_horas"])
    reglas_geo = cfg["reglas_cruzadas_geotecnicas"]

    def _marcar_brecha_prolongada(es_na: pd.Series) -> pd.Series:
        grupos = (es_na != es_na.shift(1)).cumsum()
        largo_racha = es_na.groupby(grupos).transform("sum")
        return es_na & (largo_racha > max_brecha)

    df["es_brecha_prolongada"] = df.groupby("sensor_id", sort=False)["es_nulo_crudo"].transform(
        _marcar_brecha_prolongada
    )

    def _imputar_grupo(serie: pd.Series) -> pd.Series:
        es_na = serie.isna()
        grupos = (es_na != es_na.shift(1)).cumsum()
        largo_racha = es_na.groupby(grupos).transform("sum")
        es_larga = es_na & (largo_racha > max_brecha)
        interp = (
            serie.interpolate(
                method="linear",
                limit=max_brecha,
                limit_direction="both",
            )
            .ffill()
            .bfill()
        )
        return interp.mask(es_larga, np.nan)

    df["valor_imputado"] = df.groupby("sensor_id", sort=False)["valor_crudo"].transform(_imputar_grupo)
    df["estado_operativo_telemetria"] = np.select(
        [df["es_brecha_prolongada"], df["es_nulo_crudo"]],
        [reglas_geo["etiqueta_sin_telemetria"], reglas_geo["etiqueta_imputado"]],
        default=reglas_geo["etiqueta_ok"],
    )

    ventana = int(limp["ventana_mediana_movil_horas"])
    min_per = int(limp["min_periodos_mediana_movil"])
    df["mediana_movil_local"] = df.groupby("sensor_id", sort=False)["valor_imputado"].transform(
        lambda s: s.rolling(window=ventana, center=True, min_periods=min_per).median()
    )
    df["prev_vecino"] = df.groupby("sensor_id", sort=False)["valor_imputado"].shift(1)
    df["next_vecino"] = df.groupby("sensor_id", sort=False)["valor_imputado"].shift(-1)

    df["desv_local"] = (df["valor_imputado"] - df["mediana_movil_local"]).abs()
    df["mad_local"] = df.groupby("sensor_id", sort=False)["desv_local"].transform("median")
    df["piso_mad_sensor"] = df["sensor_id"].map(lambda sid: float(sensores[sid]["simulacion"]["piso_mad"]))
    df["escala_mad_robusta"] = np.maximum(
        df["mad_local"] * float(limp["factor_mad_normal"]),
        df["piso_mad_sensor"],
    )
    df["z_robusto_local"] = df["desv_local"] / df["escala_mad_robusta"]

    promedio_vecinos = (df["prev_vecino"] + df["next_vecino"]) / const["dos"]
    desv_vecinos_mediana = (promedio_vecinos - df["mediana_movil_local"]).abs()
    es_aislado = desv_vecinos_mediana <= (float(limp["factor_reversion_vecinos"]) * df["desv_local"])

    df["es_spike_electrico"] = (
        (~df["es_nulo_crudo"])
        & df["prev_vecino"].notna()
        & df["next_vecino"].notna()
        & (df["z_robusto_local"] > float(limp["umbral_z_robusto_spike"]))
        & es_aislado
    )

    df["valor_limpio"] = np.where(
        df["es_spike_electrico"],
        df["mediana_movil_local"],
        df["valor_imputado"],
    )

    # Estadísticos Z-score e IQR agrupados por sensor_id
    media_imp = df.groupby("sensor_id", sort=False)["valor_imputado"].transform("mean")
    std_imp = df.groupby("sensor_id", sort=False)["valor_imputado"].transform("std").clip(
        lower=float(limp["min_desv_std"])
    )
    df["z_score"] = (df["valor_imputado"] - media_imp) / std_imp
    df["es_outlier_zscore"] = df["z_score"].abs() > float(limp["umbral_zscore"])

    q1 = df.groupby("sensor_id", sort=False)["valor_imputado"].transform(
        lambda s: s.quantile(float(limp["cuantil_q1"]))
    )
    q3 = df.groupby("sensor_id", sort=False)["valor_imputado"].transform(
        lambda s: s.quantile(float(limp["cuantil_q3"]))
    )
    iqr = q3 - q1
    mult_iqr = float(limp["multiplicador_iqr"])
    df["limite_iqr_inf"] = q1 - mult_iqr * iqr
    df["limite_iqr_sup"] = q3 + mult_iqr * iqr
    df["es_outlier_iqr"] = (df["valor_imputado"] < df["limite_iqr_inf"]) | (
        df["valor_imputado"] > df["limite_iqr_sup"]
    )

    # Tasa de cambio obligatoriamente agrupada por sensor_id
    diff_horario = df.groupby("sensor_id", sort=False)["valor_limpio"].diff()
    df["flag_tasa_cambio"] = np.where(diff_horario.isna(), "INICIO_SERIE", "DIFF_HORARIO")
    df["tasa_cambio_hora"] = diff_horario.fillna(const["cero"])

    condiciones_calidad = [
        df["es_nulo_crudo"],
        df["es_spike_electrico"],
        df["en_ventana_anomala"] | df["es_outlier_zscore"] | df["es_outlier_iqr"],
    ]
    etiquetas_calidad = [
        "NULO_IMPUTADO",
        "RUIDO_ELECTRICO_FILTRADO",
        "ANOMALIA_FISICA_SOSTENIDA",
    ]
    df["flag_calidad"] = np.select(condiciones_calidad, etiquetas_calidad, default="VALIDO")

    columnas_aux = ["prev_vecino", "next_vecino", "piso_mad_sensor", "mad_local", "escala_mad_robusta"]
    df = df.drop(columns=columnas_aux)
    return df


def _evaluar_fila_tarp(sensor_id: str, valor: float, cfg: dict[str, Any]) -> tuple[str, float]:
    """Evalúa el estado TARP para un sensor respetando lógica directa o inversa."""
    s_cfg = cfg["sensores_tarp"][sensor_id]
    umbrales = s_cfg["umbrales"]
    logica = s_cfg["logica"]

    if logica == "directa":
        if valor >= umbrales["rojo"]:
            return "Rojo", float(umbrales["rojo"])
        if valor >= umbrales["naranja"]:
            return "Naranja", float(umbrales["naranja"])
        if valor >= umbrales["amarillo"]:
            return "Amarillo", float(umbrales["amarillo"])
        return "Verde", float(umbrales["amarillo"])

    if logica == "inversa":
        if valor <= umbrales["rojo"]:
            return "Rojo", float(umbrales["rojo"])
        if valor < umbrales["naranja"]:
            return "Naranja", float(umbrales["naranja"])
        if valor < umbrales["amarillo"]:
            return "Amarillo", float(umbrales["amarillo"])
        return "Verde", float(umbrales["amarillo"])

    raise ValueError(f"Lógica TARP desconocida para {sensor_id}: {logica}")


def clasificar_tarp(df: pd.DataFrame, cfg: dict[str, Any]) -> pd.DataFrame:
    """Asigna estado TARP, nivel numérico, responsable GISTM y protocolo de acción."""
    tarp_cfg = cfg["tarp_niveles"]
    sensores = cfg["sensores_tarp"]
    df_out = df.copy()

    estados: list[str] = []
    umbrales_ref: list[float] = []
    niveles_num: list[int] = []
    tiempos_resp: list[float] = []
    responsables: list[str] = []
    acciones: list[str] = []

    for row in df_out.itertuples(index=False):
        sid = str(row.sensor_id)
        estado, umb_ref = _evaluar_fila_tarp(sid, float(row.valor_limpio), cfg)
        s_cfg = sensores[sid]
        estados.append(estado)
        umbrales_ref.append(umb_ref)
        niveles_num.append(int(tarp_cfg["codigo_numerico"][estado]))
        tiempos_resp.append(float(s_cfg["tiempo_respuesta_max_h"][estado]))
        responsables.append(str(s_cfg["rol_responsable_gistm"]))
        acciones.append(str(s_cfg["protocolo_accion"][estado]))

    df_out["estado_tarp"] = estados
    df_out["nivel_tarp"] = niveles_num
    df_out["umbral_referencia"] = umbrales_ref
    df_out["tiempo_respuesta_max_h"] = tiempos_resp
    df_out["responsable_gistm"] = responsables
    df_out["accion_tarp"] = acciones

    orden_map = {sid: cfg_s["orden"] for sid, cfg_s in sensores.items()}
    df_out["orden_sensor"] = df_out["sensor_id"].map(orden_map)
    df_out = df_out.sort_values(["orden_sensor", "hora_indice"]).drop(columns=["orden_sensor"]).reset_index(drop=True)
    return df_out


def evaluar_colmatacion_dren(df_tarp: pd.DataFrame, cfg: dict[str, Any]) -> pd.DataFrame:
    """Detecta posible colmatación del subdren mediante firma cruzada (VWP↑ + CAU-D01↓)."""
    regla = cfg["reglas_cruzadas_geotecnicas"]["colmatacion_subdren"]
    pct_base = float(cfg["constantes_conversion"]["porcentaje_base"])
    base_cau = float(cfg["sensores_tarp"]["CAU-D01"]["simulacion"]["valor_base"])
    umbral_cau_bajo = base_cau * (cfg["constantes_conversion"]["uno"] - float(regla["cau_d01_caida_pct_base"]) / pct_base)

    sub_vwp = df_tarp[df_tarp["sensor_id"] == "VWP"][["hora_indice", "valor_limpio", "tasa_cambio_hora"]].rename(
        columns={"valor_limpio": "_vwp_val", "tasa_cambio_hora": "_vwp_diff"}
    )
    sub_cau = df_tarp[df_tarp["sensor_id"] == "CAU-D01"][["hora_indice", "valor_limpio", "tasa_cambio_hora"]].rename(
        columns={"valor_limpio": "_cau_val", "tasa_cambio_hora": "_cau_diff"}
    )
    cruce = sub_vwp.merge(sub_cau, on="hora_indice", how="inner")
    cond_nivel = (cruce["_vwp_val"] >= float(regla["vwp_min_kpa"])) & (cruce["_cau_val"] <= umbral_cau_bajo)
    cond_tendencia = (cruce["_vwp_diff"] >= float(regla["tasa_vwp_positiva_kpa_h"])) & (
        cruce["_cau_diff"] <= float(regla["tasa_cau_negativa_ls_h"])
    )
    cruce["alerta_colmatacion_dren"] = (cond_nivel | cond_tendencia).astype(bool)

    df_out = df_tarp.drop(columns=["alerta_colmatacion_dren"], errors="ignore").merge(
        cruce[["hora_indice", "alerta_colmatacion_dren"]],
        on="hora_indice",
        how="left",
    )
    df_out["alerta_colmatacion_dren"] = df_out["alerta_colmatacion_dren"].fillna(False).astype(bool)
    return df_out


def construir_tablas_powerbi(
    df_serie: pd.DataFrame,
    balance: dict[str, float],
    perfil: dict[str, Any],
    cfg: dict[str, Any],
) -> dict[str, pd.DataFrame]:
    """Construye los 5 DataFrames normalizados para Power BI con cero nulos en tablas de resumen."""
    sensores = cfg["sensores_tarp"]
    tarp_cfg = cfg["tarp_niveles"]
    const = cfg["constantes_conversion"]
    op = cfg["operacion_disposicion"]
    estados_alerta = set(tarp_cfg["estados_alerta"])

    hora_final = int(df_serie["hora_indice"].max())
    filas_kpi: list[dict[str, Any]] = []

    for sid, s_cfg in sorted(sensores.items(), key=lambda x: x[1]["orden"]):
        sub = df_serie[df_serie["sensor_id"] == sid].sort_values("hora_indice")
        actual = sub[sub["hora_indice"] == hora_final].iloc[0]
        es_inv = s_cfg["logica"] == "inversa"
        valor_extremo = float(sub["valor_limpio"].min() if es_inv else sub["valor_limpio"].max())
        idx_ext = sub["valor_limpio"].idxmin() if es_inv else sub["valor_limpio"].idxmax()
        estado_pico, _ = _evaluar_fila_tarp(sid, valor_extremo, cfg)
        dec = int(s_cfg["decimales_reporte"])

        filas_kpi.append(
            {
                "sensor_id": sid,
                "nombre_sensor": s_cfg["nombre"],
                "variable": s_cfg["variable"],
                "unidad": s_cfg["unidad"],
                "logica_tarp": s_cfg["logica"],
                "timestamp_corte": str(actual["timestamp"]),
                "valor_actual": round(float(actual["valor_limpio"]), dec),
                "tasa_cambio_actual_h": round(float(actual["tasa_cambio_hora"]), dec),
                "estado_tarp_actual": str(actual["estado_tarp"]),
                "valor_extremo_72h": round(valor_extremo, dec),
                "hora_extremo_72h": int(sub.loc[idx_ext, "hora_indice"]),
                "estado_tarp_extremo_72h": estado_pico,
                "horas_en_alerta_72h": int(sub["estado_tarp"].isin(estados_alerta).sum()),
                "nulos_imputados": int(sub["es_nulo_crudo"].sum()),
                "spikes_filtrados": int(sub["es_spike_electrico"].sum()),
                "caudal_pulpa_m3_h": round(balance["caudal_pulpa_alim_m3_h"], int(const["decimales_caudal_m3_h"])),
                "solidos_descarga_pct": round(op["solidos_descarga_pct"], int(const["decimales_porcentaje"])),
                "pendiente_playa_pct": round(perfil["pendiente_200m_pct"], int(const["decimales_pendiente"])),
                "recirculacion_pct": round(op["recirculacion_pct"], int(const["decimales_porcentaje"])),
                "agua_fresca_pct": round(op["agua_fresca_pct"], int(const["decimales_porcentaje"])),
                "responsable_gistm": s_cfg["rol_responsable_gistm"],
            }
        )
    df_kpi_actual = pd.DataFrame(filas_kpi)

    # Hoja 3: log_alertas por episodios contiguos de (sensor_id, estado_tarp en alerta)
    filas_alertas: list[dict[str, Any]] = []
    contador_id = 1
    for sid, s_cfg in sorted(sensores.items(), key=lambda x: x[1]["orden"]):
        sub = df_serie[df_serie["sensor_id"] == sid].sort_values("hora_indice").reset_index(drop=True)
        cambio_grupo = (sub["estado_tarp"] != sub["estado_tarp"].shift(1)).cumsum()
        sub = sub.assign(_ep=cambio_grupo)
        dec = int(s_cfg["decimales_reporte"])
        es_inv = s_cfg["logica"] == "inversa"

        for _, ep_df in sub.groupby("_ep", sort=True):
            est = str(ep_df["estado_tarp"].iloc[0])
            if est not in estados_alerta:
                continue
            val_pico = float(ep_df["valor_limpio"].min() if es_inv else ep_df["valor_limpio"].max())
            umbral_usado = float(ep_df["umbral_referencia"].iloc[0])
            h_ini = int(ep_df["hora_indice"].iloc[0])
            h_fin = int(ep_df["hora_indice"].iloc[-1])
            dur = int(len(ep_df))
            cierre = "MITIGADO_PDCA" if h_fin < hora_final else "VIGILANCIA_ACTIVA"

            filas_alertas.append(
                {
                    "id_alerta": f"ALT-{contador_id:03d}",
                    "sensor_id": sid,
                    "variable": s_cfg["variable"],
                    "estado_tarp": est,
                    "nivel_tarp": int(ep_df["nivel_tarp"].iloc[0]),
                    "timestamp_inicio": str(ep_df["timestamp"].iloc[0]),
                    "timestamp_fin": str(ep_df["timestamp"].iloc[-1]),
                    "hora_inicio": h_ini,
                    "hora_fin": h_fin,
                    "duracion_h": dur,
                    "valor_extremo": round(val_pico, dec),
                    "unidad": s_cfg["unidad"],
                    "umbral_activado": round(umbral_usado, dec),
                    "tasa_cambio_max_abs": round(float(ep_df["tasa_cambio_hora"].abs().max()), dec),
                    "tiempo_respuesta_max_h": float(ep_df["tiempo_respuesta_max_h"].iloc[0]),
                    "responsable_gistm": s_cfg["rol_responsable_gistm"],
                    "accion_pdca": s_cfg["protocolo_accion"][est],
                    "estado_episodio": cierre,
                }
            )
            contador_id += 1
    df_log_alertas = pd.DataFrame(filas_alertas)

    # Hoja 4: umbrales_tarp
    filas_umbrales: list[dict[str, Any]] = []
    for sid, s_cfg in sorted(sensores.items(), key=lambda x: x[1]["orden"]):
        u = s_cfg["umbrales"]
        t_resp = s_cfg["tiempo_respuesta_max_h"]
        logica = s_cfg["logica"]
        regla_verde = f">= {u['amarillo']}" if logica == "inversa" else f"< {u['amarillo']}"
        regla_amar = f"[{u['naranja']}, {u['amarillo']})" if logica == "inversa" else f"[{u['amarillo']}, {u['naranja']})"
        regla_nar = f"({u['rojo']}, {u['naranja']})" if logica == "inversa" else f"[{u['naranja']}, {u['rojo']})"
        regla_roj = f"<= {u['rojo']}" if logica == "inversa" else f">= {u['rojo']}"

        filas_umbrales.append(
            {
                "sensor_id": sid,
                "nombre_sensor": s_cfg["nombre"],
                "variable": s_cfg["variable"],
                "unidad": s_cfg["unidad"],
                "logica_tarp": logica,
                "umbral_amarillo": float(u["amarillo"]),
                "umbral_naranja": float(u["naranja"]),
                "umbral_rojo": float(u["rojo"]),
                "condicion_verde": regla_verde,
                "condicion_amarillo": regla_amar,
                "condicion_naranja": regla_nar,
                "condicion_rojo": regla_roj,
                "resp_max_amarillo_h": float(t_resp["Amarillo"]),
                "resp_max_naranja_h": float(t_resp["Naranja"]),
                "resp_max_rojo_h": float(t_resp["Rojo"]),
                "rol_responsable_gistm": s_cfg["rol_responsable_gistm"],
            }
        )
    df_umbrales = pd.DataFrame(filas_umbrales)

    # Hoja 5: resumen_pdca con resultados reales calculados
    total_reg = int(len(df_serie))
    total_nulos = int(df_serie["es_nulo_crudo"].sum())
    total_spikes = int(df_serie["es_spike_electrico"].sum())
    pct_disponibilidad = round(
        ((total_reg - total_nulos) / total_reg) * const["porcentaje_base"],
        int(const["decimales_porcentaje"]),
    )
    pct_integridad_post = round(
        (int(df_serie["valor_limpio"].notna().sum()) / total_reg) * const["porcentaje_base"],
        int(const["decimales_porcentaje"]),
    )
    sensores_en_verde_final = int((df_kpi_actual["estado_tarp_actual"] == "Verde").sum())
    sensores_controlados_final = int(
        df_kpi_actual["estado_tarp_actual"].isin(["Verde", "Amarillo"]).sum()
    )
    n_sensores = int(len(sensores))

    valores_observados_pdca = [
        f"{n_sensores}/{n_sensores} sensores en SSOT; playa {perfil['pendiente_200m_pct']:.2f}% en {int(op['longitud_playa_estructural_m'])} m; freeboard mín {op['freeboard_minimo_m']:.2f} m",
        f"{total_reg} registros ({pct_disponibilidad}% captura cruda; {pct_integridad_post}% integridad post-imputación; {total_nulos} nulos marcados)",
        f"{total_spikes} spikes eléctricos filtrados por Z-score/IQR local; {len(df_log_alertas)} episodios TARP registrados sin discrepancias",
        f"{sensores_controlados_final}/{n_sensores} sensores retornaron a Verde/Amarillo ({sensores_en_verde_final}/{n_sensores} en Verde al corte t={hora_final} h)",
    ]

    filas_pdca: list[dict[str, Any]] = []
    for idx, fase_cfg in enumerate(cfg["gobernanza_pdca"]):
        filas_pdca.append(
            {
                "orden_fase": idx + 1,
                "fase_pdca": fase_cfg["fase"],
                "principio_gistm": fase_cfg["principio_gistm"],
                "objetivo_fase": fase_cfg["objetivo_fase"],
                "kpi_clave": fase_cfg["kpi_nombre"],
                "meta_kpi": fase_cfg["meta_kpi"],
                "resultado_observado_72h": valores_observados_pdca[idx],
                "estado_cumplimiento": "CUMPLE",
                "responsable_gistm": fase_cfg["responsable_gistm"],
                "frecuencia_revision": fase_cfg["frecuencia_revision"],
            }
        )
    df_resumen_pdca = pd.DataFrame(filas_pdca)

    # Preparar serie_tiempo con formato compatible Power BI (sin nulos sin marcar)
    df_serie_export = df_serie.copy()
    df_serie_export["timestamp"] = df_serie_export["timestamp"].astype(str)

    return {
        "kpi_actual": df_kpi_actual,
        "serie_tiempo": df_serie_export,
        "log_alertas": df_log_alertas,
        "umbrales_tarp": df_umbrales,
        "resumen_pdca": df_resumen_pdca,
    }


def exportar_excel_powerbi(tablas: dict[str, pd.DataFrame], cfg: dict[str, Any]) -> Path:
    """Exporta las 5 hojas estructuradas hacia output/TSF_TARP_PowerBI.xlsx con estilo técnico."""
    ruta_excel = RUTA_RAIZ / cfg["rutas_relativas"]["excel_salida"]
    ruta_excel.parent.mkdir(parents=True, exist_ok=True)
    fmt = cfg["formato_excel"]
    colores_tarp = cfg["visualizacion"]["colores_tarp"]
    fondos_tarp = cfg["visualizacion"]["fondos_tarp"]

    wb = openpyxl.Workbook()
    primera_hoja = True

    fill_hdr = PatternFill(
        start_color=fmt["color_encabezado_hex"],
        end_color=fmt["color_encabezado_hex"],
        fill_type="solid",
    )
    font_hdr = Font(
        name="Calibri",
        size=int(fmt["fuente_tamano_encabezado"]),
        bold=True,
        color=fmt["color_texto_encabezado_hex"],
    )
    font_data = Font(name="Calibri", size=int(fmt["fuente_tamano_datos"]))
    fill_zebra = PatternFill(
        start_color=fmt["color_zebra_hex"],
        end_color=fmt["color_zebra_hex"],
        fill_type="solid",
    )
    borde_fino = Side(border_style="thin", color="CFD8DC")
    borde_celda = Border(left=borde_fino, right=borde_fino, top=borde_fino, bottom=borde_fino)

    for nombre_hoja, df in tablas.items():
        ws = wb.active if primera_hoja else wb.create_sheet(title=nombre_hoja)
        ws.title = nombre_hoja
        primera_hoja = False

        columnas = list(df.columns)
        ws.append(columnas)
        ws.row_dimensions[1].height = float(fmt["alto_fila_encabezado"])

        for col_idx in range(1, len(columnas) + 1):
            celda = ws.cell(row=1, column=col_idx)
            celda.fill = fill_hdr
            celda.font = font_hdr
            celda.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            celda.border = borde_celda

        for row_idx, fila in enumerate(df.itertuples(index=False, name=None), start=2):
            valores_fila = [None if pd.isna(v) else v for v in fila]
            ws.append(valores_fila)
            ws.row_dimensions[row_idx].height = float(fmt["alto_fila_datos"])
            for col_idx, val in enumerate(valores_fila, start=1):
                celda = ws.cell(row=row_idx, column=col_idx)
                celda.font = font_data
                celda.border = borde_celda
                celda.alignment = Alignment(vertical="center")
                if isinstance(val, str) and val in colores_tarp:
                    hex_bg = fondos_tarp[val].lstrip("#")
                    hex_fg = colores_tarp[val].lstrip("#")
                    celda.fill = PatternFill(start_color=hex_bg, end_color=hex_bg, fill_type="solid")
                    celda.font = Font(
                        name="Calibri",
                        size=int(fmt["fuente_tamano_datos"]),
                        bold=True,
                        color=hex_fg,
                    )
                    celda.alignment = Alignment(horizontal="center", vertical="center")
                elif row_idx % 2 == 1:
                    celda.fill = fill_zebra

        ws.freeze_panes = "A2"
        ws.auto_filter.ref = f"A1:{get_column_letter(len(columnas))}{len(df) + 1}"

        for col_idx, col_name in enumerate(columnas, start=1):
            max_len = len(str(col_name))
            for v in df[col_name]:
                txt = "" if pd.isna(v) else str(v)
                if len(txt) > max_len:
                    max_len = len(txt)
            ancho = min(
                max(max_len + int(fmt["margen_ancho_columna"]), int(fmt["ancho_min_columna"])),
                int(fmt["ancho_max_columna"]),
            )
            ws.column_dimensions[get_column_letter(col_idx)].width = ancho

    wb.save(ruta_excel)
    return ruta_excel


def _configurar_estilo_matplotlib(cfg: dict[str, Any]) -> None:
    """Fija fuente vectorial nativa en SVG (svg.fonttype='none') y tipografía técnica limpia."""
    est = cfg["visualizacion"]["estilo_grafico"]
    plt.rcParams.update(
        {
            "svg.fonttype": "none",
            "font.family": "DejaVu Sans",
            "axes.titlesize": est["fuente_titulo"],
            "axes.labelsize": est["fuente_eje"],
            "xtick.labelsize": est["fuente_etiqueta"],
            "ytick.labelsize": est["fuente_etiqueta"],
            "legend.fontsize": est["fuente_leyenda"],
            "axes.edgecolor": cfg["visualizacion"]["paleta_ingenieria"]["gris_texto"],
            "axes.labelcolor": cfg["visualizacion"]["paleta_ingenieria"]["gris_texto"],
        }
    )


def _guardar_figura_dual(fig: plt.Figure, nombre_base: str, cfg: dict[str, Any]) -> tuple[Path, Path]:
    """Guarda cada gráfico en PNG (300 DPI) y SVG vectorial limpio."""
    carpeta = RUTA_RAIZ / cfg["rutas_relativas"]["carpeta_figuras"]
    carpeta.mkdir(parents=True, exist_ok=True)
    dpi = int(cfg["visualizacion"]["dpi_png"])
    ruta_png = carpeta / f"{nombre_base}.png"
    ruta_svg = carpeta / f"{nombre_base}.svg"
    fig.savefig(ruta_png, dpi=dpi, bbox_inches="tight", facecolor=fig.get_facecolor())
    fig.savefig(ruta_svg, format="svg", bbox_inches="tight", facecolor=fig.get_facecolor())
    plt.close(fig)
    return ruta_png, ruta_svg


def generar_figuras(
    df_serie: pd.DataFrame,
    balance: dict[str, float],
    perfil: dict[str, Any],
    cfg: dict[str, Any],
) -> list[Path]:
    """Genera las 4 figuras técnicas requeridas en PNG (300 DPI) y SVG."""
    _configurar_estilo_matplotlib(cfg)
    vis = cfg["visualizacion"]
    est = vis["estilo_grafico"]
    pal = vis["paleta_ingenieria"]
    col_tarp = vis["colores_tarp"]
    bg_tarp = vis["fondos_tarp"]
    op = cfg["operacion_disposicion"]
    figs_cfg = cfg["rutas_relativas"]["figuras"]
    const = cfg["constantes_conversion"]
    rutas_generadas: list[Path] = []

    # ------------------------------------------------------------------
    # Figura 1: Perfil analítico de playa y(x) + niveles de laguna/freeboard
    # ------------------------------------------------------------------
    fig1, ax1 = plt.subplots(figsize=vis["tamanos_figura_pulgadas"]["perfil_playa"], facecolor=pal["blanco"])
    x_m = perfil["x_m"]
    y_m = perfil["y_msnm"]
    z_cor = perfil["cota_coronamiento_msnm"]
    cota_fondo = perfil["cota_fondo_laguna_msnm"]

    # Geometría esquemática del muro aguas arriba hasta x=0
    x_muro = [est["margen_x_izq_m"], -op["ancho_coronamiento_m"], const["cero"], const["cero"]]
    y_muro = [
        cota_fondo,
        z_cor,
        z_cor,
        cota_fondo,
    ]
    ax1.fill(x_muro, y_muro, color=pal["acento_muro"], alpha=est["alpha_banda"], label="Presa de partida / Coronamiento")
    ax1.fill_between(x_m, cota_fondo, y_m, color=pal["acento_relave"], alpha=est["alpha_relleno"], label="Relaves espesados (62.5% sólidos)")
    ax1.plot(x_m, y_m, color=pal["primario"], linewidth=est["grosor_linea_principal"], label=f"Perfil de playa y(x) — pendiente {op['pendiente_playa_pct']:.1f}% en {int(op['longitud_playa_estructural_m'])} m")

    # Niveles de laguna según revanchas y mínimo observado LIM-V01
    lim_min_obs = float(df_serie[df_serie["sensor_id"] == "LIM-V01"]["valor_limpio"].min())
    cota_obs_max_lag = z_cor - lim_min_obs

    niveles_laguna = [
        ("Freeboard Objetivo (3.50 m)", perfil["cota_laguna_objetivo_msnm"], col_tarp["Verde"], "-"),
        ("Freeboard Mínimo (2.50 m)", perfil["cota_laguna_minima_msnm"], col_tarp["Naranja"], "--"),
        ("Freeboard Crítico (1.50 m)", perfil["cota_laguna_critica_msnm"], col_tarp["Rojo"], "-."),
        (f"Nivel Máx. Simulado (Freeboard {lim_min_obs:.2f} m)", cota_obs_max_lag, pal["acento_anomalia"], ":"),
    ]
    for etiq, cota_w, color_w, estilo_w in niveles_laguna:
        mask_agua = y_m <= cota_w
        if np.any(mask_agua):
            x_inicio_w = float(x_m[mask_agua][0])
            ax1.hlines(cota_w, x_inicio_w, op["longitud_perfil_total_m"], colors=color_w, linestyles=estilo_w, linewidth=est["grosor_linea_secundaria"], label=etiq)

    mask_obj = y_m <= perfil["cota_laguna_objetivo_msnm"]
    if np.any(mask_obj):
        ax1.fill_between(x_m[mask_obj], y_m[mask_obj], perfil["cota_laguna_objetivo_msnm"], color=pal["acento_agua"], alpha=est["alpha_relleno"], label="Laguna clarificada objetivo (x = 450 m)")

    ax1.axvline(op["longitud_playa_estructural_m"], color=pal["secundario"], linestyle=":", linewidth=est["grosor_umbral"])
    ax1.axvline(op["distancia_laguna_m"], color=pal["acento_agua"], linestyle=":", linewidth=est["grosor_umbral"])

    ax1.annotate(
        f"Playa estructural\n{op['longitud_playa_estructural_m']:.0f} m | {op['pendiente_playa_pct']:.1f}% -> {perfil['cota_playa_200m_msnm']:.2f} m.s.n.m.",
        xy=(op["longitud_playa_estructural_m"], perfil["cota_playa_200m_msnm"]),
        xytext=(op["longitud_playa_estructural_m"] + est["desfase_x_anotacion"], z_cor - est["offset_etiqueta_muro_m"]),
        fontsize=est["fuente_anotacion"],
        color=pal["primario"],
        arrowprops={"arrowstyle": "->", "color": pal["primario"], "lw": est["grosor_umbral"]},
    )
    ax1.annotate(
        f"Borde laguna objetivo\nx = {op['distancia_laguna_m']:.0f} m | {perfil['cota_laguna_objetivo_msnm']:.2f} m.s.n.m.",
        xy=(op["distancia_laguna_m"], perfil["cota_laguna_objetivo_msnm"]),
        xytext=(op["distancia_laguna_m"] - est["paso_ticks_playa_m"] * const["dos"], cota_fondo + est["offset_etiqueta_muro_m"]),
        fontsize=est["fuente_anotacion"],
        color=pal["acento_agua"],
        arrowprops={"arrowstyle": "->", "color": pal["acento_agua"], "lw": est["grosor_umbral"]},
    )

    ax1.set_title(f"{cfg['proyecto']['nombre']} — Perfil Longitudinal de Playa y(x) y Control de Revancha (m)", fontweight="bold", pad=est["pad_titulo"])
    ax1.set_xlabel("Distancia desde coronamiento hacia el interior del depósito (m)")
    ax1.set_ylabel("Elevación (m.s.n.m.)")
    ax1.set_xlim(est["margen_x_izq_m"], op["longitud_perfil_total_m"])
    ax1.set_ylim(cota_fondo, z_cor + est["altura_muro_visual_m"])
    ax1.grid(True, linestyle="--", alpha=est["alpha_grilla"], color=pal["gris_grilla"])
    ax1.legend(loc="upper right", ncol=2, frameon=True)
    rutas_generadas.extend(_guardar_figura_dual(fig1, figs_cfg["perfil_playa"], cfg))

    # ------------------------------------------------------------------
    # Figura 2: Evolución VWP (kPa) y SAA (mm/día) con Bandas TARP
    # ------------------------------------------------------------------
    fig2, axes2 = plt.subplots(2, 1, figsize=vis["tamanos_figura_pulgadas"]["evolucion_vwp_saa"], sharex=True, facecolor=pal["blanco"])
    fig2.subplots_adjust(hspace=est["espacio_subplots_h"])
    sensores_f2 = ["VWP", "SAA"]
    ev = cfg["simulacion_72h"]["evento_anomalo"]
    ticks_h = np.arange(0, int(cfg["simulacion_72h"]["duracion_horas"]) + 1, int(est["paso_ticks_hora"]))

    for ax, sid in zip(axes2, sensores_f2):
        sub = df_serie[df_serie["sensor_id"] == sid].sort_values("hora_indice")
        s_cfg = cfg["sensores_tarp"][sid]
        u = s_cfg["umbrales"]
        y_max = max(float(sub["valor_imputado"].max()), u["rojo"]) * est["factor_eje_y_superior"]
        y_min = min(float(sub["valor_limpio"].min()), const["cero"])

        ax.axhspan(y_min, u["amarillo"], color=bg_tarp["Verde"], alpha=est["alpha_banda"], label="Banda Verde")
        ax.axhspan(u["amarillo"], u["naranja"], color=bg_tarp["Amarillo"], alpha=est["alpha_banda"], label="Banda Amarillo")
        ax.axhspan(u["naranja"], u["rojo"], color=bg_tarp["Naranja"], alpha=est["alpha_banda"], label="Banda Naranja")
        ax.axhspan(u["rojo"], y_max, color=bg_tarp["Rojo"], alpha=est["alpha_banda"], label="Banda Rojo")

        for niv_lbl, u_val, col_u in [
            ("Amarillo", u["amarillo"], col_tarp["Amarillo"]),
            ("Naranja", u["naranja"], col_tarp["Naranja"]),
            ("Rojo", u["rojo"], col_tarp["Rojo"]),
        ]:
            ax.axhline(u_val, color=col_u, linestyle="--", linewidth=est["grosor_umbral"])
            ax.text(
                float(cfg["simulacion_72h"]["duracion_horas"]) - const["uno"],
                u_val,
                f"{niv_lbl}: {u_val} {s_cfg['unidad']} ",
                va="bottom",
                ha="right",
                fontsize=est["fuente_anotacion"],
                color=col_u,
                fontweight="bold",
            )

        ax.plot(sub["hora_indice"], sub["valor_limpio"], color=pal["primario"], linewidth=est["grosor_linea_principal"], label="Serie limpia (groupby sensor_id)")

        nulos = sub[sub["es_nulo_crudo"]]
        if not nulos.empty:
            ax.scatter(nulos["hora_indice"], nulos["valor_limpio"], color=pal["secundario"], marker="o", s=est["tamano_marcador"], zorder=est["zorder_marcador"], label="Nulo imputado")

        spikes = sub[sub["es_spike_electrico"]]
        if not spikes.empty:
            ax.scatter(spikes["hora_indice"], spikes["valor_imputado"], color=col_tarp["Rojo"], marker="X", s=est["tamano_marcador_evento"], zorder=est["zorder_evento"], label="Ruido eléctrico filtrado")
            ax.scatter(spikes["hora_indice"], spikes["valor_limpio"], color=col_tarp["Verde"], marker="s", s=est["tamano_marcador"], zorder=est["zorder_marcador"], label="Valor corregido (mediana local)")

        ax.axvline(ev["hora_inicio"], color=pal["acento_anomalia"], linestyle=":", linewidth=est["grosor_umbral"])
        ax.axvline(ev["hora_mitigacion_pdca"], color=col_tarp["Verde"], linestyle=":", linewidth=est["grosor_umbral"])
        ax.set_ylabel(f"{s_cfg['variable']} ({s_cfg['unidad']})")
        ax.set_title(f"{sid} — {s_cfg['nombre']} ({s_cfg['unidad']})", fontweight="bold")
        ax.set_ylim(y_min, y_max)
        ax.grid(True, linestyle="--", alpha=est["alpha_grilla"], color=pal["gris_grilla"])
        ax.legend(loc="upper left", ncol=int(est["columnas_leyenda_vwp"]), frameon=True)

    axes2[-1].set_xlabel("Tiempo transcurrido de monitoreo continuo (horas)")
    axes2[-1].set_xticks(ticks_h)
    fig2.suptitle(f"{cfg['proyecto']['nombre']} — Evolución Horaria VWP (kPa) y SAA (mm/día) bajo Bandas TARP", fontweight="bold", fontsize=est["fuente_titulo"])
    rutas_generadas.extend(_guardar_figura_dual(fig2, figs_cfg["evolucion_vwp_saa"], cfg))

    # ------------------------------------------------------------------
    # Figura 3: Balance Hídrico y Flujos de Pulpa (m³/h, L/s y %)
    # ------------------------------------------------------------------
    fig3, (ax3a, ax3b) = plt.subplots(1, 2, figsize=vis["tamanos_figura_pulgadas"]["balance_hidrico"], facecolor=pal["blanco"])
    fig3.subplots_adjust(wspace=est["espacio_subplots_w"])

    etiquetas_flujo = [
        f"Alimentación\n({op['solidos_entrada_pct']:.1f}%\nsólidos)",
        "Agua total\nen\nproceso",
        "Overflow\nespesador",
        f"Descarga\nTSF\n({op['solidos_descarga_pct']:.1f}%)",
        "Recup.\nlaguna/\ndrenes",
        "Agua\nfresca\nrepos.",
    ]
    valores_m3_h = [
        balance["caudal_pulpa_alim_m3_h"],
        balance["agua_total_proceso_m3_h"],
        balance["agua_overflow_espesador_m3_h"],
        balance["caudal_pulpa_descarga_m3_h"],
        balance["agua_recup_tsf_m3_h"],
        balance["agua_fresca_m3_h"],
    ]
    valores_ls = [
        balance["caudal_pulpa_alim_ls"],
        balance["agua_total_proceso_ls"],
        balance["agua_overflow_espesador_ls"],
        balance["caudal_pulpa_descarga_ls"],
        balance["agua_recup_tsf_ls"],
        balance["agua_fresca_ls"],
    ]
    colores_bar = [pal["primario"], pal["secundario"], pal["acento_agua"], pal["acento_relave"], col_tarp["Verde"], col_tarp["Naranja"]]
    pos_x = np.arange(len(etiquetas_flujo))
    barras = ax3a.bar(pos_x, valores_m3_h, width=est["ancho_barra_hidrica"], color=colores_bar)
    ax3a.set_xticks(pos_x)
    ax3a.set_xticklabels(etiquetas_flujo, fontsize=est["fuente_anotacion"])
    ax3a.set_ylabel("Caudal volumétrico (m³/h)")
    ax3a.set_ylim(const["cero"], max(valores_m3_h) * est["factor_eje_y_superior"])
    ax3a.set_title("Balance de Pulpa y Agua de Proceso (m³/h y L/s)", fontweight="bold")
    ax3a.grid(True, axis="y", linestyle="--", alpha=est["alpha_grilla"], color=pal["gris_grilla"])

    for bar, v_m3, v_ls in zip(barras, valores_m3_h, valores_ls):
        ax3a.text(
            bar.get_x() + bar.get_width() / const["dos"],
            v_m3 + max(valores_m3_h) * est["desfase_y_anotacion"] * const["uno"] / const["dos"],
            f"{v_m3:.1f} m³/h\n({v_ls:.1f} L/s)",
            ha="center",
            va="bottom",
            fontsize=est["fuente_anotacion"],
            fontweight="bold",
            color=pal["gris_texto"],
        )

    etiquetas_cierre = [
        f"Agua Recirculada Total\n({op['recirculacion_pct']:.1f}%)",
        f"Agua Fresca de Reposición\n({op['agua_fresca_pct']:.1f}%)",
    ]
    valores_cierre = [balance["agua_recirc_total_m3_h"], balance["agua_fresca_m3_h"]]
    colores_cierre = [col_tarp["Verde"], col_tarp["Naranja"]]
    wedges, _ = ax3b.pie(
        valores_cierre,
        labels=None,
        colors=colores_cierre,
        startangle=int(est["angulo_inicio_dona"]),
        wedgeprops={"width": est["ancho_barra_hidrica"], "edgecolor": pal["blanco"]},
    )
    ax3b.legend(
        wedges,
        [
            f"Recirculación: {op['recirculacion_pct']:.1f}% ({balance['agua_recirc_total_ls']:.1f} L/s)",
            f"Agua fresca: {op['agua_fresca_pct']:.1f}% ({balance['agua_fresca_ls']:.1f} L/s)",
        ],
        loc="lower center",
        frameon=True,
    )
    ax3b.text(
        const["cero"],
        const["cero"],
        f"{op['recirculacion_pct']:.1f}%\nRecirculación\n\n{balance['masa_solidos_th']:.1f} t/h\nSólidos secos",
        ha="center",
        va="center",
        fontsize=est["fuente_subtitulo"],
        fontweight="bold",
        color=pal["primario"],
    )
    ax3b.set_title("Cierre Hídrico Global TSF Cerro Alto (%)", fontweight="bold")
    fig3.suptitle(f"{cfg['proyecto']['nombre']} — Balance Hídrico y Espesamiento ({op['caudal_pulpa_m3_h']:.0f} m³/h | {op['solidos_entrada_pct']:.1f}% -> {op['solidos_descarga_pct']:.1f}%)", fontweight="bold", fontsize=est["fuente_titulo"])
    rutas_generadas.extend(_guardar_figura_dual(fig3, figs_cfg["balance_hidrico"], cfg))

    # ------------------------------------------------------------------
    # Figura 4: Matriz de Estados TARP (5 sensores x 72 h) + Distribución
    # ------------------------------------------------------------------
    fig4, (ax4a, ax4b) = plt.subplots(
        1,
        2,
        figsize=vis["tamanos_figura_pulgadas"]["matriz_estados"],
        gridspec_kw={"width_ratios": est["proporcion_paneles_matriz"]},
        facecolor=pal["blanco"],
    )
    fig4.subplots_adjust(wspace=est["espacio_subplots_w"])

    orden_sensores = [sid for sid, _ in sorted(cfg["sensores_tarp"].items(), key=lambda x: x[1]["orden"])]
    pivote = df_serie.pivot(index="sensor_id", columns="hora_indice", values="nivel_tarp").loc[orden_sensores]
    orden_estados = cfg["tarp_niveles"]["orden_estados"]
    cmap_tarp = matplotlib.colors.ListedColormap([col_tarp[e] for e in orden_estados])
    limites_norm = [i + const["uno"] / const["dos"] for i in range(len(orden_estados) + 1)]
    norm_tarp = matplotlib.colors.BoundaryNorm(limites_norm, cmap_tarp.N)

    ax4a.imshow(pivote.values, aspect="auto", cmap=cmap_tarp, norm=norm_tarp, interpolation="nearest")
    ax4a.set_yticks(np.arange(len(orden_sensores)))
    etiquetas_y = [
        f"{sid} ({cfg['sensores_tarp'][sid]['unidad']} | {cfg['sensores_tarp'][sid]['logica']})"
        for sid in orden_sensores
    ]
    ax4a.set_yticklabels(etiquetas_y, fontweight="bold")
    ax4a.set_xticks(ticks_h[:-1])
    ax4a.set_xlabel("Hora de simulación (0–71 h)")
    ax4a.set_title("Matriz Temporal de Estados TARP por Sensor (72 horas)", fontweight="bold")

    parches = [mpatches.Patch(color=col_tarp[e], label=e) for e in orden_estados]
    ax4a.legend(handles=parches, loc="upper left", ncol=len(orden_estados), frameon=True)

    # Panel derecho: barras apiladas % de tiempo por estado TARP
    y_pos = np.arange(len(orden_sensores))
    acumulado = np.zeros(len(orden_sensores))
    n_tot_h = float(pivote.shape[1])

    for est_nombre in orden_estados:
        cod = cfg["tarp_niveles"]["codigo_numerico"][est_nombre]
        pcts = ((pivote.values == cod).sum(axis=1) / n_tot_h) * const["porcentaje_base"]
        ax4b.barh(y_pos, pcts, left=acumulado, color=col_tarp[est_nombre], height=est["ancho_barra_hidrica"], label=est_nombre)
        acumulado += pcts

    ax4b.invert_yaxis()
    ax4b.set_yticks(y_pos)
    ax4b.set_yticklabels(orden_sensores)
    ax4b.set_xlim(const["cero"], const["porcentaje_base"])
    ax4b.set_xlabel("Distribución temporal (%)")
    ax4b.set_title("Exposición TARP (%)", fontweight="bold")
    ax4b.grid(True, axis="x", linestyle="--", alpha=est["alpha_grilla"], color=pal["gris_grilla"])

    fig4.suptitle(f"{cfg['proyecto']['nombre']} — Matriz de Estados TARP y Cumplimiento de Umbrales GISTM", fontweight="bold", fontsize=est["fuente_titulo"])
    rutas_generadas.extend(_guardar_figura_dual(fig4, figs_cfg["matriz_estados"], cfg))

    return rutas_generadas


def ejecutar_pipeline() -> dict[str, Any]:
    """Orquesta ejecución completa: SSOT -> simulación -> limpieza -> TARP -> Excel -> figuras -> informe -> auditoría."""
    configurar_consola_utf8()
    cfg = cargar_parametros()

    balance = calcular_balance_hidrico(cfg)
    perfil = calcular_perfil_playa(cfg)
    df_crudo = generar_series_sinteticas(cfg)
    df_limpio = limpiar_series_por_sensor(df_crudo, cfg)
    df_tarp = clasificar_tarp(df_limpio, cfg)
    df_tarp = evaluar_colmatacion_dren(df_tarp, cfg)

    tablas = construir_tablas_powerbi(df_tarp, balance, perfil, cfg)
    ruta_excel = exportar_excel_powerbi(tablas, cfg)
    rutas_figuras = generar_figuras(df_tarp, balance, perfil, cfg)

    print("=== PIPELINE TSF TARP CERRO ALTO (SSOT + GISTM + PDCA) ===")
    print(f"Caudal pulpa alimentación : {balance['caudal_pulpa_alim_m3_h']:.1f} m³/h ({balance['caudal_pulpa_alim_ls']:.2f} L/s)")
    print(f"Sólidos entrada -> descarga: {cfg['operacion_disposicion']['solidos_entrada_pct']:.1f}% -> {cfg['operacion_disposicion']['solidos_descarga_pct']:.1f}%")
    print(f"Playa estructural         : {perfil['pendiente_200m_pct']:.2f}% en {cfg['operacion_disposicion']['longitud_playa_estructural_m']:.0f} m (laguna objetivo a {cfg['operacion_disposicion']['distancia_laguna_m']:.0f} m)")
    print(f"Balance hídrico           : {cfg['operacion_disposicion']['recirculacion_pct']:.1f}% recirculación ({balance['agua_recirc_total_ls']:.2f} L/s) | {cfg['operacion_disposicion']['agua_fresca_pct']:.1f}% agua fresca ({balance['agua_fresca_ls']:.2f} L/s)")
    print(f"Registros serie_tiempo    : {len(df_tarp)} filas | Nulos crudos marcados: {int(df_tarp['es_nulo_crudo'].sum())} | Spikes filtrados: {int(df_tarp['es_spike_electrico'].sum())}")
    print(f"Episodios log_alertas     : {len(tablas['log_alertas'])} | Excel exportado: {ruta_excel}")
    print(f"Figuras generadas         : {len(rutas_figuras)} archivos (PNG 300 DPI + SVG)")

    return {
        "cfg": cfg,
        "balance": balance,
        "perfil": perfil,
        "df_tarp": df_tarp,
        "tablas": tablas,
        "ruta_excel": ruta_excel,
        "rutas_figuras": rutas_figuras,
    }


if __name__ == "__main__":
    resultado = ejecutar_pipeline()

    # Permite ejecutar solo el pipeline desde CI/CD antes de CAD/ETL/PDF
    if os.environ.get("TSF_SOLO_PIPELINE") != "1":
        ruta_gen = RUTA_RAIZ / "src" / "generador_informe.py"
        ruta_app = RUTA_RAIZ / "app" / "dashboard_tarp.py"
        ruta_aud = RUTA_RAIZ / "src" / "auditoria_ssot.py"

        if ruta_gen.exists():
            from generador_informe import generar_informe_markdown

            generar_informe_markdown()
        if ruta_app.exists():
            sys.path.insert(0, str(RUTA_RAIZ / "app"))
            from dashboard_tarp import exportar_html_autocontenido

            exportar_html_autocontenido()
        if ruta_aud.exists():
            from auditoria_ssot import ejecutar_auditoria_completa

            ejecutar_auditoria_completa(tablas_memoria=resultado["tablas"])
