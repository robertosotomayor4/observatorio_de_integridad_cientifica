#!/usr/bin/env python3
"""Validación local sin internet para una entrega del Verificador de revistas."""
from __future__ import annotations

import gzip
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def assert_gzip_matches(path: Path) -> None:
    gz = Path(str(path) + ".gz")
    if not gz.exists():
        raise AssertionError(f"Falta {gz.relative_to(ROOT)}")
    with gzip.open(gz, "rt", encoding="utf-8") as handle:
        compressed = json.load(handle)
    plain = load_json(path)
    if compressed != plain:
        raise AssertionError(f"El JSON y su copia gzip difieren: {path.relative_to(ROOT)}")


def run(command: list[str]) -> None:
    result = subprocess.run(command, cwd=ROOT, text=True, capture_output=True)
    if result.returncode:
        print(result.stdout)
        print(result.stderr, file=sys.stderr)
        raise SystemExit(result.returncode)
    if result.stdout.strip():
        print(result.stdout.strip())


def main() -> None:
    catalog = load_json(ROOT / "data/catalog.json")
    if len(catalog.get("rows") or []) != 61807:
        raise AssertionError("El catálogo ya no contiene 61 807 revistas.")

    for relative in (
        "data/catalog.json",
        "data/complementary/pilot_integrated.json",
        "data/openalex_full/manifest.json",
    ):
        assert_gzip_matches(ROOT / relative)

    manifest = load_json(ROOT / "data/openalex_full/manifest.json")
    core_chunks = manifest.get("core_chunks") or []
    enriched_chunks = manifest.get("enriched_chunks") or []
    if len(core_chunks) != 256:
        raise AssertionError(f"Se esperaban 256 fragmentos básicos de OpenAlex y se encontraron {len(core_chunks)}.")
    if any(not (ROOT / "data/openalex_full/enriched" / f"{chunk}.json").exists() for chunk in enriched_chunks):
        raise AssertionError("El manifiesto declara fragmentos enriquecidos inexistentes.")

    app = (ROOT / "assets/app.js").read_text(encoding="utf-8")
    for forbidden in ("MutationObserver", "No iniciado No iniciado"):
        if forbidden in app:
            raise AssertionError(f"Se encontró un patrón prohibido en app.js: {forbidden}")

    for relative in (
        "scripts/crossref_pilot.py",
        "scripts/build_web_integration.py",
        "scripts/openalex_full_core.py",
        "scripts/openalex_full_enrich.py",
    ):
        source = (ROOT / relative).read_text(encoding="utf-8")
        compile(source, relative, "exec")

    node = shutil.which("node")
    if node:
        run([node, "--check", "assets/app.js"])
        run([node, "tests/event_dedup.test.js"])
        run([node, "tests/presentation_corrections.test.js"])
        run([node, "tests/render_regression.test.js"])
    else:
        print("AVISO: Node.js no está disponible; se omitieron las pruebas JavaScript.")

    print("OK: validación local completada sin errores.")


if __name__ == "__main__":
    main()
