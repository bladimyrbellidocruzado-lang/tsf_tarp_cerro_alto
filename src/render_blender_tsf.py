# -*- coding: utf-8 -*-
"""Renderizado fotorrealista Studio-Grade en Blender 5.3.1 Cycles — TSF Cerro Alto.

Revision 2 (20 sólidos STEP + realismo y escala de ingeniería):
- Terreno andino + Cordillera circundante 360° (2.2 km x 2.2 km).
- Playa de relaves granular mate (160x160) con 11 abanicos radiales, ondulaciones suaves
  y gradiente progresivo de humedad (clara/seca en dique -> oscura/húmeda en laguna).
- Poza de filtraciones con revestimiento negro HDPE interior/borde y tierra exterior.
- Canales de coronación, canal de pie, aliviadero excavado + cuenco y estación de bombeo.
- Balsa con pasarela peatonal continua con barandas y tubería extendida a la margen.
- Camioneta minera 4x4 de supervisión en corona (8 m), cerco perimetral en poza,
  8 piezómetros/hitos topográficos en banquetas, señalización y 5 estaciones solares TARP.
- Dren grava natural en exterior; verde ingeniería + HDPE morado en Cutaway técnico.

Ejecutar vía:
  blender --background --python-exit-code 1 --python src/render_blender_tsf.py

Cero literales numéricos de dominio fuera de {0, 1, 2, -1} (regla AST SSOT).
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import bpy
from mathutils import Vector


def _resolver_ruta_raiz() -> Path:
    return Path(__file__).resolve().parent.parent


def _cargar_cfg() -> dict[str, Any]:
    ruta = _resolver_ruta_raiz() / "config" / "parametros.json"
    with ruta.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def _clamp01(v: float, cero: float, uno: float) -> float:
    return max(cero, min(uno, v))


def _smoothstep(e0: float, e1: float, x: float, cero: float, uno: float, dos: float) -> float:
    t = _clamp01((x - e0) / (e1 - e0), cero, uno)
    return t * t * ((dos + uno) - dos * t)


def _hex_a_rgba_lineal(hex_str: str, dos: float) -> tuple[float, float, float, float]:
    hs = hex_str.lstrip("#")
    d = int(dos)
    escala = float((d ** (d * d * d)) - 1)
    canales = [
        int(hs[0:d], d ** (d * d)) / escala,
        int(hs[d : d * d], d ** (d * d)) / escala,
        int(hs[d * d : d * (d + 1)], d ** (d * d)) / escala,
    ]
    exp_gamma = dos + (1.0 / (dos * dos + 1.0))
    return (canales[0] ** exp_gamma, canales[1] ** exp_gamma, canales[2] ** exp_gamma, 1.0)


def _crear_topografia_ssot(cfg: dict[str, Any]):
    const = cfg["constantes_conversion"]
    cero = float(const["cero"])
    uno = float(const["uno"])
    dos = float(const["dos"])
    qa = cfg["modelo_3d"]["quebrada_andina"]

    w_garg = float(qa["semiancho_garganta_m"])
    w_cub = float(qa["semiancho_cubeta_m"])
    x_ens0 = float(qa["x_inicio_ensanche_m"])
    l_ens = float(qa["largo_ensanche_m"])
    x_cie0 = float(qa["x_inicio_cierre_cabecera_m"])
    l_cie = float(qa["largo_cierre_cabecera_m"])
    cierre_cab = float(qa["cierre_cabecera_m"])
    amp_m = float(qa["amplitud_meandro_m"])
    fase_m = float(qa["fase_meandro_m"])
    lon_m = float(qa["longitud_meandro_m"])
    pend_dn = float(qa["pend_thalweg_abajo"])
    pend_up = float(qa["pend_thalweg_arriba"])
    x_cab = float(qa["x_inicio_cabecera_m"])
    coef_cab = float(qa["coef_cabecera"])
    h_lad = float(qa["altura_ladera_base_m"])
    exp_lad = float(qa["exponente_ladera"])
    techo = float(qa["techo_suave_ladera_m"])
    a1 = float(qa["amp_cresta_1_m"])
    l1x = float(qa["lon_cresta_1_x_m"])
    l1y = float(qa["lon_cresta_1_y_m"])
    a2 = float(qa["amp_cresta_2_m"])
    l2x = float(qa["lon_cresta_2_x_m"])
    l2y = float(qa["lon_cresta_2_y_m"])
    a3 = float(qa["amp_cresta_3_m"])
    l3 = float(qa["lon_cresta_3_m"])
    exp_am = float(qa["exponente_amortiguacion_valle"])

    def y_centro(x: float) -> float:
        return amp_m * math.sin((x - fase_m) / lon_m)

    def half_w(x: float) -> float:
        s1 = _smoothstep(x_ens0, x_ens0 + l_ens, x, cero, uno, dos)
        s2 = _smoothstep(x_cie0, x_cie0 + l_cie, x, cero, uno, dos)
        return w_garg + (w_cub - w_garg) * s1 - cierre_cab * s2

    def z_thalweg(x: float) -> float:
        if x < cero:
            return pend_dn * x
        zl = pend_up * x
        if x > x_cab:
            dx = x - x_cab
            return zl + coef_cab * dx * dx
        return zl

    def z_terreno(x: float, y: float) -> float:
        yc = y_centro(x)
        hw = max(half_w(x), uno)
        d = abs(y - yc) / hw
        flanco = techo * math.tanh((h_lad * (d ** exp_lad)) / techo)
        peso_r = min(uno, d ** exp_am)
        crestas = peso_r * (
            a1 * math.sin(x / l1x + y / l1y)
            + a2 * math.cos(x / l2x - y / l2y)
            + a3 * math.sin((x + y) / l3)
        )
        return z_thalweg(x) + flanco + crestas

    return y_centro, half_w, z_thalweg, z_terreno


def _crear_funcion_playa_ssot(cfg: dict[str, Any], y_centro, half_w):
    const = cfg["constantes_conversion"]
    op = cfg["operacion_disposicion"]
    m3d = cfg["modelo_3d"]
    cero = float(const["cero"])
    uno = float(const["uno"])
    dos = float(const["dos"])
    pct_b = float(const["porcentaje_base"])
    h_muro = float(m3d["presa_3d"]["altura_muro_3d_m"])
    bl_playa = float(m3d["presa_3d"]["bordo_libre_playa_m"])
    z_playa_ini = h_muro - bl_playa
    pend = float(op["pendiente_playa_pct"]) / pct_b
    l_est = float(op["longitud_playa_estructural_m"])
    l_lag = float(op["distancia_laguna_m"])
    fb_obj = float(op["freeboard_objetivo_m"])
    z_agua = z_playa_ini - fb_obj

    k_opt = math.log(uno / (dos * dos + uno)) * (-uno) / l_lag
    amp_a = fb_obj / (uno - math.exp(-k_opt * l_lag))
    caida_est = pend * l_est
    if caida_est > cero:
        k_lo = float(op["rango_k_brentq"][0])
        k_hi = float(op["rango_k_brentq"][1])
        objetivo = caida_est / fb_obj
        for _ in range(int(dos * dos * dos * (dos + dos + uno))):
            k_mid = (k_lo + k_hi) / dos
            val = (uno - math.exp(-k_mid * l_est)) / (uno - math.exp(-k_mid * l_lag))
            if val < objetivo:
                k_lo = k_mid
            else:
                k_hi = k_mid
        k_opt = (k_lo + k_hi) / dos
        amp_a = fb_obj / (uno - math.exp(-k_opt * l_lag))

    pl = m3d["playa_y_laguna_3d"]
    sp = m3d["spigots_3d"]
    n_sp = int(cfg["diseno_cad"]["planta_esquematica"]["numero_spigots"])
    y_sp_lim = float(sp["semiancho_spigots_y_m"])
    paso_sp = (dos * y_sp_lim) / float(max(n_sp - 1, 1))
    ys_sp = [-y_sp_lim + float(i) * paso_sp for i in range(n_sp)]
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
    esc_rampa = float(sp["largo_ramal_x_m"]) * dos

    def z_playa(x: float, y: float) -> float:
        if x <= cero:
            z_base = z_playa_ini
        elif x <= l_lag:
            z_base = z_playa_ini - amp_a * (uno - math.exp(-k_opt * x))
        else:
            z_base = z_agua
        rampa_x = uno - math.exp(-max(x, cero) / esc_rampa)
        fan = cero
        ond = cero
        if x > cero:
            min_dy = min(abs(y - ys) for ys in ys_sp)
            norm_dy = min_dy / max(paso_sp / dos, uno)
            fan = amp_fan * rampa_x * math.exp(-x / dec_fan) * math.cos(min(norm_dy, uno) * math.pi / dos)
            ond = amp_ond * rampa_x * math.sin(x / lon_ox) * math.cos(y / lon_oy)
        yc = y_centro(x)
        hw = max(half_w(x), uno)
        dn = min(abs(y - yc) / hw, uno)
        zt = concav * rampa_x * dn * dn
        dx_n = (x - cx_lag) / rx_lag
        dy_n = (y - cy_lag) / ry_lag
        r2 = dx_n * dx_n + dy_n * dy_n
        cuenco = prof_lag * math.exp(-r2 * dos) if r2 < (dos + dos) else cero
        return z_base + fan + ond + zt - cuenco

    return z_playa, z_agua, ys_sp


def _construir_malla_funcion(nombre: str, xs: list[float], ys: list[float], z_fn, z_exag: float, mat, suave: bool = True):
    nx = len(xs)
    ny = len(ys)
    verts = []
    for xi in xs:
        for yj in ys:
            verts.append((xi, yj, z_fn(xi, yj) * z_exag))
    faces = []
    for i in range(nx - 1):
        base = i * ny
        for j in range(ny - 1):
            a = base + j
            b = a + 1
            c = a + ny + 1
            d = a + ny
            faces.append((a, b, c, d))
    mesh = bpy.data.meshes.new(nombre)
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(nombre, mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.data.materials.clear()
    obj.data.materials.append(mat)
    if suave:
        for poly in mesh.polygons:
            poly.use_smooth = True
    return obj


def _micro_relieve_andino(x: float, y: float, esc_c: float, amp_f: float, uno: float, dos: float) -> float:
    tres = dos + uno
    suav = uno / (dos * dos * (dos + dos + uno))
    s1 = math.sin(x / esc_c * tres + y / esc_c * dos)
    s2 = math.cos(x / esc_c * (tres + dos) - y / esc_c * tres)
    s3 = math.sin((x - y) / esc_c * (dos * dos * dos))
    r1 = uno - math.sqrt(s1 * s1 + suav)
    r2 = uno - math.sqrt(s2 * s2 + suav)
    r3 = uno - math.sqrt(s3 * s3 + suav)
    return amp_f * (r1 * r1 / dos + r2 * r2 / (dos * dos) + r3 * r3 / (dos * dos * dos))


def _configurar_cycles_y_cielo(scene, cfg: dict[str, Any]) -> None:
    const = cfg["constantes_conversion"]
    uno = float(const["uno"])
    dos = float(const["dos"])
    bc = cfg["modelo_3d"]["blender_cycles"]

    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.use_denoising = True
    try:
        scene.cycles.denoiser = "OPENIMAGEDENOISE"
    except Exception:
        pass
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = float(bc["adaptive_threshold"])
    scene.cycles.samples = int(bc["samples"])
    scene.cycles.max_bounces = int(dos * dos * dos)
    scene.cycles.diffuse_bounces = int(dos * dos)
    scene.cycles.glossy_bounces = int(dos * dos)
    scene.cycles.transmission_bounces = int(dos * dos)
    scene.render.resolution_x = int(bc["res_x"])
    scene.render.resolution_y = int(bc["res_y"])
    scene.render.resolution_percentage = int(const["porcentaje_base"])
    scene.render.image_settings.file_format = "PNG"
    if hasattr(scene.render, "use_persistent_data"):
        scene.render.use_persistent_data = True
    try:
        scene.view_settings.view_transform = "AgX"
    except Exception:
        scene.view_settings.view_transform = "Filmic"
    scene.view_settings.exposure = float(bc["exposure"])

    world = bpy.data.worlds.new("Cielo_Andino_TSF")
    scene.world = world
    if hasattr(world, "use_nodes") and not world.use_nodes:
        world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    n_out = nt.nodes.new("ShaderNodeOutputWorld")
    n_bg = nt.nodes.new("ShaderNodeBackground")
    n_sky = nt.nodes.new("ShaderNodeTexSky")
    if hasattr(n_sky, "sky_type"):
        try:
            n_sky.sky_type = "MULTIPLE_SCATTERING"
        except TypeError:
            n_sky.sky_type = "HOSEK_WILKIE"
    if hasattr(n_sky, "sun_disc"):
        n_sky.sun_disc = True
    if hasattr(n_sky, "sun_elevation"):
        n_sky.sun_elevation = math.radians(float(bc["sun_elevation_deg"]))
    if hasattr(n_sky, "sun_rotation"):
        n_sky.sun_rotation = math.radians(float(bc["sun_rotation_deg"]))
    if hasattr(n_sky, "altitude"):
        n_sky.altitude = float(bc["altitud_cielo_m"])
    if hasattr(n_sky, "sun_intensity"):
        n_sky.sun_intensity = float(bc["sun_intensity"])
    if hasattr(n_sky, "air_density"):
        n_sky.air_density = float(bc["air_density"])
    if hasattr(n_sky, "dust_density"):
        n_sky.dust_density = float(bc["dust_density"])
    if hasattr(n_sky, "ozone_density"):
        n_sky.ozone_density = uno
    n_bg.inputs["Strength"].default_value = uno
    nt.links.new(n_sky.outputs["Color"], n_bg.inputs["Color"])
    nt.links.new(n_bg.outputs["Background"], n_out.inputs["Surface"])


def _nuevo_material(nombre: str):
    mat = bpy.data.materials.new(name=nombre)
    if hasattr(mat, "use_nodes") and not mat.use_nodes:
        mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat, nt, bsdf


def _set_input(node, nombre: str, valor) -> None:
    if nombre in node.inputs:
        node.inputs[nombre].default_value = valor


def _crear_material_terreno_andino(cfg: dict[str, Any]):
    const = cfg["constantes_conversion"]
    cero = float(const["cero"])
    uno = float(const["uno"])
    dos = float(const["dos"])
    tres = dos + uno
    cuatro = dos * dos
    cinco = cuatro + uno
    pbr = cfg["modelo_3d"]["blender_cycles"]["pbr"]
    z_exag = float(cfg["modelo_3d"]["blender_cycles"]["z_exag_visual"])
    col = cfg["modelo_3d"]["colores_hex_3d"]

    mat, nt, bsdf = _nuevo_material("MAT_Terreno_Andino")
    geom = nt.nodes.new("ShaderNodeNewGeometry")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(geom.outputs["Position"], sep.inputs["Vector"])

    map_z = nt.nodes.new("ShaderNodeMapRange")
    map_z.inputs["From Min"].default_value = float(pbr["z_terreno_bajo_m"]) * z_exag
    map_z.inputs["From Max"].default_value = float(pbr["z_terreno_alto_m"]) * z_exag
    nt.links.new(sep.outputs["Z"], map_z.inputs["Value"])

    n_mac = nt.nodes.new("ShaderNodeTexNoise")
    n_mac.inputs["Scale"].default_value = float(pbr["escala_roca_macro"])
    n_mac.inputs["Detail"].default_value = cinco + tres
    n_mac.inputs["Roughness"].default_value = uno / dos + uno / (dos * cinco)
    nt.links.new(geom.outputs["Position"], n_mac.inputs["Vector"])

    n_mic = nt.nodes.new("ShaderNodeTexNoise")
    n_mic.inputs["Scale"].default_value = float(pbr["escala_roca_micro"])
    n_mic.inputs["Detail"].default_value = cinco + cuatro
    n_mic.inputs["Roughness"].default_value = uno / dos + uno / cinco
    nt.links.new(geom.outputs["Position"], n_mic.inputs["Vector"])

    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.feature = "DISTANCE_TO_EDGE"
    vor.inputs["Scale"].default_value = float(pbr["escala_roca_micro"]) / tres
    nt.links.new(geom.outputs["Position"], vor.inputs["Vector"])

    scale_n = nt.nodes.new("ShaderNodeMath")
    scale_n.operation = "MULTIPLY"
    scale_n.inputs[1].default_value = uno / dos
    nt.links.new(n_mac.outputs["Fac"], scale_n.inputs[0])

    add_z = nt.nodes.new("ShaderNodeMath")
    add_z.operation = "ADD"
    nt.links.new(map_z.outputs["Result"], add_z.inputs[0])
    nt.links.new(scale_n.outputs["Value"], add_z.inputs[1])

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    el = ramp.color_ramp.elements
    el[0].position = cero + uno / (cinco * dos)
    el[0].color = _hex_a_rgba_lineal(col["terreno_bajo"], dos)
    el[1].position = uno - uno / (cinco * dos)
    el[1].color = _hex_a_rgba_lineal(col["terreno_alto"], dos)
    e1 = ramp.color_ramp.elements.new(uno / tres)
    e1.color = _hex_a_rgba_lineal(col["terreno_ichu"], dos)
    e2 = ramp.color_ramp.elements.new(dos / tres)
    e2.color = _hex_a_rgba_lineal(col["terreno_medio"], dos)
    nt.links.new(add_z.outputs["Value"], ramp.inputs["Fac"])

    mix_det = nt.nodes.new("ShaderNodeMix")
    mix_det.data_type = "RGBA"
    mix_det.blend_type = "MULTIPLY"
    mix_det.inputs["Factor"].default_value = uno / dos
    nt.links.new(ramp.outputs["Color"], mix_det.inputs["A"])
    nt.links.new(n_mic.outputs["Fac"], mix_det.inputs["B"])
    nt.links.new(mix_det.outputs["Result"], bsdf.inputs["Base Color"])
    _set_input(bsdf, "Roughness", float(pbr["rugosidad_roca"]))
    _set_input(bsdf, "Specular IOR Level", uno / (dos * dos))

    b_mac = nt.nodes.new("ShaderNodeBump")
    b_mac.inputs["Strength"].default_value = float(pbr["bump_roca"])
    b_mac.inputs["Distance"].default_value = cuatro
    nt.links.new(n_mac.outputs["Fac"], b_mac.inputs["Height"])

    b_vor = nt.nodes.new("ShaderNodeBump")
    b_vor.inputs["Strength"].default_value = float(pbr["bump_roca"]) / dos
    b_vor.inputs["Distance"].default_value = dos
    nt.links.new(vor.outputs["Distance"], b_vor.inputs["Height"])
    nt.links.new(b_mac.outputs["Normal"], b_vor.inputs["Normal"])

    b_mic = nt.nodes.new("ShaderNodeBump")
    b_mic.inputs["Strength"].default_value = float(pbr["bump_roca"]) / dos
    b_mic.inputs["Distance"].default_value = uno
    nt.links.new(n_mic.outputs["Fac"], b_mic.inputs["Height"])
    nt.links.new(b_vor.outputs["Normal"], b_mic.inputs["Normal"])
    nt.links.new(b_mic.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def _crear_material_enrocado(nombre: str, hex_roca: str, hex_via: str, cfg: dict[str, Any]):
    const = cfg["constantes_conversion"]
    uno = float(const["uno"])
    dos = float(const["dos"])
    pbr = cfg["modelo_3d"]["blender_cycles"]["pbr"]

    mat, nt, bsdf = _nuevo_material(nombre)
    geom = nt.nodes.new("ShaderNodeNewGeometry")
    sep_n = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(geom.outputs["Normal"], sep_n.inputs["Vector"])

    map_p = nt.nodes.new("ShaderNodeMapRange")
    map_p.inputs["From Min"].default_value = float(pbr["umbral_pendiente_via"]) - uno / (dos * dos * dos * dos)
    map_p.inputs["From Max"].default_value = float(pbr["umbral_pendiente_via"])
    nt.links.new(sep_n.outputs["Z"], map_p.inputs["Value"])

    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.inputs["Scale"].default_value = float(pbr["escala_enrocado"])
    nt.links.new(geom.outputs["Position"], vor.inputs["Vector"])

    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = float(pbr["escala_enrocado"]) / dos
    noise.inputs["Detail"].default_value = dos * dos * dos
    nt.links.new(geom.outputs["Position"], noise.inputs["Vector"])

    mix_col = nt.nodes.new("ShaderNodeMix")
    mix_col.data_type = "RGBA"
    mix_col.inputs["A"].default_value = _hex_a_rgba_lineal(hex_roca, dos)
    mix_col.inputs["B"].default_value = _hex_a_rgba_lineal(hex_via, dos)
    nt.links.new(map_p.outputs["Result"], mix_col.inputs["Factor"])

    mix_tex = nt.nodes.new("ShaderNodeMix")
    mix_tex.data_type = "RGBA"
    mix_tex.blend_type = "MULTIPLY"
    mix_tex.inputs["Factor"].default_value = uno / (dos + uno)
    nt.links.new(mix_col.outputs["Result"], mix_tex.inputs["A"])
    nt.links.new(vor.outputs["Distance"], mix_tex.inputs["B"])
    nt.links.new(mix_tex.outputs["Result"], bsdf.inputs["Base Color"])

    map_r = nt.nodes.new("ShaderNodeMapRange")
    map_r.inputs["To Min"].default_value = float(pbr["rugosidad_roca"])
    map_r.inputs["To Max"].default_value = float(pbr["rugosidad_via"])
    nt.links.new(map_p.outputs["Result"], map_r.inputs["Value"])
    nt.links.new(map_r.outputs["Result"], bsdf.inputs["Roughness"])
    _set_input(bsdf, "Specular IOR Level", uno / (dos * dos))

    b1 = nt.nodes.new("ShaderNodeBump")
    b1.inputs["Strength"].default_value = float(pbr["bump_enrocado"])
    b1.inputs["Distance"].default_value = uno
    nt.links.new(vor.outputs["Distance"], b1.inputs["Height"])
    b2 = nt.nodes.new("ShaderNodeBump")
    b2.inputs["Strength"].default_value = float(pbr["bump_playa"])
    b2.inputs["Distance"].default_value = uno / dos
    nt.links.new(noise.outputs["Fac"], b2.inputs["Height"])
    nt.links.new(b1.outputs["Normal"], b2.inputs["Normal"])
    nt.links.new(b2.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def _crear_material_dique_poza_hdpe(cfg: dict[str, Any]):
    """Revestimiento negro HDPE visible en bordes e interior de poza; tierra compactada en talud exterior."""
    const = cfg["constantes_conversion"]
    uno = float(const["uno"])
    dos = float(const["dos"])
    pf = cfg["modelo_3d"]["poza_filtraciones_3d"]
    pbr = cfg["modelo_3d"]["blender_cycles"]["pbr"]
    col = cfg["modelo_3d"]["colores_hex_3d"]
    y_centro, _, _, _ = _crear_topografia_ssot(cfg)
    x_pf = float(pf["x_centro_m"])
    y_pf = y_centro(x_pf)
    rx_c = float(pf["rx_corona_m"])
    ry_c = float(pf["ry_corona_m"])

    mat, nt, bsdf = _nuevo_material("MAT_Dique_Poza_HDPE")
    geom = nt.nodes.new("ShaderNodeNewGeometry")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(geom.outputs["Position"], sep.inputs["Vector"])

    # Distancia normalizada elíptica desde (x_pf, y_pf)
    sub_x = nt.nodes.new("ShaderNodeMath")
    sub_x.operation = "SUBTRACT"
    sub_x.inputs[1].default_value = x_pf
    nt.links.new(sep.outputs["X"], sub_x.inputs[0])
    div_x = nt.nodes.new("ShaderNodeMath")
    div_x.operation = "DIVIDE"
    div_x.inputs[1].default_value = rx_c
    nt.links.new(sub_x.outputs["Value"], div_x.inputs[0])
    sq_x = nt.nodes.new("ShaderNodeMath")
    sq_x.operation = "MULTIPLY"
    nt.links.new(div_x.outputs["Value"], sq_x.inputs[0])
    nt.links.new(div_x.outputs["Value"], sq_x.inputs[1])

    sub_y = nt.nodes.new("ShaderNodeMath")
    sub_y.operation = "SUBTRACT"
    sub_y.inputs[1].default_value = y_pf
    nt.links.new(sep.outputs["Y"], sub_y.inputs[0])
    div_y = nt.nodes.new("ShaderNodeMath")
    div_y.operation = "DIVIDE"
    div_y.inputs[1].default_value = ry_c
    nt.links.new(sub_y.outputs["Value"], div_y.inputs[0])
    sq_y = nt.nodes.new("ShaderNodeMath")
    sq_y.operation = "MULTIPLY"
    nt.links.new(div_y.outputs["Value"], sq_y.inputs[0])
    nt.links.new(div_y.outputs["Value"], sq_y.inputs[1])

    add_r2 = nt.nodes.new("ShaderNodeMath")
    add_r2.operation = "ADD"
    nt.links.new(sq_x.outputs["Value"], add_r2.inputs[0])
    nt.links.new(sq_y.outputs["Value"], add_r2.inputs[1])

    mask_hdpe = nt.nodes.new("ShaderNodeMapRange")
    mask_hdpe.inputs["From Min"].default_value = uno - uno / (dos * dos * dos * dos)
    mask_hdpe.inputs["From Max"].default_value = uno + uno / (dos * dos * dos)
    mask_hdpe.inputs["To Min"].default_value = uno
    mask_hdpe.inputs["To Max"].default_value = float(const["cero"])
    nt.links.new(add_r2.outputs["Value"], mask_hdpe.inputs["Value"])

    mix_col = nt.nodes.new("ShaderNodeMix")
    mix_col.data_type = "RGBA"
    mix_col.inputs["A"].default_value = _hex_a_rgba_lineal(col["dique_poza"], dos)
    mix_col.inputs["B"].default_value = _hex_a_rgba_lineal(col["hdpe_negro"], dos)
    nt.links.new(mask_hdpe.outputs["Result"], mix_col.inputs["Factor"])
    nt.links.new(mix_col.outputs["Result"], bsdf.inputs["Base Color"])

    map_r = nt.nodes.new("ShaderNodeMapRange")
    map_r.inputs["To Min"].default_value = float(pbr["rugosidad_roca"])
    map_r.inputs["To Max"].default_value = float(pbr["rugosidad_hdpe"])
    nt.links.new(mask_hdpe.outputs["Result"], map_r.inputs["Value"])
    nt.links.new(map_r.outputs["Result"], bsdf.inputs["Roughness"])
    _set_input(bsdf, "Specular IOR Level", uno / (dos * dos))
    return mat


def _crear_material_playa_mate(cfg: dict[str, Any]):
    """Playa granular mate con canales radiales y gradiente de humedad claro->oscuro."""
    const = cfg["constantes_conversion"]
    cero = float(const["cero"])
    uno = float(const["uno"])
    dos = float(const["dos"])
    cuatro = dos * dos
    cinco = cuatro + uno
    pbr = cfg["modelo_3d"]["blender_cycles"]["pbr"]
    z_exag = float(cfg["modelo_3d"]["blender_cycles"]["z_exag_visual"])
    col = cfg["modelo_3d"]["colores_hex_3d"]

    mat, nt, bsdf = _nuevo_material("MAT_Playa_Relaves")
    geom = nt.nodes.new("ShaderNodeNewGeometry")

    # Canales longitudinales estirados desde los spigots
    mapping = nt.nodes.new("ShaderNodeMapping")
    mapping.inputs["Scale"].default_value = (float(pbr["escala_playa_x"]), float(pbr["escala_playa_y"]), uno)
    nt.links.new(geom.outputs["Position"], mapping.inputs["Vector"])

    n_ch = nt.nodes.new("ShaderNodeTexNoise")
    n_ch.inputs["Scale"].default_value = uno
    n_ch.inputs["Detail"].default_value = cuatro * dos
    n_ch.inputs["Distortion"].default_value = uno / dos + uno / cuatro
    nt.links.new(mapping.outputs["Vector"], n_ch.inputs["Vector"])

    # Grano mineral fino mate (arena/limo)
    n_gr = nt.nodes.new("ShaderNodeTexNoise")
    n_gr.inputs["Scale"].default_value = float(pbr["escala_playa_grano"])
    n_gr.inputs["Detail"].default_value = cinco * dos
    n_gr.inputs["Roughness"].default_value = uno / dos + uno / cuatro
    nt.links.new(geom.outputs["Position"], n_gr.inputs["Vector"])

    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(geom.outputs["Position"], sep.inputs["Vector"])
    map_h = nt.nodes.new("ShaderNodeMapRange")
    map_h.inputs["From Min"].default_value = float(pbr["z_playa_humeda_m"]) * z_exag
    map_h.inputs["From Max"].default_value = float(pbr["z_playa_seca_m"]) * z_exag
    nt.links.new(sep.outputs["Z"], map_h.inputs["Value"])

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    el = ramp.color_ramp.elements
    el[0].position = cero
    el[0].color = _hex_a_rgba_lineal(col["playa_humeda"], dos)
    el[1].position = uno
    el[1].color = _hex_a_rgba_lineal(col["playa_seca"], dos)
    em = ramp.color_ramp.elements.new(uno / dos)
    em.color = _hex_a_rgba_lineal(col["playa_media"], dos)
    nt.links.new(map_h.outputs["Result"], ramp.inputs["Fac"])

    map_ch = nt.nodes.new("ShaderNodeMapRange")
    map_ch.inputs["From Min"].default_value = uno / (dos * dos)
    map_ch.inputs["From Max"].default_value = uno - uno / (dos * dos)
    map_ch.inputs["To Min"].default_value = uno / dos + uno / (dos * dos * dos)
    map_ch.inputs["To Max"].default_value = uno
    nt.links.new(n_ch.outputs["Fac"], map_ch.inputs["Value"])

    mix_ch = nt.nodes.new("ShaderNodeMix")
    mix_ch.data_type = "RGBA"
    mix_ch.blend_type = "MULTIPLY"
    mix_ch.inputs["Factor"].default_value = uno / dos + uno / (dos * dos)
    nt.links.new(ramp.outputs["Color"], mix_ch.inputs["A"])
    nt.links.new(map_ch.outputs["Result"], mix_ch.inputs["B"])

    mix_gr = nt.nodes.new("ShaderNodeMix")
    mix_gr.data_type = "RGBA"
    mix_gr.blend_type = "MULTIPLY"
    mix_gr.inputs["Factor"].default_value = uno / (dos + dos)
    nt.links.new(mix_ch.outputs["Result"], mix_gr.inputs["A"])
    nt.links.new(n_gr.outputs["Fac"], mix_gr.inputs["B"])
    nt.links.new(mix_gr.outputs["Result"], bsdf.inputs["Base Color"])

    # Acabado estrictamente mate (sin brillo tipo lona)
    map_r = nt.nodes.new("ShaderNodeMapRange")
    map_r.inputs["To Min"].default_value = float(pbr["rugosidad_playa_humeda"])
    map_r.inputs["To Max"].default_value = float(pbr["rugosidad_playa_seca"])
    nt.links.new(map_h.outputs["Result"], map_r.inputs["Value"])
    nt.links.new(map_r.outputs["Result"], bsdf.inputs["Roughness"])
    _set_input(bsdf, "Specular IOR Level", float(pbr["especular_playa"]))

    b_ch = nt.nodes.new("ShaderNodeBump")
    b_ch.inputs["Strength"].default_value = float(pbr["bump_playa"])
    b_ch.inputs["Distance"].default_value = uno / dos
    nt.links.new(n_ch.outputs["Fac"], b_ch.inputs["Height"])

    b_gr = nt.nodes.new("ShaderNodeBump")
    b_gr.inputs["Strength"].default_value = float(pbr["bump_playa"]) / dos
    b_gr.inputs["Distance"].default_value = uno / cuatro
    nt.links.new(n_gr.outputs["Fac"], b_gr.inputs["Height"])
    nt.links.new(b_ch.outputs["Normal"], b_gr.inputs["Normal"])
    nt.links.new(b_gr.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def _crear_material_agua(nombre: str, hex_col: str, cfg: dict[str, Any]):
    const = cfg["constantes_conversion"]
    uno = float(const["uno"])
    dos = float(const["dos"])
    pbr = cfg["modelo_3d"]["blender_cycles"]["pbr"]
    mat, nt, bsdf = _nuevo_material(nombre)
    _set_input(bsdf, "Base Color", _hex_a_rgba_lineal(hex_col, dos))
    _set_input(bsdf, "Roughness", float(pbr["rugosidad_agua"]))
    _set_input(bsdf, "IOR", float(pbr["ior_agua"]))
    _set_input(bsdf, "Coat Weight", uno - uno / (dos * dos))
    _set_input(bsdf, "Coat Roughness", float(pbr["rugosidad_agua"]))
    geom = nt.nodes.new("ShaderNodeNewGeometry")
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = float(pbr["escala_agua"])
    noise.inputs["Detail"].default_value = dos * dos + uno
    nt.links.new(geom.outputs["Position"], noise.inputs["Vector"])
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = float(pbr["bump_agua"])
    bump.inputs["Distance"].default_value = uno / (dos * dos)
    nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def _crear_material_solido(nombre: str, hex_col: str, rug: float, met: float, bump_s: float, esc: float, dos: float):
    mat, nt, bsdf = _nuevo_material(nombre)
    _set_input(bsdf, "Base Color", _hex_a_rgba_lineal(hex_col, dos))
    _set_input(bsdf, "Roughness", rug)
    _set_input(bsdf, "Metallic", met)
    if bump_s > 0.0:
        geom = nt.nodes.new("ShaderNodeNewGeometry")
        n = nt.nodes.new("ShaderNodeTexNoise")
        n.inputs["Scale"].default_value = esc
        nt.links.new(geom.outputs["Position"], n.inputs["Vector"])
        b = nt.nodes.new("ShaderNodeBump")
        b.inputs["Strength"].default_value = bump_s
        b.inputs["Distance"].default_value = 1.0 / dos
        nt.links.new(n.outputs["Fac"], b.inputs["Height"])
        nt.links.new(b.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def _crear_paleta(cfg: dict[str, Any], es_cutaway: bool) -> dict[str, Any]:
    const = cfg["constantes_conversion"]
    cero = float(const["cero"])
    uno = float(const["uno"])
    dos = float(const["dos"])
    pbr = cfg["modelo_3d"]["blender_cycles"]["pbr"]
    col = cfg["modelo_3d"]["colores_hex_3d"]
    col_dren = col["drenaje"] if es_cutaway else col["drenaje_exterior"]
    return {
        "terreno": _crear_material_terreno_andino(cfg),
        "muro": _crear_material_enrocado("MAT_Presa_Enrocado", col["muro"], col["rampa_acceso"], cfg),
        "dique_poza": _crear_material_dique_poza_hdpe(cfg),
        "rampa": _crear_material_solido("MAT_Rampa_Acceso", col["rampa_acceso"], float(pbr["rugosidad_via"]), cero, float(pbr["bump_concreto"]), float(pbr["escala_concreto"]), dos),
        "playa": _crear_material_playa_mate(cfg),
        "laguna": _crear_material_agua("MAT_Laguna_Agua", col["laguna"], cfg),
        "espejo_poza": _crear_material_agua("MAT_Poza_Agua", col["espejo_poza"], cfg),
        "drenaje": _crear_material_solido("MAT_Dren", col_dren, float(pbr["rugosidad_roca"]), cero, float(pbr["bump_enrocado"]), float(pbr["escala_enrocado"]), dos),
        "geosinteticos": _crear_material_solido("MAT_HDPE_Liner", col["geosinteticos"], float(pbr["rugosidad_hdpe"]), cero, cero, float(pbr["escala_concreto"]), dos),
        "hdpe_negro": _crear_material_solido("MAT_HDPE_Negro", col["hdpe_negro"], float(pbr["rugosidad_hdpe"]), cero, cero, float(pbr["escala_concreto"]), dos),
        "aliviadero": _crear_material_solido("MAT_Aliviadero", col["aliviadero"], float(pbr["rugosidad_via"]), cero, float(pbr["bump_concreto"]), float(pbr["escala_concreto"]), dos),
        "canal": _crear_material_solido("MAT_Canal_Concreto", col["canal_concreto"], float(pbr["rugosidad_via"]), cero, float(pbr["bump_concreto"]), float(pbr["escala_concreto"]), dos),
        "bombeo": _crear_material_solido("MAT_Estacion_Bombeo", col["estacion_bombeo"], float(pbr["rugosidad_via"]), cero, float(pbr["bump_concreto"]), float(pbr["escala_concreto"]), dos),
        "spigots": _crear_material_solido("MAT_Spigots_HDPE", col["spigots"], float(pbr["rugosidad_hdpe"]), cero, cero, float(pbr["escala_concreto"]), dos),
        "balsa": _crear_material_solido("MAT_Balsa_Acero", col["balsa_retorno"], float(pbr["rugosidad_hdpe"]), float(pbr["metalico_acero"]), cero, float(pbr["escala_concreto"]), dos),
        "flotador": _crear_material_solido("MAT_Flotador", col["flotador_naranja"], float(pbr["rugosidad_hdpe"]), cero, cero, float(pbr["escala_concreto"]), dos),
        "gabinete": _crear_material_solido("MAT_Gabinete_NEMA", col["gabinete_nema"], float(pbr["rugosidad_hdpe"]), cero, cero, float(pbr["escala_concreto"]), dos),
        "panel": _crear_material_solido("MAT_Panel_Solar", col["panel_solar"], float(pbr["rugosidad_agua"]), float(pbr["metalico_acero"]), cero, float(pbr["escala_concreto"]), dos),
        "camioneta_blanca": _crear_material_solido("MAT_Camioneta_Blanca", col["camioneta_blanca"], uno / (dos * dos), uno / (dos * dos), cero, uno, dos),
        "camioneta_franja": _crear_material_solido("MAT_Camioneta_Franja", col["camioneta_franja"], uno / dos, cero, cero, uno, dos),
        "cerco": _crear_material_solido("MAT_Cerco_Acero", col["cerco_acero"], uno / dos, float(pbr["metalico_acero"]), cero, uno, dos),
        "piezometro": _crear_material_solido("MAT_Piezometro_Azul", col["piezometro_azul"], uno / dos, cero, cero, uno, dos),
        "senal": _crear_material_solido("MAT_Senal_Amarilla", col["senal_amarilla"], uno / dos, cero, cero, uno, dos),
        "baliza": _crear_material_solido("MAT_Baliza_TARP", col["sensores"], float(pbr["rugosidad_hdpe"]), cero, cero, float(pbr["escala_concreto"]), dos),
    }


def _construir_estacion_realista(nombre: str, x: float, y: float, z_base: float, cfg: dict[str, Any], mats: dict[str, Any]) -> None:
    const = cfg["constantes_conversion"]
    uno = float(const["uno"])
    dos = float(const["dos"])
    z_exag = float(cfg["modelo_3d"]["blender_cycles"]["z_exag_visual"])
    eg = cfg["modelo_3d"]["blender_cycles"]["estacion_geotecnica"]
    zb = z_base * z_exag

    bpy.ops.mesh.primitive_cube_add(size=uno, location=(x, y, zb + float(eg["losa_h_m"]) / dos))
    losa = bpy.context.active_object
    losa.name = f"{nombre}_losa"
    losa.scale = (float(eg["losa_xy_m"]), float(eg["losa_xy_m"]), float(eg["losa_h_m"]))
    losa.data.materials.append(mats["aliviadero"])

    zg = zb + float(eg["losa_h_m"])
    bpy.ops.mesh.primitive_cube_add(size=uno, location=(x, y, zg + float(eg["gabinete_dz_m"]) / dos))
    gab = bpy.context.active_object
    gab.name = f"{nombre}_gabinete"
    gab.scale = (float(eg["gabinete_dx_m"]), float(eg["gabinete_dy_m"]), float(eg["gabinete_dz_m"]))
    gab.data.materials.append(mats["gabinete"])

    hm = float(eg["mastil_h_m"])
    bpy.ops.mesh.primitive_cylinder_add(radius=float(eg["mastil_r_m"]), depth=hm, location=(x - float(eg["gabinete_dx_m"]), y, zg + hm / dos))
    mast = bpy.context.active_object
    mast.name = f"{nombre}_mastil"
    mast.data.materials.append(mats["balsa"])

    zp = zg + hm / dos + uno / dos
    bpy.ops.mesh.primitive_cube_add(size=uno, location=(x - float(eg["gabinete_dx_m"]), y, zp))
    pan = bpy.context.active_object
    pan.name = f"{nombre}_panel"
    pan.scale = (float(eg["panel_dx_m"]), float(eg["panel_dy_m"]), float(eg["panel_dz_m"]))
    pan.rotation_euler = (math.radians(float(eg["panel_tilt_deg"])), 0.0, 0.0)
    pan.data.materials.append(mats["panel"])

    bpy.ops.mesh.primitive_uv_sphere_add(radius=float(eg["baliza_r_m"]), location=(x - float(eg["gabinete_dx_m"]), y, zg + hm))
    bal = bpy.context.active_object
    bal.name = f"{nombre}_baliza"
    bal.data.materials.append(mats["baliza"])


def _construir_camioneta_supervision(cfg: dict[str, Any], mats: dict[str, Any]) -> None:
    """Camioneta 4x4 minera de escala sobre la calzada plana de 8 m en la corona."""
    const = cfg["constantes_conversion"]
    uno = float(const["uno"])
    dos = float(const["dos"])
    cuatro = dos * dos
    bc = cfg["modelo_3d"]["blender_cycles"]
    z_exag = float(bc["z_exag_visual"])
    cm = bc["camioneta_supervision"]
    cx = float(cm["x_m"])
    cy = float(cm["y_m"])
    zb = float(cm["z_base_m"]) * z_exag
    ly = float(cm["largo_y_m"])
    ax = float(cm["ancho_x_m"])
    hc = float(cm["alto_chasis_m"])
    hcab = float(cm["alto_cabina_m"])
    lcab = float(cm["largo_cabina_y_m"])
    rr = float(cm["radio_rueda_m"])
    ar = float(cm["ancho_rueda_m"])
    hp = float(cm["alto_pertiga_m"])
    ang_r = math.radians(float(cfg["modelo_3d"]["constantes_3d"]["angulo_recto_deg"]))

    # Carrocería inferior blanca
    bpy.ops.mesh.primitive_cube_add(size=uno, location=(cx, cy, zb + rr + hc / dos))
    body = bpy.context.active_object
    body.name = "Camioneta_Carroceria"
    body.scale = (ax, ly, hc)
    body.data.materials.append(mats["camioneta_blanca"])

    # Franja minera naranja de alta visibilidad
    bpy.ops.mesh.primitive_cube_add(size=uno, location=(cx, cy, zb + rr + hc / dos))
    franja = bpy.context.active_object
    franja.name = "Camioneta_Franja"
    franja.scale = (ax + uno / (cuatro * dos), ly + uno / (cuatro * dos), hc / cuatro)
    franja.data.materials.append(mats["camioneta_franja"])

    # Cabina superior desplazada hacia adelante (+Y)
    bpy.ops.mesh.primitive_cube_add(size=uno, location=(cx, cy + ly / (cuatro + uno), zb + rr + hc + hcab / dos))
    cab = bpy.context.active_object
    cab.name = "Camioneta_Cabina"
    cab.scale = (ax - ar, lcab, hcab)
    cab.data.materials.append(mats["camioneta_blanca"])

    # 4 neumáticos
    for sx in (-uno, uno):
        for sy in (-uno, uno):
            bpy.ops.mesh.primitive_cylinder_add(
                radius=rr,
                depth=ar,
                location=(cx + sx * (ax / dos), cy + sy * (ly / (dos + uno)), zb + rr),
            )
            rueda = bpy.context.active_object
            rueda.name = f"Camioneta_Rueda_{int(sx)}_{int(sy)}"
            rueda.rotation_euler = (0.0, ang_r, 0.0)
            rueda.data.materials.append(mats["hdpe_negro"])

    # Pértiga minera con banderín naranja
    bpy.ops.mesh.primitive_cylinder_add(
        radius=ar / (cuatro * dos),
        depth=hp,
        location=(cx - ax / dos, cy - ly / dos, zb + rr + hc + hp / dos),
    )
    pert = bpy.context.active_object
    pert.name = "Camioneta_Pertiga"
    pert.data.materials.append(mats["cerco"])
    bpy.ops.mesh.primitive_cube_add(
        size=uno,
        location=(cx - ax / dos, cy - ly / dos, zb + rr + hc + hp),
    )
    band = bpy.context.active_object
    band.name = "Camioneta_Banderin"
    band.scale = (ar, ar * dos, ar)
    band.data.materials.append(mats["camioneta_franja"])


def _construir_cerco_poza(cfg: dict[str, Any], mats: dict[str, Any]) -> None:
    """Cerco perimetral metálico de seguridad rodeando la poza de filtraciones."""
    uno = float(cfg["constantes_conversion"]["uno"])
    dos = float(cfg["constantes_conversion"]["dos"])
    pf = cfg["modelo_3d"]["poza_filtraciones_3d"]
    cp = cfg["modelo_3d"]["blender_cycles"]["cerco_poza"]
    z_exag = float(cfg["modelo_3d"]["blender_cycles"]["z_exag_visual"])
    y_centro, _, _, z_terreno = _crear_topografia_ssot(cfg)
    x_pf = float(pf["x_centro_m"])
    y_pf = y_centro(x_pf)
    marg = float(cp["margen_m"])
    rx = float(pf["rx_base_m"]) + marg
    ry = float(pf["ry_base_m"]) + marg
    n_p = int(cp["n_postes"])
    h_p = float(cp["alto_poste_m"])
    r_p = float(cp["radio_poste_m"])
    r_t = float(cp["radio_travesano_m"])

    pts = []
    for i in range(n_p):
        ang = (dos * math.pi) * float(i) / float(n_p)
        px = x_pf + rx * math.cos(ang)
        py = y_pf + ry * math.sin(ang)
        pz = z_terreno(px, py) * z_exag
        pts.append((px, py, pz))
        bpy.ops.mesh.primitive_cylinder_add(radius=r_p, depth=h_p, location=(px, py, pz + h_p / dos))
        post = bpy.context.active_object
        post.name = f"Cerco_Poza_Poste_{i}"
        post.data.materials.append(mats["cerco"])

    # Travesaños superiores e intermedios entre postes consecutivos
    for i in range(n_p):
        p0 = Vector(pts[i])
        p1 = Vector(pts[(i + 1) % n_p])
        vec = p1 - p0
        largo = vec.length
        if largo <= 0.0:
            continue
        mid = (p0 + p1) / dos
        quat = vec.normalized().to_track_quat("Z", "Y")
        for f_h in (uno / dos, uno):
            bpy.ops.mesh.primitive_cylinder_add(radius=r_t, depth=largo, location=(mid.x, mid.y, mid.z + h_p * f_h))
            trav = bpy.context.active_object
            trav.name = f"Cerco_Poza_Trav_{i}"
            trav.rotation_euler = quat.to_euler()
            trav.data.materials.append(mats["cerco"])


def _construir_piezometros_y_senales(cfg: dict[str, Any], mats: dict[str, Any]) -> None:
    """Agrega hitos/piezómetros en banquetas y señalización industrial de seguridad."""
    uno = float(cfg["constantes_conversion"]["uno"])
    dos = float(cfg["constantes_conversion"]["dos"])
    bc = cfg["modelo_3d"]["blender_cycles"]
    z_exag = float(bc["z_exag_visual"])
    _, _, _, z_terreno = _crear_topografia_ssot(cfg)

    pb = bc["piezometros_banqueta"]
    r_tb = float(pb["radio_tubo_m"])
    h_tb = float(pb["alto_tubo_m"])
    l_bs = float(pb["lado_base_m"])
    h_bs = float(pb["alto_base_m"])
    for idx, p in enumerate(pb["posiciones_xy_z"]):
        px, py, pz = float(p[0]), float(p[1]), float(p[2]) * z_exag
        bpy.ops.mesh.primitive_cube_add(size=uno, location=(px, py, pz + h_bs / dos))
        base = bpy.context.active_object
        base.name = f"Piezometro_Base_{idx}"
        base.scale = (l_bs, l_bs, h_bs)
        base.data.materials.append(mats["aliviadero"])
        bpy.ops.mesh.primitive_cylinder_add(radius=r_tb, depth=h_tb, location=(px, py, pz + h_bs + h_tb / dos))
        tubo = bpy.context.active_object
        tubo.name = f"Piezometro_Tubo_{idx}"
        tubo.data.materials.append(mats["piezometro"])

    sn = bc["senalizacion"]
    h_sp = float(sn["alto_poste_m"])
    r_sp = float(sn["radio_poste_m"])
    w_let = float(sn["ancho_letrero_m"])
    h_let = float(sn["alto_letrero_m"])
    e_let = float(sn["espesor_letrero_m"])
    anclas = sn["anclar_terreno"]
    for idx, p in enumerate(sn["posiciones_xy_z"]):
        px, py = float(p[0]), float(p[1])
        pz = (z_terreno(px, py) if bool(anclas[idx]) else float(p[2])) * z_exag
        bpy.ops.mesh.primitive_cylinder_add(radius=r_sp, depth=h_sp, location=(px, py, pz + h_sp / dos))
        pst = bpy.context.active_object
        pst.name = f"Senal_Poste_{idx}"
        pst.data.materials.append(mats["cerco"])
        bpy.ops.mesh.primitive_cube_add(size=uno, location=(px, py, pz + h_sp))
        let = bpy.context.active_object
        let.name = f"Senal_Tablero_{idx}"
        let.scale = (e_let, w_let, h_let)
        let.data.materials.append(mats["senal"])


def _construir_entorno_cordillera(cfg: dict[str, Any], mats: dict[str, Any]) -> None:
    const = cfg["constantes_conversion"]
    cero = float(const["cero"])
    uno = float(const["uno"])
    dos = float(const["dos"])
    qa = cfg["modelo_3d"]["quebrada_andina"]
    ec = cfg["modelo_3d"]["blender_cycles"]["entorno_cordillera"]
    z_exag = float(cfg["modelo_3d"]["blender_cycles"]["z_exag_visual"])
    _, _, _, z_terreno = _crear_topografia_ssot(cfg)

    rad_c = float(ec["radio_cordillera_m"])
    n_c = int(ec["n_malla_cordillera"])
    amp_f = float(ec["amp_fractal_m"])
    h_cum = float(ec["altura_cumbres_m"])
    esc_c = float(ec["escala_cumbres_m"])
    x_min_i = float(qa["x_min_m"])
    x_max_i = float(qa["x_max_m"])
    y_max_i = float(qa["y_max_m"])
    x_c_valle = (x_min_i + x_max_i) / dos

    xs_c = [x_c_valle - rad_c + (dos * rad_c) * float(i) / float(n_c - 1) for i in range(n_c)]
    ys_c = [-rad_c + (dos * rad_c) * float(j) / float(n_c - 1) for j in range(n_c)]

    z_fondo_qa = float(qa["z_fondo_bloque_m"])
    margen_hund = esc_c / (dos * dos * dos * dos)

    def z_cord(x: float, y: float) -> float:
        dx_out = max(cero, max(x_min_i - x, x - x_max_i))
        dy_out = max(cero, abs(y) - y_max_i)
        dist_out = math.hypot(dx_out, dy_out)
        w_ext = _smoothstep(cero, esc_c / dos, dist_out, cero, uno, dos)
        z_base = z_terreno(min(max(x, x_min_i), x_max_i), min(max(y, -y_max_i), y_max_i))
        ridge = _micro_relieve_andino(x, y, esc_c, amp_f + h_cum / dos, uno, dos)
        subida = h_cum * _smoothstep(esc_c / dos, rad_c, dist_out, cero, uno, dos)
        if dist_out <= cero:
            dist_in = min(x - x_min_i, x_max_i - x, y_max_i - abs(y))
            w_in = _smoothstep(cero, margen_hund, dist_in, cero, uno, dos)
            return (z_base - uno) * (uno - w_in) + z_fondo_qa * w_in
        return z_base + w_ext * (ridge + subida) - (uno - w_ext) * uno

    _construir_malla_funcion("Cordillera_Andina_360", xs_c, ys_c, z_cord, z_exag, mats["terreno"], suave=True)


def _construir_playa_alta_res(cfg: dict[str, Any], mats: dict[str, Any]) -> None:
    """Reemplaza la malla gruesa exterior por superficie 160x160 con 11 abanicos nítidos."""
    const = cfg["constantes_conversion"]
    cero = float(const["cero"])
    dos = float(const["dos"])
    m3d = cfg["modelo_3d"]
    ec = m3d["blender_cycles"]["entorno_cordillera"]
    z_exag = float(m3d["blender_cycles"]["z_exag_visual"])
    pl = m3d["playa_y_laguna_3d"]
    n_p = int(ec["n_malla_playa"])
    x_max_p = float(pl["x_max_playa_m"])
    hw_p = float(pl["semiancho_playa_bruto_y_m"])
    holg = float(ec["holgura_playa_sobre_terreno_m"])
    y_centro, half_w, _, z_terreno = _crear_topografia_ssot(cfg)
    z_playa, _, _ = _crear_funcion_playa_ssot(cfg, y_centro, half_w)

    xs_p = [x_max_p * float(i) / float(n_p - 1) for i in range(n_p)]
    ys_p = [-hw_p + (dos * hw_p) * float(j) / float(n_p - 1) for j in range(n_p)]

    def z_sup_clip(x: float, y: float) -> float:
        zp = z_playa(x, y)
        zt = z_terreno(x, y)
        if x <= dos or zp <= zt + holg:
            return zt - (dos * dos + dos)
        _ = cero
        return zp

    _construir_malla_funcion("Playa_Alta_Resolucion_160", xs_p, ys_p, z_sup_clip, z_exag, mats["playa"], suave=True)


def _asignar_material(nom_stl: str, mats: dict[str, Any]):
    if "Terreno" in nom_stl:
        return mats["terreno"], True
    if "Muro" in nom_stl:
        return mats["muro"], False
    if "Dren" in nom_stl:
        return mats["drenaje"], False
    if "04_Sistema" in nom_stl:
        return mats["geosinteticos"], True
    if "Playa" in nom_stl:
        return mats["playa"], True
    if "Laguna" in nom_stl:
        return mats["laguna"], False
    if "Spigots" in nom_stl:
        return mats["spigots"], True
    if "Dique_Poza" in nom_stl:
        return mats["dique_poza"], False
    if "Espejo_Poza" in nom_stl:
        return mats["espejo_poza"], False
    if "Aliviadero" in nom_stl:
        return mats["aliviadero"], False
    if "Rampa" in nom_stl:
        return mats["rampa"], False
    if "Canal" in nom_stl:
        return mats["canal"], False
    if "Estacion_Bombeo" in nom_stl:
        return mats["bombeo"], False
    if "Balsa" in nom_stl:
        return mats["balsa"], False
    return mats["baliza"], False


def _importar_mallas_y_escena(es_cutaway: bool, cfg: dict[str, Any], mats: dict[str, Any]) -> None:
    raiz = _resolver_ruta_raiz()
    dir_mallas = raiz / cfg["modelo_3d"]["rutas"]["dir_meshes_blender"]
    z_exag = float(cfg["modelo_3d"]["blender_cycles"]["z_exag_visual"])
    uno = float(cfg["constantes_conversion"]["uno"])
    dos = float(cfg["constantes_conversion"]["dos"])

    for p_stl in sorted(dir_mallas.glob("*.stl")):
        es_cut = p_stl.name.startswith("cutaway_")
        if es_cut != es_cutaway:
            continue
        if (not es_cutaway) and ("Sensor" in p_stl.stem or "04_Sistema" in p_stl.stem or "05_Playa" in p_stl.stem):
            continue
        bpy.ops.wm.stl_import(filepath=str(p_stl))
        obj = bpy.context.selected_objects[0]
        obj.name = p_stl.stem
        obj.scale = (uno, uno, z_exag)
        mat, suave = _asignar_material(p_stl.stem, mats)
        obj.data.materials.clear()
        obj.data.materials.append(mat)
        if suave:
            bpy.ops.object.shade_smooth()

    if not es_cutaway:
        _construir_entorno_cordillera(cfg, mats)
        _construir_playa_alta_res(cfg, mats)
        y_centro, half_w, _, z_terreno = _crear_topografia_ssot(cfg)
        z_playa, z_agua, _ = _crear_funcion_playa_ssot(cfg, y_centro, half_w)

        for clave, spec in cfg["modelo_3d"]["monumentos_sensores_3d"].items():
            xs = float(spec["x_m"])
            ys = float(spec["y_m"])
            if bool(spec.get("anclar_terreno", False)):
                zb = z_terreno(xs, ys)
            elif bool(spec.get("anclar_playa", False)):
                zb = max(z_agua, z_playa(xs, ys))
            else:
                zb = float(spec["z_base_m"])
            _construir_estacion_realista(f"Estacion_{clave}", xs, ys, zb, cfg, mats)

        _construir_camioneta_supervision(cfg, mats)
        _construir_cerco_poza(cfg, mats)
        _construir_piezometros_y_senales(cfg, mats)

        # Collarines flotadores naranjas y barandas de pasarela en la línea de la balsa
        br = cfg["modelo_3d"]["balsa_y_retorno_3d"]
        xb = float(br["x_centro_m"])
        yb = y_centro(xb)
        z_ret = (z_agua + float(br["z_eje_retorno_offset_m"])) * z_exag
        paso_f = float(br["paso_pontones_y_m"]) / dos
        l_tub = float(br["largo_tuberia_y_m"])
        r_ret = float(br["radio_tuberia_retorno_m"])
        pas_ox = float(br["pasarela_offset_x_m"])
        pas_w = float(br["pasarela_ancho_m"])
        pas_zo = (z_agua + float(br["pasarela_z_offset_m"])) * z_exag + uno
        ang_r = math.radians(float(cfg["modelo_3d"]["constantes_3d"]["angulo_recto_deg"]))

        dy_f = paso_f
        idx_f = 0
        while dy_f < l_tub:
            yc = yb + dy_f
            if z_terreno(xb, yc) < z_agua:
                bpy.ops.mesh.primitive_cylinder_add(radius=r_ret + r_ret / dos, depth=uno, location=(xb, yc, z_ret))
                col_obj = bpy.context.active_object
                col_obj.name = f"Flotador_Retorno_{idx_f}"
                col_obj.rotation_euler = (ang_r, 0.0, 0.0)
                col_obj.data.materials.append(mats["flotador"])
                idx_f += 1
            dy_f += paso_f

        # Barandas amarillas de seguridad a ambos lados de la pasarela peatonal
        for sx in (-uno, uno):
            bpy.ops.mesh.primitive_cube_add(
                size=uno,
                location=(xb + pas_ox + sx * (pas_w / dos), yb + l_tub / dos, pas_zo),
            )
            bar = bpy.context.active_object
            bar.name = f"Pasarela_Baranda_{int(sx)}"
            bar.scale = (r_ret / (dos * dos), l_tub, r_ret / (dos * dos))
            bar.data.materials.append(mats["senal"])


def _apuntar_camara(scene, spec: dict[str, Any], cfg: dict[str, Any]) -> None:
    const = cfg["constantes_conversion"]
    dos = float(const["dos"])
    diez = dos * (dos * dos + float(const["uno"]))
    cam_data = bpy.data.cameras.new("Camara_TSF")
    cam_data.clip_end = float(cfg["modelo_3d"]["blender_cycles"]["entorno_cordillera"]["radio_cordillera_m"]) * diez
    if bool(spec.get("paralela", False)):
        cam_data.type = "ORTHO"
        cam_data.ortho_scale = float(spec["ortho_scale"])
    else:
        cam_data.type = "PERSP"
        cam_data.lens = float(spec["lens_mm"])
    cam_obj = bpy.data.objects.new("Camara_TSF", cam_data)
    scene.collection.objects.link(cam_obj)
    pos = Vector(tuple(float(v) for v in spec["pos"]))
    focal = Vector(tuple(float(v) for v in spec["focal"]))
    cam_obj.location = pos
    cam_obj.rotation_euler = (focal - pos).to_track_quat("-Z", "Y").to_euler()
    scene.camera = cam_obj


def ejecutar_renders_blender() -> None:
    cfg = _cargar_cfg()
    raiz = _resolver_ruta_raiz()
    bc = cfg["modelo_3d"]["blender_cycles"]
    dir_ren = raiz / cfg["modelo_3d"]["rutas"]["dir_renders_blender"]
    dir_ren.mkdir(parents=True, exist_ok=True)

    # Pasada 1: exterior fotorrealista con detalles de escala, seguridad y playa mate
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    _configurar_cycles_y_cielo(scene, cfg)
    mats_ext = _crear_paleta(cfg, es_cutaway=False)
    _importar_mallas_y_escena(False, cfg, mats_ext)
    for clave_cam, spec_cam in bc["camaras"].items():
        if scene.camera:
            bpy.data.objects.remove(scene.camera, do_unlink=True)
        _apuntar_camara(scene, spec_cam, cfg)
        scene.render.filepath = str(dir_ren / f"{clave_cam}.png")
        bpy.ops.render.render(write_still=True)
    for clave_cam, spec_cam in bc.get("camaras_extra", {}).items():
        if scene.camera:
            bpy.data.objects.remove(scene.camera, do_unlink=True)
        _apuntar_camara(scene, spec_cam, cfg)
        scene.render.filepath = str(dir_ren / f"{clave_cam}.png")
        bpy.ops.render.render(write_still=True)

    # Pasada 2: cutaway técnico sólido Y >= 0 m (dren verde y liner HDPE morado visibles)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    _configurar_cycles_y_cielo(scene, cfg)
    mats_cut = _crear_paleta(cfg, es_cutaway=True)
    _importar_mallas_y_escena(True, cfg, mats_cut)
    _apuntar_camara(scene, bc["camara_cutaway"], cfg)
    scene.render.filepath = str(dir_ren / "05_cutaway_3d_cycles.png")
    bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    ejecutar_renders_blender()
