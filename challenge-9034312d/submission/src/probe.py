"""Environment probe: evidence about the runtime toolchain.

The judge (and a reviewer) needs to know the renderer stack actually used,
not what the README claims.  This module writes probe.json: available
modules, shell commands and CJK fonts, plus the sha256 of every input file
the pipeline read.  All checks are non-fatal; missing tools are recorded,
not treated as errors.
"""

import hashlib
import json
import os
import shutil
import subprocess
import sys


def _have(module):
    try:
        __import__(module)
        return True
    except Exception:
        return False


def _which(cmd):
    return shutil.which(cmd) or None


def _sha256(path):
    try:
        h = hashlib.sha256()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        return h.hexdigest()
    except Exception:
        return None


def _fc_list_cjk():
    """CJK-capable fonts registered with fontconfig (fc-list)."""
    try:
        out = subprocess.run(["fc-list", ":lang=zh", "family"],
                             capture_output=True, text=True, timeout=15)
        fams = sorted({line.strip() for line in out.stdout.splitlines() if line.strip()})
        return fams[:40]
    except Exception:
        return []


def _python_info():
    return {"version": sys.version.split()[0], "executable": sys.executable}


def probe(material_paths=(), extra_files=()):
    """material_paths: absolute paths of every input file the pipeline used.
    Returns a dict ready to be written as probe.json."""
    files = {}
    for p in sorted(set(material_paths) | set(extra_files)):
        if p and os.path.isfile(p):
            files[os.path.basename(p)] = {"sha256": _sha256(p),
                                          "bytes": os.path.getsize(p)}
    return {
        "checker": "runner.probe.v1",
        "python": _python_info(),
        "modules": {
            "cairosvg": _have("cairosvg"),
            "matplotlib": _have("matplotlib"),
            "fitz": _have("fitz"),
            "openpyxl": _have("openpyxl"),
            "PIL": _have("PIL"),
        },
        "commands": {
            "pdftotext": _which("pdftotext"),
            "pdffonts": _which("pdffonts"),
            "fc-list": _which("fc-list"),
            "libreoffice": _which("libreoffice"),
            "rsvg-convert": _which("rsvg-convert"),
        },
        "cjk_fonts": _fc_list_cjk(),
        "input_files": files,
    }


def write_probe(path, material_paths=(), extra_files=()):
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(probe(material_paths, extra_files), f, ensure_ascii=False, indent=2)
        return path
    except Exception:
        return None
