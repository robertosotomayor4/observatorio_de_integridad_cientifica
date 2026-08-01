#!/usr/bin/env python3
"""Valida el esquema y la completitud del piloto Crossref v1.6."""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

HIGH_SIGNAL_EVENTS = {"retraction", "expression_of_concern", "withdrawal", "removal"}
INFORMATIONAL_EVENTS = {"correction", "erratum", "corrigendum", "addendum"}
ALLOWED_QUERY_STATUS = {
    "not_run",
    "complete_no_findings",
    "complete_with_findings",
    "partial",
    "failed",
}


def normalize_doi(value: Any) -> str:
    return str(value or "").strip().lower().removeprefix("https://doi.org/")


def validate(payload: dict[str, Any], fail_on_incomplete: bool = False) -> list[str]:
    errors: list[str] = []
    records = payload.get("records") or []
    event_ids: set[str] = set()

    for record in records:
        journal_id = str(record.get("journal_id") or "<sin journal_id>")
        query_status = str(record.get("query_status") or record.get("status") or "")
        if query_status not in ALLOWED_QUERY_STATUS:
            errors.append(f"{journal_id}: query_status no permitido: {query_status!r}")
        if fail_on_incomplete and query_status in {"not_run", "partial", "failed"}:
            errors.append(f"{journal_id}: consulta incompleta ({query_status})")

        pair_directions: dict[tuple[str, frozenset[str]], set[tuple[str, str]]] = {}
        for event in record.get("events") or []:
            event_id = str(event.get("event_id") or "")
            if not event_id:
                errors.append(f"{journal_id}: evento sin event_id")
            elif event_id in event_ids:
                errors.append(f"{journal_id}: event_id duplicado: {event_id}")
            else:
                event_ids.add(event_id)

            event_type = str(event.get("event_type") or "")
            review_status = str(event.get("review_status") or "")
            if event_type in HIGH_SIGNAL_EVENTS and review_status != "pending_human_review":
                errors.append(
                    f"{journal_id}/{event_id}: {event_type} debe iniciar pending_human_review"
                )
            if event_type in INFORMATIONAL_EVENTS and review_status == "pending_human_review":
                errors.append(
                    f"{journal_id}/{event_id}: {event_type} informativa no debe saturar la cola humana"
                )

            notice_doi = normalize_doi(event.get("notice_doi"))
            work_doi = normalize_doi(event.get("work_doi"))
            single_record = bool(event.get("single_record_event"))
            orientation_status = str(event.get("orientation_status") or "")

            if event_type not in HIGH_SIGNAL_EVENTS | INFORMATIONAL_EVENTS:
                errors.append(f"{journal_id}/{event_id}: event_type no reconocido: {event_type!r}")
            if event_type in HIGH_SIGNAL_EVENTS and not (work_doi or notice_doi):
                errors.append(f"{journal_id}/{event_id}: evento prioritario sin DOI verificable")

            if single_record:
                if not work_doi:
                    errors.append(f"{journal_id}/{event_id}: evento de registro único sin work_doi")
                if notice_doi:
                    errors.append(
                        f"{journal_id}/{event_id}: evento de registro único no debe inventar notice_doi"
                    )
                if orientation_status != "single_record_no_distinct_notice":
                    errors.append(
                        f"{journal_id}/{event_id}: orientation_status inconsistente para registro único"
                    )
            elif notice_doi and notice_doi == work_doi:
                errors.append(f"{journal_id}/{event_id}: obra y aviso tienen el mismo DOI")

            if notice_doi and work_doi:
                pair_key = (event_type, frozenset((notice_doi, work_doi)))
                pair_directions.setdefault(pair_key, set()).add((notice_doi, work_doi))

        for (event_type, _pair), directions in pair_directions.items():
            if len(directions) > 1:
                errors.append(
                    f"{journal_id}: par recíproco sin resolver para {event_type}: {sorted(directions)}"
                )

    return errors


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("path", nargs="?", default="data/evidencias/crossref_events_clean.json")
    parser.add_argument("--fail-on-incomplete", action="store_true")
    args = parser.parse_args()

    path = Path(args.path)
    payload = json.loads(path.read_text(encoding="utf-8"))
    errors = validate(payload, args.fail_on_incomplete)
    status_counts = Counter(
        str(record.get("query_status") or record.get("status") or "")
        for record in payload.get("records") or []
    )
    print(f"Archivo: {path}")
    print(f"Registros: {len(payload.get('records') or [])}")
    print(f"Estados: {dict(sorted(status_counts.items()))}")
    print(f"Eventos: {sum(len(record.get('events') or []) for record in payload.get('records') or [])}")

    if errors:
        print("Validación fallida:", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        raise SystemExit(1)
    print("Validación Crossref v1.6: correcta")


if __name__ == "__main__":
    main()
