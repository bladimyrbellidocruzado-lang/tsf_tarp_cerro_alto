# -*- coding: utf-8 -*-
"""Punto de entrada auditoria_tsot.py sincronizado con auditoria_ssot.py (SSOT / TSOT)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

RUTA_SRC = Path(__file__).resolve().parent
if str(RUTA_SRC) not in sys.path:
    sys.path.insert(0, str(RUTA_SRC))

from auditoria_ssot import ejecutar_auditoria_completa  # noqa: E402


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Auditoría integral TSOT / SSOT")
    parser.add_argument("--sin-pdf", action="store_true", help="Omite validación del PDF binario (útil en CI sin Chrome)")
    args = parser.parse_args()
    ejecutar_auditoria_completa(verificar_pdf=not args.sin_pdf)
