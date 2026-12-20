# `tsf_tarp_cerro_alto` — Gestión de Relaves Espesados, TARP (GISTM + PDCA), CAD y Power BI bajo SSOT

**Autor:** Bladimyr Sthefano Bellido Cruzado — *Bachiller en Ingeniería Metalúrgica (UNMSM)*  
**Enfoque:** Portafolio técnico junior/asistente orientado a gran minería, plantas concentradoras, OEMs Tier-1 y QA/QC.

> **Única Fuente de Verdad (SSOT):** Todos los parámetros físicos, geométricos, hidráulicos, umbrales TARP (directos e inversos), reglas cruzadas geotécnicas, configuración CAD y glosario se centralizan en [`config/parametros.json`](config/parametros.json). La auditoría AST verifica **0 literales numéricos de dominio hardcodeados** en `src/*.py` y `app/*.py`.

---

## Arquitectura e Integración

```text
tsf_tarp_cerro_alto/
├── config/parametros.json                 # Única fuente de verdad (SSOT)
├── src/
│   ├── pipeline_tarp.py                   # Simulación 72 h, QA/QC groupby('sensor_id'), colmatación, TARP, Excel y figuras
│   ├── etl_powerbi_estrella.py            # ETL a esquema estrella (CSV + Parquet + SHA-256 + XLSX espejo)
│   ├── generar_pbix_spec.py               # Especificación Power Query (M) y 6 medidas DAX
│   ├── generador_cad.py                   # DXF R2010 (8 capas, HATCH, DIMENSION, Layout A1) + SCR + vistas PNG/SVG
│   ├── generador_modelo_3d.py             # Modelo 3D orgánico B-Rep NURBS (20 sólidos, STEP/STL + STLs Blender)
│   ├── render_blender_tsf.py              # Render fotorrealista Blender 5.3.1 Cycles + PBR + Cielo físico
│   ├── generador_informe.py               # Informe técnico PDF-ready + estilo CSS Times New Roman 12 pt
│   ├── exportar_pdf.py                    # Exportación HTML base64 -> Chromium headless -> PDF + QA PNG
│   └── auditoria_ssot.py / auditoria_tsot.py # Auditoría AST, cierre hídrico, FK estrella, SHA-256, CAD y PDF
├── data_model/                            # 4 dimensiones + 4 hechos (.csv/.parquet) + pbix_spec.json + XLSX estrella
├── cad/                                   # disposicion_tsf.dxf/.scr + relavera_cerro_alto_3d.step/.stl + vistas 2D/3D
├── figures/                               # 4 gráficos vectoriales (PNG 300 DPI + SVG)
├── output/                                # TSF_TARP_PowerBI.xlsx + auditoria_ssot.json
├── app/                                   # dashboard_tarp.py (Streamlit) + dashboard_tarp_demo.html (offline)
├── docs/                                  # Bladimyr Sthefano Bellido Cruzado.pdf (19 pág.) + informe MD + GUIA_POWERBI_MODELO.md + PORTAFOLIO_LINKEDIN_Y_ENTREVISTA.md
├── tests/test_tarp_qaqc.py                # 7 pruebas unitarias e integración (pytest)
└── .github/workflows/ci.yml               # Pipeline de verificación continua (GitHub Actions)
```

---

## Vista Previa Técnica

![Render 3D fotorrealista del depósito de relaves Cerro Alto](cad/render_fotorrealista_tsf_hero.png)

![Corte longitudinal XZ del modelo 3D (dique, drenes, HDPE, playa y laguna)](cad/vista_3d_tsf_corte_xz.png)

![Vista desde el estribo sur (-Y) de la vía de acceso lateral y taludes](cad/vista_3d_acceso_lado_sur.png)

![Evolución horaria VWP y SAA bajo bandas TARP](figures/02_evolucion_vwp_saa_tarp.png)

![Lámina general CAD SSOT](cad/vista_planos_tsf_cad.png)

---

## Reproducibilidad Rápida

```powershell
# 1. Pipeline principal (datos sintéticos 72 h, QA/QC, TARP, Excel y figuras)
$env:TSF_SOLO_PIPELINE = "1"; .venv\Scripts\python.exe src\pipeline_tarp.py; Remove-Item Env:TSF_SOLO_PIPELINE

# 2. Planos CAD 2D, Modelo 3D NURBS (.STEP/.STL, 20 sólidos) y Renders Blender Cycles
.venv\Scripts\python.exe src\generador_cad.py
# (Build123d + Blender 5.3.1 Cycles)
python src\generador_modelo_3d.py
blender --background --python src\render_blender_tsf.py
python src\generador_modelo_3d.py --componer-blender

# 3. Modelo estrella Power BI + especificación DAX
.venv\Scripts\python.exe src\etl_powerbi_estrella.py
.venv\Scripts\python.exe src\generar_pbix_spec.py

# 4. Dashboard HTML autocontenido, informe PDF y auditoría completa
.venv\Scripts\python.exe app\dashboard_tarp.py --export-html
.venv\Scripts\python.exe src\generador_informe.py
.venv\Scripts\python.exe src\exportar_pdf.py
.venv\Scripts\python.exe src\auditoria_tsot.py

# 5. Pruebas unitarias
.venv\Scripts\pytest.exe -v

# 6. Tablero interactivo Streamlit
.venv\Scripts\streamlit.exe run app\dashboard_tarp.py
```

---

## Guía Rápida para Power BI Desktop (`.pbix`)

1. **Obtener datos:** Abre Power BI Desktop → *Inicio → Obtener datos → Libro de Excel* y selecciona [`data_model/TSF_TARP_Modelo_Estrella.xlsx`](data_model/TSF_TARP_Modelo_Estrella.xlsx) (o carga los `.parquet`/`.csv` de `data_model/` con el script Power Query M de [`docs/GUIA_POWERBI_MODELO.md`](docs/GUIA_POWERBI_MODELO.md)).
2. **Validar relaciones:** En *Vista de modelo*, confirma relaciones `1:*` con filtro único: `dim_sensor[sensor_id]` → `fact_telemetria_limpia`, `fact_episodios_tarp` y `dim_umbral_tarp`; `dim_calendario[timestamp]` → `fact_telemetria_limpia[timestamp]`.
3. **Crear medidas DAX:** Copia las 6 medidas listas desde [`docs/GUIA_POWERBI_MODELO.md`](docs/GUIA_POWERBI_MODELO.md) (`Disponibilidad Efectiva %`, `Horas en Rojo/Naranja`, `MTTR Alerta (h)`, `Ratio EMI vs Evento Real`, `Cumplimiento SLA TARP %` y `Cierre Hidrico %`).
4. **Guardar entregable:** Replica las vistas operativas de referencia (`output/dashboard_captura.png`) y guarda como `output/TSF_TARP_Cerro_Alto.pbix`.

---

## Separación Explícita de Datos

- **Parámetros de Diseño (SSOT):** `4000.0 m³/h`, sólidos `45.0% → 62.5%`, playa `1.2%` en `200 m`, laguna `450 m`, revancha `3.50 / 2.50 / 1.50 m`, recirculación `97.2%` / agua fresca `2.8%`, relación de vacíos `e = 0.68`, HDPE `2.0 mm`, geotextil `500 g/m²`.
- **Modelo 3D Conceptual Paramétrico (`cad/relavera_cerro_alto_3d.step` + `cad/render_fotorrealista_tsf_hero.png`):** `[MODELO 3D CONCEPTUAL PARAMÉTRICO — SSOT]` generado con Build123d/OpenCASCADE (20 sólidos NURBS/B-Rep válidos, 0 colisiones, 1 componente conectado, escala `1 mm CAD = 1 m real` / `1:1000`; escalar `×1000` para inserción `1:1` en metros en Civil 3D/AutoCAD) y renderizado con Blender 5.3.1 Cycles + OpenImageDenoise + cielo físico andino. Incluye presa `2.75H:1V` con calzada de `8 m`, banquetas de `4.5 m` con cunetas, bordo libre de playa `2.20 m`, aliviadero excavado en roca (`+Y`) con cuenco amortiguador y disipadores, rampa lateral suave (`-Y`) con berma de seguridad, canal colector de pie (`08e`), canales de coronación perimetrales en U (`08f`), poza de filtraciones revestida en HDPE negro con cerco y estación de bombeo/retorno (`08g`), playa granular mate con 11 abanicos radiales, balsa con pasarela peatonal con barandas y tubería ascendente, camioneta minera de escala, 8 piezómetros de banqueta, señalización y 5 estaciones solares TARP. Sin topografía real del sitio.
- **Benchmark Sintético Local (72 h):** `360` registros horarios simulados (`15` nulos imputados, `10` spikes EMI filtrados, `19` episodios TARP reales, regla cruzada `VWP ↑ + CAU-D01 ↓` y detección de brechas `> 3 h` como `SIN_TELEMETRIA_CRITICO`).
- **Evidencia Externa Verificada:** GISTM (2020), ICOLD Bulletin 194 (2022), ANCOLD (2019), MAC (2021), DOIs revisados por pares y repositorios abiertos (`ezdxf`, `tsod`, `adtk`, `pyod`, `streamlit`, `plotly`).
