<div class="portada">
<h1>Gestión Integral de Relaves Espesados, Arquitectura TARP y Dashboard Analítico bajo GISTM y Ciclo PDCA en Minera Cerro Alto</h1>
<p><strong>Autor:</strong> Bladimyr Sthefano Bellido Cruzado — Bachiller en Ingeniería Metalúrgica (UNMSM)<br>
<strong>Perfil profesional:</strong> Perfil junior/asistente orientado a gran minería, plantas concentradoras, OEMs Tier-1 y QA/QC<br>
<strong>Código de repositorio:</strong> <code>tsf_tarp_cerro_alto</code> | <strong>Estándar:</strong> GISTM (2020) + Ciclo PDCA<br>
<strong>Clasificación de consecuencia:</strong> Extrema (GISTM Tabla 1 — Monitoreo Continuo Nivel IV)<br>
<strong>Única Fuente de Verdad (SSOT):</strong> <code>config/parametros.json</code> | <strong>Fecha de verificación web:</strong> 2026-12-19</p>
</div>

<blockquote><strong>Nota metodológica de integridad:</strong> Este informe sigue la estructura oficial solicitada (Título, Resumen Ejecutivo, Introducción, Identificación y Análisis, Materiales y Métodos, Resultados, Discusión, Conclusiones y Bibliografía) y separa explícitamente los <strong>Parámetros de Diseño SSOT</strong>, el <strong>Benchmark Sintético Local (72 h)</strong> y la <strong>Evidencia Externa Verificada</strong>. No reporta factores de seguridad (FoS) no calculados ni certificaciones no acreditadas.</blockquote>

## Resumen Ejecutivo

El presente estudio propone una estrategia integral de gestión, control de calidad y trazabilidad digital para el depósito de relaves (TSF) de **Minera Cerro Alto**, cuyo problema crítico inicial es la **descarga por punto único**, causante de una playa irregular y acumulación de agua libre contra el muro. Bajo los lineamientos del **GISTM (2020)** y el ciclo **PDCA**, la propuesta reemplaza ese esquema por una descarga perimetral mediante **11 spigots** con relaves espesados (**4000.0 m³/h** de pulpa, **45.0% → 62.5%** sólidos), logrando en diseño una playa estructural de **1.20%** en **200 m**, laguna confinada a **450 m**, revancha objetivo/mínima/crítica de **3.50 / 2.50 / 1.50 m**, y cierre hídrico de **97.2%** recirculación (832.36 L/s) / **2.8%** agua fresca (23.98 L/s).

Metodológicamente, todo el diseño se consolidó en una Única Fuente de Verdad (`config/parametros.json`) que alimenta automáticamente planos AutoCAD en **8 capas** (`cad/disposicion_tsf.dxf`/`.scr` con `HATCH`, `DIMENSION` y Layout A1), un **pipeline Python QA/QC** agrupado por `sensor_id`, un **esquema estrella Power BI** con hashes SHA-256 y 6 medidas DAX, y un **dashboard interactivo** (`app/dashboard_tarp.py` / `dashboard_tarp_demo.html`). En el benchmark sintético de **72 horas** (`360` registros en `VWP`, `SAA`, `LIM-V01`, `CAU-D01` y `CAU-S01`), el sistema imputó **`15` nulos** (`95.8% → 100.0%`), filtró **`10` spikes EMI** (`0` falsas alarmas) y clasificó **`19` episodios TARP reales** (`2` Rojo, `7` Naranja, `10` Amarillo; `18` `MITIGADO_PDCA`, `1` `VIGILANCIA_ACTIVA`), con **0 discrepancias** auditadas y **7/7 pruebas unitarias (`pytest`) aprobadas**.

---

## 1. Introducción

### 1.1 Contexto y Problemática en Minera Cerro Alto

La seguridad física y química de las Instalaciones de Almacenamiento de Relaves (TSF) constituye una prioridad crítica de la minería moderna debido a las consecuencias irreversibles que puede generar una falla estructural sobre comunidades, ecosistemas y continuidad operacional (Williams, 2021). En **Minera Cerro Alto**, la operación actual presenta vulnerabilidad por **descarga desde un punto único**, lo cual genera segregación descontrolada, **playa de relaves irregular** y **acumulación de agua libre contra el muro de contención**. Esta configuración eleva la línea freática dentro del dique e incrementa la presión de poros, favoreciendo modos de falla creíbles como **licuación estática**, **sifonamiento interno (*piping*)** y **desborde por insuficiente revancha (*overtopping*)** ante eventos hidrológicos extremos.

### 1.2 Relevancia del Estudio

Transformar la gestión del TSF hacia un estándar corporativo exige articular tres pilares: **(i) gobernanza normativa**, alineando operaciones al **GISTM (2020)**, ICOLD Bulletin 194, ANCOLD y MAC; **(ii) eficiencia hídrica y estabilidad**, mediante espesamiento de alta densidad, descarga perimetral por spigots y barreras de impermeabilización/drenaje; y **(iii) trazabilidad analítica**, reemplazando hojas sueltas y revisiones manuales esporádicas por un pipeline reproducible (Python + Power BI + CAD) que garantice que la ejecución en campo permanezca dentro de la envolvente de diseño.

### 1.3 Objetivos

- **Objetivo general:** Diseñar una propuesta técnica y digital integral bajo GISTM y ciclo PDCA para la gestión segura, control de calidad y trazabilidad operativa del TSF de Minera Cerro Alto.
- **Objetivos específicos:** (1) Definir la estructura, componentes, planos CAD y parámetros del plan de disposición con descarga perimetral por spigots; (2) Establecer el sistema estratégico de KPIs y su integración con el ciclo PDCA y roles GISTM; (3) Evaluar la necesidad crítica de herramientas de monitoreo avanzado sobre la secuencia de deposición y la estabilidad estructural; y (4) Validar un pipeline QA/QC reproducible, un esquema estrella Power BI y un dashboard interactivo TARP sobre un benchmark sintético de 72 h bajo una Única Fuente de Verdad (SSOT).

---

## 2. Identificación y Análisis del Plan de Disposición

### 2.1 Estructura y Componentes del Plan de Disposición (Integración CAD)

1. **Circuito de espesamiento de alta densidad:** Recibe 4000.0 m³/h de pulpa al 45.0% de sólidos (ρ = 1.401 t/m³) y descarga 2430.6 m³/h al 62.5% (ρ = 1.660 t/m³), recuperando 1569.4 m³/h (435.95 L/s) en overflow directo hacia planta.
2. **Sistema de distribución perimetral por spigots:** 11 spigots rotacionales instalados sobre el coronamiento (12 m de ancho) depositan capas delgadas secuenciales para conformar **200 m** de playa estructural al **1.2%**, desecando el relave y desplazando la laguna lejos del muro.
3. **Laguna clarificada, bombeo y control de revancha:** Confinada a **450 m** del coronamiento (3850.00 m.s.n.m.) con balsa flotante de retorno y vigilancia continua mediante limnímetro radar `LIM-V01` en lógica inversa (Objetivo 3.50 m / Mínimo 2.50 m / Crítico 1.50 m).
4. **Impermeabilización y sistema de drenaje interno:** Desde la fundación compactada hacia arriba se dispone sub-base de arcilla (0.30 m, k ≤ 1 × 10⁻⁷ m/s), geomembrana HDPE (2.0 mm), geotextil no tejido (500 g/m²), capa drenante de grava (0.40 m) con tubería perforada Ø 200 mm, dren chimenea (3.2 m) y cobertura de relaves espesados.
5. **Red de instrumentación, OMS y matriz TARP:** Sensores continuos `VWP` (kPa), `SAA` (mm/día), `LIM-V01` (m), `CAU-D01` (L/s) y `CAU-S01` (L/s) vinculados al Manual de Operación, Mantenimiento y Vigilancia (OMS) y protocolos de acción por nivel (`Verde`, `Amarillo`, `Naranja`, `Rojo`).

#### Tabla 2.1 — Capas CAD Normalizadas (`cad/disposicion_tsf.dxf` / `.scr`, Layout `Lamina_A1_Cerro_Alto`)

| Capa CAD | ACI | Línea | Espesor (mm) | Descripción |
| --- | --- | --- | --- | --- |
| MURO | 8 | CONTINUOUS | 0.5 | Presa de partida, coronamiento, fundación y taludes estructurales |
| PLAYA | 40 | CONTINUOUS | 0.35 | Playa de relaves espesados (62.5% sólidos) y curvas de depositación |
| LAGUNA | 5 | CONTINUOUS | 0.35 | Espejo de laguna clarificada, balsa de bombeo y niveles de freeboard |
| SPIGOTS | 30 | CONTINUOUS | 0.3 | Línea de impulsión perimetral y puntos de descarga por spigots |
| DRENAJE | 3 | DASHED | 0.3 | Línea freática, dren chimenea, capa drenante basal y tuberías colectoras |
| GEOSINTETICOS | 6 | CONTINUOUS | 0.35 | Sub-base compactada, geomembrana HDPE y geotextil de protección |
| COTAS | 1 | CONTINUOUS | 0.18 | Líneas de referencia, ejes, marcas de cota y marcos técnicos |
| TEXTOS | 7 | CONTINUOUS | 0.18 | Rótulos técnicos, notas de diseño vs. benchmark y cajetín SSOT |

<div class="bloque-figura">
<img src="../cad/vista_planos_tsf_cad.png" alt="Lámina general CAD TSF Cerro Alto">
<p class="caption-fig">Figura 2.1 — Lámina general CAD generada desde el SSOT (planta con 11 spigots, perfil longitudinal con línea freática, sección de impermeabilización y cajetín). Incluye HATCH por material, DIMENSION nativas y Layout A1.</p>
</div>

De manera complementaria, se construyó un modelo tridimensional paramétrico en formato abierto B-Rep NURBS (`cad/relavera_cerro_alto_3d.step`, **20 sólidos válidos**, cero colisiones, escala `1 mm CAD = 1 m real (escala 1:1000); escalar x1000 para inserción 1:1 en entorno civil en metros`, etiquetado como `[MODELO 3D CONCEPTUAL PARAMÉTRICO — SSOT]` — sin topografía real de sitio). Integra la presa de enrocado con talud `2.75H:1V`, calzada plana de `8 m` en corona, banquetas de `4.5 m` con cunetas longitudinales, bordo libre visible de playa de `2.20 m`, aliviadero excavado en roca en el estribo `+Y` con cuenco amortiguador, rampa lateral de acceso en `-Y`, canal colector curvo de pie hacia la poza con geomembrana negra HDPE y caseta/tubería de retorno, canales de coronación trapezoidales empotrados con disipador sur, balsa con pasarela y tubería ascendente hacia la margen `+Y`, y las 5 estaciones solares TARP (Figuras 2.2 y 2.3).

<div class="bloque-figura">
<img src="../cad/render_fotorrealista_tsf_hero.png" alt="Vista aérea 3D fotorrealista TSF Cerro Alto">
<p class="caption-fig">Figura 2.2 — Vista aérea fotorrealista Blender 5.3.1 Cycles del modelo paramétrico 3D (20 sólidos STEP, [MODELO 3D CONCEPTUAL PARAMÉTRICO — SSOT]): presa 2.75H:1V con cunetas, aliviadero excavado (+Y), canal colector curvo hacia poza HDPE, canales de coronación trapezoidales empotrados y playa granular mate con 11 abanicos.</p>
</div>

<div class="bloque-figura">
<img src="../cad/vista_3d_tsf_corte_xz.png" alt="Corte 3D sólido y perfil transversal XZ">
<p class="caption-fig">Figura 2.3 — Corte 3D sólido (Y ≥ 0 m) y sección transversal XZ (Y = 0 m) mostrando el bordo libre de playa (2.20 m bajo corona), dren chimenea y manto basal, liner HDPE oculto bajo relaves y laguna clarificada ([MODELO 3D CONCEPTUAL PARAMÉTRICO — SSOT]).</p>
</div>

### 2.2 Gestión Estratégica mediante KPIs

**¿Qué permiten evaluar los KPIs en un plan de disposición de relaves?** Permiten transformar criterios de ingeniería en mediciones objetivas y auditables para responder cinco preguntas gerenciales: **(1) fidelidad campo vs. diseño** (pendiente real de playa, distancia a laguna y contenido de sólidos); **(2) salud geohidráulica y estructural** (presión de poros en `VWP`, velocidad de deformación en `SAA` y drenajes `CAU-D01`/`CAU-S01`); **(3) eficiencia hídrica** (recirculación frente a agua fresca de reposición); **(4) integridad de datos y disponibilidad de vigilancia** (captura cruda, nulos imputados, brechas `> 3 h` y ruido EMI excluido); y **(5) desempeño de gobernanza TARP/PDCA** (horas en alerta, MTTR y cumplimiento de tiempos máximos de respuesta).

#### Tabla 2.2 — Matriz de KPIs de Diseño y Reconciliación de Masa y Agua (SSOT)

| Componente | Valor SSOT | Naturaleza | Reconciliación |
| --- | --- | --- | --- |
| Alimentación espesador (pulpa) | 4000.0 m³/h (1111.11 L/s) | Diseño SSOT | Sólidos 254.78 L/s + Agua 856.33 L/s |
| Sólidos secos (Gs=2.75) | 2522.3 t/h (917.2 m³/h) | Diseño SSOT | 45.0% → 62.5% sólidos |
| Agua total en proceso (base 100%) | 3082.8 m³/h (856.33 L/s) | Diseño SSOT | Recirc. 832.36 L/s + Fresca 23.98 L/s |
| Overflow espesador (recirc. directa) | 1569.4 m³/h (435.95 L/s) | Diseño SSOT | Parte de recirculación total (97.2%) |
| Descarga espesada a TSF (underflow) | 2430.6 m³/h (675.16 L/s) | Diseño SSOT | ρ = 1.660 t/m³ \| Agua 420.38 L/s |
| Recuperación laguna/drenes TSF | 1427.1 m³/h (396.40 L/s) | Diseño SSOT | Completa recirculación global del 97.2% |
| Reposición agua fresca | 86.3 m³/h (23.98 L/s) | Diseño SSOT | 2.8% (base de cierre hídrico) |
| Retención poros (e=0.68) y evap. | 623.7 + 45.0 m³/h | Parámetro SSOT | Brecha estacional cuenca: 582.4 m³/h |
| Playa estructural y laguna | 1.20% en 200 m \| Laguna 450 m | Diseño SSOT | Cota coronamiento 3850.00 m.s.n.m. |
| Revancha operacional (Freeboard) | 3.50 / 2.50 / 1.50 m | Diseño / TARP | Obj / Mín / Crít — LIM-V01 (inversa) |
| Impermeabilización / Drenaje CAD | Sub-base 0.30 m \| HDPE 2.0 mm \| GTX 500 g/m² | Diseño CAD | Grava 0.40 m + Ø 200 mm |

**Cierre de masa y agua verificado:** En la alimentación al espesador, la suma del volumen de sólidos (254.78 L/s) más el agua total de proceso (856.33 L/s) equivale exactamente a **1111.11 L/s** (4000.0 m³/h). Sobre la base de agua de proceso (856.33 L/s = 100.0%), la recirculación total de **97.2%** (832.36 L/s = overflow 435.95 L/s + recuperación TSF 396.40 L/s) más el agua fresca de reposición de **2.8%** (23.98 L/s) cierran exactamente en **856.33 L/s** (error < 1 × 10⁻⁶ L/s). Para *e* = 0.68, la retención intersticial equivale a 623.7 m³/h y la evaporación neta a 45.0 m³/h; la brecha neta (582.4 m³/h) queda explicitada como aporte/déficit estacional de cuenca para calibración en sitio.

### 2.3 Ciclo de Mejora Continua (PDCA) aplicado al Plan de Disposición

| Fase | Principios GISTM | KPI Indispensable | Resultado Observado (72 h) | Estado |
| --- | --- | --- | --- | --- |
| Planificar (Plan) | Principios 4, 5, 6 y 10 — Criterios de diseño, OMS y matriz TARP | Cobertura SSOT de umbrales críticos y criterios de diseño | 5/5 sensores en SSOT; playa 1.20% en 200 m; freeboard mín 2.50 m | CUMPLE |
| Hacer (Do) | Principios 7 y 8 — Monitoreo continuo y gestión operativa de agua y playa | Disponibilidad efectiva e integridad post-limpieza de telemetría 72 h | 360 registros (95.8% captura cruda; 100.0% integridad post-imputación; 15 nulos marcados) | CUMPLE |
| Verificar (Check) | Principios 7, 10 y 11 — Auditoría de desempeño, QA/QC y revisión ITRB | Tasa de cumplimiento de auditoría SSOT y tiempo de detección de alerta | 10 spikes eléctricos filtrados por Z-score/IQR local; 19 episodios TARP registrados sin discrepancias | CUMPLE |
| Actuar (Act) | Principios 8, 10 y 13 — Respuesta TARP, mitigación hidráulica y lecciones aprendidas | Eficacia de recuperación tras mitigación PDCA | 5/5 sensores retornaron a Verde/Amarillo (4/5 en Verde al corte t=71 h) | CUMPLE |

La cadena de responsabilidad GISTM articula al **Accountable Executive** (recursos y tolerancia al riesgo), **EoR** (verificación de intención de diseño), **RTFE** (operación diaria y ejecución TARP) e **ITRB** (revisión técnica independiente periódica).

### 2.4 Evaluación de Herramientas de Monitoreo Avanzado y su Impacto

**Respuesta directa: Sí, es estrictamente necesario implementar herramientas de monitoreo avanzado automatizado; no se puede prescindir de ellas** en un TSF clasificado como de consecuencia **Extrema (GISTM Tabla 1 — Nivel IV)** con antecedentes de descarga por punto único. Su ausencia impide detectar anomalías intradiarias y rompe el ciclo preventivo del TARP:

- **Impacto en la secuencia de deposición planificada:** Sin limnímetros radar (`LIM-V01`), caudalímetros electromagnéticos en spigots/drenes y batimetrías periódicas, los operadores no pueden verificar oportunamente si la rotación de spigots mantiene la playa estructural de 200 m al 1.2% ni si la laguna migra hacia el coronamiento, derivando en zonas sub-consolidadas, pérdida de revancha y retrabajos hidráulicos.
- **Impacto en la estabilidad estructural:** Prescindir de `VWP` automatizados y columnas inclinómetricas `SAA` impide capturar picos transitorios de presión de poros (disparador de **licuación estática**), tendencias de arrastre/colmatación del dren basal (`VWP ↑` + `CAU-D01 ↓`, riesgo de **sifonamiento/*piping***) y aceleraciones progresivas del talud antes de una falla súbita o un **desborde (*overtopping*)**.

#### Tabla 2.3 — Comparativa: Monitoreo Avanzado Automatizado vs. Manual

| Dimensión | Monitoreo Avanzado Automatizado | Monitoreo Manual Tradicional | Alineamiento GISTM (2020) |
| --- | --- | --- | --- |
| Frecuencia de muestreo | Continua / horaria automatizada (telemetría IoT + SCADA) | Semanal, quincenal o mensual en campañas de campo | Cumple detección temprana Nivel IV para consecuencias Extremas (Principio 7). |
| Presión de poros (VWP) | Piezómetros de cuerda vibrante automatizados (resolución < 0.2 kPa) | Casagrande / lectura portátil manual con pozo abierto | Elimina rezago hidráulico en relaves finos y captura picos nocturnos/tormenta. |
| Deformación interna (SAA) | ShapeAccelArray 3D continuo + radar interferométrico / InSAR | Inclinómetro manual con sonda torpedo + prismas mensuales | Detecta aceleración 1/v de falla progresiva en tiempo real (< 1 h). |
| Revancha y laguna (LIM-V01) | Limnímetro radar sin contacto + batimetría dron/USV periódica | Regla limnimétrica visual desde orilla o balsa | Operable bajo neblina, lluvia intensa o sismos sin exposición de personal. |
| Integridad y QA/QC | Limpieza reproducible por sensor_id, filtrado de ruido EMI y trazabilidad SSOT | Transcripción en planillas locales propensa a errores de unidad y omisión | Asegura auditabilidad ante EoR, ITRB y autoridades bajo ciclo PDCA. |

---

## 3. Materiales y Métodos de Análisis Empleados

### 3.1 Herramientas, Arquitectura Digital y Flujo Metodológico

1. **Única Fuente de Verdad (SSOT) y Balance Analítico:** `config/parametros.json` centraliza parámetros físicos, umbrales TARP, reglas geotécnicas cruzadas y configuración CAD. El perfil cóncavo de playa se resuelve con `scipy.optimize.brentq` mediante <em>y(x) = Z<sub>cor</sub> − A·(1 − e<sup>−kx</sup>)</em> (*k* = 0.004544 m⁻¹), logrando caída exacta de 1.2% en 200 m y cota objetivo de laguna en 450 m.
2. **Pipeline QA/QC en Python (`src/pipeline_tarp.py`):** Simula 72 h horarias (`360` lecturas en `VWP`, `SAA`, `LIM-V01`, `CAU-D01` y `CAU-S01`) e implementa limpieza estricta con `groupby('sensor_id')`: imputación lineal acotada (3 h; rachas mayores se marcan `SIN_TELEMETRIA_CRITICO` sin imputar a ciegas), filtro EMI por mediana móvil (5 h) + MAD local (factor 1.4826, umbral 3.5) + reversión de vecinos (`0.45`), Z-score (2.5), IQR (1.5 × IQR), tasa de cambio horaria `groupby('sensor_id')['valor_limpio'].diff()`, clasificación TARP directa/inversa (`LIM-V01`) y regla cruzada de colmatación de subdren (`evaluar_colmatacion_dren`: `VWP ↑` + `CAU-D01 ↓`).
3. **CAD Programático (`ezdxf`), Modelo 3D (`Build123d` / Blender) y Esquema Estrella Power BI:** `src/generador_cad.py` genera `cad/disposicion_tsf.dxf` (R2010, 8 capas, `HATCH`, `DIMENSION`, Layout A1) y `.scr`. `src/generador_modelo_3d.py` construye el ensamblaje paramétrico conceptual de **20 sólidos B-Rep** (`cad/relavera_cerro_alto_3d.step`) y `src/render_blender_tsf.py` ejecuta el renderizado físico en Blender 5.3.1 Cycles + OpenImageDenoise. `src/etl_powerbi_estrella.py` produce 4 dimensiones (`dim_sensor`, `dim_calendario`, `dim_umbral_tarp`, `dim_fuente_ssot` con SHA-256 reales) y 4 hechos (`fact_telemetria_limpia.parquet/.csv`, `fact_episodios_tarp.csv`, `fact_auditoria_qaqc.csv`, `fact_estado_del_arte_refs.csv`). `src/generar_pbix_spec.py` documenta Power Query (M) y 6 medidas DAX (`Disponibilidad Efectiva %`, `Horas en Rojo/Naranja`, `MTTR Alerta (h)`, `Ratio EMI vs Evento Real`, `Cumplimiento SLA TARP %`, `Cierre Hidrico %`).
4. **Auditoría Automática y Pruebas Unitarias:** `src/auditoria_tsot.py` verifica AST (`0` literales de dominio hardcodeados), cierre hídrico, integridad referencial FK, hashes SHA-256, fronteras de `LIM-V01`, planos CAD y calidad textual del PDF; `tests/test_tarp_qaqc.py` ejecuta **7 pruebas `pytest`** e integración continua en `.github/workflows/ci.yml`.

### 3.2 Separación Estricta: Diseño SSOT vs. Benchmark Sintético vs. Evidencia Externa

| Categoría | Contenido | Origen |
| --- | --- | --- |
| Parámetros de Diseño (SSOT) | Caudal 4000.0 m³/h, sólidos 45.0% → 62.5%, playa 1.2% en 200 m, laguna 450 m, freeboard 3.50/2.50/1.50 m, recirc. 97.2% / 2.8%, HDPE 2.0 mm. | config/parametros.json + cad/disposicion_tsf.dxf + cad/relavera_cerro_alto_3d.step (20 sólidos conceptuales sin topografía real) |
| Benchmark Sintético Local (72 h) | 360 registros horarios (semilla 42), 15 nulos imputados, 10 spikes EMI filtrados y 19 episodios TARP. | src/pipeline_tarp.py → data_model/ + XLSX |
| Evidencia Externa / Estado del Arte | Normas GISTM, ICOLD 194, ANCOLD, MAC; literatura DOI verificada (2010–2023) y 6 repositorios GitHub abiertos. | Verificado en web (2026-12-19) |

---

## 4. Resultados

### 4.1 Reingeniería de Deposición: Línea Base (Punto Único) vs. Diseño Propuesto (Spigots)

| Aspecto Operativo | Línea Base (Punto Único — Problema) | Propuesta (Spigots + SSOT Cerro Alto) |
| --- | --- | --- |
| Sistema de descarga | Descarga concentrada en un solo punto del muro; segregación y playa irregular. | Descarga perimetral con 11 spigots rotacionales; capas delgadas y playa controlada. |
| Geometría de playa | Irregular, con zonas saturadas cercanas al dique y baja consolidación. | Pendiente de diseño 1.20% en los primeros 200 m (y(x) cóncavo). |
| Ubicación de laguna | Acumulación de agua libre contra el muro principal (riesgo de sobrepresión). | Laguna confinada a 450 m del coronamiento; presión hidrostática desacoplada. |
| Revancha (Freeboard) | Reducida por avance de laguna e imprevisibilidad de avenidas. | Objetivo 3.50 m / Mínimo 2.50 m / Crítico 1.50 m (LIM-V01 inversa). |
| Concentración y agua | Relave de menor densidad con pérdidas de agua y baja recirculación. | Espesamiento 45.0% → 62.5% sólidos; 97.2% recirculación / 2.8% fresca. |
| Monitoreo y trazabilidad | Lecturas manuales esporádicas, planillas aisladas y riesgo de falsas alarmas. | Telemetría horaria QA/QC por sensor_id, TARP, CAD, esquema estrella Power BI y auditoría SHA-256. |
| Estabilidad física (FoS) | Sin modelo de equilibrio límite acoplado en este repositorio. | No se reportan valores FoS no calculados; el abatimiento freático favorece σ' = σ − u (requiere GeoStudio/Slide2 en sitio). |

### 4.2 Resultados del Benchmark Sintético (Datos Simulados 72 h) y Dashboard

#### Tabla 4.1 — Umbrales Independientes TARP (`umbrales_tarp`)

| Sensor | Unidad | Lógica | Verde | Amarillo | Naranja | Rojo | SLA N/R (h) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| VWP | kPa | directa | < 180.0 | [180.0, 220.0) | [220.0, 260.0) | >= 260.0 | 1 / 0.25 |
| SAA | mm/día | directa | < 1.5 | [1.5, 3.0) | [3.0, 5.0) | >= 5.0 | 1 / 0.25 |
| LIM-V01 | m | inversa | >= 3.5 | [2.5, 3.5) | (1.5, 2.5) | <= 1.5 | 1 / 0.25 |
| CAU-D01 | L/s | directa | < 20.0 | [20.0, 28.0) | [28.0, 36.0) | >= 36.0 | 1 / 0.25 |
| CAU-S01 | L/s | directa | < 1.0 | [1.0, 2.5) | [2.5, 4.5) | >= 4.5 | 1 / 0.25 |

#### Tabla 4.2 — Estado Actual, Extremos 72 h y Auditoría por Sensor (`kpi_actual`)

| Sensor | Unidad | Corte (h=71) | Estado Final | Extremo 72 h | Horas Alerta | Nulos Imp. | EMI Filt. |
| --- | --- | --- | --- | --- | --- | --- | --- |
| VWP | kPa | 154.59 | Verde | 269.59 (h=54, Rojo) | 13 | 3 | 2 |
| SAA | mm/día | 1.181 | Verde | 4.625 (h=54, Naranja) | 13 | 3 | 2 |
| LIM-V01 | m | 3.46 | Amarillo | 1.424 (h=53, Rojo) | 27 | 3 | 2 |
| CAU-D01 | L/s | 16.25 | Verde | 32.09 (h=54, Naranja) | 12 | 3 | 2 |
| CAU-S01 | L/s | 0.894 | Verde | 3.575 (h=55, Naranja) | 15 | 3 | 2 |

#### Tabla 4.3 — Log Consolidado de Episodios TARP (`log_alertas`: 19 episodios reales, 10 EMI excluidos)

| ID | Sensor | TARP | Horas | Extremo | Umbral | Cierre PDCA |
| --- | --- | --- | --- | --- | --- | --- |
| ALT-001 | VWP | Amarillo | h=48–49 (2 h) | 201.17 kPa | 180.0 kPa | MITIGADO_PDCA |
| ALT-002 | VWP | Naranja | h=50–52 (3 h) | 253.75 kPa | 220.0 kPa | MITIGADO_PDCA |
| ALT-003 | VWP | Rojo | h=53–55 (3 h) | 269.59 kPa | 260.0 kPa | MITIGADO_PDCA |
| ALT-004 | VWP | Naranja | h=56–58 (3 h) | 258.78 kPa | 220.0 kPa | MITIGADO_PDCA |
| ALT-005 | VWP | Amarillo | h=59–60 (2 h) | 210.33 kPa | 180.0 kPa | MITIGADO_PDCA |
| ALT-006 | SAA | Amarillo | h=49–50 (2 h) | 2.569 mm/día | 1.5 mm/día | MITIGADO_PDCA |
| ALT-007 | SAA | Naranja | h=51–59 (9 h) | 4.625 mm/día | 3.0 mm/día | MITIGADO_PDCA |
| ALT-008 | SAA | Amarillo | h=60–61 (2 h) | 2.763 mm/día | 1.5 mm/día | MITIGADO_PDCA |
| ALT-009 | LIM-V01 | Amarillo | h=45–48 (4 h) | 2.658 m | 3.5 m | MITIGADO_PDCA |
| ALT-010 | LIM-V01 | Naranja | h=49–52 (4 h) | 1.525 m | 2.5 m | MITIGADO_PDCA |
| ALT-011 | LIM-V01 | Rojo | h=53–53 (1 h) | 1.424 m | 1.5 m | MITIGADO_PDCA |
| ALT-012 | LIM-V01 | Naranja | h=54–58 (5 h) | 1.517 m | 2.5 m | MITIGADO_PDCA |
| ALT-013 | LIM-V01 | Amarillo | h=59–71 (13 h) | 2.874 m | 3.5 m | VIGILANCIA_ACTIVA |
| ALT-014 | CAU-D01 | Amarillo | h=48–50 (3 h) | 25.4 L/s | 20.0 L/s | MITIGADO_PDCA |
| ALT-015 | CAU-D01 | Naranja | h=51–57 (7 h) | 32.09 L/s | 28.0 L/s | MITIGADO_PDCA |
| ALT-016 | CAU-D01 | Amarillo | h=58–59 (2 h) | 27.62 L/s | 20.0 L/s | MITIGADO_PDCA |
| ALT-017 | CAU-S01 | Amarillo | h=48–51 (4 h) | 2.432 L/s | 1.0 L/s | MITIGADO_PDCA |
| ALT-018 | CAU-S01 | Naranja | h=52–59 (8 h) | 3.575 L/s | 2.5 L/s | MITIGADO_PDCA |
| ALT-019 | CAU-S01 | Amarillo | h=60–62 (3 h) | 2.052 L/s | 1.0 L/s | MITIGADO_PDCA |

<div class="bloque-figura">
<img src="../figures/01_perfil_playa.png" alt="Perfil longitudinal de playa">
<p class="caption-fig">Figura 4.1 — Perfil longitudinal de playa y(x) con pendiente 1.2% en 200 m y cotas de revancha [Diseño SSOT + mínimo LIM-V01 simulado].</p>
</div>

<div class="bloque-figura">
<img src="../figures/02_evolucion_vwp_saa_tarp.png" alt="Evolución VWP y SAA con bandas TARP">
<p class="caption-fig">Figura 4.2 — Evolución horaria de VWP (kPa) y SAA (mm/día) con nulos imputados, spikes EMI filtrados y anomalía física preservada [Datos Simulados 72 h].</p>
</div>

<div class="bloque-figura">
<img src="../figures/03_balance_hidrico.png" alt="Balance hídrico y espesamiento">
<p class="caption-fig">Figura 4.3 — Balance de pulpa y cierre hídrico global (97.2% recirculación / 2.8% agua fresca) [Parámetros de Diseño SSOT].</p>
</div>

<div class="bloque-figura">
<img src="../figures/04_matriz_estados_tarp.png" alt="Matriz de estados TARP">
<p class="caption-fig">Figura 4.4 — Matriz temporal de estados TARP (5 sensores × 72 h) y exposición porcentual [Datos Simulados 72 h].</p>
</div>

<div class="bloque-figura">
<img src="../output/dashboard_captura.png" alt="Captura real del Dashboard TARP Cerro Alto">
<p class="caption-fig">Figura 4.5 — Captura real del tablero interactivo autocontenido (app/dashboard_tarp_demo.html) generado desde los mismos datos de output/TSF_TARP_PowerBI.xlsx (0 discrepancias).</p>
</div>

---

## 5. Discusión

### 5.1 Interpretación Geomecánica, Hidráulica y Conciliación EMI vs. TARP

Desde la mecánica de suelos, alejar la laguna a **450 m** y deprimir la línea freática mediante el dren chimenea reduce la presión de poros (*u*) dentro del muro, incrementando el esfuerzo efectivo (*σ'*) según el principio de Terzaghi:

<div class="ecuacion"><em>σ' = σ − u</em></div>

Al no disponerse en este repositorio de un modelo numérico de equilibrio límite (p. ej., Slide2/GeoStudio) ni ensayos triaxiales de sitio, **no se reportan valores ficticios de Factor de Seguridad (FoS)**; el principio de Terzaghi sustenta cualitativa y físicamente por qué la reingeniería hidráulica reduce el riesgo de licuación estática.

En el benchmark de 72 h, los **`10` spikes EMI** (2 por sensor) fueron filtrados *antes* de clasificar alertas (`0` falsas alarmas), mientras que el evento hidromecánico acoplado generó **`19` episodios reales** (`2` Rojo, `7` Naranja, `10` Amarillo; razón **EMI/Evento = 0.53**). La caída de revancha en `LIM-V01` hasta **1.424 m** (`Rojo`, ≤ 1.50 m) en la hora 53 antecedió en 1–2 horas los picos de `VWP` (269.59 kPa), `CAU-D01` (32.09 L/s), `CAU-S01` (3.575 L/s) y `SAA` (4.625 mm/día), confirmando la importancia de su lógica inversa como indicador líder.

### 5.2 Estado del Arte (2019–2026) y Benchmark con Repositorios Abiertos

La literatura técnica (Williams, 2021; Flottmann et al., 2023) respalda el paso de pulpa diluida a relaves espesados (TT) o filtrados (FT), donde el *yield stress* gobierna la pendiente de playa y el riesgo de flujo (*runout*). Asimismo, Rotta et al. (2020) demuestran el valor de complementar sensores internos (`VWP`/`SAA`) con monitoreo satelital **InSAR**. Bajo el **GISTM (2020)** (6 tópicos, 15 principios y 77 requisitos auditables), este proyecto da soporte técnico digital principalmente a los **Principios 5–11 y 13**.

| Tipo | Fuente / Repositorio | Licencia / Editorial | Verificado | Limitación Principal |
| --- | --- | --- | --- | --- |
| Norma Oficial | ICMM/UNEP/PRI — Global Industry Standard on Tailings Management (GISTM, 2020) | ICMM / UNEP / PRI | SI (2026-12-19) | Exige evidencia de campo y auditoría independiente continua; el benchmark local cubre el esqueleto digital Nivel IV. |
| Boletín Técnico | ICOLD Bulletin 194 — Tailings Dam Safety (2022) | ICOLD / CIGB | SI (2026-12-19) | Documento técnico de acceso regulado; requiere ingeniería de detalle específica del sitio. |
| Guía Técnica | ANCOLD (2019) — Guidelines on Tailings Dams (Rev. 1) | ANCOLD | SI (2026-12-19) | No sustituye la normativa minera nacional aplicable ni los estudios de sitio. |
| Guía Gestión | MAC (2021) — A Guide to the Management of Tailings Facilities (v3.2) | MAC (TSM) | SI (2026-12-19) | Enfoque de sistema de gestión; debe complementarse con instrumentación calibrada. |
| Artículo Científico | Rotta et al. (2020) — 2019 Brumadinho tailings dam collapse (InSAR) | Elsevier (Int. J. Appl. Earth Obs. Geoinf.) | SI (2026-12-19) | InSAR depende de revisita orbital y coherencia superficial; no reemplaza telemetría horaria interna. |
| Artículo Científico | Williams (2021) — Lessons from Tailings Dam Failures | MDPI Minerals (Open Access) | SI (2026-12-19) | La viabilidad de FT frente a TT depende de arcillas, clima y CAPEX/OPEX de la concentradora. |
| Artículo Científico | Flottmann, Williams & Kazmi (2023) — Cost-effectiveness of dewatering and stacking | Australian Geomechanics Journal | SI (2026-12-19) | Costos de referencia australianos; deben recalibrarse a condiciones andinas y energía local. |
| Repositorio GitHub | mozman/ezdxf (Lectura/creación DXF en Python) | MIT | SI (2026-12-19) | No ejecuta motor geométrico propietario de AutoCAD ni ploteo Layout/XREF avanzado. |
| Repositorio GitHub | DHI/tsod (Anomaly detection for operational time series) | MIT | SI (2026-12-19) | Menor flexibilidad para reglas TARP duales (directa/inversa) con trazabilidad SSOT propia. |
| Repositorio GitHub | arundo/adtk (Anomaly Detection Toolkit industrial) | MPL-2.0 | SI (2026-12-19) | Licencia MPL-2.0 (copyleft débil) y menor ritmo de mantenimiento frente a pipelines numpy/pandas nativos. |
| Repositorio GitHub | yzhao062/pyod (Python Outlier Detection) | BSD-2-Clause | SI (2026-12-19) | Sobredimensionado para 5 sensores y 72 h sintéticas; menor interpretabilidad directa que MAD/IQR para EoR. |
| Repositorio GitHub | streamlit/streamlit (Dashboards de datos en Python) | Apache-2.0 | SI (2026-12-19) | No reemplaza plataformas industriales SCADA/PI ni control de acceso corporativo sin infraestructura adicional. |
| Repositorio GitHub | plotly/plotly.py (Visualización interactiva) | MIT | SI (2026-12-19) | Archivos HTML autocontenidos con Plotly embebido pesan varios MB al incluir JS offline. |

### 5.3 Implicancias Operativas, Brechas SCADA y Matriz de *Trade-offs*

| Decisión de Arquitectura | Alternativa Descartada | Justificación Técnica | Trade-off |
| --- | --- | --- | --- |
| Agrupar siempre por sensor_id (groupby('sensor_id')) | Imputar o aplicar .diff() sobre la tabla apilada completa | Evita contaminación cruzada entre variables con unidades y órdenes de magnitud incompatibles (kPa, mm/día, m, L/s) y elimina saltos ficticios en fronteras de sensor. | Mayor rigor de esquema y validación previa de sensor_id/orden temporal. |
| Lógica TARP inversa explícita en LIM-V01 | Regla global única valor >= umbral para todos los sensores | En revancha operacional (freeboard), un valor menor indica mayor riesgo de rebalse (Rojo <= 1.50 m, Verde >= 3.50 m). Una regla directa habría invertido alarmas críticas. | Obliga a parametrizar logica: 'directa'\|'inversa' en SSOT y agregar pruebas unitarias de frontera. |
| Mediana móvil + MAD local + reversión de vecinos | Filtro global por Z-score o IQR puro | Un filtro global decapitaría el evento físico real (VWP=269.59 kPa, SAA=4.625 mm/día). La condición de reversión elimina los 10 spikes EMI de 1 h preservando la emergencia real. | No filtra ráfagas EMI sostenidas de varias horas; en SCADA real se combina con banderas de calidad OPC-UA/PLC. |
| Esquema estrella CSV/Parquet + DAX sobre tabla plana | Cargar solo una hoja plana en Power BI | Separa dimensiones (sensor, calendario/turno, umbrales, hashes SSOT) de hechos (telemetría, episodios, QA/QC), permitiendo auditoría referencial y medidas DAX reutilizables. | Requiere definir relaciones 1:* en Power BI Desktop y mantener sincronizado el script ETL. |
| SSOT en config/parametros.json + auditoría AST | Constantes repartidas en scripts, Excel y Word | Garantiza cero discrepancias entre CAD, balance hídrico, Excel, dashboard y PDF; cualquier cambio de diseño (MOC) se propaga al re-ejecutar el pipeline. | Exige disciplina al evitar literales numéricos de dominio dentro del código Python. |

El benchmark sintético no reproduce deriva térmica real de piezómetros, pérdidas prolongadas de enlace ni consolidación estacional no lineal. Antes de uso en faena, se recomienda ingesta de solo lectura vía **OPC-UA / OSIsoft PI**, operación paralela (*shadow mode*) junto al RTFE y calibración de `piso_mad` y umbrales bajo Gestión del Cambio (MOC) aprobada por el EoR.

---

## 6. Conclusiones y Líneas Futuras de Mejora

1. **Reducción estructural del riesgo hidráulico:** Pasar de descarga por punto único a 11 spigots perimetrales con relaves espesados (62.5% sólidos) permite conformar una playa estructural de 1.2% en 200 m, confinar la laguna a 450 m y sostener una recirculación hídrica del 97.2% con cierre de masa/agua auditado.
2. **Integridad analítica y trazabilidad SSOT:** El agrupamiento estricto por `sensor_id`, la lógica inversa validada en fronteras de `LIM-V01`, la regla cruzada de colmatación (`VWP ↑` + `CAU-D01 ↓`), la alerta de brecha prolongada (`SIN_TELEMETRIA_CRITICO`) y la auditoría AST/FK/SHA-256 eliminan inconsistencias entre código, Excel, gráficos, CAD, dashboard e informe PDF.
3. **Líneas futuras de mejora:** (a) Georreferenciar `disposicion_tsf.dxf` sobre topografía LIDAR y ejecutar análisis de estabilidad límite (GeoStudio/Slide2) para obtener FoS reales; (b) Conectar el ETL a telemetría SCADA/PI/OPC-UA y evaluar detección multivariada (`pyod`) supervisada por el EoR; (c) Integrar monitoreo satelital InSAR y campañas con dron/USV; y (d) Evaluar técnico-económicamente la transición futura de relaves espesados (TT) hacia relaves filtrados (FT / *dry stacking*).

---

## 7. Bibliografía (APA 7ª Edición — Verificadas el 2026-12-19)

<p class="apa-ref">International Council on Mining and Metals [ICMM], United Nations Environment Programme [UNEP], & Principles for Responsible Investment [PRI] (2020). <em>Global Industry Standard on Tailings Management (GISTM)</em>. ICMM (6 tópicos, 15 principios, 77 requisitos auditables). https://globaltailingsreview.org/ (Consultado: 2026-12-19).</p>
<p class="apa-ref">Australian National Committee on Large Dams [ANCOLD] (2019). <em>Guidelines on Tailings Dams: Planning, Design, Construction, Operation and Closure (Rev. 1)</em>. ANCOLD Incorporated. https://www.ancold.org.au/ (Consultado: 2026-12-19).</p>
<p class="apa-ref">International Commission on Large Dams [ICOLD] (2022). <em>Tailings Dam Safety — Bulletin 194</em>. ICOLD / CIGB. https://www.icold-cigb.org/ (Consultado: 2026-12-19).</p>
<p class="apa-ref">Mining Association of Canada [MAC] (2021). <em>A Guide to the Management of Tailings Facilities (Version 3.2)</em>. MAC. https://mining.ca/ (Consultado: 2026-12-19).</p>
<p class="apa-ref">Rotta, L. H. S., Alcântara, E., Park, E., Negri, R. G., Lin, Y. N., Bernardo, N., Mendes, T. S. G., & Souza Filho, C. R. (2020). <em>The 2019 Brumadinho tailings dam collapse: Possible cause and impacts of the worst human and environmental disaster in Brazil</em>. International Journal of Applied Earth Observation and Geoinformation, 90, 102119. https://doi.org/10.1016/j.jag.2020.102119 (Consultado: 2026-12-19).</p>
<p class="apa-ref">Williams, D. J. (2021). <em>Lessons from Tailings Dam Failures—Where to Go from Here?</em>. Minerals, 11(8), 853. https://doi.org/10.3390/min11080853 (Consultado: 2026-12-19).</p>
<p class="apa-ref">Flottmann, S., Williams, D. J., & Kazmi, D. (2023). <em>Cost-effectiveness of tailings dewatering and stacking</em>. Australian Geomechanics Journal, 58(1). https://doi.org/10.56295/agj5814 (Consultado: 2026-12-19).</p>
<p class="apa-ref">Blight, G. E. (2010). <em>Geotechnical Engineering for Mine Waste Storage Facilities</em>. CRC Press / Taylor & Francis Group. https://doi.org/10.1201/9780203859407 (Consultado: 2026-12-19).</p>
<p class="apa-ref">Robinsky, E. I. (1999). <em>Thickened Tailings Disposal in the Mining Industry</em>. E. I. Robinsky Associates (Monografía impresa). Sin DOI — Monografía técnica (Consultado: 2026-12-19).</p>
<p class="apa-ref">Vick, S. G. (1990). <em>Planning, Design, and Analysis of Tailings Dams</em>. BiTech Publishers (Monografía impresa). Sin DOI — Monografía técnica (Consultado: 2026-12-19).</p>

---

## 8. Anexo: Glosario Técnico Normalizado

| Término (A–M) | Término (M–Z) |
| --- | --- |
| **Accountable Executive:** Ejecutivo designado bajo el GISTM con responsabilidad directa sobre la seguridad, gobernanza y rendición de cuentas de la instalación de relaves. | **ITRB:** Independent Tailings Review Board; panel independiente de especialistas que audita el diseño, desempeño y revisión de seguridad del depósito. |
| **Benchmark Sintético:** Conjunto de datos reproducibles generados por simulación controlada para validar algoritmos QA/QC y respuesta TARP antes del despliegue con telemetría real. | **LIM-V01:** Limnímetro radar sin contacto que mide la revancha operacional (m) en la laguna clarificada bajo lógica TARP inversa (menor valor implica mayor severidad). |
| **CAU-D01:** Caudalímetro del drenaje basal principal ubicado al pie/interior de la presa; mide flujo subterráneo captado en L/s bajo lógica TARP directa. | **Línea Freática:** Superficie piezométrica dentro del cuerpo de relaves y muro donde la presión de poros iguala a la presión atmosférica. |
| **CAU-S01:** Caudalímetro de filtración superficial en canaleta de pie de presa; detecta afloramientos o escorrentía subsuperficial en L/s bajo lógica TARP directa. | **OMS:** Manual de Operación, Mantenimiento y Vigilancia que documenta procedimientos de disposición, balances de agua, inspecciones y matriz TARP. |
| **Ciclo PDCA:** Metodología de mejora continua (Planificar, Hacer, Verificar, Actuar) integrada al OMS y TARP para retroalimentar criterios de diseño y operación. | **Playa Estructural:** Franja subaérea de relaves espesados inmediatamente adyacente al muro (200 m al 1.2% en Cerro Alto) que aporta soporte y aleja la laguna. |
| **Dato Simulado:** Registro temporal sintético (72 horas horarias) que incorpora señal base, ciclo diurno, ruido blanco, nulos, spikes EMI y evento anómalo acoplado. | **RTFE:** Responsible Tailings Facility Engineer; ingeniero interno responsable de la operación diaria, vigilancia e implementación de controles. |
| **Dren Chimenea:** Elemento filtrante granular vertical o inclinado adosado al talud aguas abajo/núcleo para interceptar infiltraciones y abatir la línea freática. | **SAA (ShapeAccelArray):** Inclinómetro automatizado multiaxial en columna que mide velocidad de deformación del talud en mm/día en tiempo real. |
| **EoR (Engineer of Record):** Ingeniero calificado responsable de verificar que el depósito sea diseñado, construido y operado conforme a la intención de diseño y estándares GISTM. | **Spigot:** Válvula o boquilla de descarga perimetral dispuesta a lo largo del coronamiento para conformar uniformemente la playa de relaves. |
| **Freeboard (Revancha Operacional):** Distancia vertical libre entre la cota del coronamiento de la presa y el espejo de agua de la laguna clarificada (objetivo 3.50 m, mínimo 2.50 m, crítico 1.50 m). | **SSOT (Single Source of Truth):** Principio de arquitectura donde config/parametros.json centraliza todos los valores numéricos de diseño y análisis para evitar incoherencias. |
| **Geomembrana HDPE:** Lámina polimérica de polietileno de alta densidad (2.0 mm de espesor de diseño en este proyecto) empleada como barrera impermeable basal. | **TARP:** Trigger Action Response Plan; matriz jerarquizada de umbrales (Verde, Amarillo, Naranja, Rojo) asociada a acciones obligatorias y tiempos de respuesta. |
| **Geotextil no tejido:** Lámina permeable de fibras sintéticas (500 g/m²) que protege mecánicamente la geomembrana HDPE contra punzonamiento y actúa como filtro. | **VWP (Vibrating Wire Piezometer):** Piezómetro de cuerda vibrante que registra presión de poros en kPa dentro del muro o fundación. |
| **GISTM:** Global Industry Standard on Tailings Management (2020), estándar internacional de 15 principios para la gestión segura de depósitos de relaves. | **Z-score / MAD:** Estadísticos de estandarización clásica (desviación estándar) y robusta (Desviación Absoluta Mediana, factor 1.4826) empleados en limpieza por sensor_id. |
| **IQR (Rango Intercuartílico):** Medida robusta de dispersión estadística (Q3 − Q1) utilizada junto a cercos Q1 − 1.5 × IQR y Q3 + 1.5 × IQR para identificar valores atípicos por sensor. |  |

### Anexo Visual 3D — Verificación Lateral (-Y) de Accesos y Drenaje

<div class="bloque-figura">
<img src="../cad/vista_3d_acceso_lado_sur.png" alt="Vista lateral -Y de vía de acceso, taludes y descarga de coronación">
<p class="caption-fig">Figura 8.1 — Vista lateral desde el estribo derecho (-Y) para verificación visual de la rampa de acceso lateral con berma de seguridad, sus taludes de corte, la tubería de retorno desde la estación de bombeo de filtraciones y la descarga del canal de coronación derecho con disipador de energía al fondo de la quebrada ([MODELO 3D CONCEPTUAL PARAMÉTRICO — SSOT]).</p>
</div>
