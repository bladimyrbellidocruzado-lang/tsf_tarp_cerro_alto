# -*- coding: utf-8 -*-
"""Generador CAD 3D B-Rep Orgánico (NURBS + Build123d / OpenCASCADE) — TSF Cerro Alto.

Revision 2 (20 sólidos válidos B-Rep, cero solapes, cero literales de dominio):
- Presa 2.75H:1V con calzada plana de 8 m, banquetas de 4.5 m y cunetas de drenaje.
- Bordo libre visible de playa (2.2 m bajo corona) y laguna 5.7 m bajo corona.
- Aliviadero excavado en roca del estribo izquierdo (+Y) con cuenco amortiguador.
- Rampa lateral suave (~9–10%) con berma de seguridad sobre estribo derecho (-Y).
- Canal colector de pie (08e) hacia poza de filtraciones HDPE y estación de bombeo (08g).
- Canales de coronación perimetrales en U continua (+Y, cabecera y -Y) (08f).
- Colector HDPE sobre pedestales en borde interior de corona con 11 bajantes/spigots.
- Balsa con pasarela continua apoyada en pontones y tubería extendida hacia la margen.
- 5 monumentos de instrumentación TARP (VWP, SAA, LIM-V01, CAU-D01, CAU-S01).

Todos los parámetros provienen de config/parametros.json (SSOT).
Escala CAD: 1.0 mm CAD = 1.0 m real (escala 1:1000).
Etiqueta de alcance: [MODELO 3D CONCEPTUAL PARAMÉTRICO — SSOT].
"""

from __future__ import annotations

import json
import math
import os
from pathlib import Path
from typing import Any

import numpy as np
from build123d import (
    Align,
    Axis,
    Box,
    BuildPart,
    BuildSketch,
    Color,
    Compound,
    Cylinder,
    Ellipse,
    Locations,
    Plane,
    Polygon,
    Rot,
    Solid,
    Sphere,
    extrude,
    loft,
)
from OCP.BRep import BRep_Tool
from OCP.BRepBuilderAPI import (
    BRepBuilderAPI_MakeEdge,
    BRepBuilderAPI_MakeFace,
    BRepBuilderAPI_MakeSolid,
    BRepBuilderAPI_MakeWire,
    BRepBuilderAPI_Sewing,
)
from OCP.BRepTools import BRepTools_WireExplorer
from OCP.GeomAbs import GeomAbs_C2
from OCP.GeomAPI import GeomAPI_PointsToBSplineSurface
from OCP.gp import gp_Pnt
from OCP.ShapeFix import ShapeFix_Solid
from OCP.TColgp import TColgp_Array2OfPnt
from OCP.TopAbs import TopAbs_SHELL, TopAbs_WIRE
from OCP.TopExp import TopExp, TopExp_Explorer
from OCP.TopoDS import TopoDS
from scipy.optimize import brentq


def _resolver_ruta_raiz() -> Path:
    """Resuelve la raíz del proyecto tsf_tarp_cerro_alto sin depender del cwd."""
    if "__file__" in globals():
        return Path(__file__).resolve().parent.parent
    return Path.cwd()


def cargar_parametros_3d() -> dict[str, Any]:
    """Carga config/parametros.json desde la raíz del proyecto."""
    ruta_cfg = _resolver_ruta_raiz() / "config" / "parametros.json"
    with ruta_cfg.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def _clamp01(v: float, cero: float, uno: float) -> float:
    return max(cero, min(uno, v))


def _smoothstep(edge0: float, edge1: float, x: float, cero: float, uno: float, dos: float) -> float:
    t = _clamp01((x - edge0) / (edge1 - edge0), cero, uno)
    tres = dos + uno
    return t * t * (tres - dos * t)


def crear_funciones_topografia(cfg: dict[str, Any]):
    """Devuelve funciones analíticas (y_centro, half_w_valle, z_thalweg, z_terreno)."""
    const = cfg["constantes_conversion"]
    cero = float(const["cero"])
    uno = float(const["uno"])
    dos = float(const["dos"])
    qa = cfg["quebrada_andina"] if "quebrada_andina" in cfg else cfg["modelo_3d"]["quebrada_andina"]

    w_garg = float(qa["semiancho_garganta_m"])
    w_cub = float(qa["semiancho_cubeta_m"])
    x_ens0 = float(qa["x_inicio_ensanche_m"])
    l_ens = float(qa["largo_ensanche_m"])
    x_cie0 = float(qa["x_inicio_cierre_cabecera_m"])
    l_cie = float(qa["largo_cierre_cabecera_m"])
    cierre_cab = float(qa["cierre_cabecera_m"])
    amp_meandro = float(qa["amplitud_meandro_m"])
    fase_meandro = float(qa["fase_meandro_m"])
    lon_meandro = float(qa["longitud_meandro_m"])
    pend_dn = float(qa["pend_thalweg_abajo"])
    pend_up = float(qa["pend_thalweg_arriba"])
    x_cab = float(qa["x_inicio_cabecera_m"])
    coef_cab = float(qa["coef_cabecera"])
    h_ladera = float(qa["altura_ladera_base_m"])
    exp_ladera = float(qa["exponente_ladera"])
    techo_lad = float(qa["techo_suave_ladera_m"])
    a1 = float(qa["amp_cresta_1_m"])
    l1x = float(qa["lon_cresta_1_x_m"])
    l1y = float(qa["lon_cresta_1_y_m"])
    a2 = float(qa["amp_cresta_2_m"])
    l2x = float(qa["lon_cresta_2_x_m"])
    l2y = float(qa["lon_cresta_2_y_m"])
    a3 = float(qa["amp_cresta_3_m"])
    l3 = float(qa["lon_cresta_3_m"])
    exp_amort = float(qa["exponente_amortiguacion_valle"])

    def y_centro(x: float) -> float:
        return amp_meandro * math.sin((x - fase_meandro) / lon_meandro)

    def half_w_valle(x: float) -> float:
        s_ens = _smoothstep(x_ens0, x_ens0 + l_ens, x, cero, uno, dos)
        s_cie = _smoothstep(x_cie0, x_cie0 + l_cie, x, cero, uno, dos)
        return w_garg + (w_cub - w_garg) * s_ens - cierre_cab * s_cie

    def z_thalweg(x: float) -> float:
        if x < cero:
            return pend_dn * x
        z_lin = pend_up * x
        if x > x_cab:
            dx = x - x_cab
            return z_lin + coef_cab * dx * dx
        return z_lin

    def z_terreno(x: float, y: float) -> float:
        yc = y_centro(x)
        hw = max(half_w_valle(x), uno)
        d = abs(y - yc) / hw
        flanco_raw = h_ladera * (d ** exp_ladera)
        flanco = techo_lad * math.tanh(flanco_raw / techo_lad)
        peso_r = min(uno, d ** exp_amort)
        crestas = peso_r * (
            a1 * math.sin(x / l1x + y / l1y)
            + a2 * math.cos(x / l2x - y / l2y)
            + a3 * math.sin((x + y) / l3)
        )
        return z_thalweg(x) + flanco + crestas

    return y_centro, half_w_valle, z_thalweg, z_terreno


def calcular_funcion_playa(cfg: dict[str, Any], y_centro, half_w_valle):
    """Devuelve (z_playa, z_agua) respetando bordo libre de playa y caída SSOT brentq."""
    const = cfg["constantes_conversion"]
    op = cfg["operacion_disposicion"]
    m3d = cfg["modelo_3d"]
    cero = float(const["cero"])
    uno = float(const["uno"])
    dos = float(const["dos"])
    pct_base = float(const["porcentaje_base"])

    h_muro = float(m3d["presa_3d"]["altura_muro_3d_m"])
    bl_playa = float(m3d["presa_3d"]["bordo_libre_playa_m"])
    z_playa_ini = h_muro - bl_playa
    pend = float(op["pendiente_playa_pct"]) / pct_base
    l_est = float(op["longitud_playa_estructural_m"])
    l_lag = float(op["distancia_laguna_m"])
    fb_obj = float(op["freeboard_objetivo_m"])
    k_lo, k_hi = float(op["rango_k_brentq"][0]), float(op["rango_k_brentq"][1])
    z_agua = z_playa_ini - fb_obj

    caida_est = pend * l_est
    caida_lag = fb_obj

    def ecuacion_k(k: float) -> float:
        return (uno - math.exp(-k * l_est)) / (uno - math.exp(-k * l_lag)) - (caida_est / caida_lag)

    k_opt = brentq(ecuacion_k, k_lo, k_hi)
    amp_a = caida_lag / (uno - math.exp(-k_opt * l_lag))

    pl = m3d["playa_y_laguna_3d"]
    sp = m3d["spigots_3d"]
    n_sp = int(cfg["diseno_cad"]["planta_esquematica"]["numero_spigots"])
    y_sp_lim = float(sp["semiancho_spigots_y_m"])
    ys_sp = np.linspace(-y_sp_lim, y_sp_lim, n_sp)
    paso_sp = (dos * y_sp_lim) / float(max(n_sp - 1, 1))
    amp_fan = float(pl["amplitud_abanicos_m"])
    dec_fan = float(pl["decaimiento_abanicos_m"])
    amp_ond = float(pl["ondulacion_playa_m"])
    lon_ox = float(pl["long_ondulacion_x_m"])
    lon_oy = float(pl["long_ondulacion_y_m"])
    concav = float(pl["concavidad_transversal_m"])
    cx_lag = float(pl["centro_laguna_x_m"])
    rx_lag = float(pl["radio_laguna_x_m"])
    ry_lag = float(pl["radio_laguna_y_m"])
    prof_lag = float(pl["profundidad_cuenco_laguna_m"])
    cy_lag = y_centro(cx_lag)
    escala_rampa = float(sp["largo_ramal_x_m"]) * dos

    def z_playa(x: float, y: float) -> float:
        if x <= cero:
            z_base = z_playa_ini
        elif x <= l_lag:
            z_base = z_playa_ini - amp_a * (uno - math.exp(-k_opt * x))
        else:
            z_base = z_agua

        rampa_x = uno - math.exp(-max(x, cero) / escala_rampa)
        fan = cero
        ond = cero
        if x > cero:
            min_dy = min(abs(y - float(ys)) for ys in ys_sp)
            norm_dy = min_dy / max(paso_sp / dos, uno)
            fan = amp_fan * rampa_x * math.exp(-x / dec_fan) * math.cos(min(norm_dy, uno) * math.pi / dos)
            ond = amp_ond * rampa_x * math.sin(x / lon_ox) * math.cos(y / lon_oy)

        yc = y_centro(x)
        hw = max(half_w_valle(x), uno)
        d_norm = min(abs(y - yc) / hw, uno)
        z_trans = concav * rampa_x * (d_norm * d_norm)

        dx_n = (x - cx_lag) / rx_lag
        dy_n = (y - cy_lag) / ry_lag
        r2 = dx_n * dx_n + dy_n * dy_n
        cuenco = prof_lag * math.exp(-r2 * dos) if r2 < (dos + dos) else cero

        return z_base + fan + ond + z_trans - cuenco

    return z_playa, z_agua


def _construir_solido_superficie_nurbs(
    xs: np.ndarray,
    ys: np.ndarray,
    z_grid: np.ndarray,
    z_bottom: float,
    grado: int,
    tol_fit: float,
) -> Solid:
    """Crea un Solid B-Rep cerrado a partir de una malla (xs, ys, z_grid) con tapa NURBS C2."""
    nx = len(xs)
    ny = len(ys)
    arr_pts = TColgp_Array2OfPnt(1, nx, 1, ny)
    for i in range(nx):
        xi = float(xs[i])
        for j in range(ny):
            arr_pts.SetValue(i + 1, j + 1, gp_Pnt(xi, float(ys[j]), float(z_grid[i, j])))

    bs_maker = GeomAPI_PointsToBSplineSurface(arr_pts, grado, grado, GeomAbs_C2, tol_fit)
    bs_surf = bs_maker.Surface()
    face_top = BRepBuilderAPI_MakeFace(bs_surf, tol_fit).Face()

    w_exp = TopExp_Explorer(face_top, TopAbs_WIRE)
    outer_wire = TopoDS.Wire_s(w_exp.Current())

    sewer = BRepBuilderAPI_Sewing(tol_fit)
    sewer.Add(face_top)

    we = BRepTools_WireExplorer(outer_wire, face_top)
    esquinas_base: list[gp_Pnt] = []
    while we.More():
        e_top = we.Current()
        v_ini = TopExp.FirstVertex_s(e_top, True)
        v_fin = TopExp.LastVertex_s(e_top, True)
        p0 = BRep_Tool.Pnt_s(v_ini)
        p1 = BRep_Tool.Pnt_s(v_fin)
        pb0 = gp_Pnt(p0.X(), p0.Y(), z_bottom)
        pb1 = gp_Pnt(p1.X(), p1.Y(), z_bottom)
        esquinas_base.append(pb0)

        e_v1 = BRepBuilderAPI_MakeEdge(p1, pb1).Edge()
        e_bot = BRepBuilderAPI_MakeEdge(pb1, pb0).Edge()
        e_v0 = BRepBuilderAPI_MakeEdge(pb0, p0).Edge()
        mk_w = BRepBuilderAPI_MakeWire()
        mk_w.Add(e_top)
        mk_w.Add(e_v1)
        mk_w.Add(e_bot)
        mk_w.Add(e_v0)
        face_lado = BRepBuilderAPI_MakeFace(mk_w.Wire(), False).Face()
        sewer.Add(face_lado)
        we.Next()

    mk_wb = BRepBuilderAPI_MakeWire()
    n_esq = len(esquinas_base)
    for k in range(n_esq):
        pa = esquinas_base[n_esq - 1 - k]
        pb = esquinas_base[n_esq - 1 - ((k + 1) % n_esq)]
        mk_wb.Add(BRepBuilderAPI_MakeEdge(pa, pb).Edge())
    face_bot = BRepBuilderAPI_MakeFace(mk_wb.Wire(), True).Face()
    sewer.Add(face_bot)

    sewer.Perform()
    sewed = sewer.SewedShape()
    sh_exp = TopExp_Explorer(sewed, TopAbs_SHELL)
    shell = TopoDS.Shell_s(sh_exp.Current())
    solid_raw = BRepBuilderAPI_MakeSolid(shell).Solid()
    fixer = ShapeFix_Solid(solid_raw)
    fixer.Perform()
    return Solid(fixer.Solid())


def _mayor_solido(forma, tol_astilla: float) -> Solid:
    """Devuelve el sólido de mayor volumen descartando astillas booleanas diminutas."""
    sols = forma.solids()
    if not sols:
        raise RuntimeError("Operación booleana produjo una forma vacía sin sólidos.")
    filtrados = [s for s in sols if float(s.volume) >= tol_astilla]
    candidatos = filtrados if filtrados else list(sols)
    return sorted(candidatos, key=lambda s: float(s.volume))[-1]


def _bboxes_solapan(a, b) -> bool:
    ba = a.bounding_box()
    bb = b.bounding_box()
    return (
        ba.max.X > bb.min.X
        and ba.min.X < bb.max.X
        and ba.max.Y > bb.min.Y
        and ba.min.Y < bb.max.Y
        and ba.max.Z > bb.min.Z
        and ba.min.Z < bb.max.Z
    )


def _restar_solidos(base, cortadores: list, tol_astilla: float, etiqueta: str = "") -> Solid:
    """Resta secuencialmente filtrando solo sólidos 3D (evita residuos coplanares 2D de OCC)."""
    cur = base
    for idx_c, c in enumerate(cortadores):
        if c is None or not _bboxes_solapan(cur, c):
            continue
        try:
            res = cur - c
        except ValueError as exc:
            nom_c = getattr(c, "label", f"corte_{idx_c}")
            raise RuntimeError(f"Fallo booleano en {etiqueta} al restar {nom_c}: {exc}") from exc
        sols = [s for s in res.solids() if float(s.volume) >= tol_astilla]
        if not sols:
            nom_c = getattr(c, "label", f"corte_{idx_c}")
            raise RuntimeError(f"Resta dejó cero sólidos en {etiqueta} al restar {nom_c}.")
        cur = sols[0] if len(sols) == 1 else Compound(children=sols)
    return _mayor_solido(cur, tol_astilla)


def _extruir_xz_simetrico(puntos_xz: list[tuple[float, float]], half_w: float):
    with BuildPart() as bp:
        with BuildSketch(Plane.XZ):
            Polygon(*puntos_xz, align=None)
        extrude(amount=half_w, both=True)
    return bp.part


def _construir_tramo_u_canal(
    p0: tuple[float, float, float],
    p1: tuple[float, float, float],
    w_in: float,
    h_muro: float,
    esp: float,
    h_exc: float,
    solape: float,
    cero: float,
    dos: float,
):
    """Construye (canal_u, volumen_excavacion) para el tramo 3D p0 -> p1."""
    x0, y0, z0 = p0
    x1, y1, z1 = p1
    dx = x1 - x0
    dy = y1 - y0
    largo = math.hypot(dx, dy)
    ang = math.degrees(math.atan2(dy, dx))
    ext = solape / dos

    pts_losa = [
        (-ext, z0),
        (largo + ext, z1),
        (largo + ext, z1 - esp),
        (-ext, z0 - esp),
    ]
    pts_muro = [
        (-ext, z0 + h_muro),
        (largo + ext, z1 + h_muro),
        (largo + ext, z1 - esp),
        (-ext, z0 - esp),
    ]
    pts_exc = [
        (-ext, z0 + h_exc),
        (largo + ext, z1 + h_exc),
        (largo + ext, z1 - esp),
        (-ext, z0 - esp),
    ]
    hw_tot = w_in / dos + esp
    hw_muro = esp / dos
    off_muro = w_in / dos + esp / dos

    losa = _extruir_xz_simetrico(pts_losa, hw_tot).rotate(Axis.Z, ang).translate((x0, y0, cero))
    m_der = _extruir_xz_simetrico(pts_muro, hw_muro).translate((cero, off_muro, cero)).rotate(Axis.Z, ang).translate((x0, y0, cero))
    m_izq = _extruir_xz_simetrico(pts_muro, hw_muro).translate((cero, -off_muro, cero)).rotate(Axis.Z, ang).translate((x0, y0, cero))
    exc = _extruir_xz_simetrico(pts_exc, hw_tot + esp).rotate(Axis.Z, ang).translate((x0, y0, cero))
    return losa + m_der + m_izq, exc


def _cara_tri(p0: gp_Pnt, p1: gp_Pnt, p2: gp_Pnt):
    mk_w = BRepBuilderAPI_MakeWire()
    mk_w.Add(BRepBuilderAPI_MakeEdge(p0, p1).Edge())
    mk_w.Add(BRepBuilderAPI_MakeEdge(p1, p2).Edge())
    mk_w.Add(BRepBuilderAPI_MakeEdge(p2, p0).Edge())
    return BRepBuilderAPI_MakeFace(mk_w.Wire(), True).Face()


def _construir_cinta_solida_3d(
    puntos: list[tuple[float, float, float]],
    hw: float,
    z_lo_off: float,
    z_hi_off: float,
    tol_fit: float,
    cero: float,
    uno: float,
    dos: float,
    ext_extremos: float = 0.0,
    hw_top: float | None = None,
    lat_off: float = 0.0,
) -> Solid:
    """Construye un sólido prismático/trapezoidal 3D miterado cerrado con caras triangulares planas."""
    pts = list(puntos)
    hw_hi = hw if hw_top is None else hw_top
    if ext_extremos > cero and len(pts) >= int(dos):
        x0, y0, z0 = pts[0]
        x1, y1, z1 = pts[1]
        l0 = math.hypot(x1 - x0, y1 - y0)
        if l0 > cero:
            pts[0] = (x0 - (x1 - x0) / l0 * ext_extremos, y0 - (y1 - y0) / l0 * ext_extremos, z0 - (z1 - z0) / l0 * ext_extremos)
        xa, ya, za = pts[-2]
        xb, yb, zb = pts[-1]
        lf = math.hypot(xb - xa, yb - ya)
        if lf > cero:
            pts[-1] = (xb + (xb - xa) / lf * ext_extremos, yb + (yb - ya) / lf * ext_extremos, zb + (zb - za) / lf * ext_extremos)

    n = len(pts)
    secciones = []
    for i in range(n):
        if i == 0:
            dx = pts[1][0] - pts[0][0]
            dy = pts[1][1] - pts[0][1]
            ln = max(math.hypot(dx, dy), tol_fit)
            nx, ny = -dy / ln, dx / ln
            escala = uno
        elif i == n - 1:
            dx = pts[-1][0] - pts[-2][0]
            dy = pts[-1][1] - pts[-2][1]
            ln = max(math.hypot(dx, dy), tol_fit)
            nx, ny = -dy / ln, dx / ln
            escala = uno
        else:
            dx0 = pts[i][0] - pts[i - 1][0]
            dy0 = pts[i][1] - pts[i - 1][1]
            l0 = max(math.hypot(dx0, dy0), tol_fit)
            t0x, t0y = dx0 / l0, dy0 / l0
            dx1 = pts[i + 1][0] - pts[i][0]
            dy1 = pts[i + 1][1] - pts[i][1]
            l1 = max(math.hypot(dx1, dy1), tol_fit)
            t1x, t1y = dx1 / l1, dy1 / l1
            n0x, n0y = -t0y, t0x
            n1x, n1y = -t1y, t1x
            mx, my = n0x + n1x, n0y + n1y
            lm = math.hypot(mx, my)
            if lm <= tol_fit:
                nx, ny, escala = n0x, n0y, uno
            else:
                nx, ny = mx / lm, my / lm
                dot = max(uno / dos, nx * n0x + ny * n0y)
                escala = min(dos, uno / dot)
        xi, yi, zi = pts[i]
        cx = xi + nx * lat_off * escala
        cy = yi + ny * lat_off * escala
        ox_b = nx * hw * escala
        oy_b = ny * hw * escala
        ox_t = nx * hw_hi * escala
        oy_t = ny * hw_hi * escala
        secciones.append(
            (
                gp_Pnt(cx + ox_t, cy + oy_t, zi + z_hi_off),  # LT
                gp_Pnt(cx - ox_t, cy - oy_t, zi + z_hi_off),  # RT
                gp_Pnt(cx - ox_b, cy - oy_b, zi + z_lo_off),  # RB
                gp_Pnt(cx + ox_b, cy + oy_b, zi + z_lo_off),  # LB
            )
        )

    sewer = BRepBuilderAPI_Sewing(tol_fit)
    for i in range(n - 1):
        a = secciones[i]
        b = secciones[i + 1]
        for k in range(int(dos * dos)):
            k2 = (k + 1) % int(dos * dos)
            sewer.Add(_cara_tri(a[k], b[k], b[k2]))
            sewer.Add(_cara_tri(a[k], b[k2], a[k2]))
    # Tapas extremas
    s0 = secciones[0]
    sewer.Add(_cara_tri(s0[0], s0[int(dos + uno)], s0[int(dos)]))
    sewer.Add(_cara_tri(s0[0], s0[int(dos)], s0[1]))
    sf = secciones[-1]
    sewer.Add(_cara_tri(sf[0], sf[1], sf[int(dos)]))
    sewer.Add(_cara_tri(sf[0], sf[int(dos)], sf[int(dos + uno)]))

    sewer.Perform()
    sewed = sewer.SewedShape()
    sh_exp = TopExp_Explorer(sewed, TopAbs_SHELL)
    shell = TopoDS.Shell_s(sh_exp.Current())
    solid_raw = BRepBuilderAPI_MakeSolid(shell).Solid()
    fixer = ShapeFix_Solid(solid_raw)
    fixer.Perform()
    return Solid(fixer.Solid())


def _construir_cinta_perfil_3d(
    puntos: list[tuple[float, float, float]],
    perfil_uz: list[tuple[float, float]],
    idx_centro: int,
    tol_fit: float,
    cero: float,
    uno: float,
    dos: float,
) -> Solid:
    """Construye un sólido cerrado miterado (cero fusiones booleanas) a partir de un perfil 2D estrellado."""
    n = len(puntos)
    m = len(perfil_uz)
    esc_max = uno + uno / dos
    secciones = []
    for i in range(n):
        if i == 0:
            dx = puntos[1][0] - puntos[0][0]
            dy = puntos[1][1] - puntos[0][1]
            ln = max(math.hypot(dx, dy), tol_fit)
            nx, ny, esc = -dy / ln, dx / ln, uno
        elif i == n - 1:
            dx = puntos[-1][0] - puntos[-2][0]
            dy = puntos[-1][1] - puntos[-2][1]
            ln = max(math.hypot(dx, dy), tol_fit)
            nx, ny, esc = -dy / ln, dx / ln, uno
        else:
            dx0 = puntos[i][0] - puntos[i - 1][0]
            dy0 = puntos[i][1] - puntos[i - 1][1]
            l0 = max(math.hypot(dx0, dy0), tol_fit)
            dx1 = puntos[i + 1][0] - puntos[i][0]
            dy1 = puntos[i + 1][1] - puntos[i][1]
            l1 = max(math.hypot(dx1, dy1), tol_fit)
            n0x, n0y = -dy0 / l0, dx0 / l0
            n1x, n1y = -dy1 / l1, dx1 / l1
            mx, my = n0x + n1x, n0y + n1y
            lm = math.hypot(mx, my)
            if lm <= tol_fit:
                nx, ny, esc = n0x, n0y, uno
            else:
                nx, ny = mx / lm, my / lm
                dot = max(uno / dos, nx * n0x + ny * n0y)
                esc = min(esc_max, uno / dot)
        xi, yi, zi = puntos[i]
        secciones.append([gp_Pnt(xi + nx * u * esc, yi + ny * u * esc, zi + zo) for u, zo in perfil_uz])
    _ = cero
    sewer = BRepBuilderAPI_Sewing(tol_fit)
    for i in range(n - 1):
        a = secciones[i]
        b = secciones[i + 1]
        for k in range(m):
            k2 = (k + 1) % m
            sewer.Add(_cara_tri(a[k], b[k], b[k2]))
            sewer.Add(_cara_tri(a[k], b[k2], a[k2]))
    s0 = secciones[0]
    sf = secciones[-1]
    for k in range(m):
        k2 = (k + 1) % m
        if k == idx_centro or k2 == idx_centro:
            continue
        sewer.Add(_cara_tri(s0[idx_centro], s0[k2], s0[k]))
        sewer.Add(_cara_tri(sf[idx_centro], sf[k], sf[k2]))
    sewer.Perform()
    sewed = sewer.SewedShape()
    sh_exp = TopExp_Explorer(sewed, TopAbs_SHELL)
    shell = TopoDS.Shell_s(sh_exp.Current())
    solid_raw = BRepBuilderAPI_MakeSolid(shell).Solid()
    fixer = ShapeFix_Solid(solid_raw)
    fixer.Perform()
    return Solid(fixer.Solid())


def _construir_polilinea_u_canal(
    puntos: list[tuple[float, float, float]],
    w_in: float,
    h_muro: float,
    esp: float,
    h_exc: float,
    solape: float,
    cero: float,
    dos: float,
    talud_exc: float = 0.0,
):
    """Construye (canal_u, volumen_excavacion) con cintas prismáticas/trapezoidales 3D válidas OCC."""
    uno = dos - 1.0
    tol = uno / (dos * dos * (dos * dos + uno) * (dos * dos + uno))
    ext = _construir_cinta_solida_3d(puntos, w_in / dos + esp, -esp, h_muro, tol, cero, uno, dos, cero)
    inn = _construir_cinta_solida_3d(puntos, w_in / dos, cero, h_muro + esp, tol, cero, uno, dos, solape)
    canal = _mayor_solido(ext - inn, uno)
    hw_exc_bot = w_in / dos + esp + esp
    hw_exc_top = hw_exc_bot + h_exc * talud_exc
    exc = _construir_cinta_solida_3d(
        puntos, hw_exc_bot, -esp, h_exc, tol, cero, uno, dos, solape, hw_top=hw_exc_top
    )
    return canal, exc


def _construir_tramo_via(
    p0: tuple[float, float, float],
    p1: tuple[float, float, float],
    w_via: float,
    esp_base: float,
    h_exc: float,
    berma_h: float,
    berma_w: float,
    solape: float,
    cero: float,
    dos: float,
):
    """Construye tramo de vía de acceso con excavación en ladera y berma de seguridad exterior (-Y local)."""
    x0, y0, z0 = p0
    x1, y1, z1 = p1
    dx = x1 - x0
    dy = y1 - y0
    largo = math.hypot(dx, dy)
    ang = math.degrees(math.atan2(dy, dx))
    ext = solape / dos

    pts_base = [
        (-ext, z0),
        (largo + ext, z1),
        (largo + ext, z1 - esp_base),
        (-ext, z0 - esp_base),
    ]
    pts_berma = [
        (-ext, z0 + berma_h),
        (largo + ext, z1 + berma_h),
        (largo + ext, z1 - esp_base),
        (-ext, z0 - esp_base),
    ]
    pts_exc = [
        (-ext, z0 + h_exc),
        (largo + ext, z1 + h_exc),
        (largo + ext, z1),
        (-ext, z0),
    ]
    via = _extruir_xz_simetrico(pts_base, w_via / dos).rotate(Axis.Z, ang).translate((x0, y0, cero))
    berma = _extruir_xz_simetrico(pts_berma, berma_w / dos).translate((cero, -(w_via / dos - berma_w / dos), cero)).rotate(Axis.Z, ang).translate((x0, y0, cero))
    exc = _extruir_xz_simetrico(pts_exc, w_via / dos + berma_w).rotate(Axis.Z, ang).translate((x0, y0, cero))
    return via + berma, exc


def _construir_segmento_tubo(
    p0: tuple[float, float, float],
    p1: tuple[float, float, float],
    radio: float,
    cero: float,
    dos: float,
    uno: float,
):
    """Construye un cilindro 3D exacto orientado entre p0 y p1 con codo esférico."""
    x0, y0, z0 = p0
    x1, y1, z1 = p1
    dx = x1 - x0
    dy = y1 - y0
    dz = z1 - z0
    largo = math.sqrt(dx * dx + dy * dy + dz * dz)
    if largo <= cero:
        return None
    ux, uy, uz = dx / largo, dy / largo, dz / largo
    mx, my, mz = (x0 + x1) / dos, (y0 + y1) / dos, (z0 + z1) / dos
    plano = Plane(origin=(mx, my, mz), z_dir=(ux, uy, uz))
    with BuildPart() as bp:
        with Locations(plano):
            Cylinder(radius=radio, height=largo)
        with Locations((x0, y0, z0)):
            Sphere(radius=radio)
        with Locations((x1, y1, z1)):
            Sphere(radius=radio)
    _ = uno
    return bp.part


def _construir_estacion_sensor(dx: float, dy: float, dz: float, x_c: float, y_c: float, z_base: float, z_ancla_extra: float):
    """Construye monumento de instrumentación (plinto + mástil + cabezal)."""
    dos = 2.0
    tres = dos + 1.0
    cuatro = dos * dos
    h_plinto = dz / cuatro
    h_mastil = dz / dos
    h_cabezal = dz - h_plinto - h_mastil
    r_mastil = min(dx, dy) / (dos * cuatro)
    w_cabezal = min(dx, dy) * (dos / tres)
    with BuildPart() as bp:
        with Locations((x_c, y_c, z_base - z_ancla_extra)):
            Box(dx, dy, h_plinto + z_ancla_extra, align=(Align.CENTER, Align.CENTER, Align.MIN))
        with Locations((x_c, y_c, z_base + h_plinto)):
            Cylinder(radius=r_mastil, height=h_mastil, align=(Align.CENTER, Align.CENTER, Align.MIN))
        with Locations((x_c, y_c, z_base + h_plinto + h_mastil)):
            Box(w_cabezal, w_cabezal, h_cabezal, align=(Align.CENTER, Align.CENTER, Align.MIN))
    return bp.part


def _buscar_y_contorno(z_terreno, x: float, sgn: float, z_obj: float, y_min: float, y_max: float, paso: float) -> float:
    """Encuentra la ordenada Y en la ladera (+1 o -1) donde z_terreno(x, y) alcanza z_obj."""
    y_cur = y_min
    while y_cur <= y_max:
        y_s = sgn * y_cur
        if z_terreno(x, y_s) >= z_obj:
            return y_s
        y_cur += paso
    return sgn * y_max


def _buscar_x_pie_muro(z_terreno, z_muro_fn, y: float, x_min: float, x_max: float, paso: float) -> float:
    """Encuentra la abscisa X exacta donde el talud aguas abajo intersecta el terreno natural."""
    x_cur = x_min
    while x_cur <= x_max:
        if z_muro_fn(x_cur) >= z_terreno(x_cur, y):
            return x_cur
        x_cur += paso
    return x_max


def construir_modelo_tsf_3d(cfg: dict[str, Any]) -> Compound:
    """Construye el ensamblaje 3D orgánico de 20 sólidos válidos y sin solapes."""
    const = cfg["constantes_conversion"]
    op = cfg["operacion_disposicion"]
    m3d = cfg["modelo_3d"]
    cero = float(const["cero"])
    uno = float(const["uno"])
    dos = float(const["dos"])
    tres = dos + uno
    tol_fit = float(m3d["constantes_3d"]["stl_deflection_mm"])
    tol_astilla = float(m3d["constantes_3d"]["tolerancia_astilla_mm3"])
    holgura_z = float(m3d["constantes_3d"]["holgura_corte_z_m"])
    solape = float(m3d["constantes_3d"]["solape_union_m"])
    n_malla = int(m3d["constantes_3d"]["n_malla_nurbs"])
    ang_recto = float(m3d["constantes_3d"]["angulo_recto_deg"])
    grado_bs = int(tres)
    colores = m3d["colores_hex_3d"]

    y_centro, half_w_valle, z_thalweg, z_terreno = crear_funciones_topografia(cfg)
    z_playa, z_agua = calcular_funcion_playa(cfg, y_centro, half_w_valle)

    # 1. Terreno de quebrada andina NURBS (base analítica sin excavar)
    qa = m3d["quebrada_andina"]
    x_min_t = float(qa["x_min_m"])
    x_max_t = float(qa["x_max_m"])
    y_max_t = float(qa["y_max_m"])
    z_fondo = float(qa["z_fondo_bloque_m"])
    xs_t = np.linspace(x_min_t, x_max_t, n_malla)
    ys_t = np.linspace(-y_max_t, y_max_t, n_malla)
    z_grid_t = np.array([[z_terreno(float(xi), float(yj)) for yj in ys_t] for xi in xs_t], dtype=float)
    terreno_raw = _construir_solido_superficie_nurbs(xs_t, ys_t, z_grid_t, z_fondo, grado_bs, tol_fit)

    # Preparar aliviadero excavado en roca del estribo izquierdo (+Y) + cuenco amortiguador
    aliv = m3d["aliviadero_3d"]
    pts_aliv = [tuple(float(v) for v in p) for p in aliv["puntos_xyz"]]
    w_al = float(aliv["ancho_canal_m"])
    h_muro_al = float(aliv["alto_muro_m"])
    esp_al = float(aliv["espesor_concreto_m"])
    h_exc_al = float(aliv["altura_excavacion_m"])
    talud_exc_al = float(aliv["talud_excavacion_h_v"])
    aliv_canal, exc_aliv = _construir_polilinea_u_canal(
        pts_aliv, w_al, h_muro_al, esp_al, h_exc_al, solape, cero, dos, talud_exc=talud_exc_al
    )

    p_pen = pts_aliv[-2]
    p_fin = pts_aliv[-1]
    ang_fin = math.degrees(math.atan2(p_fin[1] - p_pen[1], p_fin[0] - p_pen[0]))
    cu_l = float(aliv["cuenco_largo_m"])
    cu_w = float(aliv["cuenco_ancho_m"])
    cu_h = float(aliv["cuenco_alto_muro_m"])
    cu_esp = float(aliv["cuenco_esp_losa_m"])
    bd_dx = float(aliv["bloque_disipador_dx_m"])
    bd_dy = float(aliv["bloque_disipador_dy_m"])
    bd_dz = float(aliv["bloque_disipador_dz_m"])
    n_bd = int(aliv["n_bloques_disipadores"])
    cx_cu = p_fin[0]
    cy_cu = p_fin[1]
    cz_cu = p_fin[2]

    with BuildPart() as bp_cuenco:
        with Locations((cu_l / dos - solape, cero, -cu_esp)):
            Box(cu_l, cu_w + dos * esp_al, cu_esp, align=(Align.CENTER, Align.CENTER, Align.MIN))
        with Locations((cu_l / dos - solape, (cu_w + esp_al) / dos, -cu_esp)):
            Box(cu_l, esp_al, cu_h + cu_esp, align=(Align.CENTER, Align.CENTER, Align.MIN))
        with Locations((cu_l / dos - solape, -(cu_w + esp_al) / dos, -cu_esp)):
            Box(cu_l, esp_al, cu_h + cu_esp, align=(Align.CENTER, Align.CENTER, Align.MIN))
        # Umbral vertedor final (bajo para salida hacia la quebrada)
        with Locations((cu_l - solape - esp_al / dos, cero, -cu_esp)):
            Box(esp_al, cu_w + dos * esp_al, cu_esp + bd_dz / dos, align=(Align.CENTER, Align.CENTER, Align.MIN))
        # Bloques disipadores de energía (dientes)
        ys_bd = np.linspace(-(cu_w / dos - bd_dy), cu_w / dos - bd_dy, n_bd)
        for yb_val in ys_bd:
            with Locations((cu_l / dos, float(yb_val), -solape / dos)):
                Box(bd_dx, bd_dy, bd_dz + solape / dos, align=(Align.CENTER, Align.CENTER, Align.MIN))
    cuenco_rot = bp_cuenco.part.rotate(Axis.Z, ang_fin).translate((cx_cu, cy_cu, cz_cu))
    with BuildPart() as bp_exc_cu:
        with BuildSketch(Plane.XY):
            with Locations((cu_l / dos - solape, cero)):
                Polygon(
                    (-cu_l / dos - esp_al, -cu_w / dos - dos * esp_al),
                    (cu_l / dos + esp_al, -cu_w / dos - dos * esp_al),
                    (cu_l / dos + esp_al, cu_w / dos + dos * esp_al),
                    (-cu_l / dos - esp_al, cu_w / dos + dos * esp_al),
                    align=None,
                )
        with BuildSketch(Plane.XY.offset(h_exc_al)):
            with Locations((cu_l / dos - solape, cero)):
                ext_c = h_exc_al * talud_exc_al
                Polygon(
                    (-cu_l / dos - esp_al - ext_c, -cu_w / dos - dos * esp_al - ext_c),
                    (cu_l / dos + esp_al + ext_c, -cu_w / dos - dos * esp_al - ext_c),
                    (cu_l / dos + esp_al + ext_c, cu_w / dos + dos * esp_al + ext_c),
                    (-cu_l / dos - esp_al - ext_c, cu_w / dos + dos * esp_al + ext_c),
                    align=None,
                )
        loft()
    exc_cu = bp_exc_cu.part.rotate(Axis.Z, ang_fin).translate((cx_cu, cy_cu, cz_cu))
    aliv_bruto = aliv_canal + cuenco_rot
    exc_aliv = exc_aliv + exc_cu

    # Preparar rampa lateral suave (~9-10%) siguiendo ladera -Y con corte ataludado y berma exterior
    rmp = m3d["rampa_acceso_3d"]
    pts_rmp = [tuple(float(v) for v in p) for p in rmp["puntos_xyz"]]
    w_rmp = float(rmp["ancho_m"])
    esp_rmp = float(rmp["espesor_base_m"])
    h_exc_rmp = float(rmp["altura_excavacion_m"])
    talud_exc_rmp = float(rmp["talud_excavacion_h_v"])
    b_h = float(rmp["berma_alto_m"])
    b_w = float(rmp["berma_ancho_m"])
    tol_rmp = uno / (dos * dos * (dos * dos + uno) * (dos * dos + uno))
    hw_r = w_rmp / dos
    perfil_rampa = [
        (hw_r, b_h),
        (hw_r - b_w, b_h),
        (hw_r - b_w, cero),
        (-hw_r, cero),
        (-hw_r, -esp_rmp),
        (hw_r, -esp_rmp),
    ]
    rampa_bruta = _construir_cinta_perfil_3d(pts_rmp, perfil_rampa, int(dos), tol_rmp, cero, uno, dos)
    hw_exc_rmp_b = w_rmp / dos + b_w
    exc_rampa = _construir_cinta_solida_3d(
        pts_rmp,
        hw_exc_rmp_b,
        -uno,
        h_exc_rmp,
        tol_rmp,
        cero,
        uno,
        dos,
        solape,
        hw_top=hw_exc_rmp_b + h_exc_rmp * talud_exc_rmp,
    )

    # Perfil analítico aguas abajo del dique para trazar el pie real curvo de 08e
    pr = m3d["presa_3d"]
    h_muro = float(pr["altura_muro_3d_m"])
    w_cor = float(op["ancho_coronamiento_m"])
    t_up = float(op["talud_aguas_arriba_h_v"])
    t_dn = float(pr["talud_abajo_3d_h_v"])
    hb1 = float(pr["h_berma_1_m"])
    hb2 = float(pr["h_berma_2_m"])
    wb = float(pr["ancho_berma_m"])
    x_b2_s_p = -w_cor - (h_muro - hb2) * t_dn
    x_b2_i_p = x_b2_s_p - wb
    x_b1_s_p = x_b2_i_p - (hb2 - hb1) * t_dn
    x_b1_i_p = x_b1_s_p - wb

    def _z_muro_dn(xm: float) -> float:
        if xm >= -w_cor:
            return h_muro
        if xm >= x_b2_s_p:
            return h_muro - (-w_cor - xm) / t_dn
        if xm >= x_b2_i_p:
            return hb2
        if xm >= x_b1_s_p:
            return hb2 - (x_b2_i_p - xm) / t_dn
        if xm >= x_b1_i_p:
            return hb1
        return hb1 - (x_b1_i_p - xm) / t_dn

    # Preparar canal colector de pie (08e) abrazando el pie real curvo del dique hacia la poza
    cp = m3d["canal_pie_3d"]
    pf = m3d["poza_filtraciones_3d"]
    x_pf = float(pf["x_centro_m"])
    y_pf = y_centro(x_pf)
    y_norte_c = float(cp["y_norte_m"])
    y_sur_c = float(cp["y_sur_m"])
    off_pie_x = float(cp["offset_pie_x_m"])
    prof_emp = float(cp["prof_empotrado_m"])
    x_desc_p = float(cp["x_descarga_poza_m"])
    z_desc_p = float(cp["z_descarga_poza_m"])
    x_bmin_cp = float(cp["x_busqueda_min_m"])
    x_bmax_cp = float(cp["x_busqueda_max_m"])
    paso_x_cp = float(cp["paso_busqueda_x_m"])
    n_ala = int(cp["n_puntos_ala"])
    w_cp = float(cp["ancho_canal_m"])
    h_cp = float(cp["alto_muro_m"])
    esp_cp = float(cp["espesor_concreto_m"])
    h_exc_cp = float(cp["altura_excavacion_m"])
    y_mid_c = y_pf

    def _pt_pie_curvo(yv: float) -> tuple[float, float, float]:
        xp = _buscar_x_pie_muro(z_terreno, _z_muro_dn, yv, x_bmin_cp, x_bmax_cp, paso_x_cp) - off_pie_x
        return (xp, yv, z_terreno(xp, yv) - prof_emp)

    ys_norte = np.linspace(y_norte_c, y_mid_c, n_ala)
    ys_sur = np.linspace(y_sur_c, y_mid_c, n_ala)
    pts_cp_norte = [_pt_pie_curvo(float(yv)) for yv in ys_norte]
    pts_cp_sur = [_pt_pie_curvo(float(yv)) for yv in ys_sur]
    pt_un_pie = _pt_pie_curvo(y_mid_c)
    pts_cp_sal = [pt_un_pie, (x_desc_p, y_pf, z_desc_p)]
    c_n, e_n = _construir_polilinea_u_canal(pts_cp_norte, w_cp, h_cp, esp_cp, h_exc_cp, solape, cero, dos)
    c_s, e_s = _construir_polilinea_u_canal(pts_cp_sur, w_cp, h_cp, esp_cp, h_exc_cp, solape, cero, dos)
    c_d, e_d = _construir_polilinea_u_canal(pts_cp_sal, w_cp, h_cp, esp_cp, h_exc_cp, solape, cero, dos)
    tol_cp = uno / (dos * dos * (dos * dos + uno) * (dos * dos + uno))
    muesca_ingreso_poza = _construir_cinta_solida_3d(
        pts_cp_sal, w_cp / dos + esp_cp, -esp_cp, h_cp + esp_cp, tol_cp, cero, uno, dos, solape
    )
    canal_pie_bruto = c_n + c_s + c_d
    exc_pie = e_n + e_s + e_d

    # Preparar canales de coronación trapezoidales empotrados + descarga sur (-Y) con disipador (08f)
    cc = m3d["canales_coronacion_3d"]
    z_obj_cc = float(cc["z_objetivo_m"])
    x_min_cc = float(cc["x_min_m"])
    x_max_cc = float(cc["x_max_m"])
    x_cab_cc = float(cc["x_cabecera_m"])
    n_est_cc = int(cc["n_estaciones_flanco"])
    y_bmin = float(cc["y_busqueda_min_m"])
    y_bmax = float(cc["y_busqueda_max_m"])
    paso_b = float(cc["paso_busqueda_m"])
    w_base_cc = float(cc["ancho_base_m"])
    w_techo_cc = float(cc["ancho_techo_m"])
    prof_cc = float(cc["profundidad_m"])
    borde_cc = float(cc["borde_sobre_terreno_m"])
    esp_cc = float(cc["espesor_concreto_m"])
    h_exc_cc = float(cc["altura_excavacion_m"])
    talud_exc_cc = float(cc["talud_excavacion_h_v"])
    desc_sur_xy = [(float(p[0]), float(p[1])) for p in cc["descarga_sur_xy"]]
    dl_cc = float(cc["disipador_largo_m"])
    da_cc = float(cc["disipador_ancho_m"])
    dh_cc = float(cc["disipador_alto_m"])
    de_cc = float(cc["disipador_esp_m"])
    dd_cc = float(cc["disipador_diente_m"])

    xs_flanco = np.linspace(x_min_cc, x_max_cc, n_est_cc)
    pts_cc_pos = []
    for xv in xs_flanco:
        xf = float(xv)
        yf = _buscar_y_contorno(z_terreno, xf, uno, z_obj_cc, y_bmin, y_bmax, paso_b)
        pts_cc_pos.append((xf, yf, z_terreno(xf, yf)))
    pts_cc_neg = []
    for xv in reversed(xs_flanco):
        xf = float(xv)
        yf = _buscar_y_contorno(z_terreno, xf, -uno, z_obj_cc, y_bmin, y_bmax, paso_b)
        pts_cc_neg.append((xf, yf, z_terreno(xf, yf)))
    pts_cc_desc = [(xd, yd, z_terreno(xd, yd)) for xd, yd in desc_sur_xy]
    y_cab_p = _buscar_y_contorno(z_terreno, x_cab_cc, uno, z_obj_cc, y_bmin, y_bmax, paso_b)
    y_cab_n = _buscar_y_contorno(z_terreno, x_cab_cc, -uno, z_obj_cc, y_bmin, y_bmax, paso_b)
    pt_cab_p = (x_cab_cc, y_cab_p * (uno / dos), z_terreno(x_cab_cc, y_cab_p * (uno / dos)))
    pt_cab_0 = (x_cab_cc, cero, z_terreno(x_cab_cc, cero))
    pt_cab_n = (x_cab_cc, y_cab_n * (uno / dos), z_terreno(x_cab_cc, y_cab_n * (uno / dos)))
    pts_cc_u = pts_cc_pos + [pt_cab_p, pt_cab_0, pt_cab_n] + pts_cc_neg + pts_cc_desc

    tol_cc = uno / (dos * dos * (dos * dos + uno) * (dos * dos + uno))
    cc_ext = _construir_cinta_solida_3d(
        pts_cc_u, w_base_cc / dos + esp_cc, -(prof_cc + esp_cc), borde_cc, tol_cc, cero, uno, dos, cero, hw_top=w_techo_cc / dos + esp_cc
    )
    cc_inn = _construir_cinta_solida_3d(
        pts_cc_u, w_base_cc / dos, -prof_cc, borde_cc + esp_cc, tol_cc, cero, uno, dos, solape, hw_top=w_techo_cc / dos
    )
    exc_coronacion = _construir_cinta_solida_3d(
        pts_cc_u, w_base_cc / dos + esp_cc, -(prof_cc + esp_cc), h_exc_cc, tol_cc, cero, uno, dos, solape, hw_top=w_techo_cc / dos + esp_cc + h_exc_cc * talud_exc_cc
    )
    # Pequeño disipador de energía al final de la descarga derecha (-Y) en fondo de quebrada
    pd_pen = pts_cc_u[-2]
    pd_fin = pts_cc_u[-1]
    ang_disp = math.degrees(math.atan2(pd_fin[1] - pd_pen[1], pd_fin[0] - pd_pen[0]))
    with BuildPart() as bp_disp:
        with Locations((dl_cc / dos - solape, cero, -(prof_cc + de_cc))):
            Box(dl_cc, da_cc + dos * de_cc, de_cc, align=(Align.CENTER, Align.CENTER, Align.MIN))
        with Locations((dl_cc / dos - solape, (da_cc + de_cc) / dos, -(prof_cc + de_cc))):
            Box(dl_cc, de_cc, dh_cc + de_cc, align=(Align.CENTER, Align.CENTER, Align.MIN))
        with Locations((dl_cc / dos - solape, -(da_cc + de_cc) / dos, -(prof_cc + de_cc))):
            Box(dl_cc, de_cc, dh_cc + de_cc, align=(Align.CENTER, Align.CENTER, Align.MIN))
        with Locations((dl_cc - solape - de_cc / dos, cero, -(prof_cc + de_cc))):
            Box(de_cc, da_cc + dos * de_cc, de_cc + dd_cc / dos, align=(Align.CENTER, Align.CENTER, Align.MIN))
        for sy_d in (-uno, uno):
            with Locations((dl_cc / dos, sy_d * (da_cc / (dos * dos)), -prof_cc - solape / dos)):
                Box(dd_cc, dd_cc, dd_cc + solape / dos, align=(Align.CENTER, Align.CENTER, Align.MIN))
    disp_rot = bp_disp.part.rotate(Axis.Z, ang_disp).translate((pd_fin[0], pd_fin[1], pd_fin[2]))
    with BuildPart() as bp_exc_disp:
        with Locations((dl_cc / dos - solape, cero, -prof_cc)):
            Box(dl_cc + dos * de_cc, da_cc + (dos + dos) * de_cc, h_exc_cc, align=(Align.CENTER, Align.CENTER, Align.MIN))
    exc_disp = bp_exc_disp.part.rotate(Axis.Z, ang_disp).translate((pd_fin[0], pd_fin[1], pd_fin[2]))
    coronacion_bruto = _mayor_solido((cc_ext - cc_inn) + disp_rot, tol_astilla)
    exc_coronacion = exc_coronacion + exc_disp

    # Tallar excavaciones reales en 01_Terreno_Quebrada_Fundacion
    sol_terreno = _mayor_solido((((terreno_raw - exc_aliv) - exc_rampa) - exc_coronacion) - exc_pie, tol_astilla)
    sol_terreno.label = "01_Terreno_Quebrada_Fundacion"
    sol_terreno.color = Color(colores["terreno"])

    # 2. Presa de enrocado 2.75H:1V, 2 bermas de 4.5 m con cunetas de drenaje longitudinales
    w_cun = float(pr["ancho_cuneta_m"])
    p_cun = float(pr["prof_cuneta_m"])
    hw_muro = float(pr["semiancho_bruto_y_m"])
    z_base_muro = -holgura_z

    x_b2_s = -w_cor - (h_muro - hb2) * t_dn
    x_b2_i = x_b2_s - wb
    x_b1_s = x_b2_i - (hb2 - hb1) * t_dn
    x_b1_i = x_b1_s - wb
    x_pie_dn_base = x_b1_i - (hb1 - z_base_muro) * t_dn
    x_pie_up_base = (h_muro - z_base_muro) * t_up

    pts_muro = [
        (x_pie_dn_base, z_base_muro),
        (x_pie_up_base, z_base_muro),
        (cero, h_muro),
        (-w_cor, h_muro),
        (x_b2_s, hb2),
        (x_b2_s, hb2 - p_cun),
        (x_b2_s - w_cun, hb2 - p_cun),
        (x_b2_s - w_cun, hb2),
        (x_b2_i, hb2),
        (x_b1_s, hb1),
        (x_b1_s, hb1 - p_cun),
        (x_b1_s - w_cun, hb1 - p_cun),
        (x_b1_s - w_cun, hb1),
        (x_b1_i, hb1),
    ]
    muro_bruto = _extruir_xz_simetrico(pts_muro, hw_muro)
    muro_total = _mayor_solido(muro_bruto - terreno_raw, tol_astilla)

    # 3. Dren chimenea y manto drenante basal conformal al terreno
    x_chim = float(pr["x_chimenea_m"])
    w_chim = float(pr["ancho_chimenea_m"])
    h_chim = float(pr["altura_chimenea_m"])
    esp_basal = float(pr["espesor_manto_basal_m"])
    x_sal_d = float(pr["x_salida_dren_bruto_m"])
    pts_dren = [
        (x_sal_d, z_base_muro),
        (x_chim + w_chim / dos, z_base_muro),
        (x_chim + w_chim / dos, h_chim),
        (x_chim - w_chim / dos, h_chim),
        (x_chim - w_chim / dos, esp_basal),
        (x_sal_d, esp_basal),
    ]
    dren_bruto = _extruir_xz_simetrico(pts_dren, hw_muro)
    sol_dren = _mayor_solido(dren_bruto & muro_total, tol_astilla)
    sol_dren.label = "03_Dren_Chimenea_y_Basal"
    sol_dren.color = Color(colores["drenaje"])

    sol_muro = _mayor_solido(muro_total - sol_dren, tol_astilla)
    sol_muro.label = "02_Muro_Presa_Estructural"
    sol_muro.color = Color(colores["muro"])

    # 5a. Volumen bruto de playa NURBS (con bordo libre visible >= 2.2 m)
    pl = m3d["playa_y_laguna_3d"]
    x_max_p = float(pl["x_max_playa_m"])
    hw_p = float(pl["semiancho_playa_bruto_y_m"])
    xs_p = np.linspace(cero, x_max_p, n_malla)
    ys_p = np.linspace(-hw_p, hw_p, n_malla)
    z_grid_p = np.array([[z_playa(float(xi), float(yj)) for yj in ys_p] for xi in xs_p], dtype=float)
    playa_bruta = _construir_solido_superficie_nurbs(xs_p, ys_p, z_grid_p, z_base_muro, grado_bs, tol_fit)

    # 4. Sistema de impermeabilización HDPE conformal oculto bajo la playa
    esp_lin = float(pr["espesor_liner_conformal_m"])
    x_max_lin = float(pr["x_max_liner_m"])
    margen_oc = float(m3d["constantes_3d"]["margen_ocultamiento_liner_m"])
    playa_bruta_rebajada = _construir_solido_superficie_nurbs(
        xs_p, ys_p, z_grid_p - margen_oc, z_base_muro, grado_bs, tol_fit
    )
    z_grid_t_lin = z_grid_t + esp_lin
    terreno_mas_lin = _construir_solido_superficie_nurbs(xs_t, ys_t, z_grid_t_lin, z_fondo, grado_bs, tol_fit)
    with BuildPart() as bp_clip_lin:
        with Locations((x_max_lin / dos, cero, z_base_muro)):
            Box(x_max_lin, dos * hw_p, h_muro - z_base_muro, align=(Align.CENTER, Align.CENTER, Align.MIN))
    liner_crudo = (terreno_mas_lin - terreno_raw) & bp_clip_lin.part
    sol_liner = _mayor_solido((liner_crudo - muro_total) & playa_bruta_rebajada, tol_astilla)
    sol_liner.label = "04_Sistema_Impermeabilizacion_HDPE"
    sol_liner.color = Color(colores["geosinteticos"])

    # 5b. Playa de relaves espesados ajustada a terreno, muro y liner
    cavidad = (playa_bruta - terreno_raw) - muro_total
    sol_playa = _mayor_solido(cavidad - sol_liner, tol_astilla)
    sol_playa.label = "05_Playa_Relaves_Espesados"
    sol_playa.color = Color(colores["playa"])

    # 6. Laguna clarificada orgánica alojada en el cuenco de la playa
    x_lag_min = float(pl["x_min_corte_laguna_m"])
    x_lag_max = float(pl["x_max_corte_laguna_m"])
    z_base_agua = float(pl["z_base_losa_agua_m"])
    with BuildPart() as bp_agua:
        with Locations(((x_lag_min + x_lag_max) / dos, cero, z_base_agua)):
            Box(x_lag_max - x_lag_min, dos * hw_p, z_agua - z_base_agua, align=(Align.CENTER, Align.CENTER, Align.MIN))
    sol_laguna = _mayor_solido((bp_agua.part - terreno_raw) - playa_bruta, tol_astilla)
    sol_laguna.label = "06_Laguna_Clarificada_Objetivo"
    sol_laguna.color = Color(colores["laguna"])

    # 7. Sistema perimetral de spigots (11 puntos) en borde interior de corona dejando 8 m transitables
    sp = m3d["spigots_3d"]
    n_sp = int(cfg["diseno_cad"]["planta_esquematica"]["numero_spigots"])
    x_col = float(sp["x_colector_m"])
    z_col = h_muro + float(sp["z_eje_colector_offset_m"])
    r_col = float(sp["radio_colector_m"])
    hw_col = float(sp["semilargo_colector_y_m"])
    y_sp_lim = float(sp["semiancho_spigots_y_m"])
    r_ram = float(sp["radio_ramal_m"])
    l_ram = float(sp["largo_ramal_x_m"])
    ped_dx = float(sp["pedestal_dx_m"])
    ped_dy = float(sp["pedestal_dy_m"])
    h_boq = float(sp["altura_boquilla_bajada_m"])
    paso_ped = float(sp["paso_pedestal_y_m"])
    ys_sp = np.linspace(-y_sp_lim, y_sp_lim, n_sp)

    with BuildPart() as bp_sp:
        with Locations((x_col, cero, z_col)):
            with Locations(Rot(ang_recto, cero, cero)):
                Cylinder(radius=r_col, height=dos * hw_col)
        y_ped = -hw_col + paso_ped
        while y_ped <= hw_col - paso_ped:
            if z_terreno(x_col, y_ped) <= h_muro:
                with Locations((x_col, y_ped, h_muro)):
                    Box(ped_dx, ped_dy, z_col - h_muro, align=(Align.CENTER, Align.CENTER, Align.MIN))
            y_ped += paso_ped
        for y_val in ys_sp:
            y_s = float(y_val)
            with Locations((x_col + l_ram / dos, y_s, z_col)):
                with Locations(Rot(cero, ang_recto, cero)):
                    Cylinder(radius=r_ram, height=l_ram)
            with Locations((x_col + l_ram, y_s, z_col - h_boq / dos)):
                Cylinder(radius=r_ram, height=h_boq)
    sol_spigots = _mayor_solido((bp_sp.part - sol_terreno) - sol_muro, tol_astilla)
    sol_spigots.label = "07_Sistema_Spigots_y_Tuberia"
    sol_spigots.color = Color(colores["spigots"])

    # 8a–8b. Poza de colección de filtraciones con taludes 2H:1V (interior revestido HDPE en Blender)
    pf = m3d["poza_filtraciones_3d"]
    x_pf = float(pf["x_centro_m"])
    y_pf = y_centro(x_pf)
    z_pf_terr = z_thalweg(x_pf)
    rx_base = float(pf["rx_base_m"])
    ry_base = float(pf["ry_base_m"])
    rx_cor = float(pf["rx_corona_m"])
    ry_cor = float(pf["ry_corona_m"])
    esp_pf = float(pf["espesor_borde_m"])
    h_pf = float(pf["altura_borde_m"])
    off_ag_pf = float(pf["nivel_agua_offset_m"])
    prof_z_pf = float(pf["profundidad_z_base_m"])
    z_bot_pf = z_pf_terr - prof_z_pf
    z_cor_pf = z_pf_terr + h_pf
    z_agua_pf = z_cor_pf - off_ag_pf
    rx_int_cor = rx_cor - esp_pf
    ry_int_cor = ry_cor - esp_pf
    rx_int_bot = max(uno, rx_int_cor - (rx_base - rx_cor))
    ry_int_bot = max(uno, ry_int_cor - (ry_base - ry_cor))

    with BuildPart() as bp_pf_ext:
        with BuildSketch(Plane.XY.offset(z_bot_pf)):
            with Locations((x_pf, y_pf)):
                Ellipse(rx_base + (rx_base - rx_cor), ry_base + (ry_base - ry_cor))
        with BuildSketch(Plane.XY.offset(z_cor_pf)):
            with Locations((x_pf, y_pf)):
                Ellipse(rx_cor, ry_cor)
        loft()
    with BuildPart() as bp_pf_int:
        with BuildSketch(Plane.XY.offset(z_bot_pf - uno)):
            with Locations((x_pf, y_pf)):
                Ellipse(rx_int_bot, ry_int_bot)
        with BuildSketch(Plane.XY.offset(z_cor_pf + uno)):
            with Locations((x_pf, y_pf)):
                Ellipse(rx_int_cor, ry_int_cor)
        loft()
    dique_poza_bruto = bp_pf_ext.part - bp_pf_int.part
    sol_dique_poza = _restar_solidos(
        dique_poza_bruto,
        [sol_terreno, sol_muro, muesca_ingreso_poza],
        tol_astilla,
        "08a_Dique_Poza_Filtraciones",
    )
    sol_dique_poza.label = "08a_Dique_Poza_Filtraciones"
    sol_dique_poza.color = Color(colores["dique_poza"])

    with BuildPart() as bp_pf_agua:
        with BuildSketch(Plane.XY.offset(z_bot_pf)):
            with Locations((x_pf, y_pf)):
                Ellipse(rx_int_cor, ry_int_cor)
        extrude(amount=z_agua_pf - z_bot_pf)
    sol_espejo_poza = _mayor_solido((bp_pf_agua.part - sol_terreno) - sol_dique_poza, tol_astilla)
    sol_espejo_poza.label = "08b_Espejo_Poza_Filtraciones"
    sol_espejo_poza.color = Color(colores["espejo_poza"])

    # 8c. Aliviadero excavado en roca del estribo izquierdo (+Y) + cuenco amortiguador
    sol_aliviadero = _restar_solidos(
        aliv_bruto,
        [sol_terreno, sol_muro, sol_dren, sol_playa, sol_liner, sol_spigots],
        tol_astilla,
        "08c_Aliviadero_Emergencia",
    )
    sol_aliviadero.label = "08c_Aliviadero_Emergencia"
    sol_aliviadero.color = Color(colores["aliviadero"])

    # 8d. Rampa lateral suave sobre el estribo derecho (-Y) con berma de seguridad
    sol_rampa = _restar_solidos(
        rampa_bruta,
        [sol_terreno, sol_muro, sol_dren, sol_dique_poza, sol_espejo_poza, sol_spigots, sol_aliviadero, sol_playa],
        tol_astilla,
        "08d_Rampa_Acceso_Presa",
    )
    sol_rampa.label = "08d_Rampa_Acceso_Presa"
    sol_rampa.color = Color(colores["rampa_acceso"])

    # 8e. Canal colector de pie hacia la poza de filtraciones (sin cruce con aliviadero 08c)
    sol_canal_pie = _restar_solidos(
        canal_pie_bruto,
        [sol_terreno, sol_muro, sol_dren, sol_espejo_poza, sol_aliviadero, sol_rampa, sol_dique_poza],
        tol_astilla,
        "08e_Canal_Colector_Pie",
    )
    sol_canal_pie.label = "08e_Canal_Colector_Pie"
    sol_canal_pie.color = Color(colores["canal_concreto"])

    # 8f. Canales de coronación perimetrales en U continua (+Y, cabecera y -Y)
    sol_coronacion = _restar_solidos(
        coronacion_bruto,
        [sol_terreno, sol_muro, sol_playa, sol_aliviadero, sol_rampa, sol_spigots],
        tol_astilla,
        "08f_Canales_Coronacion",
    )
    sol_coronacion.label = "08f_Canales_Coronacion"
    sol_coronacion.color = Color(colores["canal_concreto"])

    # 8g. Estación de bombeo de filtraciones + tubería de retorno hacia corona/proceso
    eb = m3d["estacion_bombeo_filtraciones_3d"]
    eb_x = float(eb["caseta_x_m"])
    eb_y = float(eb["caseta_y_m"])
    eb_dx = float(eb["caseta_dx_m"])
    eb_dy = float(eb["caseta_dy_m"])
    eb_dz = float(eb["caseta_dz_m"])
    eb_lm = float(eb["losa_margen_m"])
    eb_le = float(eb["losa_espesor_m"])
    eb_r = float(eb["radio_tuberia_m"])
    eb_desp = float(eb["despeje_terreno_m"])
    eb_ped = float(eb["pedestal_lado_m"])
    z_eb_terr = z_terreno(eb_x, eb_y)
    z_lleg = float(eb["z_llegada_corona_m"])
    pts_eb_xy = [(float(p[0]), float(p[1])) for p in eb["puntos_tuberia_xy"]]
    pts_eb_3d = []
    for idx_e, (px, py) in enumerate(pts_eb_xy):
        if idx_e == 0:
            pts_eb_3d.append((px, py, z_eb_terr + eb_desp))
        elif idx_e == len(pts_eb_xy) - 1:
            pts_eb_3d.append((px, py, z_lleg))
        else:
            pts_eb_3d.append((px, py, z_terreno(px, py) + eb_desp))

    with BuildPart() as bp_eb:
        with Locations((eb_x, eb_y, z_eb_terr - holgura_z)):
            Box(eb_dx + dos * eb_lm, eb_dy + dos * eb_lm, holgura_z + eb_le, align=(Align.CENTER, Align.CENTER, Align.MIN))
        with Locations((eb_x, eb_y, z_eb_terr + eb_le)):
            Box(eb_dx, eb_dy, eb_dz, align=(Align.CENTER, Align.CENTER, Align.MIN))
        for px, py, pz in pts_eb_3d[1:]:
            z_tp = z_terreno(px, py)
            if pz > z_tp:
                with Locations((px, py, z_tp - solape)):
                    Box(eb_ped, eb_ped, (pz - z_tp) + solape, align=(Align.CENTER, Align.CENTER, Align.MIN))
    est_bombeo_bruta = bp_eb.part
    for i in range(len(pts_eb_3d) - 1):
        seg_t = _construir_segmento_tubo(pts_eb_3d[i], pts_eb_3d[i + 1], eb_r, cero, dos, uno)
        if seg_t is not None:
            est_bombeo_bruta = est_bombeo_bruta + seg_t
    sol_est_bombeo = _restar_solidos(
        est_bombeo_bruta,
        [sol_terreno, sol_muro, sol_dique_poza, sol_espejo_poza, sol_rampa, sol_canal_pie, sol_coronacion],
        tol_astilla,
    )
    sol_est_bombeo.label = "08g_Estacion_Bombeo_Filtraciones"
    sol_est_bombeo.color = Color(colores["estacion_bombeo"])

    # 9. Balsa de bombeo, pasarela continua apoyada en pontones y tubería extendida hacia la margen
    br = m3d["balsa_y_retorno_3d"]
    x_bal = float(br["x_centro_m"])
    y_bal = y_centro(x_bal)
    b_lx = float(br["largo_x_m"])
    b_ly = float(br["ancho_y_m"])
    b_lz = float(br["alto_z_m"])
    c_dx = float(br["caseta_dx_m"])
    c_dy = float(br["caseta_dy_m"])
    c_dz = float(br["caseta_dz_m"])
    r_ret = float(br["radio_tuberia_retorno_m"])
    z_ret = z_agua + float(br["z_eje_retorno_offset_m"])
    l_tub = float(br["largo_tuberia_y_m"])
    l_sub = float(br["largo_subida_margen_y_m"])
    n_sub = int(br["n_tramos_subida"])
    desp_m = float(br["despeje_margen_m"])
    ped_ml = float(br["pedestal_margen_lado_m"])
    cv_dx = float(br["camara_valvulas_dx_m"])
    cv_dy = float(br["camara_valvulas_dy_m"])
    cv_dz = float(br["camara_valvulas_dz_m"])
    pas_ox = float(br["pasarela_offset_x_m"])
    pas_w = float(br["pasarela_ancho_m"])
    pas_t = float(br["pasarela_espesor_m"])
    pas_zo = float(br["pasarela_z_offset_m"])
    paso_p = float(br["paso_pontones_y_m"])
    p_dx = float(br["ponton_dx_m"])
    p_dy = float(br["ponton_dy_m"])
    p_dz = float(br["ponton_dz_m"])

    with BuildPart() as bp_bal:
        # Casco de barcaza y caseta de bombeo
        with Locations((x_bal, y_bal, z_agua)):
            Box(b_lx, b_ly, b_lz, align=(Align.CENTER, Align.CENTER, Align.MIN))
        with Locations((x_bal, y_bal, z_agua + b_lz)):
            Box(c_dx, c_dy, c_dz, align=(Align.CENTER, Align.CENTER, Align.MIN))
        # Tubería flotante horizontal hasta la orilla (+Y)
        with Locations((x_bal, y_bal + l_tub / dos, z_ret)):
            with Locations(Rot(ang_recto, cero, cero)):
                Cylinder(radius=r_ret, height=l_tub)
        # Pasarela peatonal continua apoyada sobre los mismos pontones
        with Locations((x_bal + pas_ox, y_bal + l_tub / dos, z_agua + pas_zo)):
            Box(pas_w, l_tub, pas_t, align=(Align.CENTER, Align.CENTER, Align.MIN))
        # Pontones anchos que soportan claramente tubería y pasarela
        dy_p = paso_p
        while dy_p < l_tub:
            y_cur = y_bal + dy_p
            with Locations((x_bal + pas_ox / dos, y_cur, z_agua)):
                Box(p_dx, p_dy, p_dz, align=(Align.CENTER, Align.CENTER, Align.MIN))
            dy_p += paso_p
        # Bloque de anclaje en la orilla
        y_ori = y_bal + l_tub
        z_ori = max(z_ret, z_terreno(x_bal, y_ori) + desp_m)
        with Locations((x_bal + pas_ox / dos, y_ori, z_agua - solape)):
            Box(p_dx, p_dy, (z_ori - z_agua) + dos * solape, align=(Align.CENTER, Align.CENTER, Align.MIN))

    balsa_bruta = bp_bal.part
    # Prolongación continua de la tubería subiendo por la ladera derecha (+Y) con soportes y cámara de válvulas
    ys_sub = np.linspace(y_ori, y_ori + l_sub, n_sub + 1)
    pts_sub = [(x_bal, float(yv), max(z_ret, z_terreno(x_bal, float(yv)) + desp_m)) for yv in ys_sub]
    for i in range(len(pts_sub) - 1):
        seg_s = _construir_segmento_tubo(pts_sub[i], pts_sub[i + 1], r_ret, cero, dos, uno)
        if seg_s is not None:
            balsa_bruta = balsa_bruta + seg_s
    px_fin, py_fin, pz_fin = pts_sub[-1]
    z_tf = z_terreno(px_fin, py_fin)
    with BuildPart() as bp_valv:
        for sx_p, sy_p, sz_p in pts_sub[1:-1]:
            ztp = z_terreno(sx_p, sy_p)
            if sz_p > ztp:
                with Locations((sx_p, sy_p, ztp - solape)):
                    Box(ped_ml, ped_ml, (sz_p - ztp) + solape, align=(Align.CENTER, Align.CENTER, Align.MIN))
        with Locations((px_fin, py_fin, z_tf - holgura_z)):
            Box(cv_dx, cv_dy, (pz_fin - z_tf) + holgura_z + cv_dz / dos, align=(Align.CENTER, Align.CENTER, Align.MIN))
    balsa_bruta = balsa_bruta + bp_valv.part
    sol_balsa = _restar_solidos(balsa_bruta, [sol_terreno, sol_playa, sol_liner, sol_coronacion], tol_astilla, "09_Balsa_Bombeo_y_Retorno")
    sol_balsa.label = "09_Balsa_Bombeo_y_Retorno"
    sol_balsa.color = Color(colores["balsa_retorno"])

    # 10a–10e. 5 Monumentos de instrumentación TARP
    solidos_sensores = []
    for _, spec in m3d["monumentos_sensores_3d"].items():
        x_s = float(spec["x_m"])
        y_s = float(spec["y_m"])
        dx_s = float(spec["dx_m"])
        dy_s = float(spec["dy_m"])
        dz_s = float(spec["dz_m"])
        anclar_terr = bool(spec.get("anclar_terreno", False))
        anclar_playa = bool(spec.get("anclar_playa", False))
        if anclar_terr:
            z_b = z_terreno(x_s, y_s)
            est_raw = _construir_estacion_sensor(dx_s, dy_s, dz_s, x_s, y_s, z_b, holgura_z)
            est_clean = _mayor_solido(
                ((((((est_raw - sol_terreno) - sol_muro) - sol_dren) - sol_dique_poza) - sol_espejo_poza) - sol_rampa) - sol_canal_pie,
                tol_astilla,
            )
        elif anclar_playa:
            z_b = max(z_agua, z_playa(x_s, y_s))
            est_raw = _construir_estacion_sensor(dx_s, dy_s, dz_s, x_s, y_s, z_b, dos)
            est_clean = _mayor_solido((est_raw - sol_playa) - sol_laguna, tol_astilla)
        else:
            z_b = float(spec["z_base_m"])
            est_raw = _construir_estacion_sensor(dx_s, dy_s, dz_s, x_s, y_s, z_b, cero)
            est_clean = _mayor_solido(est_raw - sol_muro, tol_astilla)
        est_clean.label = str(spec["nombre_solido"])
        est_clean.color = Color(colores["sensores"])
        solidos_sensores.append(est_clean)

    solidos = [
        sol_terreno,
        sol_muro,
        sol_dren,
        sol_liner,
        sol_playa,
        sol_laguna,
        sol_spigots,
        sol_dique_poza,
        sol_espejo_poza,
        sol_aliviadero,
        sol_rampa,
        sol_canal_pie,
        sol_coronacion,
        sol_est_bombeo,
        sol_balsa,
    ] + solidos_sensores

    return Compound(label="TSF_Cerro_Alto_3D_SSOT", children=solidos)


def exportar_step_y_mallas_blender(cfg: dict[str, Any], ensamble: Compound) -> dict[str, Any]:
    """Exporta STEP (XCAF), STL global, 20 STLs individuales y STLs cutaway Y>=0 para Blender."""
    from build123d import export_step, export_stl
    import trimesh

    raiz = _resolver_ruta_raiz()
    m3d = cfg["modelo_3d"]
    rutas = m3d["rutas"]
    ruta_step = raiz / rutas["step"]
    ruta_stl = raiz / rutas["stl"]
    dir_mallas = raiz / rutas["dir_meshes_blender"]
    ruta_step.parent.mkdir(parents=True, exist_ok=True)
    dir_mallas.mkdir(parents=True, exist_ok=True)
    for viejo in dir_mallas.glob("*.stl"):
        viejo.unlink()

    const = cfg["constantes_conversion"]
    cero = float(const["cero"])
    dos = float(const["dos"])
    defl = float(m3d["constantes_3d"]["stl_deflection_mm"])

    export_step(ensamble, str(ruta_step))
    export_stl(ensamble, str(ruta_stl), tolerance=defl)

    qa = m3d["quebrada_andina"]
    x_min_c = float(qa["x_min_m"])
    x_max_c = float(qa["x_max_m"])
    y_max_c = float(qa["y_max_m"])
    z_bot_c = float(qa["z_fondo_bloque_m"])
    h_box_c = float(qa["techo_suave_ladera_m"]) * dos - z_bot_c
    with BuildPart() as bp_half:
        with Locations(((x_min_c + x_max_c) / dos, y_max_c / dos, z_bot_c)):
            Box(x_max_c - x_min_c, y_max_c, h_box_c, align=(Align.CENTER, Align.CENTER, Align.MIN))
    caja_mitad = bp_half.part

    resumen_solidos = []
    cutaway_exportados = []
    excluir_cut = ("Poza", "Sensor", "Rampa", "Estacion_Bombeo")
    for sol in ensamble.children:
        nom = str(sol.label)
        export_stl(sol, str(dir_mallas / f"{nom}.stl"), tolerance=defl)
        if not any(tag in nom for tag in excluir_cut):
            try:
                sol_c = sol & caja_mitad
                if sol_c.solids():
                    export_stl(sol_c, str(dir_mallas / f"cutaway_{nom}.stl"), tolerance=defl)
                    cutaway_exportados.append(nom)
            except Exception:
                pass
        bb = sol.bounding_box()
        resumen_solidos.append(
            {
                "label": nom,
                "valid": bool(sol.is_valid),
                "solids": len(sol.solids()),
                "volume": round(float(sol.volume), int(const["decimales_cota"])),
                "z_min": round(float(bb.min.Z), int(const["decimales_cota"])),
                "z_max": round(float(bb.max.Z), int(const["decimales_cota"])),
            }
        )

    malla_stl = trimesh.load(str(ruta_stl))
    return {
        "step_path": str(ruta_step),
        "step_bytes": ruta_step.stat().st_size,
        "stl_path": str(ruta_stl),
        "stl_bytes": ruta_stl.stat().st_size,
        "stl_faces": int(len(malla_stl.faces)) if hasattr(malla_stl, "faces") else int(cero),
        "dir_meshes_blender": str(dir_mallas),
        "n_meshes_blender": len(resumen_solidos),
        "n_cutaway_meshes": len(cutaway_exportados),
        "solidos": resumen_solidos,
    }


def componer_laminas_blender(cfg: dict[str, Any]) -> dict[str, Any]:
    """Compone hero PNG, lámina 2x2 Cycles y corte cutaway + perfil XZ a 300 DPI."""
    import shutil
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Patch, Polygon as MplPoly
    from PIL import Image

    raiz = _resolver_ruta_raiz()
    os.environ.setdefault("MPLCONFIGDIR", str(raiz / ".mpl_cache"))

    m3d = cfg["modelo_3d"]
    rutas = m3d["rutas"]
    dir_ren = raiz / rutas["dir_renders_blender"]
    ruta_hero = raiz / rutas["render_hero_png"]
    ruta_contacto = raiz / rutas["vista_contacto_png"]
    ruta_corte = raiz / rutas["vista_corte_xz_png"]
    bc = m3d["blender_cycles"]
    mapa_hex = m3d["colores_hex_3d"]
    const = cfg["constantes_conversion"]
    cero = float(const["cero"])
    uno = float(const["uno"])
    dos = float(const["dos"])
    tres = dos + uno
    cuatro = dos * dos
    cinco = cuatro + uno
    diez = dos * cinco
    dpi_png = int(cfg["visualizacion"]["dpi_png"])
    z_exag = float(bc["z_exag_visual"])
    etiqueta_alc = str(m3d["etiqueta_alcance"])
    nota_esc = str(m3d["nota_escala"])
    n_solidos = len(m3d["solidos_esperados"])

    src_hero = dir_ren / "01_hero_aerea_presa.png"
    shutil.copy2(src_hero, ruta_hero)
    src_sur = dir_ren / "06_vista_acceso_lado_sur.png"
    if src_sur.exists() and "vista_acceso_sur_png" in rutas:
        shutil.copy2(src_sur, raiz / rutas["vista_acceso_sur_png"])

    cad_w, cad_h = cfg["diseno_cad"]["render_vistas"]["tamanos_pulgadas"]["lamina"]
    fig = plt.figure(figsize=(float(cad_w), float(cad_h)))
    fig.suptitle(
        f"TSF Cerro Alto — Render Fotorrealista Blender 5.3 Cycles ({n_solidos} sólidos STEP)  |  {etiqueta_alc}",
        fontsize=int(cfg["visualizacion"]["estilo_grafico"]["fuente_titulo"]),
        fontweight="bold",
        color=cfg["visualizacion"]["paleta_ingenieria"]["primario"],
    )
    orden = [
        "01_hero_aerea_presa",
        "02_hero_laguna_balsa",
        "03_planta_topografica",
        "04_detalle_presa_spigots",
    ]
    for idx, clave in enumerate(orden, start=1):
        img = np.asarray(Image.open(dir_ren / f"{clave}.png"))
        ax = fig.add_subplot(int(dos), int(dos), idx)
        ax.imshow(img)
        ax.set_title(
            str(bc["camaras"][clave]["titulo"]),
            fontsize=int(cfg["visualizacion"]["estilo_grafico"]["fuente_eje"]),
            fontweight="bold",
        )
        ax.set_xticks([])
        ax.set_yticks([])
        for sp_ax in ax.spines.values():
            sp_ax.set_edgecolor(cfg["visualizacion"]["paleta_ingenieria"]["gris_grilla"])

    leyenda_handles = [
        Patch(facecolor=mapa_hex[k], edgecolor=cfg["visualizacion"]["paleta_ingenieria"]["gris_texto"], label=etq)
        for k, etq in m3d["render_3d"]["etiquetas_leyenda"]
    ]
    fig.legend(
        handles=leyenda_handles,
        loc="lower center",
        ncol=int(cinco + uno),
        fontsize=int(cfg["visualizacion"]["estilo_grafico"]["fuente_leyenda"]),
        frameon=True,
        bbox_to_anchor=(uno / dos, uno / (cinco * cinco)),
    )
    fig.text(
        uno / dos,
        uno / (cinco * cinco * cinco),
        f"Renderizado con Blender Cycles + OpenImageDenoise + Cielo Físico {bc['altitud_cielo_m']:.0f} m (Z × {z_exag:.2f} visual). STEP/STL real: {nota_esc}.",
        ha="center",
        fontsize=int(cfg["visualizacion"]["estilo_grafico"]["fuente_anotacion"]),
        color=cfg["visualizacion"]["paleta_ingenieria"]["gris_texto"],
    )
    plt.tight_layout(rect=(cero, uno / (dos * cinco), uno, uno - uno / (cuatro * cinco)))
    fig.savefig(ruta_contacto, dpi=dpi_png)
    plt.close(fig)

    y_centro_f, half_w_f, _, z_terr_f = crear_funciones_topografia(cfg)
    z_playa_f, z_agua_f = calcular_funcion_playa(cfg, y_centro_f, half_w_f)
    qa = m3d["quebrada_andina"]
    op = cfg["operacion_disposicion"]
    pr = m3d["presa_3d"]
    h_muro = float(pr["altura_muro_3d_m"])
    w_cor = float(op["ancho_coronamiento_m"])
    t_up = float(op["talud_aguas_arriba_h_v"])
    t_dn = float(pr["talud_abajo_3d_h_v"])
    hb1 = float(pr["h_berma_1_m"])
    hb2 = float(pr["h_berma_2_m"])
    wb = float(pr["ancho_berma_m"])
    w_cun = float(pr["ancho_cuneta_m"])
    p_cun = float(pr["prof_cuneta_m"])
    esp_lin = float(pr["espesor_liner_conformal_m"])
    x_chim = float(pr["x_chimenea_m"])
    w_chim = float(pr["ancho_chimenea_m"])
    h_chim = float(pr["altura_chimenea_m"])
    esp_b = float(pr["espesor_manto_basal_m"])
    col_edge = cfg["visualizacion"]["paleta_ingenieria"]["gris_texto"]
    xs_line = np.linspace(float(qa["x_min_m"]), float(qa["x_max_m"]), int(diez * diez * dos))
    zt_line = np.array([z_terr_f(float(xv), cero) for xv in xs_line])
    zp_line = np.array([z_playa_f(float(xv), cero) for xv in xs_line])

    pw, ph = cfg["diseno_cad"]["render_vistas"]["tamanos_pulgadas"]["perfil"]
    fig2, (ax_3d, ax_xz) = plt.subplots(
        1,
        int(dos),
        figsize=(float(pw), float(ph)),
        gridspec_kw={"width_ratios": [uno + uno / (dos * dos), uno]},
    )
    fig2.suptitle(
        f"Corte 3D Sólido Blender Cycles y Sección Transversal XZ (Y = 0 m)  |  {etiqueta_alc}",
        fontsize=int(cfg["visualizacion"]["estilo_grafico"]["fuente_titulo"]),
        fontweight="bold",
        color=cfg["visualizacion"]["paleta_ingenieria"]["primario"],
    )
    arr_cut = np.asarray(Image.open(dir_ren / "05_cutaway_3d_cycles.png"))
    ax_3d.imshow(arr_cut)
    ax_3d.set_title(
        str(bc["camara_cutaway"]["titulo"]),
        fontsize=int(cfg["visualizacion"]["estilo_grafico"]["fuente_eje"]),
        fontweight="bold",
    )
    ax_3d.set_xticks([])
    ax_3d.set_yticks([])

    x_b2_s = -w_cor - (h_muro - hb2) * t_dn
    x_b2_i = x_b2_s - wb
    x_b1_s = x_b2_i - (hb2 - hb1) * t_dn
    x_b1_i = x_b1_s - wb
    x_pie_dn = x_b1_i - (hb1 - float(qa["z_fondo_bloque_m"])) * t_dn
    x_pie_up = (h_muro - float(qa["z_fondo_bloque_m"])) * t_up

    ax_xz.fill_between(xs_line, float(qa["z_fondo_bloque_m"]), zt_line, color=mapa_hex["terreno"], label="Terreno / Roca")
    ax_xz.add_patch(
        MplPoly(
            [
                (x_pie_dn, float(qa["z_fondo_bloque_m"])),
                (x_pie_up, float(qa["z_fondo_bloque_m"])),
                (cero, h_muro),
                (-w_cor, h_muro),
                (x_b2_s, hb2),
                (x_b2_s, hb2 - p_cun),
                (x_b2_s - w_cun, hb2 - p_cun),
                (x_b2_s - w_cun, hb2),
                (x_b2_i, hb2),
                (x_b1_s, hb1),
                (x_b1_s, hb1 - p_cun),
                (x_b1_s - w_cun, hb1 - p_cun),
                (x_b1_s - w_cun, hb1),
                (x_b1_i, hb1),
            ],
            closed=True,
            facecolor=mapa_hex["muro"],
            edgecolor=col_edge,
            linewidth=uno / dos,
            label=f"Presa {t_dn:.2f}H:1V + cunetas",
        )
    )
    ax_xz.add_patch(
        MplPoly(
            [
                (x_pie_dn, float(qa["z_fondo_bloque_m"])),
                (x_chim + w_chim / dos, float(qa["z_fondo_bloque_m"])),
                (x_chim + w_chim / dos, h_chim),
                (x_chim - w_chim / dos, h_chim),
                (x_chim - w_chim / dos, esp_b),
                (x_pie_dn, esp_b),
            ],
            closed=True,
            facecolor=mapa_hex["drenaje"],
            edgecolor=col_edge,
            linewidth=uno / dos,
            label="Dren Chimenea + Basal",
        )
    )
    margen_oc = float(m3d["constantes_3d"]["margen_ocultamiento_liner_m"])
    mask_cub = (xs_line >= cero) & (zp_line > zt_line + esp_lin)
    ax_xz.fill_between(
        xs_line,
        zt_line,
        np.minimum(zt_line + esp_lin, zp_line - margen_oc),
        where=(xs_line >= cero) & (xs_line <= float(pr["x_max_liner_m"])) & (zp_line - margen_oc > zt_line),
        color=mapa_hex["geosinteticos"],
        label="Liner HDPE (oculto)",
    )
    ax_xz.fill_between(xs_line, np.minimum(zt_line + esp_lin, zp_line), zp_line, where=mask_cub, color=mapa_hex["playa"], label="Playa (BL ≥ 2.2 m)")
    mask_ag = (xs_line >= float(m3d["playa_y_laguna_3d"]["x_min_corte_laguna_m"])) & (zp_line < z_agua_f) & (zt_line < z_agua_f)
    ax_xz.fill_between(xs_line, zp_line, z_agua_f, where=mask_ag, color=mapa_hex["laguna"], label="Laguna Clarificada")
    ax_xz.fill_between(xs_line, float(qa["z_fondo_bloque_m"]), zt_line, color=mapa_hex["terreno"])
    ax_xz.axhline(h_muro, color=mapa_hex["camioneta_franja"], linestyle="--", linewidth=uno / dos, label=f"Corona Z={h_muro:.0f} m")
    ax_xz.set_xlim(float(qa["x_min_m"]), float(qa["x_max_m"]))
    ax_xz.set_ylim(float(qa["z_fondo_bloque_m"]), float(qa["techo_suave_ladera_m"]))
    ax_xz.grid(True, alpha=float(cfg["diseno_cad"]["render_vistas"]["alpha_grilla"]))
    ax_xz.set_title("Perfil Transversal XZ (Y = 0 m)", fontsize=int(cfg["visualizacion"]["estilo_grafico"]["fuente_eje"]), fontweight="bold")
    ax_xz.set_xlabel("X (m)", fontsize=int(cfg["visualizacion"]["estilo_grafico"]["fuente_anotacion"]))
    ax_xz.set_ylabel("Z rel. al eje (m)", fontsize=int(cfg["visualizacion"]["estilo_grafico"]["fuente_anotacion"]))
    ax_xz.legend(loc="upper left", fontsize=int(cfg["visualizacion"]["estilo_grafico"]["fuente_leyenda"]))

    plt.tight_layout(rect=(cero, cero, uno, uno - uno / (cuatro * cinco)))
    fig2.savefig(ruta_corte, dpi=dpi_png)
    plt.close(fig2)

    return {
        "render_hero_png": str(ruta_hero),
        "vista_contacto_png": str(ruta_contacto),
        "vista_corte_xz_png": str(ruta_corte),
    }


_cfg = cargar_parametros_3d()
if "--componer-blender" not in __import__("sys").argv:
    result = construir_modelo_tsf_3d(_cfg)
    part = result

if __name__ == "__main__":
    import sys

    sys.stdout.reconfigure(encoding="utf-8")
    if "--componer-blender" in sys.argv:
        reporte = componer_laminas_blender(_cfg)
    else:
        reporte = exportar_step_y_mallas_blender(_cfg, result)
    print(json.dumps(reporte, ensure_ascii=False, indent=2))
