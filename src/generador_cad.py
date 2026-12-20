# -*- coding: utf-8 -*-
"""Generador CAD reproducible (DXF R2010 + AutoCAD SCR + Vistas PNG 300 DPI / SVG) desde SSOT."""

from __future__ import annotations

import math
import os
import sys
from pathlib import Path
from typing import Any

RUTA_RAIZ = Path(__file__).resolve().parent.parent
_DIR_MPL = RUTA_RAIZ / ".mpl_cache"
_DIR_MPL.mkdir(parents=True, exist_ok=True)
os.environ.setdefault("MPLCONFIGDIR", str(_DIR_MPL))

import ezdxf
from ezdxf.enums import TextEntityAlignment
import matplotlib

matplotlib.use("Agg")
import matplotlib.lines as mlines
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

RUTA_SRC = RUTA_RAIZ / "src"
if str(RUTA_SRC) not in sys.path:
    sys.path.insert(0, str(RUTA_SRC))

from pipeline_tarp import (  # noqa: E402
    calcular_balance_hidrico,
    calcular_perfil_playa,
    cargar_parametros,
    configurar_consola_utf8,
)


class ConstructorCAD:
    """Registra primitivas 2D en un documento DXF y en un script AutoCAD (.scr) de forma sincronizada."""

    def __init__(self, cfg: dict[str, Any]) -> None:
        self.cfg = cfg
        self.cad_cfg = cfg["diseno_cad"]
        self.capas_cfg = self.cad_cfg["capas"]
        self.doc = ezdxf.new(self.cad_cfg["dxf_version"], setup=True)
        self.doc.header["$INSUNITS"] = int(self.cad_cfg["insunits_metros"])
        self.msp = self.doc.modelspace()
        self.comandos_scr: list[str] = []
        self._inicializar_capas()
        self._inicializar_dimstyle()

    def _inicializar_dimstyle(self) -> None:
        lay = self.cad_cfg["layout_papel"]
        nombre_ds = str(lay["dimstyle_nombre"])
        if nombre_ds not in self.doc.dimstyles:
            self.doc.dimstyles.new(
                nombre_ds,
                dxfattribs={
                    "dimtxt": float(lay["altura_texto_dim_m"]),
                    "dimasz": float(lay["tamano_flecha_dim_m"]),
                    "dimdec": 2,
                    "dimclrd": int(self.capas_cfg["COTAS"]["aci"]),
                    "dimclre": int(self.capas_cfg["COTAS"]["aci"]),
                    "dimclrt": int(self.capas_cfg["TEXTOS"]["aci"]),
                },
            )

    def _inicializar_capas(self) -> None:
        const = self.cfg["constantes_conversion"]
        self.comandos_scr.append(f"CMDECHO {int(self.cad_cfg['cmdecho_inicio'])}")
        self.comandos_scr.append(f"OSMODE {int(self.cad_cfg['osmode_inicio'])}")
        self.comandos_scr.append(f"INSUNITS {int(self.cad_cfg['insunits_metros'])}")

        for nombre_capa, props in self.capas_cfg.items():
            lt = str(props["linetype"])
            if lt not in self.doc.linetypes:
                lt = "CONTINUOUS"
            lw_centimm = int(round(float(props["lineweight_mm"]) * float(const["porcentaje_base"])))
            if nombre_capa in self.doc.layers:
                capa = self.doc.layers.get(nombre_capa)
                capa.color = int(props["aci"])
                capa.dxf.linetype = lt
                capa.dxf.lineweight = lw_centimm
            else:
                self.doc.layers.add(
                    nombre_capa,
                    color=int(props["aci"]),
                    linetype=lt,
                    lineweight=lw_centimm,
                )
            self.comandos_scr.append(f"-LAYER N {nombre_capa} C {int(props['aci'])} {nombre_capa} ")

    def _set_capa_scr(self, capa: str) -> None:
        self.comandos_scr.append(f"-LAYER S {capa} ")

    def agregar_linea(self, p1: tuple[float, float], p2: tuple[float, float], capa: str) -> None:
        self.msp.add_line(p1, p2, dxfattribs={"layer": capa})
        self._set_capa_scr(capa)
        self.comandos_scr.append(f"LINE {p1[0]:.3f},{p1[1]:.3f} {p2[0]:.3f},{p2[1]:.3f} ")

    def agregar_polilinea(
        self,
        puntos: list[tuple[float, float]],
        capa: str,
        cerrada: bool = False,
    ) -> None:
        self.msp.add_lwpolyline(puntos, close=cerrada, dxfattribs={"layer": capa})
        self._set_capa_scr(capa)
        self.comandos_scr.append("PLINE")
        for x, y in puntos:
            self.comandos_scr.append(f"{x:.3f},{y:.3f}")
        self.comandos_scr.append("C" if cerrada else "")

    def agregar_circulo(self, centro: tuple[float, float], radio: float, capa: str) -> None:
        self.msp.add_circle(centro, radio, dxfattribs={"layer": capa})
        self._set_capa_scr(capa)
        self.comandos_scr.append(f"CIRCLE {centro[0]:.3f},{centro[1]:.3f} {radio:.3f}")

    def agregar_texto(
        self,
        texto: str,
        posicion: tuple[float, float],
        altura: float,
        capa: str,
    ) -> None:
        texto_limpio = str(texto).replace("\n", " ")
        ent = self.msp.add_text(
            texto_limpio,
            height=altura,
            dxfattribs={"layer": capa},
        )
        ent.set_placement(posicion, align=TextEntityAlignment.LEFT)
        self._set_capa_scr(capa)
        self.comandos_scr.append(f"-TEXT {posicion[0]:.3f},{posicion[1]:.3f} {altura:.2f} 0 {texto_limpio}")

    def agregar_hatch_poligono(
        self,
        puntos: list[tuple[float, float]],
        capa: str,
        escala: float | None = None,
    ) -> None:
        h_cfg = self.cad_cfg["hatches"]
        patron = str(h_cfg.get(capa, "SOLID"))
        hatch = self.msp.add_hatch(
            color=int(self.capas_cfg[capa]["aci"]),
            dxfattribs={"layer": capa},
        )
        if patron != "SOLID":
            hatch.set_pattern_fill(
                patron,
                scale=float(escala if escala is not None else h_cfg["escala_hatch"]),
            )
        hatch.paths.add_polyline_path(puntos, is_closed=True)

    def agregar_cota_lineal(
        self,
        p1: tuple[float, float],
        p2: tuple[float, float],
        base: tuple[float, float],
        angulo: float,
    ) -> None:
        lay = self.cad_cfg["layout_papel"]
        dim = self.msp.add_linear_dim(
            base=base,
            p1=p1,
            p2=p2,
            angle=angulo,
            dimstyle=str(lay["dimstyle_nombre"]),
            dxfattribs={"layer": "COTAS"},
        )
        dim.render()

    def crear_layout_a1(self, bbox_modelo: tuple[float, float, float, float]) -> str:
        """Crea el Paper Space Layout Lamina_A1_Cerro_Alto (841 x 594 mm) con VIEWPORT encuadrado."""
        lay = self.cad_cfg["layout_papel"]
        const = self.cfg["constantes_conversion"]
        nombre_lay = str(lay["nombre"])
        w_mm = float(lay["ancho_mm"])
        h_mm = float(lay["alto_mm"])
        m_mm = float(lay["margen_mm"])

        layout = self.doc.layouts.new(nombre_lay)
        layout.page_setup(size=(w_mm, h_mm), margins=(m_mm, m_mm, m_mm, m_mm), units="mm")
        layout.add_lwpolyline(
            [(m_mm, m_mm), (w_mm - m_mm, m_mm), (w_mm - m_mm, h_mm - m_mm), (m_mm, h_mm - m_mm)],
            close=True,
            dxfattribs={"layer": "COTAS"},
        )

        x0, y0, x1, y1 = bbox_modelo
        cx = (x0 + x1) / const["dos"]
        cy = (y0 + y1) / const["dos"]
        vw_h = max(1.0, (y1 - y0))
        vp_w = w_mm - const["dos"] * m_mm
        vp_h = h_mm - const["dos"] * m_mm
        layout.add_viewport(
            center=(w_mm / const["dos"], h_mm / const["dos"]),
            size=(vp_w, vp_h),
            view_center_point=(cx, cy),
            view_height=vw_h,
            dxfattribs={"layer": "COTAS"},
        )
        return nombre_lay

    def finalizar_y_guardar(self) -> tuple[Path, Path]:
        ruta_dxf = RUTA_RAIZ / self.cad_cfg["rutas"]["dxf"]
        ruta_scr = RUTA_RAIZ / self.cad_cfg["rutas"]["scr"]
        ruta_dxf.parent.mkdir(parents=True, exist_ok=True)

        self.doc.saveas(ruta_dxf)

        self.comandos_scr.extend(
            [
                "ZOOM E",
                "REGEN",
                f"OSMODE {int(self.cad_cfg['osmode_fin'])}",
                f"CMDECHO {int(self.cad_cfg['cmdecho_fin'])}",
            ]
        )
        ruta_scr.write_text("\n".join(self.comandos_scr) + "\n", encoding="utf-8")
        return ruta_dxf, ruta_scr


def _dibujar_planta(
    cad: ConstructorCAD,
    cfg: dict[str, Any],
    balance: dict[str, float],
) -> tuple[float, float, float, float]:
    """Construye Vista 1: Planta esquemática de spigots, playa estructural y laguna."""
    pl = cfg["diseno_cad"]["planta_esquematica"]
    op = cfg["operacion_disposicion"]
    const = cfg["constantes_conversion"]

    ox = float(pl["origen_x"])
    oy = float(pl["origen_y"])
    ancho = float(pl["ancho_muro_m"])
    prof = float(pl["profundidad_cubeta_m"])
    talud_ab = float(pl["ancho_talud_aguas_abajo_m"])
    cor = float(pl["ancho_coronamiento_m"])

    # Muro aguas abajo y coronamiento
    cad.agregar_polilinea(
        [(ox, oy - talud_ab), (ox + ancho, oy - talud_ab), (ox + ancho, oy), (ox, oy)],
        "MURO",
        cerrada=True,
    )
    cad.agregar_polilinea(
        [(ox, oy), (ox + ancho, oy), (ox + ancho, oy + cor), (ox, oy + cor)],
        "MURO",
        cerrada=True,
    )
    # Contorno de cubeta
    cad.agregar_polilinea(
        [(ox, oy + cor), (ox + ancho, oy + cor), (ox + ancho, oy + prof), (ox, oy + prof)],
        "MURO",
        cerrada=True,
    )

    # Tubería perimetral de spigots y flechas de descarga
    y_cor_sup = oy + cor
    cad.agregar_linea((ox, y_cor_sup), (ox + ancho, y_cor_sup), "SPIGOTS")
    n_spig = int(pl["numero_spigots"])
    margen_sp = float(pl["margen_extremos_spigots_m"])
    l_flecha = float(pl["longitud_flecha_spigot_m"])
    cab = float(pl["cabeza_flecha_m"])
    paso_sp = (ancho - const["dos"] * margen_sp) / max(1, n_spig - 1)

    for i in range(n_spig):
        xs = ox + margen_sp + i * paso_sp
        y_ini = y_cor_sup
        y_fin = y_cor_sup + l_flecha
        cad.agregar_linea((xs, y_ini), (xs, y_fin), "SPIGOTS")
        cad.agregar_linea((xs, y_fin), (xs - cab / const["dos"], y_fin - cab), "SPIGOTS")
        cad.agregar_linea((xs, y_fin), (xs + cab / const["dos"], y_fin - cab), "SPIGOTS")

    # Curvas de depositación de playa (50..375 m) y límite de playa estructural (200 m)
    for d_curva in pl["curvas_playa_m"]:
        yc = y_cor_sup + float(d_curva)
        cad.agregar_linea((ox, yc), (ox + ancho, yc), "PLAYA")

    # Laguna clarificada a 450 m desde coronamiento
    y_lag_ini = y_cor_sup + float(op["distancia_laguna_m"])
    m_lag_x = float(pl["margen_borde_laguna_x_m"])
    pts_laguna = [
        (ox + m_lag_x, y_lag_ini),
        (ox + ancho - m_lag_x, y_lag_ini),
        (ox + ancho - m_lag_x, oy + prof - m_lag_x / const["dos"]),
        (ox + m_lag_x, oy + prof - m_lag_x / const["dos"]),
    ]
    cad.agregar_polilinea(pts_laguna, "LAGUNA", cerrada=True)
    cad.agregar_hatch_poligono(pts_laguna, "LAGUNA")

    # Balsa de bombeo y tubería de retorno hídrico
    cx_balsa = ox + ancho / const["dos"]
    cy_balsa = oy + float(pl["posicion_y_balsa_m"])
    r_balsa = float(pl["radio_balsa_m"])
    cad.agregar_circulo((cx_balsa, cy_balsa), r_balsa, "LAGUNA")
    l_ret = float(pl["largo_tuberia_retorno_m"])
    cad.agregar_polilinea(
        [(cx_balsa, cy_balsa), (ox + ancho + l_ret / const["dos"], cy_balsa), (ox + ancho + l_ret / const["dos"], oy)],
        "DRENAJE",
        cerrada=False,
    )

    # Subdrenaje al pie de presa y puntos instrumentación
    cad.agregar_linea((ox, oy - talud_ab), (ox + ancho, oy - talud_ab), "DRENAJE")
    cad.agregar_circulo((ox + ancho / const["dos"], oy + cor / const["dos"]), r_balsa / const["dos"], "GEOSINTETICOS")
    cad.agregar_circulo((cx_balsa, y_lag_ini), r_balsa / const["dos"], "COTAS")

    # Cotas de planta (200 m playa estructural, 450 m laguna, 600 m frente)
    x_cota_izq = ox - float(pl["desfase_cota_izq_m"])
    y_200 = y_cor_sup + float(op["longitud_playa_estructural_m"])
    cad.agregar_linea((x_cota_izq, y_cor_sup), (x_cota_izq, y_200), "COTAS")
    cad.agregar_linea((x_cota_izq, y_cor_sup), (ox, y_cor_sup), "COTAS")
    cad.agregar_linea((x_cota_izq, y_200), (ox, y_200), "COTAS")

    x_cota_lag = ox - float(pl["desfase_cota_izq_m"]) * const["dos"]
    cad.agregar_linea((x_cota_lag, y_cor_sup), (x_cota_lag, y_lag_ini), "COTAS")
    cad.agregar_linea((x_cota_lag, y_lag_ini), (ox + m_lag_x, y_lag_ini), "COTAS")

    # Entidades DIMENSION nativas en DXF (AutoCAD DIMSTYLE TSF_METROS)
    ang_v = float(cfg["visualizacion"]["estilo_grafico"]["angulo_inicio_dona"])
    cad.agregar_cota_lineal((ox, y_cor_sup), (ox, y_200), (x_cota_izq, (y_cor_sup + y_200) / const["dos"]), ang_v)
    cad.agregar_cota_lineal((ox, y_cor_sup), (ox + m_lag_x, y_lag_ini), (x_cota_lag, (y_cor_sup + y_lag_ini) / const["dos"]), ang_v)
    cad.agregar_cota_lineal((ox, oy - talud_ab), (ox + ancho, oy - talud_ab), (ox + ancho / const["dos"], oy - talud_ab - float(pl["desfase_titulo_y_m"])), float(const["cero"]))

    # Flecha Norte
    xn = ox + ancho + float(pl["desfase_cota_der_m"])
    yn = oy + prof - float(pl["tamano_norte_m"])
    cad.agregar_linea((xn, yn), (xn, yn + float(pl["tamano_norte_m"])), "COTAS")
    cad.agregar_texto("N", (xn - float(pl["tamano_texto_cota"]) / const["dos"], yn + float(pl["tamano_norte_m"]) + const["dos"]), float(pl["tamano_texto_etiqueta"]), "TEXTOS")

    # Textos técnicos
    h_tit = float(pl["tamano_texto_titulo"])
    h_etq = float(pl["tamano_texto_etiqueta"])
    h_cot = float(pl["tamano_texto_cota"])
    cad.agregar_texto(
        f"VISTA 1: PLANTA ESQUEMÁTICA — DISPOSICIÓN PERIMETRAL Y LAGUNA ({cfg['proyecto']['nombre']})",
        (ox, oy + prof + float(pl["desfase_titulo_y_m"])),
        h_tit,
        "TEXTOS",
    )
    cad.agregar_texto(
        f"CORONAMIENTO {cor:.0f} m (Cota {cfg['proyecto']['cota_coronamiento_msnm']:.2f} m.s.n.m.) | {n_spig} SPIGOTS | VWP + SAA [DISEÑO]",
        (ox + margen_sp, oy + cor / const["dos"] - h_cot / const["dos"]),
        h_cot,
        "TEXTOS",
    )
    cad.agregar_texto(
        f"PLAYA ESTRUCTURAL {op['longitud_playa_estructural_m']:.0f} m | PENDIENTE {op['pendiente_playa_pct']:.1f}% | {op['solidos_descarga_pct']:.1f}% SÓLIDOS [DISEÑO]",
        (ox + margen_sp, y_cor_sup + float(op["longitud_playa_estructural_m"]) / const["dos"]),
        h_etq,
        "TEXTOS",
    )
    cad.agregar_texto(
        f"LAGUNA CLARIFICADA (x = {op['distancia_laguna_m']:.0f} m) | LIM-V01 (m, lógica inversa) [DISEÑO]",
        (ox + m_lag_x + h_etq, y_lag_ini + h_etq * const["dos"]),
        h_etq,
        "TEXTOS",
    )
    cad.agregar_texto(
        f"RETORNO HÍDRICO {op['recirculacion_pct']:.1f}% ({balance['agua_recirc_total_ls']:.1f} L/s) | FRESCA {op['agua_fresca_pct']:.1f}% [DISEÑO]",
        (ox + ancho + h_etq, cy_balsa + h_cot),
        h_cot,
        "TEXTOS",
    )
    cad.agregar_texto(
        f"PIE DE PRESA: CAU-D01 + CAU-S01 (L/s)",
        (ox + margen_sp, oy - talud_ab - h_etq * const["dos"]),
        h_cot,
        "TEXTOS",
    )
    cad.agregar_texto(f"{op['longitud_playa_estructural_m']:.0f} m", (x_cota_izq - h_etq * const["dos"], (y_cor_sup + y_200) / const["dos"]), h_cot, "COTAS")
    cad.agregar_texto(f"{op['distancia_laguna_m']:.0f} m", (x_cota_lag - h_etq * const["dos"], (y_cor_sup + y_lag_ini) / const["dos"]), h_cot, "COTAS")

    return (
        x_cota_lag - float(pl["desfase_cota_izq_m"]),
        oy - talud_ab - float(pl["desfase_cota_izq_m"]),
        ox + ancho + l_ret + float(pl["desfase_cota_der_m"]),
        oy + prof + float(pl["desfase_titulo_y_m"]) * const["dos"],
    )


def _dibujar_perfil_longitudinal(
    cad: ConstructorCAD,
    cfg: dict[str, Any],
    perfil: dict[str, Any],
    df_kpi: pd.DataFrame,
) -> tuple[float, float, float, float]:
    """Construye Vista 2: Perfil longitudinal y(x), niveles de freeboard y línea freática."""
    pf = cfg["diseno_cad"]["perfil_longitudinal"]
    op = cfg["operacion_disposicion"]
    const = cfg["constantes_conversion"]

    ox = float(pf["origen_x"])
    oy = float(pf["origen_y"])
    exag = float(pf["exageracion_vertical"])
    z_cor = perfil["cota_coronamiento_msnm"]
    z_base = z_cor - float(pf["cota_base_terreno_offset_m"])

    def y_cad(z_real: float) -> float:
        return oy + (z_real - z_base) * exag

    ancho_cor = float(op["ancho_coronamiento_m"])
    talud_hv = float(pf["talud_aguas_abajo_h_v"])
    alt_muro = float(pf["altura_muro_diseno_m"])
    x_pie = -ancho_cor - talud_hv * alt_muro

    # Muro y fundación
    pts_muro = [
        (ox + x_pie, y_cad(z_base)),
        (ox - ancho_cor, y_cad(z_cor)),
        (ox, y_cad(z_cor)),
        (ox, y_cad(z_base)),
    ]
    cad.agregar_polilinea(pts_muro, "MURO", cerrada=True)
    cad.agregar_linea((ox + x_pie, y_cad(z_base)), (ox + float(op["longitud_perfil_total_m"]), y_cad(z_base)), "MURO")

    # Dren chimenea y geomembrana basal
    x_dren = ox + float(pf["x_dren_chimenea_m"])
    w_dren = float(pf["ancho_dren_chimenea_perfil_m"])
    cad.agregar_polilinea(
        [
            (x_dren - w_dren / const["dos"], y_cad(z_base)),
            (x_dren + w_dren / const["dos"], y_cad(z_base)),
            (x_dren + w_dren / const["dos"], y_cad(z_cor - float(op["freeboard_critico_m"]))),
            (x_dren - w_dren / const["dos"], y_cad(z_cor - float(op["freeboard_critico_m"]))),
        ],
        "DRENAJE",
        cerrada=True,
    )
    cad.agregar_linea((ox, y_cad(z_base)), (ox + float(op["longitud_perfil_total_m"]), y_cad(z_base)), "GEOSINTETICOS")

    # Perfil cóncavo y(x) de playa muestreado para CAD limpio
    x_arr = perfil["x_m"]
    y_arr = perfil["y_msnm"]
    paso_cad = int(pf["paso_perfil_cad_m"] / float(op["paso_perfil_m"]))
    pts_playa = [(ox + float(xv), y_cad(float(yv))) for xv, yv in zip(x_arr[::paso_cad], y_arr[::paso_cad])]
    if pts_playa[-1][0] != ox + float(x_arr[-1]):
        pts_playa.append((ox + float(x_arr[-1]), y_cad(float(y_arr[-1]))))
    cad.agregar_polilinea(pts_playa, "PLAYA", cerrada=False)

    # Niveles de laguna: Diseño (3.50, 2.50, 1.50) y Benchmark Simulado (LIM-V01 mínimo)
    lim_min_sim = float(df_kpi.loc[df_kpi["sensor_id"] == "LIM-V01", "valor_extremo_72h"].iloc[0])
    niveles = [
        ("Freeboard Objetivo 3.50 m [DISEÑO]", perfil["cota_laguna_objetivo_msnm"]),
        ("Freeboard Mínimo 2.50 m [DISEÑO]", perfil["cota_laguna_minima_msnm"]),
        ("Freeboard Crítico 1.50 m [DISEÑO]", perfil["cota_laguna_critica_msnm"]),
        (f"Nivel Máx. Benchmark LIM-V01={lim_min_sim:.3f} m [BENCHMARK SIMULADO]", z_cor - lim_min_sim),
    ]
    h_etq = float(pf["tamano_texto_etiqueta"])
    h_cot = float(pf["tamano_texto_cota"])
    desf_agua = float(pf["desfase_etiqueta_agua_m"])

    for idx_n, (lbl_n, z_agua) in enumerate(niveles):
        mask = y_arr <= z_agua
        x_ini_w = float(x_arr[mask][0]) if np.any(mask) else float(op["distancia_laguna_m"])
        yc_w = y_cad(z_agua)
        cad.agregar_linea((ox + x_ini_w, yc_w), (ox + float(op["longitud_perfil_total_m"]), yc_w), "LAGUNA")
        y_lbl = yc_w + (idx_n - 1) * h_cot
        cad.agregar_texto(
            f"{lbl_n} ({z_agua:.2f} m.s.n.m.)",
            (ox + float(op["longitud_perfil_total_m"]) + desf_agua / const["dos"], y_lbl),
            h_cot,
            "TEXTOS",
        )

    # Línea freática abatida desde laguna hacia dren chimenea y pie de presa
    z_freatica_cor = z_cor - float(pf["profundidad_freatica_muro_m"])
    z_freatica_playa = z_base + (perfil["cota_playa_200m_msnm"] - z_base) * float(pf["fraccion_altura_freatica_playa"])
    pts_freatica = [
        (ox + float(op["distancia_laguna_m"]), y_cad(perfil["cota_laguna_objetivo_msnm"])),
        (ox + float(op["longitud_playa_estructural_m"]), y_cad(z_freatica_playa)),
        (ox, y_cad(z_freatica_cor)),
        (x_dren, y_cad(z_base)),
        (ox + x_pie, y_cad(z_base)),
    ]
    cad.agregar_polilinea(pts_freatica, "DRENAJE", cerrada=False)

    # Cotas horizontales de referencia
    y_cota_inf = y_cad(z_base) - float(pf["desfase_cota_inferior_m"])
    cad.agregar_linea((ox, y_cota_inf), (ox + float(op["longitud_perfil_total_m"]), y_cota_inf), "COTAS")
    for x_ref, txt_ref in [
        (const["cero"], "0 m"),
        (float(op["longitud_playa_estructural_m"]), f"{op['longitud_playa_estructural_m']:.0f} m (1.2%)"),
        (float(op["distancia_laguna_m"]), f"{op['distancia_laguna_m']:.0f} m Laguna"),
        (float(op["longitud_perfil_total_m"]), f"{op['longitud_perfil_total_m']:.0f} m"),
    ]:
        cad.agregar_linea((ox + x_ref, y_cad(z_base)), (ox + x_ref, y_cota_inf), "COTAS")
        cad.agregar_texto(txt_ref, (ox + x_ref, y_cota_inf - h_cot * const["dos"]), h_cot, "COTAS")

    cad.agregar_texto(
        f"VISTA 2: PERFIL LONGITUDINAL y(x) Y LÍNEA FREÁTICA (Esc. H 1:1 | Esc. V {exag:.0f}:1)",
        (ox + x_pie, y_cad(z_cor) + float(pf["desfase_etiqueta_agua_m"]) * const["dos"]),
        float(pf["tamano_texto_titulo"]),
        "TEXTOS",
    )
    cad.agregar_texto(
        f"Playa {op['pendiente_playa_pct']:.1f}% en {op['longitud_playa_estructural_m']:.0f} m [DISEÑO] | Línea Freática abatida a Dren Chimenea",
        (ox + x_pie, y_cad(z_cor) + h_etq),
        h_etq,
        "TEXTOS",
    )

    return (
        ox + x_pie - float(pf["desfase_cota_inferior_m"]),
        y_cota_inf - float(pf["desfase_cota_inferior_m"]),
        float(cfg["diseno_cad"]["cajetin_y_tabla"]["origen_x"]) - float(pf["desfase_etiqueta_agua_m"]),
        y_cad(z_cor) + float(pf["desfase_cota_inferior_m"]) * const["dos"],
    )


def _dibujar_seccion_impermeabilizacion(
    cad: ConstructorCAD,
    cfg: dict[str, Any],
) -> tuple[float, float, float, float]:
    """Construye Vista 3: Sección tipo de impermeabilización HDPE, geotextil y drenaje."""
    sec = cfg["diseno_cad"]["seccion_impermeabilizacion"]
    op = cfg["operacion_disposicion"]
    const = cfg["constantes_conversion"]

    ox = float(sec["origen_x"])
    oy = float(sec["origen_y"])
    esc = float(sec["escala_detalle"])
    ancho = float(sec["ancho_detalle_m"]) * esc

    capas_sec = [
        ("Fundación Compactada Natural [DISEÑO]", float(sec["espesor_fundacion_visual_m"]) * esc, "MURO"),
        (f"Sub-base Arcilla Compactada e={sec['espesor_subbase_m']:.2f} m (k<={sec['k_subbase_max_m_s']}) [DISEÑO]", float(sec["espesor_subbase_m"]) * esc, "GEOSINTETICOS"),
        (f"Geomembrana HDPE e={sec['espesor_hdpe_mm']:.1f} mm [DISEÑO]", float(sec["espesor_hdpe_visual_m"]) * esc, "GEOSINTETICOS"),
        (f"Geotextil No Tejido {sec['gramaje_geotextil_g_m2']} g/m² [DISEÑO]", float(sec["espesor_geotextil_visual_m"]) * esc, "GEOSINTETICOS"),
        (f"Capa Drenante Grava e={sec['espesor_grava_drenaje_m']:.2f} m + Tubería Perforada Ø {sec['diametro_tuberia_dren_mm']} mm [DISEÑO]", float(sec["espesor_grava_drenaje_m"]) * esc, "DRENAJE"),
        (f"Cobertura Relaves Espesados ({op['solidos_descarga_pct']:.1f}% sólidos) [DISEÑO]", float(sec["espesor_relave_cobertura_m"]) * esc, "PLAYA"),
    ]

    h_etq = float(sec["tamano_texto_etiqueta"])
    h_cot = float(sec["tamano_texto_cota"])
    y_actual = oy
    x_cota = ox - h_etq * const["dos"]

    for nombre_c, esp_cad, capa_dx in capas_sec:
        pts_capa = [(ox, y_actual), (ox + ancho, y_actual), (ox + ancho, y_actual + esp_cad), (ox, y_actual + esp_cad)]
        cad.agregar_polilinea(pts_capa, capa_dx, cerrada=True)
        cad.agregar_hatch_poligono(
            pts_capa,
            capa_dx,
            escala=float(cfg["diseno_cad"]["hatches"]["escala_hatch_detalle"]),
        )
        cad.agregar_linea((x_cota, y_actual), (ox, y_actual), "COTAS")
        cad.agregar_texto(nombre_c, (ox + h_etq, y_actual + esp_cad / const["dos"] - h_cot / const["dos"]), h_etq, "TEXTOS")
        y_actual += esp_cad

    # Tubería perforada dentro de capa drenante + columna de dren chimenea lateral
    y_base_grava = oy + (
        float(sec["espesor_fundacion_visual_m"])
        + float(sec["espesor_subbase_m"])
        + float(sec["espesor_hdpe_visual_m"])
        + float(sec["espesor_geotextil_visual_m"])
    ) * esc
    h_grava = float(sec["espesor_grava_drenaje_m"]) * esc
    r_tubo = h_grava / (const["dos"] * const["dos"])
    cad.agregar_circulo((ox + ancho / const["dos"], y_base_grava + h_grava / const["dos"]), r_tubo, "DRENAJE")

    w_chim = float(sec["ancho_dren_chimenea_m"]) * esc
    h_chim = float(sec["altura_dren_chimenea_m"]) * esc
    cad.agregar_polilinea(
        [(ox + ancho - w_chim, y_base_grava), (ox + ancho, y_base_grava), (ox + ancho, y_base_grava + h_chim), (ox + ancho - w_chim, y_base_grava + h_chim)],
        "DRENAJE",
        cerrada=True,
    )
    cad.agregar_texto(
        f"Dren Chimenea ({sec['ancho_dren_chimenea_m']:.1f} m)",
        (ox + ancho - w_chim + h_cot, y_base_grava + h_chim - h_etq * const["dos"]),
        h_cot,
        "TEXTOS",
    )
    cad.agregar_linea((x_cota, oy), (x_cota, y_actual), "COTAS")
    cad.agregar_texto(
        f"VISTA 3: SECCIÓN TIPO IMPERMEABILIZACIÓN Y DRENAJE (Escala {esc:.0f}:1)",
        (ox, y_actual + h_etq * const["dos"]),
        float(sec["tamano_texto_titulo"]),
        "TEXTOS",
    )

    return (
        x_cota - h_etq * const["dos"],
        oy - h_etq * const["dos"],
        ox + ancho + h_etq * const["dos"] * const["dos"],
        y_actual + h_etq * const["dos"] * const["dos"],
    )


def _dibujar_cajetin_y_resumen(
    cad: ConstructorCAD,
    cfg: dict[str, Any],
    balance: dict[str, float],
    df_kpi: pd.DataFrame,
) -> None:
    """Construye el cajetín técnico SSOT separando Diseño vs. Benchmark Simulado."""
    caj = cfg["diseno_cad"]["cajetin_y_tabla"]
    op = cfg["operacion_disposicion"]
    const = cfg["constantes_conversion"]

    ox = float(caj["origen_x"])
    oy = float(caj["origen_y"])
    w = float(caj["ancho"])
    h = float(caj["alto"])
    paso = float(caj["paso_fila_m"])
    marg = float(caj["margen_izq_m"])
    h_tit = float(caj["tamano_texto_titulo"])
    h_fil = float(caj["tamano_texto_fila"])

    cad.agregar_polilinea([(ox, oy), (ox + w, oy), (ox + w, oy + h), (ox, oy + h)], "COTAS", cerrada=True)
    y_cursor = oy + h - paso
    cad.agregar_texto(f"CAJETÍN SSOT: {cfg['proyecto']['nombre']} | {cfg['proyecto']['estandar']}", (ox + marg, y_cursor), h_tit, "TEXTOS")
    cad.agregar_linea((ox, y_cursor - h_fil), (ox + w, y_cursor - h_fil), "COTAS")

    lineas_caj = [
        f"[DISEÑO] Caudal pulpa: {op['caudal_pulpa_m3_h']:.0f} m³/h | Sólidos: {op['solidos_entrada_pct']:.1f}% -> {op['solidos_descarga_pct']:.1f}%",
        f"[DISEÑO] Playa: {op['pendiente_playa_pct']:.1f}% en {op['longitud_playa_estructural_m']:.0f} m | Laguna a {op['distancia_laguna_m']:.0f} m",
        f"[DISEÑO] Freeboard Obj/Mín/Crít: {op['freeboard_objetivo_m']:.2f} / {op['freeboard_minimo_m']:.2f} / {op['freeboard_critico_m']:.2f} m",
        f"[DISEÑO] Hídrico: {op['recirculacion_pct']:.1f}% recirc. ({balance['agua_recirc_total_ls']:.1f} L/s) | {op['agua_fresca_pct']:.1f}% fresca ({balance['agua_fresca_ls']:.1f} L/s)",
        f"[BENCHMARK SIMULADO 72h] VWP máx: {df_kpi.loc[df_kpi['sensor_id']=='VWP','valor_extremo_72h'].iloc[0]} kPa | SAA máx: {df_kpi.loc[df_kpi['sensor_id']=='SAA','valor_extremo_72h'].iloc[0]} mm/día",
        f"[BENCHMARK SIMULADO 72h] LIM-V01 mín (lógica inversa): {df_kpi.loc[df_kpi['sensor_id']=='LIM-V01','valor_extremo_72h'].iloc[0]} m",
        f"[BENCHMARK SIMULADO 72h] CAU-D01 máx: {df_kpi.loc[df_kpi['sensor_id']=='CAU-D01','valor_extremo_72h'].iloc[0]} L/s | CAU-S01 máx: {df_kpi.loc[df_kpi['sensor_id']=='CAU-S01','valor_extremo_72h'].iloc[0]} L/s",
        f"Unidades verificadas: kPa | mm/día | L/s | m | Capas CAD: {len(cfg['diseno_cad']['capas'])}",
    ]

    for idx_l, txt_l in enumerate(lineas_caj, start=1):
        y_l = y_cursor - (idx_l + 1) * paso
        cad.agregar_texto(txt_l, (ox + marg, y_l), h_fil, "TEXTOS")
        if idx_l < len(lineas_caj):
            cad.agregar_linea((ox, y_l - h_fil / const["dos"]), (ox + w, y_l - h_fil / const["dos"]), "COTAS")


def renderizar_vista_dxf(
    doc: ezdxf.document.Drawing,
    cfg: dict[str, Any],
    nombre_base: str,
    titulo: str,
    tamano_pulgadas: list[float],
    fuente_texto: float,
    limites: tuple[float, float, float, float] | None = None,
) -> tuple[Path, Path]:
    """Renderiza entidades reales del DXF en PNG (300 DPI) y SVG vectorial sobre fondo blanco."""
    ren = cfg["diseno_cad"]["render_vistas"]
    capas_cfg = cfg["diseno_cad"]["capas"]
    pal = cfg["visualizacion"]["paleta_ingenieria"]
    plt.rcParams["svg.fonttype"] = "none"
    plt.rcParams["font.family"] = "DejaVu Sans"

    fig, ax = plt.subplots(figsize=tamano_pulgadas, facecolor=pal["blanco"])
    msp = doc.modelspace()

    xs_all: list[float] = []
    ys_all: list[float] = []

    def _dentro(x: float, y: float) -> bool:
        if limites is None:
            return True
        return limites[0] <= x <= limites[2] and limites[1] <= y <= limites[-1]

    for ent in msp:
        capa = str(ent.dxf.layer)
        c_cfg = capas_cfg.get(capa, capas_cfg["COTAS"])
        color = c_cfg["hex_render"]
        ls = "--" if c_cfg["linetype"] == "DASHED" else "-"
        lw = float(c_cfg["lineweight_mm"]) * float(ren["factor_lw_render"])

        tipo = ent.dxftype()
        if tipo == "LINE":
            x1, y1 = float(ent.dxf.start.x), float(ent.dxf.start.y)
            x2, y2 = float(ent.dxf.end.x), float(ent.dxf.end.y)
            if _dentro(x1, y1) or _dentro(x2, y2):
                ax.plot([x1, x2], [y1, y2], color=color, linestyle=ls, linewidth=lw)
                xs_all.extend([x1, x2])
                ys_all.extend([y1, y2])
        elif tipo == "LWPOLYLINE":
            pts = [(float(p[0]), float(p[1])) for p in ent.get_points("xy")]
            if ent.closed and pts:
                pts.append(pts[0])
            if any(_dentro(px, py) for px, py in pts):
                pxs = [p[0] for p in pts]
                pys = [p[1] for p in pts]
                ax.plot(pxs, pys, color=color, linestyle=ls, linewidth=lw)
                xs_all.extend(pxs)
                ys_all.extend(pys)
        elif tipo == "CIRCLE":
            cx, cy = float(ent.dxf.center.x), float(ent.dxf.center.y)
            r = float(ent.dxf.radius)
            if _dentro(cx, cy):
                circ = plt.Circle((cx, cy), r, fill=False, edgecolor=color, linewidth=lw, linestyle=ls)
                ax.add_patch(circ)
                xs_all.extend([cx - r, cx + r])
                ys_all.extend([cy - r, cy + r])
        elif tipo == "TEXT":
            px, py = float(ent.dxf.insert.x), float(ent.dxf.insert.y)
            if _dentro(px, py):
                ax.text(px, py, str(ent.dxf.text), color=color, fontsize=fuente_texto, va="bottom", ha="left")
                xs_all.append(px)
                ys_all.append(py)

    if limites is not None:
        x0, y0, x1, y1 = limites
    else:
        x0, x1 = min(xs_all), max(xs_all)
        y0, y1 = min(ys_all), max(ys_all)

    dx = max(1.0, x1 - x0)
    dy = max(1.0, y1 - y0)
    m_rel = float(ren["margen_relativo"])
    ax.set_xlim(x0 - dx * m_rel, x1 + dx * m_rel)
    ax.set_ylim(y0 - dy * m_rel, y1 + dy * m_rel)
    ax.set_aspect("equal", adjustable="box")
    ax.set_title(titulo, fontsize=float(ren["fuente_titulo_vista"]), fontweight="bold", color=pal["primario"])
    ax.set_xlabel("Coordenada X CAD (m)")
    ax.set_ylabel("Coordenada Y CAD (m)")
    ax.grid(True, linestyle=":", alpha=float(ren["alpha_grilla"]), color=pal["gris_grilla"])

    handles = [
        mlines.Line2D([], [], color=c_p["hex_render"], linestyle="--" if c_p["linetype"] == "DASHED" else "-", label=c_nom)
        for c_nom, c_p in capas_cfg.items()
    ]
    ax.legend(handles=handles, loc="upper right", ncol=len(capas_cfg) // 2, fontsize=float(ren["fuente_leyenda_vista"]), frameon=True)

    ruta_png = RUTA_RAIZ / f"{nombre_base}.png"
    ruta_svg = RUTA_RAIZ / f"{nombre_base}.svg"
    dpi = int(ren["dpi_png"])
    fig.savefig(ruta_png, dpi=dpi, bbox_inches="tight", facecolor=pal["blanco"])
    fig.savefig(ruta_svg, format="svg", bbox_inches="tight", facecolor=pal["blanco"])
    plt.close(fig)
    return ruta_png, ruta_svg


def generar_entregables_cad() -> dict[str, Any]:
    """Genera cad/disposicion_tsf.dxf, cad/disposicion_tsf.scr y 4 vistas limpias PNG/SVG."""
    configurar_consola_utf8()
    cfg = cargar_parametros()
    balance = calcular_balance_hidrico(cfg)
    perfil = calcular_perfil_playa(cfg)

    ruta_excel = RUTA_RAIZ / cfg["rutas_relativas"]["excel_salida"]
    df_kpi = pd.read_excel(ruta_excel, sheet_name="kpi_actual")

    cad = ConstructorCAD(cfg)
    lim_planta = _dibujar_planta(cad, cfg, balance)
    lim_perfil = _dibujar_perfil_longitudinal(cad, cfg, perfil, df_kpi)
    lim_seccion = _dibujar_seccion_impermeabilizacion(cad, cfg)
    _dibujar_cajetin_y_resumen(cad, cfg, balance, df_kpi)

    bbox_global = (
        min(lim_planta[0], lim_perfil[0]),
        min(lim_perfil[1], float(cfg["diseno_cad"]["cajetin_y_tabla"]["origen_y"])),
        max(lim_seccion[2], float(cfg["diseno_cad"]["cajetin_y_tabla"]["origen_x"]) + float(cfg["diseno_cad"]["cajetin_y_tabla"]["ancho"])),
        lim_planta[-1],
    )
    layout_nombre = cad.crear_layout_a1(bbox_global)
    ruta_dxf, ruta_scr = cad.finalizar_y_guardar()

    # Leer desde disco para garantizar render fiel al DXF real
    doc_disco = ezdxf.readfile(ruta_dxf)
    rutas_cad = cfg["diseno_cad"]["rutas"]
    ren = cfg["diseno_cad"]["render_vistas"]
    tams = ren["tamanos_pulgadas"]
    fts = ren["tamanos_fuente"]

    vistas = [
        renderizar_vista_dxf(doc_disco, cfg, rutas_cad["vista_planta"], "Plano CAD 1 — Planta Esquemática Spigots, Playa y Laguna", tams["planta"], float(fts["planta"]), lim_planta),
        renderizar_vista_dxf(doc_disco, cfg, rutas_cad["vista_perfil"], "Plano CAD 2 — Perfil Longitudinal y(x) y Línea Freática", tams["perfil"], float(fts["perfil"]), lim_perfil),
        renderizar_vista_dxf(doc_disco, cfg, rutas_cad["vista_seccion"], "Plano CAD 3 — Sección Tipo de Impermeabilización y Drenaje", tams["seccion"], float(fts["seccion"]), lim_seccion),
        renderizar_vista_dxf(doc_disco, cfg, rutas_cad["vista_lamina_completa"], f"{cfg['proyecto']['nombre']} — Lámina General CAD (SSOT)", tams["lamina"], float(fts["lamina"]), None),
    ]

    print("=== GENERACIÓN CAD REPRODUCIBLE (DXF + SCR + VISTAS) ===")
    print(f"DXF R2010 generado : {ruta_dxf}")
    print(f"Script SCR generado: {ruta_scr}")
    print(f"Capas configuradas : {list(cfg['diseno_cad']['capas'].keys())}")
    print(f"Layout Papel A1    : {layout_nombre}")
    print(f"Vistas PNG/SVG     : {len(vistas) * 2} archivos")

    return {"ruta_dxf": ruta_dxf, "ruta_scr": ruta_scr, "layout": layout_nombre, "vistas": vistas}


if __name__ == "__main__":
    generar_entregables_cad()
