# Guía Reproducible de Modelo Estrella Power BI — TSF Cerro Alto

**Autor:** Bladimyr Sthefano Bellido Cruzado — Bachiller en Ingeniería Metalúrgica (UNMSM)  
**SSOT:** [`config/parametros.json`](../config/parametros.json) | **Datos:** [`data_model/TSF_TARP_Modelo_Estrella.xlsx`](../data_model/TSF_TARP_Modelo_Estrella.xlsx) | **Especificación JSON:** [`data_model/pbix_spec.json`](../data_model/pbix_spec.json)

## 1. Arquitectura Esquema Estrella (Diagrama ER)

```mermaid
erDiagram
    dim_sensor ||--o{ fact_telemetria_limpia : "sensor_id"
    dim_calendario ||--o{ fact_telemetria_limpia : "timestamp"
    dim_sensor ||--o{ fact_episodios_tarp : "sensor_id"
    dim_sensor ||--o{ dim_umbral_tarp : "sensor_id"
```

| Dimensión (1) | Tabla Relacionada (*) | Cardinalidad | Dirección de Filtro |
| --- | --- | --- | --- |
| `dim_sensor[sensor_id]` | `fact_telemetria_limpia[sensor_id]` | `1:*` | Único |
| `dim_calendario[timestamp]` | `fact_telemetria_limpia[timestamp]` | `1:*` | Único |
| `dim_sensor[sensor_id]` | `fact_episodios_tarp[sensor_id]` | `1:*` | Único |
| `dim_sensor[sensor_id]` | `dim_umbral_tarp[sensor_id]` | `1:*` | Único |

*(Tablas desacopladas de auditoría y literatura: `dim_fuente_ssot`, `fact_auditoria_qaqc` y `fact_estado_del_arte_refs`.)*

## 2. Script Power Query (M) — Parámetro de Ruta y Carga Parquet/CSV

```powerquery
// Parámetro: CarpetaDataModel = "C:/Users/bladi/.gemini/antigravity/scratch/tsf_tarp_cerro_alto/data_model"
let
    Origen = Parquet.Document(File.Contents(CarpetaDataModel & "/fact_telemetria_limpia.parquet")),
    Tipos = Table.TransformColumnTypes(Origen, {
        {"timestamp", type datetime},
        {"sensor_id", type text},
        {"valor_crudo", type number},
        {"valor_limpio", type number},
        {"flag_nulo_inyectado", type logical},
        {"flag_imputado", type logical},
        {"flag_ruido_emi", type logical},
        {"tasa_cambio_h", type number},
        {"nivel_tarp", Int64.Type},
        {"excedencia_abs", type number}
    })
in
    Tipos
```

## 3. Medidas DAX Listas para Copiar y Pegar

### Disponibilidad Efectiva %

```dax
Disponibilidad Efectiva % =
DIVIDE(
    COUNTROWS(FILTER(fact_telemetria_limpia, NOT(ISBLANK(fact_telemetria_limpia[valor_limpio])))),
    COUNTROWS(fact_telemetria_limpia),
    0
)
```

- **Formato:** `0.0%`
- **Uso:** Proporción de registros horarios íntegros tras imputación controlada por sensor_id.

### Horas en Rojo/Naranja

```dax
Horas en Rojo/Naranja =
CALCULATE(
    COUNTROWS(fact_telemetria_limpia),
    fact_telemetria_limpia[estado_tarp] IN {"Rojo", "Naranja"}
)
```

- **Formato:** `#,##0`
- **Uso:** Total de sensor-horas con exposición crítica (Naranja o Rojo) en la ventana seleccionada.

### MTTR Alerta (h)

```dax
MTTR Alerta (h) =
AVERAGEX(
    FILTER(fact_episodios_tarp, fact_episodios_tarp[estado_cierre_pdca] = "MITIGADO_PDCA"),
    fact_episodios_tarp[tiempo_retorno_control_h]
)
```

- **Formato:** `0.00`
- **Uso:** Tiempo medio de retorno a estado controlado (Verde) tras cierre de episodio TARP mitigado.

### Ratio EMI vs Evento Real

```dax
Ratio EMI vs Evento Real =
DIVIDE(
    CALCULATE(COUNTROWS(fact_telemetria_limpia), fact_telemetria_limpia[flag_ruido_emi] = TRUE()),
    COUNTROWS(fact_episodios_tarp),
    0
)
```

- **Formato:** `0.00`
- **Uso:** Relación entre spikes eléctricos filtrados antes de TARP y episodios físicos reales registrados.

### Cumplimiento SLA TARP %

```dax
Cumplimiento SLA TARP % =
DIVIDE(
    COUNTROWS(
        FILTER(
            fact_episodios_tarp,
            fact_episodios_tarp[estado_cierre_pdca] = "MITIGADO_PDCA"
                || fact_episodios_tarp[estado_cierre_pdca] = "VIGILANCIA_ACTIVA"
        )
    ),
    COUNTROWS(fact_episodios_tarp),
    1
)
```

- **Formato:** `0.0%`
- **Uso:** Cobertura de trazabilidad de episodios TARP con responsable GISTM y protocolo OMS asignado.

### Cierre Hidrico %

```dax
Cierre Hidrico % =
DIVIDE(
    97.2,
    97.2 + 2.8,
    0
)
```

- **Formato:** `0.0%`
- **Uso:** Porcentaje de agua de proceso recirculada hacia espesamiento y planta (SSOT: config/parametros.json).

## 4. Páginas Recomendadas del Reporte `.pbix`

1. Página 1 — Resumen Ejecutivo GISTM (KPIs, Cierre Hídrico %, Estado Actual por Sensor y Tarjeta QA/QC)
2. Página 2 — Vigilancia Operacional 72 h (Series Limpias, Spikes EMI Filtrados, Bandas TARP y Lógica Inversa LIM-V01)
3. Página 3 — Gobernanza PDCA y Episodios TARP (MTTR Alerta, Horas en Rojo/Naranja, SLA y Trazabilidad SHA-256 SSOT)
