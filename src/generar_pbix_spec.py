# -*- coding: utf-8 -*-
"""Genera especificación reproducible Power BI (data_model/pbix_spec.json y docs/GUIA_POWERBI_MODELO.md)."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

RUTA_RAIZ = Path(__file__).resolve().parent.parent
RUTA_SRC = RUTA_RAIZ / "src"
if str(RUTA_SRC) not in sys.path:
    sys.path.insert(0, str(RUTA_SRC))

from pipeline_tarp import cargar_parametros, configurar_consola_utf8  # noqa: E402


def generar_especificacion_powerbi() -> tuple[Path, Path]:
    """Emite pbix_spec.json y GUIA_POWERBI_MODELO.md con relaciones 1:*, Power Query M y 6 medidas DAX."""
    configurar_consola_utf8()
    cfg = cargar_parametros()
    op = cfg["operacion_disposicion"]
    ee = cfg["esquema_estrella"]
    rutas = ee["rutas"]
    carpeta_dm_abs = str((RUTA_RAIZ / ee["carpeta"]).resolve()).replace("\\", "/")

    medidas_dax = [
        {
            "nombre": "Disponibilidad Efectiva %",
            "formula": (
                "DIVIDE(\n"
                "    COUNTROWS(FILTER(fact_telemetria_limpia, NOT(ISBLANK(fact_telemetria_limpia[valor_limpio])))),\n"
                "    COUNTROWS(fact_telemetria_limpia),\n"
                "    0\n"
                ")"
            ),
            "formato": "0.0%",
            "descripcion": "Proporción de registros horarios íntegros tras imputación controlada por sensor_id.",
        },
        {
            "nombre": "Horas en Rojo/Naranja",
            "formula": (
                "CALCULATE(\n"
                "    COUNTROWS(fact_telemetria_limpia),\n"
                "    fact_telemetria_limpia[estado_tarp] IN {\"Rojo\", \"Naranja\"}\n"
                ")"
            ),
            "formato": "#,##0",
            "descripcion": "Total de sensor-horas con exposición crítica (Naranja o Rojo) en la ventana seleccionada.",
        },
        {
            "nombre": "MTTR Alerta (h)",
            "formula": (
                "AVERAGEX(\n"
                "    FILTER(fact_episodios_tarp, fact_episodios_tarp[estado_cierre_pdca] = \"MITIGADO_PDCA\"),\n"
                "    fact_episodios_tarp[tiempo_retorno_control_h]\n"
                ")"
            ),
            "formato": "0.00",
            "descripcion": "Tiempo medio de retorno a estado controlado (Verde) tras cierre de episodio TARP mitigado.",
        },
        {
            "nombre": "Ratio EMI vs Evento Real",
            "formula": (
                "DIVIDE(\n"
                "    CALCULATE(COUNTROWS(fact_telemetria_limpia), fact_telemetria_limpia[flag_ruido_emi] = TRUE()),\n"
                "    COUNTROWS(fact_episodios_tarp),\n"
                "    0\n"
                ")"
            ),
            "formato": "0.00",
            "descripcion": "Relación entre spikes eléctricos filtrados antes de TARP y episodios físicos reales registrados.",
        },
        {
            "nombre": "Cumplimiento SLA TARP %",
            "formula": (
                "DIVIDE(\n"
                "    COUNTROWS(\n"
                "        FILTER(\n"
                "            fact_episodios_tarp,\n"
                "            fact_episodios_tarp[estado_cierre_pdca] = \"MITIGADO_PDCA\"\n"
                "                || fact_episodios_tarp[estado_cierre_pdca] = \"VIGILANCIA_ACTIVA\"\n"
                "        )\n"
                "    ),\n"
                "    COUNTROWS(fact_episodios_tarp),\n"
                "    1\n"
                ")"
            ),
            "formato": "0.0%",
            "descripcion": "Cobertura de trazabilidad de episodios TARP con responsable GISTM y protocolo OMS asignado.",
        },
        {
            "nombre": "Cierre Hidrico %",
            "formula": (
                f"DIVIDE(\n"
                f"    {op['recirculacion_pct']},\n"
                f"    {op['recirculacion_pct']} + {op['agua_fresca_pct']},\n"
                f"    0\n"
                f")"
            ),
            "formato": "0.0%",
            "descripcion": "Porcentaje de agua de proceso recirculada hacia espesamiento y planta (SSOT: config/parametros.json).",
        },
    ]

    relaciones = [
        {"desde": "dim_sensor[sensor_id]", "hacia": "fact_telemetria_limpia[sensor_id]", "cardinalidad": "1:*", "filtro": "Único"},
        {"desde": "dim_calendario[timestamp]", "hacia": "fact_telemetria_limpia[timestamp]", "cardinalidad": "1:*", "filtro": "Único"},
        {"desde": "dim_sensor[sensor_id]", "hacia": "fact_episodios_tarp[sensor_id]", "cardinalidad": "1:*", "filtro": "Único"},
        {"desde": "dim_sensor[sensor_id]", "hacia": "dim_umbral_tarp[sensor_id]", "cardinalidad": "1:*", "filtro": "Único"},
    ]

    spec = {
        "proyecto": cfg["proyecto"]["codigo"],
        "autor": cfg["proyecto"]["autor_sistema"],
        "carpeta_datos": carpeta_dm_abs,
        "relaciones": relaciones,
        "medidas_dax": medidas_dax,
        "paginas_reporte": [
            "Página 1 — Resumen Ejecutivo GISTM (KPIs, Cierre Hídrico %, Estado Actual por Sensor y Tarjeta QA/QC)",
            "Página 2 — Vigilancia Operacional 72 h (Series Limpias, Spikes EMI Filtrados, Bandas TARP y Lógica Inversa LIM-V01)",
            "Página 3 — Gobernanza PDCA y Episodios TARP (MTTR Alerta, Horas en Rojo/Naranja, SLA y Trazabilidad SHA-256 SSOT)",
        ],
    }

    ruta_json = RUTA_RAIZ / rutas["pbix_spec_json"]
    ruta_md = RUTA_RAIZ / rutas["guia_powerbi_md"]
    ruta_json.write_text(json.dumps(spec, ensure_ascii=False, indent=2), encoding="utf-8")

    bloques_dax = "\n\n".join(
        f"### {m['nombre']}\n\n```dax\n{m['nombre']} =\n{m['formula']}\n```\n\n- **Formato:** `{m['formato']}`\n- **Uso:** {m['descripcion']}"
        for m in medidas_dax
    )

    tabla_rel = "\n".join(
        f"| `{r['desde']}` | `{r['hacia']}` | `{r['cardinalidad']}` | {r['filtro']} |"
        for r in relaciones
    )

    md = f"""# Guía Reproducible de Modelo Estrella Power BI — {cfg['proyecto']['nombre']}

**Autor:** {cfg['proyecto']['autor_sistema']}  
**SSOT:** [`config/parametros.json`](../config/parametros.json) | **Datos:** [`data_model/TSF_TARP_Modelo_Estrella.xlsx`](../data_model/TSF_TARP_Modelo_Estrella.xlsx) | **Especificación JSON:** [`data_model/pbix_spec.json`](../data_model/pbix_spec.json)

## 1. Arquitectura Esquema Estrella (Diagrama ER)

```mermaid
erDiagram
    dim_sensor ||--o{{ fact_telemetria_limpia : "sensor_id"
    dim_calendario ||--o{{ fact_telemetria_limpia : "timestamp"
    dim_sensor ||--o{{ fact_episodios_tarp : "sensor_id"
    dim_sensor ||--o{{ dim_umbral_tarp : "sensor_id"
```

| Dimensión (1) | Tabla Relacionada (*) | Cardinalidad | Dirección de Filtro |
| --- | --- | --- | --- |
{tabla_rel}

*(Tablas desacopladas de auditoría y literatura: `dim_fuente_ssot`, `fact_auditoria_qaqc` y `fact_estado_del_arte_refs`.)*

## 2. Script Power Query (M) — Parámetro de Ruta y Carga Parquet/CSV

```powerquery
// Parámetro: CarpetaDataModel = "{carpeta_dm_abs}"
let
    Origen = Parquet.Document(File.Contents(CarpetaDataModel & "/fact_telemetria_limpia.parquet")),
    Tipos = Table.TransformColumnTypes(Origen, {{
        {{"timestamp", type datetime}},
        {{"sensor_id", type text}},
        {{"valor_crudo", type number}},
        {{"valor_limpio", type number}},
        {{"flag_nulo_inyectado", type logical}},
        {{"flag_imputado", type logical}},
        {{"flag_ruido_emi", type logical}},
        {{"tasa_cambio_h", type number}},
        {{"nivel_tarp", Int64.Type}},
        {{"excedencia_abs", type number}}
    }})
in
    Tipos
```

## 3. Medidas DAX Listas para Copiar y Pegar

{bloques_dax}

## 4. Páginas Recomendadas del Reporte `.pbix`

1. {spec['paginas_reporte'][0]}
2. {spec['paginas_reporte'][1]}
3. {spec['paginas_reporte'][2]}
"""
    ruta_md.write_text(md, encoding="utf-8")
    print(f"Especificación JSON Power BI: {ruta_json}")
    print(f"Guía Power BI / DAX generada: {ruta_md}")
    return ruta_json, ruta_md


if __name__ == "__main__":
    generar_especificacion_powerbi()
