# Portafolio LinkedIn, Guion de Entrevista y Checklist Power BI — TSF Cerro Alto

**Autor:** Bladimyr Sthefano Bellido Cruzado — *Bachiller en Ingeniería Metalúrgica (UNMSM)*  
**Repositorio:** `tsf_tarp_cerro_alto`  
**Enfoque:** Portafolio técnico junior/asistente orientado a gran minería, plantas concentradoras, OEMs Tier-1 y QA/QC.  
**Regla de honestidad técnica:** Todos los datos de operación provienen de un **benchmark sintético de 72 h** y un **modelo 3D conceptual paramétrico** sin topografía real ni análisis de equilibrio límite (FoS) certificado por EoR.

---

## 1. Publicación para LinkedIn (Carrusel de 5 Láminas)

### Orden del Carrusel
1. [`cad/render_fotorrealista_tsf_hero.png`](../cad/render_fotorrealista_tsf_hero.png) — Portada visual: modelo 3D conceptual paramétrico (20 sólidos B-Rep NURBS, 0 colisiones, Blender Cycles).
2. [`cad/vista_3d_tsf_corte_xz.png`](../cad/vista_3d_tsf_corte_xz.png) — Corte longitudinal XZ: dique `2.75H:1V`, dren chimenea/basal, geomembrana HDPE `2.0 mm`, playa y laguna.
3. [`cad/vista_planos_tsf_cad.png`](../cad/vista_planos_tsf_cad.png) — Planos CAD 2D (`disposicion_tsf.dxf`, 8 capas, `HATCH`, `DIMENSION`, Layout A1) vinculados a `config/parametros.json`.
4. [`figures/02_evolucion_vwp_saa_tarp.png`](../figures/02_evolucion_vwp_saa_tarp.png) — Series horarias `VWP` y `SAA` con bandas TARP, spikes EMI filtrados y nulos imputados.
5. [`output/dashboard_captura.png`](../output/dashboard_captura.png) — Dashboard interactivo conectado al mismo output auditable y listo para Power BI.

### Texto del Post (~200 palabras)

> ¿Cómo evitar que el reporte PDF, el tablero de KPIs, los planos CAD y el código de monitoreo cuenten historias distintas sobre un depósito de relaves?
>
> Como bachiller en Ingeniería Metalúrgica (UNMSM), construí **tsf_tarp_cerro_alto**: un portafolio técnico reproducible inspirado en el estándar **GISTM (2020)** y el ciclo **PDCA** bajo una **Única Fuente de Verdad (SSOT)** en `config/parametros.json`.
>
> ¿Qué integra el repositorio?
> - **Pipeline QA/QC y TARP en Python:** benchmark sintético horario de `72 h` (`5` sensores, `360` registros), `15` nulos imputados (`95.8% → 100.0%`), `10` spikes EMI filtrados sin falsas alarmas, lógica inversa para revancha (`LIM-V01`) y regla cruzada de colmatación (`VWP ↑ + CAU-D01 ↓`).
> - **Auditoría automática (`6/6 APROBADO`):** control AST con `0` literales numéricos hardcodeados, cierre hídrico (`97.2%` recirculación / `2.8%` agua fresca), `19` hashes SHA-256, `7/7` pruebas `pytest` y modelo estrella para Power BI (Parquet/CSV + medidas DAX).
> - **CAD 2D + 3D paramétrico:** plano `DXF` de `8` capas y modelo conceptual de `20` sólidos B-Rep (Build123d, `0.0 mm³` de interferencia) renderizado en Blender Cycles.
> - **Informe académico listo para entrega:** `19` páginas en Times New Roman `12 pt` exportadas desde la misma fuente.
>
> Aclaro con transparencia: es un **caso simulado y conceptual** (no reemplaza levantamiento topográfico real ni análisis de estabilidad firmado por un EoR). Me interesa seguir aprendiendo junto a equipos de planta, relaves y QA/QC.
>
> #IngenieriaMetalurgica #Relaves #GISTM #Mineria #Python #PowerBI #CAD #QAQC #UNMSM

---

## 2. Guion Oral de Entrevista (60–90 segundos)

> *"Soy Bladimyr Bellido, bachiller en Ingeniería Metalúrgica por la UNMSM. Para demostrar cómo abordo problemas de control de procesos y gestión de relaves con rigor de datos, desarrollé el proyecto reproducible `tsf_tarp_cerro_alto`.*
>
> *El problema central que simula el caso es típico en planta y depósitos de relaves: descarga irregular que acerca la laguna al muro, datos con ruido eléctrico o vacíos de telemetría, y hojas de cálculo desconectadas entre ingeniería y operaciones.*
>
> *Mi solución parte de una Única Fuente de Verdad en `config/parametros.json`. Desde ahí se generan automáticamente cuatro entregables sincronizados: un pipeline QA/QC en Python sobre un benchmark sintético de `72 h` (`360` registros, `5` sensores), planos CAD 2D y un modelo 3D conceptual de `20` sólidos en Build123d sin colisiones, un modelo estrella en Parquet/CSV con medidas DAX listo para Power BI, y un informe técnico de `19` páginas en PDF.*
>
> *Lo más valioso a nivel técnico no es la visualización, sino el control de calidad: una auditoría AST verifica cero números hardcodeados en el código, se aplican limpiezas separadas por `sensor_id`, se usa lógica inversa para borde libre (`LIM-V01`) y se verifica una regla cruzada de colmatación entre presión de poros y drenaje. Todo pasa `6/6` controles automáticos y `7/7` pruebas en `pytest`, dejando explícito qué es diseño, qué es simulación y qué requeriría validación en campo con un EoR."*

---

## 3. Tres Preguntas Duras de Entrevista Técnica (y Respuestas Basadas en el Repo)

### Pregunta 1: ¿Por qué agrupas por `sensor_id` y usas MAD local + reversión de vecinos en vez de un filtro global de outliers?
**Respuesta basada en el repo:**  
En `src/pipeline_tarp.py` cada instrumento tiene distinta escala física, unidad y dinámica (`kPa` en `VWP`, `mm/día` en `SAA`, `m` en `LIM-V01`, `L/s` en `CAU-D01` y `CAU-S01`). Un cálculo global de `.diff()` o Z-score mezclaría la última lectura de un sensor con la primera del siguiente —creando falsos saltos de tasa de cambio— y podría borrar un evento geotécnico real porque los valores extremos quedan lejos de la media global.  
Por eso se aplica **siempre** `groupby('sensor_id').diff()` para `tasa_cambio_h`, imputación controlada dentro de cada serie (marcando brechas `> 3 h` como `SIN_TELEMETRIA_CRITICO`) y detección local con MAD + reversión de vecinos para distinguir un **spike eléctrico EMI de un solo punto** (`10` filtrados en el benchmark, `0` falsas alarmas) de una rampa física sostenida (`19` episodios TARP reales).

### Pregunta 2: ¿Cómo manejas la lógica inversa de `LIM-V01` y qué aporta la regla cruzada `VWP ↑ + CAU-D01 ↓` frente a evaluar sensores aislados?
**Respuesta basada en el repo:**  
En `VWP`, `SAA`, `CAU-D01` y `CAU-S01`, un aumento de lectura indica mayor riesgo (lógica directa). En **`LIM-V01` (borde libre / revancha)** ocurre lo opuesto: cuanto menor es la distancia al espejo de agua, mayor es el riesgo de sobrepaso (objetivo `3.50 m`, mínimo `2.50 m`, crítico `1.50 m`). Por eso `dim_sensor.csv` etiqueta `logica_tarp = 'inversa'` y `auditoria_tsot.py` ejecuta pruebas de frontera explícitas (`pruebas_frontera_lim_v01_ok: true`) para evitar invertir signos al actualizar umbrales en `config/parametros.json`.  
Además, evaluar sensores por separado puede perder el mecanismo físico de **colmatación o falla de drenaje**: si la presión intersticial (`VWP`) sube mientras el caudal del drenaje (`CAU-D01`) cae, el agua no está evacuando. La regla cruzada captura ese patrón combinado y escala la vigilancia operacional antes de depender solo de una alarma individual.

### Pregunta 3: ¿Qué faltaría para pasar este portafolio a una operación real con SCADA/PI System y cumplir frente a un EoR?
**Respuesta basada en el repo:**  
Este repositorio es un **benchmark sintético (`72 h`) y un modelo 3D conceptual**; no contiene topografía real, ensayos de laboratorio (reología, `yield stress`, permeabilidad in situ) ni cálculo de Factor de Seguridad (FoS) por equilibrio límite o elementos finitos. Para llevarlo a faena se requerirían cuatro pasos:
1. **Integración de datos reales:** reemplazar el generador sintético por conectores read-only a historiador **OSIsoft PI / OPC-UA / SCADA** con control de zona horaria, sellos de calidad del PLC (`Good/Bad/Uncertain`) y manejo de retrasos.
2. **Validación geotécnica certificada:** incorporar levantamientos topográficos reales (LiDAR/dron), InSAR, radar de estabilidad y campañas triaxiales/CPT para que el **EoR** y el **ITRB** aprueben umbrales TARP reales y el FoS.
3. **Resiliencia operativa:** mover el pipeline de archivos locales a base de series temporales / lakehouse con alertas automatizadas, SLA escalado por rol GISTM (`RTFE`, `EoR`, `ITRB`, `Accountable Executive`) y trazabilidad inmutable.
4. **Cierre de masa en campo:** medir evaporación neta real, aporte de cuenca y retención en poros (en el SSOT actual el cierre hídrico cierra `97.2%` recirculación / `832.36 L/s` y `2.8%` agua fresca / `23.98 L/s` con error `2.27e-13 L/s`, pero bajo parámetros de diseño).

---

## 4. Checklist de 5 Minutos para Armar `output/TSF_TARP_Cerro_Alto.pbix` en Power BI Desktop

- [ ] **Minuto 1 — Importar modelo:** Abrir Power BI Desktop → *Obtener datos → Libro de Excel* → seleccionar [`data_model/TSF_TARP_Modelo_Estrella.xlsx`](../data_model/TSF_TARP_Modelo_Estrella.xlsx) y marcar `dim_sensor`, `dim_calendario`, `dim_umbral_tarp`, `dim_fuente_ssot`, `fact_telemetria_limpia`, `fact_episodios_tarp`, `fact_auditoria_qaqc` y `fact_estado_del_arte_refs`. *(Alternativa Parquet: usar el script Power Query M de [`docs/GUIA_POWERBI_MODELO.md`](GUIA_POWERBI_MODELO.md).)*
- [ ] **Minuto 2 — Confirmar tipos y relaciones `1:*` (filtro único):** En *Vista de modelo*, verificar:
  - `dim_sensor[sensor_id]` → `fact_telemetria_limpia[sensor_id]`
  - `dim_calendario[timestamp]` → `fact_telemetria_limpia[timestamp]`
  - `dim_sensor[sensor_id]` → `fact_episodios_tarp[sensor_id]`
  - `dim_sensor[sensor_id]` → `dim_umbral_tarp[sensor_id]`
- [ ] **Minuto 3 — Pegar las 6 medidas DAX:** Crear una tabla `_Medidas` y pegar desde [`docs/GUIA_POWERBI_MODELO.md`](GUIA_POWERBI_MODELO.md): `Disponibilidad Efectiva %`, `Horas en Rojo/Naranja`, `MTTR Alerta (h)`, `Ratio EMI vs Evento Real`, `Cumplimiento SLA TARP %` y `Cierre Hidrico %`.
- [ ] **Minuto 4 — Construir 3 páginas limpias** (referencia visual: [`output/dashboard_captura.png`](../output/dashboard_captura.png)):
  1. *Resumen Ejecutivo GISTM* (KPIs, cierre hídrico, estado por sensor y tarjeta QA/QC).
  2. *Vigilancia Operacional 72 h* (series limpias, spikes EMI filtrados y lógica inversa `LIM-V01`).
  3. *Gobernanza PDCA y Episodios TARP* (MTTR, horas en Rojo/Naranja, SLA y hashes SHA-256).
- [ ] **Minuto 5 — Guardar y versionar:** Guardar como `output/TSF_TARP_Cerro_Alto.pbix` (y opcionalmente exportar captura PNG para actualizar el carrusel de LinkedIn).
