# -*- coding: utf-8 -*-
"""Exportador PDF reproducible (Markdown -> HTML autocontenido base64 -> Chromium/Edge headless -> QA PNG)."""

from __future__ import annotations

import base64
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import pymupdf as fitz
import markdown

RUTA_RAIZ = Path(__file__).resolve().parent.parent
RUTA_SRC = RUTA_RAIZ / "src"
if str(RUTA_SRC) not in sys.path:
    sys.path.insert(0, str(RUTA_SRC))

from pipeline_tarp import cargar_parametros, configurar_consola_utf8  # noqa: E402


def _embeber_imagenes_base64(html_str: str, dir_base_md: Path) -> str:
    """Reemplaza src local de <img> por data URI base64 para renderizado 100% autocontenido."""
    patron = re.compile(r'(<img\s+[^>]*src=")([^"]+)(")')

    def _reemplazar(match: re.Match[str]) -> str:
        prefijo, src_rel, sufijo = match.groups()
        if src_rel.startswith("data:") or src_rel.startswith("http"):
            return match.group(0)
        ruta_img = (dir_base_md / src_rel).resolve()
        if not ruta_img.exists():
            return match.group(0)
        ext = ruta_img.suffix.lower().lstrip(".")
        mime = "image/png" if ext == "png" else f"image/{ext}"
        b64 = base64.b64encode(ruta_img.read_bytes()).decode("ascii")
        return f"{prefijo}data:{mime};base64,{b64}{sufijo}"

    return patron.sub(_reemplazar, html_str)


def _encontrar_navegador_headless(cfg: dict[str, Any]) -> Path:
    """Ubica Chrome o Edge local configurado en config/parametros.json."""
    for ruta_txt in cfg["formato_informe_pdf"]["rutas_navegador_headless"]:
        ruta = Path(ruta_txt)
        if ruta.exists():
            return ruta
    raise FileNotFoundError("No se encontró ejecutable de Chrome ni Edge para exportar PDF headless.")


def capturar_dashboard_html(cfg: dict[str, Any]) -> Path:
    """Toma una captura real PNG del dashboard HTML autocontenido vía navegador headless."""
    fmt = cfg["formato_informe_pdf"]
    ruta_dash_html = RUTA_RAIZ / cfg["rutas_relativas"]["dashboard_html"]
    ruta_captura = RUTA_RAIZ / fmt["ruta_captura_dashboard"]
    ruta_captura.parent.mkdir(parents=True, exist_ok=True)
    navegador = _encontrar_navegador_headless(cfg)

    cmd = [
        str(navegador),
        "--headless=new",
        "--disable-gpu",
        "--no-first-run",
        "--no-default-browser-check",
        f"--window-size={fmt['ventana_captura_dashboard']}",
        f"--screenshot={str(ruta_captura.resolve())}",
        ruta_dash_html.resolve().as_uri(),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0 or not ruta_captura.exists():
        raise RuntimeError(
            f"Fallo captura de dashboard con {navegador.name} (code={proc.returncode}): {proc.stderr}"
        )
    print(f"Captura dashboard   : {ruta_captura}")
    return ruta_captura


def exportar_pdf_final() -> dict[str, Any]:
    """Convierte informe_final_cerro_alto.md -> HTML autocontenido -> PDF + PNGs QA por página."""
    configurar_consola_utf8()
    cfg = cargar_parametros()
    fmt = cfg["formato_informe_pdf"]
    capturar_dashboard_html(cfg)

    ruta_md = RUTA_RAIZ / fmt["ruta_informe_final"]
    ruta_css = RUTA_RAIZ / fmt["ruta_css_pdf"]
    ruta_html = RUTA_RAIZ / fmt["ruta_html_pdf"]
    ruta_pdf = RUTA_RAIZ / fmt["ruta_pdf_final"]
    dir_qa = RUTA_RAIZ / fmt["carpeta_qa_pdf"]

    texto_md = ruta_md.read_text(encoding="utf-8")
    css_txt = ruta_css.read_text(encoding="utf-8")

    cuerpo_html = markdown.markdown(
        texto_md,
        extensions=["tables", "fenced_code", "sane_lists", "md_in_html"],
    )
    cuerpo_html = _embeber_imagenes_base64(cuerpo_html, ruta_md.parent)

    html_completo = f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<title>{cfg['proyecto']['nombre']} — {cfg['proyecto']['autor_sistema']}</title>
<style>
{css_txt}
</style>
</head>
<body>
{cuerpo_html}
</body>
</html>
"""
    ruta_html.parent.mkdir(parents=True, exist_ok=True)
    ruta_html.write_text(html_completo, encoding="utf-8")

    navegador = _encontrar_navegador_headless(cfg)
    ruta_pdf.parent.mkdir(parents=True, exist_ok=True)
    if ruta_pdf.exists():
        ruta_pdf.unlink()

    url_html = ruta_html.resolve().as_uri()
    cmd = [
        str(navegador),
        "--headless=new",
        "--disable-gpu",
        "--no-first-run",
        "--no-default-browser-check",
        "--no-pdf-header-footer",
        f"--print-to-pdf={str(ruta_pdf.resolve())}",
        url_html,
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0 or not ruta_pdf.exists():
        raise RuntimeError(
            f"Fallo exportación PDF con {navegador.name} (code={proc.returncode}): {proc.stderr}"
        )

    # Limpiar PNGs previos y renderizar cada página del PDF para QA visual
    dir_qa.mkdir(parents=True, exist_ok=True)
    for png_ant in dir_qa.glob("page_*.png"):
        png_ant.unlink()

    escala = float(fmt["escala_render_qa"])
    mat = fitz.Matrix(escala, escala)
    rutas_qa: list[str] = []
    with fitz.open(ruta_pdf) as doc_pdf:
        n_paginas = int(doc_pdf.page_count)
        for idx, pagina in enumerate(doc_pdf, start=1):
            pix = pagina.get_pixmap(matrix=mat, alpha=False)
            ruta_p = dir_qa / f"page_{idx:02d}.png"
            pix.save(ruta_p)
            rutas_qa.append(str(ruta_p))

    max_pag = int(fmt["max_paginas"])
    print("=== EXPORTACIÓN PDF REPRODUCIBLE ===")
    print(f"Motor headless      : {navegador.name}")
    print(f"HTML autocontenido  : {ruta_html}")
    print(f"PDF final generado  : {ruta_pdf}")
    print(f"Páginas exactas PDF : {n_paginas} / {max_pag}")
    print(f"PNGs QA generados   : {len(rutas_qa)} en {dir_qa}")

    if n_paginas > max_pag:
        print(f"ADVERTENCIA: el PDF excede el límite de {max_pag} páginas ({n_paginas}).")

    return {
        "ruta_html": ruta_html,
        "ruta_pdf": ruta_pdf,
        "paginas": n_paginas,
        "max_paginas": max_pag,
        "rutas_qa": rutas_qa,
    }


if __name__ == "__main__":
    exportar_pdf_final()
