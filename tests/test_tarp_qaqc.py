# -*- coding: utf-8 -*-
"""Pruebas unitarias e integración para TSF Cerro Alto (SSOT, QA/QC, TARP, colmatación, CAD y estrella BI)."""

from __future__ import annotations

import sys
from pathlib import Path

import ezdxf
import numpy as np
import pandas as pd
import pytest

RUTA_RAIZ = Path(__file__).resolve().parent.parent
RUTA_SRC = RUTA_RAIZ / "src"
if str(RUTA_SRC) not in sys.path:
    sys.path.insert(0, str(RUTA_SRC))

from pipeline_tarp import (  # noqa: E402
    _evaluar_fila_tarp,
    calcular_balance_hidrico,
    cargar_parametros,
    clasificar_tarp,
    evaluar_colmatacion_dren,
    generar_series_sinteticas,
    limpiar_series_por_sensor,
)


@pytest.fixture(scope="module")
def cfg() -> dict:
    return cargar_parametros()


def test_ssot_y_cierre_balance_hidrico(cfg: dict) -> None:
    bal = calcular_balance_hidrico(cfg)
    op = cfg["operacion_disposicion"]
    tol = float(cfg["constantes_conversion"]["tolerancia_numerica"])

    assert abs(op["recirculacion_pct"] + op["agua_fresca_pct"] - 100.0) <= tol
    assert abs(bal["agua_recirc_total_ls"] + bal["agua_fresca_ls"] - bal["agua_total_proceso_ls"]) <= tol
    assert abs(bal["agua_overflow_espesador_ls"] + bal["agua_recup_tsf_ls"] - bal["agua_recirc_total_ls"]) <= tol
    assert bal["agua_retenida_poros_m3_h"] > 0.0
    assert bal["evaporacion_neta_m3_h"] == float(op["evaporacion_neta_m3_h"])
    assert abs(
        (bal["agua_retenida_poros_m3_h"] + bal["evaporacion_neta_m3_h"])
        - (bal["agua_fresca_m3_h"] + bal["aporte_cuenca_estacional_m3_h"])
    ) <= tol


def test_logica_tarp_directa_e_inversa_lim_v01(cfg: dict) -> None:
    casos_lim = [
        (3.50, "Verde"),
        (3.499, "Amarillo"),
        (2.50, "Amarillo"),
        (2.499, "Naranja"),
        (1.501, "Naranja"),
        (1.50, "Rojo"),
    ]
    for valor, esperado in casos_lim:
        estado, _ = _evaluar_fila_tarp("LIM-V01", valor, cfg)
        assert estado == esperado, f"LIM-V01({valor})={estado} != {esperado}"

    assert _evaluar_fila_tarp("VWP", 179.9, cfg)[0] == "Verde"
    assert _evaluar_fila_tarp("VWP", 180.0, cfg)[0] == "Amarillo"
    assert _evaluar_fila_tarp("VWP", 220.0, cfg)[0] == "Naranja"
    assert _evaluar_fila_tarp("VWP", 260.0, cfg)[0] == "Rojo"


def test_groupby_sensor_sin_contaminacion_cruzada(cfg: dict) -> None:
    df_raw = generar_series_sinteticas(cfg)
    df_clean = limpiar_series_por_sensor(df_raw, cfg)

    inicios = df_clean[df_clean["hora_indice"] == 0]
    assert len(inicios) == len(cfg["sensores_tarp"])
    assert (inicios["flag_tasa_cambio"] == "INICIO_SERIE").all()
    assert (inicios["tasa_cambio_hora"] == 0.0).all()

    for sid, sub in df_clean.groupby("sensor_id"):
        sub = sub.sort_values("hora_indice")
        diffs_calc = sub["valor_limpio"].diff().fillna(0.0)
        assert np.allclose(sub["tasa_cambio_hora"].values, diffs_calc.values), f"Fuga en diff() de {sid}"


def test_separacion_emi_vs_anomalia_fisica(cfg: dict) -> None:
    df_raw = generar_series_sinteticas(cfg)
    df_clean = limpiar_series_por_sensor(df_raw, cfg)
    df_tarp = clasificar_tarp(df_clean, cfg)

    assert int(df_tarp["es_nulo_crudo"].sum()) == 15
    assert int(df_tarp["es_spike_electrico"].sum()) == 10
    assert df_tarp.loc[df_tarp["es_spike_electrico"], "estado_tarp"].eq("Verde").all()

    assert float(df_tarp.loc[df_tarp["sensor_id"] == "VWP", "valor_limpio"].max()) >= 260.0
    assert float(df_tarp.loc[df_tarp["sensor_id"] == "SAA", "valor_limpio"].max()) >= 3.0
    assert float(df_tarp.loc[df_tarp["sensor_id"] == "LIM-V01", "valor_limpio"].min()) <= 1.50


def test_brecha_prolongada_activa_sin_telemetria_critico(cfg: dict) -> None:
    df_raw = generar_series_sinteticas(cfg)
    mask_brecha = (df_raw["sensor_id"] == "VWP") & (df_raw["hora_indice"].isin([20, 21, 22, 23]))
    df_raw.loc[mask_brecha, "valor_crudo"] = np.nan

    df_clean = limpiar_series_por_sensor(df_raw, cfg)
    sub = df_clean[mask_brecha]
    assert (sub["estado_operativo_telemetria"] == "SIN_TELEMETRIA_CRITICO").all()
    assert sub["valor_imputado"].isna().all()


def test_regla_cruzada_colmatacion_subdren(cfg: dict) -> None:
    df_test = pd.DataFrame(
        [
            {"sensor_id": "VWP", "hora_indice": 0, "valor_limpio": 150.0, "tasa_cambio_hora": 0.0},
            {"sensor_id": "VWP", "hora_indice": 1, "valor_limpio": 195.0, "tasa_cambio_hora": 4.5},
            {"sensor_id": "CAU-D01", "hora_indice": 0, "valor_limpio": 13.5, "tasa_cambio_hora": 0.0},
            {"sensor_id": "CAU-D01", "hora_indice": 1, "valor_limpio": 8.0, "tasa_cambio_hora": -1.2},
        ]
    )
    res = evaluar_colmatacion_dren(df_test, cfg)
    assert not bool(res.loc[(res["sensor_id"] == "VWP") & (res["hora_indice"] == 0), "alerta_colmatacion_dren"].iloc[0])
    assert bool(res.loc[(res["sensor_id"] == "VWP") & (res["hora_indice"] == 1), "alerta_colmatacion_dren"].iloc[0])


def test_integridad_esquema_estrella_y_cad(cfg: dict) -> None:
    rutas = cfg["esquema_estrella"]["rutas"]
    dim_sensor = pd.read_csv(RUTA_RAIZ / rutas["dim_sensor"])
    dim_cal = pd.read_csv(RUTA_RAIZ / rutas["dim_calendario"])
    fact_pq = pd.read_parquet(RUTA_RAIZ / rutas["fact_telemetria_parquet"])
    assert set(fact_pq["sensor_id"]).issubset(set(dim_sensor["sensor_id"]))
    assert set(fact_pq["timestamp"]).issubset(set(dim_cal["timestamp"]))

    ruta_dxf = RUTA_RAIZ / cfg["diseno_cad"]["rutas"]["dxf"]
    doc = ezdxf.readfile(ruta_dxf)
    capas_dxf = {l.dxf.name for l in doc.layers}
    assert set(cfg["diseno_cad"]["capas"].keys()).issubset(capas_dxf)
    tipos_ent = {e.dxftype() for e in doc.modelspace()}
    assert "HATCH" in tipos_ent
    assert "DIMENSION" in tipos_ent
    assert cfg["diseno_cad"]["layout_papel"]["nombre"] in doc.layouts.names()
