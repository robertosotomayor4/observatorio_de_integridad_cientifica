#!/usr/bin/env python3
"""Genera un resumen crítico del piloto OpenAlex y evidencias v1.6."""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from common import utc_now


def load(path: str) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def main() -> None:
    oa = load("data/openalex/pilot_openalex.json")
    cr_raw = load("data/evidencias/crossref_updates.json")
    cr_clean = load("data/evidencias/crossref_events_clean.json")
    ws = load("data/evidencias/web_scraping_pilot.json")

    oa_records = oa.get("records", [])
    cr_raw_records = cr_raw.get("records", [])
    cr_clean_records = cr_clean.get("records", [])
    ws_records = ws.get("records", [])

    matched = sum(record.get("status") == "matched" for record in oa_records)
    overridden = sum(
        record.get("status") == "matched_manual_override" for record in oa_records
    )
    ambiguous = sum(record.get("status") == "ambiguous" for record in oa_records)
    errors = sum(record.get("status") == "error" for record in oa_records)
    quality_flagged = [
        (record.get("title"), record.get("quality_flags") or [])
        for record in oa_records
        if record.get("quality_flags")
    ]
    retracted_by_journal = [
        (record.get("title"), len(record.get("retracted_works") or []))
        for record in oa_records
        if record.get("retracted_works")
    ]
    retracted = sum(count for _, count in retracted_by_journal)

    raw_crossref = sum(len(record.get("evidence") or []) for record in cr_raw_records)
    clean_events = sum(len(record.get("events") or []) for record in cr_clean_records)
    high_signal = int(cr_clean.get("high_signal_total", 0) or 0)
    event_counts = cr_clean.get("totals_by_event_type") or {}
    query_status_counts = Counter(
        str(record.get("query_status") or record.get("status") or "desconocido")
        for record in cr_clean_records
    )
    incomplete_crossref = sum(
        query_status_counts[status] for status in ("not_run", "partial", "failed")
    )

    scraped_ok = sum(record.get("status") == "ok" for record in ws_records)
    challenge = sum(
        record.get("status") == "challenge_or_invalid_page" for record in ws_records
    )
    blocked = sum(record.get("status") == "blocked_by_robots" for record in ws_records)
    http_errors = sum(record.get("status") == "http_error" for record in ws_records)
    technical_errors = sum(record.get("status") == "error" for record in ws_records)
    no_homepage = sum(record.get("status") == "no_safe_homepage" for record in ws_records)
    categories: Counter[str] = Counter()
    for record in ws_records:
        for page in record.get("pages") or []:
            if not page.get("usable"):
                continue
            for category in (page.get("categories_found") or {}).keys():
                categories[category] += 1

    lines = [
        "# Resumen del piloto OpenAlex y evidencias v1.6",
        "",
        f"Generado: {utc_now()}",
        "",
        "## OpenAlex",
        f"- Revistas procesadas: {len(oa_records)}",
        f"- Cruces únicos automáticos por ISSN/eISSN: {matched}",
        f"- Cruces resueltos mediante anulación manual documentada: {overridden}",
        f"- Cruces ambiguos pendientes: {ambiguous}",
        f"- Errores técnicos: {errors}",
        f"- Revistas con banderas de control de calidad: {len(quality_flagged)}",
        f"- Obras marcadas como retractadas en OpenAlex: {retracted}",
    ]
    if retracted_by_journal:
        lines += [f"  - {title}: {count}" for title, count in retracted_by_journal]
    if quality_flagged:
        lines += ["", "### Controles de calidad OpenAlex"]
        for title, flags in quality_flagged:
            codes = ", ".join(str(flag.get("code") or "") for flag in flags)
            lines.append(f"- {title}: {codes}")

    lines += [
        "",
        "## Crossref y Retraction Watch",
        f"- Registros brutos recuperados: {raw_crossref}",
        f"- Eventos explícitos y deduplicados: {clean_events}",
        f"- Eventos de señal prioritaria: {high_signal}",
        f"- Revistas con consulta incompleta: {incomplete_crossref}",
        "- Estados de consulta:",
    ]
    for status, count in sorted(query_status_counts.items()):
        lines.append(f"  - {status}: {count}")
    lines.append("- Eventos por tipo:")
    for event_type, count in sorted(event_counts.items()):
        lines.append(f"  - {event_type}: {count}")

    lines += [
        "",
        "## Sitios editoriales",
        f"- Sitios con páginas utilizables: {scraped_ok}",
        f"- Páginas de desafío, bloqueo o 404 detectadas: {challenge}",
        f"- Sitios bloqueados por robots.txt: {blocked}",
        f"- Respuestas HTTP de acceso denegado: {http_errors}",
        f"- Otros errores técnicos: {technical_errors}",
        f"- Sin página segura disponible: {no_homepage}",
    ]
    if categories:
        lines += ["", "### Categorías localizadas en páginas utilizables"]
        for category, count in sorted(categories.items()):
            lines.append(f"- {category}: {count} página(s)")

    lines += [
        "",
        "## Regla de interpretación",
        (
            "Los resultados son evidencia automatizada y no constituyen una conclusión "
            "general sobre la revista. Las correcciones, erratas, corrigendas y adendas "
            "se conservan como información editorial. Las retractaciones, expresiones de "
            "preocupación, retiros y remociones requieren revisión humana prioritaria. "
            "Una consulta parcial o fallida no puede presentarse como ausencia de hallazgos."
        ),
        "",
    ]
    Path("data/piloto/resumen_piloto.md").write_text(
        "\n".join(lines), encoding="utf-8"
    )


if __name__ == "__main__":
    from pathlib import Path as _GuardPath
    from guard_productores import require_legacy
    require_legacy(_GuardPath(__file__).resolve().parents[1])
    main()
