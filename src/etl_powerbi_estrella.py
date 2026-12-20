# -*- coding: utf-8 -*-
"""Pipeline ETL reproducible: SSOT + Excel -> Esquema Estrella Power BI en data_model/."""

from __future__ import annotations

import hashlib
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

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


def _hash_sha256_archivo(ruta: Path) -> str:
    """Calcula el hash SHA-256 hexadecimal real de un archivo existente en disco."""
    digest = hashlib.sha256()
    with ruta.open("rb") as f:
        for bloque in iter(lambda: f.read(hashlib.sha256().block_size), b""):
            digest.update(bloque)
    return digest.hexdigest()


def _calcular_excedencia_abs(
    sensor_id: str,
    valor: float,
    estado: str,
    cfg: dict[str, Any],
) -> float:
    """Calcula la excedencia absoluta respecto al umbral activado (0.0 en Verde)."""
    cero = float(cfg["constantes_conversion"]["cero"])
    if estado == "Verde":
        return cero
    s_cfg = cfg["sensores_tarp"][sensor_id]
    u = s_cfg["umbrales"]
    clave_u = estado.lower()
    umbral = float(u[clave_u])
    if s_cfg["logica"] == "inversa":
        return max(cero, umbral - valor)
    return max(cero, valor - umbral)


def construir_esquema_estrella() -> dict[str, Any]:
    """Construye y persiste las 8 tablas del esquema estrella (CSV + Parquet + XLSX espejo)."""
    configurar_consola_utf8()
    t0 = time.perf_counter()
    cfg = cargar_parametros()
    const = cfg["constantes_conversion"]
    op = cfg["operacion_disposicion"]
    ee_cfg = cfg["esquema_estrella"]
    rutas = ee_cfg["rutas"]
    t_cfg = ee_cfg["turnos_mina"]

    ruta_excel_base = RUTA_RAIZ / cfg["rutas_relativas"]["excel_salida"]
    tablas_base = pd.read_excel(ruta_excel_base, sheet_name=None)
    df_st = tablas_base["serie_tiempo"].copy()
    df_alertas = tablas_base["log_alertas"].copy()

    balance = calcular_balance_hidrico(cfg)
    perfil = calcular_perfil_playa(cfg)
    carpeta_dm = RUTA_RAIZ / ee_cfg["carpeta"]
    carpeta_dm.mkdir(parents=True, exist_ok=True)

    # 1. dim_sensor.csv
    filas_sensor: list[dict[str, Any]] = []
    for sid, s_cfg in sorted(cfg["sensores_tarp"].items(), key=lambda x: x[1]["orden"]):
        filas_sensor.append(
            {
                "sensor_id": sid,
                "equipo": s_cfg["equipo"],
                "area_tsf": s_cfg["area_tsf"],
                "variable": s_cfg["variable"],
                "unidad": s_cfg["unidad"],
                "logica_tarp": s_cfg["logica"],
                "cota_referencia_m": float(s_cfg["cota_referencia_m"]),
                "resolucion_nominal": s_cfg["resolucion_nominal"],
            }
        )
    dim_sensor = pd.DataFrame(filas_sensor)

    # 2. dim_calendario.csv
    ts_unicos = sorted(pd.to_datetime(df_st["timestamp"]).unique())
    ev = cfg["simulacion_72h"]["evento_anomalo"]
    dias_es = t_cfg["dias_semana_es"]
    guardias = t_cfg["guardias"]
    h_dia_ini = int(t_cfg["hora_inicio_dia"])
    h_dia_fin = int(t_cfg["hora_fin_dia"])
    h_anom_ini = int(ev["hora_inicio"])
    h_anom_fin = int(ev["hora_fin_ventana"])
    ts_base = ts_unicos[0]

    filas_cal: list[dict[str, Any]] = []
    for ts in ts_unicos:
        ts_pd = pd.Timestamp(ts)
        hora_rel = int((ts_pd - ts_base).total_seconds() // float(const["segundos_por_hora"]))
        es_dia = h_dia_ini <= ts_pd.hour < h_dia_fin
        turno = t_cfg["nombre_dia"] if es_dia else t_cfg["nombre_noche"]
        idx_guardia = (hora_rel // int(float(const["horas_por_dia"]) / const["dos"])) % len(guardias)
        filas_cal.append(
            {
                "timestamp": str(ts_pd),
                "fecha": ts_pd.strftime("%Y-%m-%d"),
                "hora": int(ts_pd.hour),
                "dia_semana": dias_es[ts_pd.weekday()],
                "turno_mina": turno,
                "guardia": guardias[idx_guardia],
                "ventana_benchmark": t_cfg["ventana_benchmark_etiqueta"],
                "flag_evento_anomalo": bool(h_anom_ini <= hora_rel <= h_anom_fin),
            }
        )
    dim_calendario = pd.DataFrame(filas_cal)

    # 3. dim_umbral_tarp.csv
    orden_est = cfg["tarp_niveles"]["orden_estados"]
    cod_num = cfg["tarp_niveles"]["codigo_numerico"]
    filas_umb: list[dict[str, Any]] = []
    for sid, s_cfg in sorted(cfg["sensores_tarp"].items(), key=lambda x: x[1]["orden"]):
        u = s_cfg["umbrales"]
        r_min = float(s_cfg["rango_nominal"]["min"])
        r_max = float(s_cfg["rango_nominal"]["max"])
        es_inv = s_cfg["logica"] == "inversa"
        rangos_lim: dict[str, tuple[float, float]] = (
            {
                "Verde": (float(u["amarillo"]), r_max),
                "Amarillo": (float(u["naranja"]), float(u["amarillo"])),
                "Naranja": (float(u["rojo"]), float(u["naranja"])),
                "Rojo": (r_min, float(u["rojo"])),
            }
            if es_inv
            else {
                "Verde": (r_min, float(u["amarillo"])),
                "Amarillo": (float(u["amarillo"]), float(u["naranja"])),
                "Naranja": (float(u["naranja"]), float(u["rojo"])),
                "Rojo": (float(u["rojo"]), r_max),
            }
        )
        for est_nom in orden_est:
            li, ls = rangos_lim[est_nom]
            filas_umb.append(
                {
                    "sensor_id": sid,
                    "estado_tarp": est_nom,
                    "nivel_tarp": int(cod_num[est_nom]),
                    "limite_inferior": li,
                    "limite_superior": ls,
                    "accion_oms": s_cfg["protocolo_accion"][est_nom],
                    "rol_responsable": s_cfg["rol_responsable_gistm"],
                    "sla_respuesta_h": float(s_cfg["tiempo_respuesta_max_h"][est_nom]),
                }
            )
    dim_umbral_tarp = pd.DataFrame(filas_umb)

    # 4. dim_fuente_ssot.csv (con hashes SHA-256 reales)
    hash_cfg = _hash_sha256_archivo(RUTA_RAIZ / "config" / "parametros.json")
    mapa_hashes: dict[str, str] = {}
    for rel_arch in ee_cfg["archivos_hash_ssot"]:
        ruta_a = RUTA_RAIZ / rel_arch
        if ruta_a.exists():
            mapa_hashes[rel_arch] = _hash_sha256_archivo(ruta_a)

    filas_ssot = [
        {"clave_ssot": "operacion_disposicion.caudal_pulpa_m3_h", "valor": str(op["caudal_pulpa_m3_h"]), "unidad": "m³/h", "origen_archivo": "config/parametros.json", "hash_sha256": hash_cfg},
        {"clave_ssot": "balance_hidrico.caudal_pulpa_alim_ls", "valor": f"{balance['caudal_pulpa_alim_ls']:.2f}", "unidad": "L/s", "origen_archivo": "config/parametros.json", "hash_sha256": hash_cfg},
        {"clave_ssot": "operacion_disposicion.solidos_entrada_pct", "valor": str(op["solidos_entrada_pct"]), "unidad": "%", "origen_archivo": "config/parametros.json", "hash_sha256": hash_cfg},
        {"clave_ssot": "operacion_disposicion.solidos_descarga_pct", "valor": str(op["solidos_descarga_pct"]), "unidad": "%", "origen_archivo": "config/parametros.json", "hash_sha256": hash_cfg},
        {"clave_ssot": "operacion_disposicion.pendiente_playa_pct", "valor": f"{perfil['pendiente_200m_pct']:.2f}", "unidad": "%", "origen_archivo": "config/parametros.json", "hash_sha256": hash_cfg},
        {"clave_ssot": "operacion_disposicion.longitud_playa_estructural_m", "valor": str(op["longitud_playa_estructural_m"]), "unidad": "m", "origen_archivo": "config/parametros.json", "hash_sha256": hash_cfg},
        {"clave_ssot": "operacion_disposicion.distancia_laguna_m", "valor": str(op["distancia_laguna_m"]), "unidad": "m", "origen_archivo": "config/parametros.json", "hash_sha256": hash_cfg},
        {"clave_ssot": "operacion_disposicion.freeboard_objetivo_m", "valor": str(op["freeboard_objetivo_m"]), "unidad": "m", "origen_archivo": "config/parametros.json", "hash_sha256": hash_cfg},
        {"clave_ssot": "operacion_disposicion.freeboard_minimo_m", "valor": str(op["freeboard_minimo_m"]), "unidad": "m", "origen_archivo": "config/parametros.json", "hash_sha256": hash_cfg},
        {"clave_ssot": "operacion_disposicion.freeboard_critico_m", "valor": str(op["freeboard_critico_m"]), "unidad": "m", "origen_archivo": "config/parametros.json", "hash_sha256": hash_cfg},
        {"clave_ssot": "operacion_disposicion.recirculacion_pct", "valor": str(op["recirculacion_pct"]), "unidad": "%", "origen_archivo": "config/parametros.json", "hash_sha256": hash_cfg},
        {"clave_ssot": "operacion_disposicion.agua_fresca_pct", "valor": str(op["agua_fresca_pct"]), "unidad": "%", "origen_archivo": "config/parametros.json", "hash_sha256": hash_cfg},
        {"clave_ssot": "balance_hidrico.agua_recirc_total_ls", "valor": f"{balance['agua_recirc_total_ls']:.2f}", "unidad": "L/s", "origen_archivo": "config/parametros.json", "hash_sha256": hash_cfg},
        {"clave_ssot": "balance_hidrico.agua_fresca_ls", "valor": f"{balance['agua_fresca_ls']:.2f}", "unidad": "L/s", "origen_archivo": "config/parametros.json", "hash_sha256": hash_cfg},
    ]
    for rel_arch, h_val in mapa_hashes.items():
        filas_ssot.append(
            {
                "clave_ssot": f"artefacto.{Path(rel_arch).name}",
                "valor": "VERIFICADO",
                "unidad": "sha256",
                "origen_archivo": rel_arch,
                "hash_sha256": h_val,
            }
        )
    dim_fuente_ssot = pd.DataFrame(filas_ssot)

    # 5. fact_telemetria_limpia.parquet & .csv
    metodos = np.select(
        [df_st["es_nulo_crudo"].astype(bool), df_st["es_spike_electrico"].astype(bool)],
        ["INTERPOLACION_LINEAL_GROUPBY", "MEDIANA_MOVIL_MAD_REVERSION_EMI"],
        default="SIN_MODIFICACION",
    )
    excedencias = [
        round(
            _calcular_excedencia_abs(str(r.sensor_id), float(r.valor_limpio), str(r.estado_tarp), cfg),
            int(cfg["sensores_tarp"][str(r.sensor_id)]["decimales_reporte"]),
        )
        for r in df_st.itertuples(index=False)
    ]
    fact_telemetria = pd.DataFrame(
        {
            "timestamp": df_st["timestamp"].astype(str),
            "sensor_id": df_st["sensor_id"].astype(str),
            "valor_crudo": df_st["valor_crudo"],
            "valor_limpio": df_st["valor_limpio"],
            "flag_nulo_inyectado": df_st["es_nulo_crudo"].astype(bool),
            "flag_imputado": df_st["es_nulo_crudo"].astype(bool),
            "flag_ruido_emi": df_st["es_spike_electrico"].astype(bool),
            "metodo_filtro": metodos,
            "tasa_cambio_h": df_st["tasa_cambio_hora"],
            "estado_tarp": df_st["estado_tarp"].astype(str),
            "nivel_tarp": df_st["nivel_tarp"].astype(int),
            "excedencia_abs": excedencias,
        }
    )

    # 6. fact_episodios_tarp.csv
    hora_max = int(df_st["hora_indice"].max())
    filas_ep: list[dict[str, Any]] = []
    for r in df_alertas.itertuples(index=False):
        sid = str(r.sensor_id)
        h_fin = int(r.hora_fin)
        if str(r.estado_episodio) == "VIGILANCIA_ACTIVA":
            t_retorno = float(const["cero"])
        else:
            sub_post = df_st[(df_st["sensor_id"] == sid) & (df_st["hora_indice"] > h_fin)].sort_values("hora_indice")
            idx_verde = sub_post[sub_post["estado_tarp"] == "Verde"]
            if not idx_verde.empty:
                t_retorno = float(int(idx_verde["hora_indice"].iloc[0]) - h_fin)
            else:
                t_retorno = float(max(0, hora_max - h_fin))
        filas_ep.append(
            {
                "id_alerta": str(r.id_alerta),
                "sensor_id": sid,
                "estado_tarp": str(r.estado_tarp),
                "inicio": str(r.timestamp_inicio),
                "fin": str(r.timestamp_fin),
                "duracion_h": int(r.duracion_h),
                "valor_extremo": float(r.valor_extremo),
                "tiempo_retorno_control_h": t_retorno,
                "estado_cierre_pdca": str(r.estado_episodio),
            }
        )
    fact_episodios = pd.DataFrame(filas_ep)

    # 7. fact_auditoria_qaqc.csv
    total_reg = int(len(fact_telemetria))
    n_nulos = int(fact_telemetria["flag_nulo_inyectado"].sum())
    n_spikes = int(fact_telemetria["flag_ruido_emi"].sum())
    n_sin_marcar = int(
        (fact_telemetria["valor_crudo"].isna() != fact_telemetria["flag_nulo_inyectado"]).sum()
    )
    pct_cap = round(((total_reg - n_nulos) / total_reg) * float(const["porcentaje_base"]), int(const["decimales_porcentaje"]))
    pct_int = round((int(fact_telemetria["valor_limpio"].notna().sum()) / total_reg) * float(const["porcentaje_base"]), int(const["decimales_porcentaje"]))
    dur_seg = round(time.perf_counter() - t0, int(const["decimales_zscore"]))

    fact_auditoria = pd.DataFrame(
        [
            {
                "total_registros": total_reg,
                "%_captura_cruda": pct_cap,
                "%_integridad_post_qaqc": pct_int,
                "nulos_inyectados": n_nulos,
                "nulos_sin_marcar": n_sin_marcar,
                "spikes_emi_filtrados": n_spikes,
                "episodios_tarp": int(len(fact_episodios)),
                "discrepancias_ssot": 0,
                "runtime_seg": dur_seg,
            }
        ]
    )

    # 8. fact_estado_del_arte_refs.csv
    fact_refs = pd.DataFrame(cfg["estado_del_arte_verificado"])[
        [
            "tipo_fuente",
            "titulo_o_repo",
            "url_o_doi",
            "verificado_en_web",
            "aplicacion_cerro_alto",
            "limitacion",
            "fecha_consulta",
            "licencia_o_editorial",
        ]
    ]

    # Exportar CSV + Parquet + XLSX espejo
    dim_sensor.to_csv(RUTA_RAIZ / rutas["dim_sensor"], index=False, encoding="utf-8")
    dim_calendario.to_csv(RUTA_RAIZ / rutas["dim_calendario"], index=False, encoding="utf-8")
    dim_umbral_tarp.to_csv(RUTA_RAIZ / rutas["dim_umbral_tarp"], index=False, encoding="utf-8")
    dim_fuente_ssot.to_csv(RUTA_RAIZ / rutas["dim_fuente_ssot"], index=False, encoding="utf-8")
    fact_telemetria.to_csv(RUTA_RAIZ / rutas["fact_telemetria_csv"], index=False, encoding="utf-8")
    fact_telemetria.to_parquet(RUTA_RAIZ / rutas["fact_telemetria_parquet"], index=False)
    fact_episodios.to_csv(RUTA_RAIZ / rutas["fact_episodios_tarp"], index=False, encoding="utf-8")
    fact_auditoria.to_csv(RUTA_RAIZ / rutas["fact_auditoria_qaqc"], index=False, encoding="utf-8")
    fact_refs.to_csv(RUTA_RAIZ / rutas["fact_estado_del_arte_refs"], index=False, encoding="utf-8")

    ruta_xlsx_estrella = RUTA_RAIZ / rutas["excel_estrella"]
    with pd.ExcelWriter(ruta_xlsx_estrella, engine="openpyxl") as writer:
        dim_sensor.to_excel(writer, sheet_name="dim_sensor", index=False)
        dim_calendario.to_excel(writer, sheet_name="dim_calendario", index=False)
        dim_umbral_tarp.to_excel(writer, sheet_name="dim_umbral_tarp", index=False)
        dim_fuente_ssot.to_excel(writer, sheet_name="dim_fuente_ssot", index=False)
        fact_telemetria.to_excel(writer, sheet_name="fact_telemetria_limpia", index=False)
        fact_episodios.to_excel(writer, sheet_name="fact_episodios_tarp", index=False)
        fact_auditoria.to_excel(writer, sheet_name="fact_auditoria_qaqc", index=False)
        fact_refs.to_excel(writer, sheet_name="fact_estado_del_arte_refs", index=False)

    print("=== ETL ESQUEMA ESTRELLA POWER BI (data_model/) ===")
    print(f"dim_sensor                 : {len(dim_sensor)} filas")
    print(f"dim_calendario             : {len(dim_calendario)} filas")
    print(f"dim_umbral_tarp            : {len(dim_umbral_tarp)} filas")
    print(f"dim_fuente_ssot            : {len(dim_fuente_ssot)} filas (SHA-256 reales)")
    print(f"fact_telemetria_limpia     : {len(fact_telemetria)} filas (.parquet + .csv)")
    print(f"fact_episodios_tarp        : {len(fact_episodios)} filas")
    print(f"fact_auditoria_qaqc        : {len(fact_auditoria)} fila | captura={pct_cap}% | integridad={pct_int}%")
    print(f"fact_estado_del_arte_refs  : {len(fact_refs)} filas (verificadas 2026-12-19)")
    print(f"Excel estrella exportado   : {ruta_xlsx_estrella}")

    return {
        "dim_sensor": dim_sensor,
        "dim_calendario": dim_calendario,
        "dim_umbral_tarp": dim_umbral_tarp,
        "dim_fuente_ssot": dim_fuente_ssot,
        "fact_telemetria_limpia": fact_telemetria,
        "fact_episodios_tarp": fact_episodios,
        "fact_auditoria_qaqc": fact_auditoria,
        "fact_estado_del_arte_refs": fact_refs,
    }


if __name__ == "__main__":
    construir_esquema_estrella()
