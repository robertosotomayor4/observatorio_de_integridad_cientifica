#!/usr/bin/env python3
"""Consulta y normaliza actualizaciones editoriales de Crossref por ISSN.

Versión 1.6: conserva la reconciliación de pares recíprocos y evita perder
eventos editoriales que Crossref representa con un único DOI. En esos casos
se conserva la obra marcada por el editor, se deja explícito que no existe un
aviso DOI distinto y no se fabrica una relación obra-aviso inexistente.
"""
from __future__ import annotations

import argparse
import collections
import csv
import hashlib
import re
import unicodedata
import urllib.error
from pathlib import Path
from typing import Any

from common import http_json, normalize_issn, read_pilot_csv, utc_now, write_json

BASE = "https://api.crossref.org/v1/works"
SELECT = "DOI,title,container-title,ISSN,published,created,URL,update-to,relation,type"
MAX_ITEMS_PER_QUERY = 500

RECOGNIZED_EVENTS = {
    "retraction",
    "expression_of_concern",
    "withdrawal",
    "removal",
    "correction",
    "erratum",
    "corrigendum",
    "addendum",
}
HIGH_SIGNAL_EVENTS = {"retraction", "expression_of_concern", "withdrawal", "removal"}
INFORMATIONAL_EVENTS = RECOGNIZED_EVENTS - HIGH_SIGNAL_EVENTS

EVENT_TYPE_ALIASES = {
    "retracted": "retraction",
    "withdrawn": "withdrawal",
    "withdraw": "withdrawal",
    "removed": "removal",
    "remove": "removal",
    "corrected": "correction",
    "corrigenda": "corrigendum",
}

QUERIES = (
    ("has-update:true", "work_updated"),
    ("is-update:true", "update_notice"),
    ("update-type:retraction", "retraction_notice"),
)


NOTICE_TITLE_PATTERNS = {
    "retraction": re.compile(r"\b(?:retraction|retracted|retractacion|retractado)\b", re.I),
    "expression_of_concern": re.compile(
        r"\b(?:expression\s+of\s+concern|expresion\s+de\s+preocupacion)\b", re.I
    ),
    "withdrawal": re.compile(r"\b(?:withdrawal|withdrawn|retiro|retirado)\b", re.I),
    "removal": re.compile(r"\b(?:removal|removed|remocion|removido)\b", re.I),
    "correction": re.compile(
        r"\b(?:author\s+correction|publisher\s+correction|correction|correccion)\b", re.I
    ),
    "erratum": re.compile(r"\b(?:erratum|fe\s+de\s+erratas)\b", re.I),
    "corrigendum": re.compile(r"\b(?:corrigendum|corrigenda)\b", re.I),
    "addendum": re.compile(r"\b(?:addendum|adenda)\b", re.I),
}
ANY_NOTICE_TITLE_PATTERN = re.compile(
    r"\b(?:retraction|retracted|expression\s+of\s+concern|withdrawal|withdrawn|"
    r"removal|removed|author\s+correction|publisher\s+correction|correction|"
    r"erratum|corrigendum|corrigenda|addendum|retractacion|expresion\s+de\s+"
    r"preocupacion|retiro|remocion|correccion|adenda)\b",
    re.I,
)

EXPLICIT_SINGLE_RECORD_TITLE_PATTERNS = {
    "retraction": re.compile(r"^\s*(?:retraction|retracted|retractacion|retractado)\b", re.I),
    "expression_of_concern": re.compile(
        r"^\s*(?:expression\s+of\s+concern|expresion\s+de\s+preocupacion)\b", re.I
    ),
    "withdrawal": re.compile(r"^\s*(?:withdrawal|withdrawn|retiro|retirado)\b", re.I),
    "removal": re.compile(r"^\s*(?:removal|removed|remocion|removido)\b", re.I),
    "correction": re.compile(
        r"^\s*(?:author\s+correction|publisher\s+correction|correction|correccion)\b", re.I
    ),
    "erratum": re.compile(r"^\s*(?:erratum|fe\s+de\s+erratas)\b", re.I),
    "corrigendum": re.compile(r"^\s*(?:corrigendum|corrigenda)\b", re.I),
    "addendum": re.compile(r"^\s*(?:addendum|adenda)\b", re.I),
}


def plain_text(value: Any) -> str:
    text = unicodedata.normalize("NFKD", str(value or ""))
    return "".join(char for char in text if not unicodedata.combining(char)).lower().strip()


def normalize_doi(value: Any) -> str:
    text = str(value or "").strip().lower()
    text = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", text)
    return text


def normalize_event_type(raw_type: Any, notice_title: Any = "", label: Any = "") -> str:
    """Normaliza tipos editoriales usando el tipo declarado y el título del aviso."""
    raw = plain_text(raw_type).replace("-", "_").replace(" ", "_")
    evidence = " ".join(filter(None, (plain_text(notice_title), plain_text(label))))
    if re.search(r"\b(?:expression|expresion)\s+of\s+concern\b", evidence) or re.search(
        r"\bexpresion\s+de\s+preocupacion\b", evidence
    ):
        return "expression_of_concern"
    if re.search(r"\b(?:retraction|retractacion)\b", evidence):
        return "retraction"
    if re.search(r"\b(?:withdrawal|withdrawn|retiro)\b", evidence):
        return "withdrawal"
    if re.search(r"\b(?:removal|removed|remocion)\b", evidence):
        return "removal"
    return EVENT_TYPE_ALIASES.get(raw, raw)


def review_status_for(event_type: str) -> str:
    """Solo los eventos prioritarios ingresan automáticamente a revisión humana."""
    return "pending_human_review" if event_type in HIGH_SIGNAL_EVENTS else "not_prioritized"


def read_reason_overrides(path: str) -> dict[tuple[str, str], str]:
    """Lee motivos editoriales verificados sin incorporarlos al código."""
    target = Path(path)
    if not target.exists():
        return {}
    overrides: dict[tuple[str, str], str] = {}
    with target.open("r", encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            notice_doi = normalize_doi(row.get("notice_doi"))
            work_doi = normalize_doi(row.get("work_doi"))
            reason = str(row.get("reason_summary") or "").strip()
            if reason:
                overrides[(notice_doi, work_doi)] = reason
    return overrides


def apply_reason_overrides(payload: dict[str, Any], overrides: dict[tuple[str, str], str]) -> int:
    """Aplica motivos solo cuando existe una coincidencia DOI verificable."""
    applied = 0
    if not overrides:
        payload["reason_overrides_applied"] = 0
        return 0
    for record in payload.get("records") or []:
        for event in record.get("events") or []:
            notice_doi = normalize_doi(event.get("notice_doi"))
            work_doi = normalize_doi(event.get("work_doi"))
            reason = overrides.get((notice_doi, work_doi))
            if reason and not str(event.get("reason_summary") or "").strip():
                event["reason_summary"] = reason
                applied += 1
    payload["reason_overrides_applied"] = applied
    return applied


def event_identity(event: dict[str, Any]) -> tuple[str, str]:
    """Clave estable: tipo + obra para señales altas; tipo + aviso para informativas."""
    event_type = str(event.get("event_type") or "other")
    work_doi = normalize_doi(event.get("work_doi"))
    notice_doi = normalize_doi(event.get("notice_doi"))
    fallback = "|".join(
        (
            plain_text(event.get("notice_title")),
            str(event.get("notice_date") or ""),
            str(event.get("notice_url") or ""),
        )
    )
    preferred_doi = work_doi if event_type in HIGH_SIGNAL_EVENTS else notice_doi
    return event_type, preferred_doi or work_doi or notice_doi or fallback


def stable_event_id(journal_id: str, event: dict[str, Any]) -> str:
    identity = event_identity(event)
    seed = f"{journal_id}|{identity[0]}|{identity[1]}"
    return "EV" + hashlib.sha256(seed.encode("utf-8")).hexdigest()[:18]


def crossref_items(
    issn: str, relation_filter: str, max_items: int = MAX_ITEMS_PER_QUERY
) -> dict[str, Any]:
    """Recupera resultados con cursor y declara si la consulta quedó truncada."""
    cursor = "*"
    items: list[dict[str, Any]] = []
    pages = 0
    complete = False
    truncated = False
    total_results: int | None = None

    while cursor:
        remaining = max_items - len(items)
        if remaining <= 0:
            truncated = True
            break
        payload = http_json(
            BASE,
            {
                "filter": f"issn:{issn},{relation_filter}",
                "select": SELECT,
                "rows": min(100, remaining),
                "cursor": cursor,
            },
            headers={
                "User-Agent": "ObservatorioIntegridadCientifica/1.6 (+https://github.com/robertosotomayor4/observatorio_de_integridad_cientifica)"
            },
        )
        pages += 1
        message = payload.get("message") or {}
        if total_results is None:
            try:
                total_results = int(message.get("total-results"))
            except (TypeError, ValueError):
                total_results = None
        batch = message.get("items") or []
        items.extend(batch)
        next_cursor = message.get("next-cursor")

        if total_results is not None and len(items) >= total_results:
            complete = True
            break
        if not batch or not next_cursor or next_cursor == cursor:
            complete = True
            break
        if len(items) >= max_items:
            truncated = total_results is None or total_results > len(items)
            complete = not truncated
            break
        cursor = next_cursor

    return {
        "items": items[:max_items],
        "complete": bool(complete and not truncated),
        "truncated": bool(truncated),
        "pages": pages,
        "item_count": min(len(items), max_items),
        "max_items": max_items,
        "total_results": total_results,
    }


def first_valid_issn(row: dict[str, str]) -> str:
    return normalize_issn(row.get("issn", "")) or normalize_issn(row.get("eissn", ""))


def compact(item: dict[str, Any], evidence_role: str) -> dict[str, Any]:
    """Conserva evidencia bruta compacta. No asigna una decisión humana."""
    return {
        "evidence_role": evidence_role,
        "doi": normalize_doi(item.get("DOI")),
        "title": (item.get("title") or [""])[0],
        "container_title": (item.get("container-title") or [""])[0],
        "issn": item.get("ISSN") or [],
        "type": item.get("type"),
        "published": item.get("published"),
        "created": item.get("created"),
        "url": item.get("URL"),
        "update_to": item.get("update-to") or [],
        "relation": item.get("relation") or {},
    }


def iso_date(value: Any) -> str:
    try:
        parts = value["date-parts"][0]
        return "-".join(str(part).zfill(2) for part in parts)
    except Exception:
        return ""


def base_event(event_type: str, role: str) -> dict[str, Any]:
    severity = "high_signal" if event_type in HIGH_SIGNAL_EVENTS else "informational"
    return {
        "event_type": event_type,
        "severity": severity,
        "priority_level": "priority" if severity == "high_signal" else "informational",
        "review_status": review_status_for(event_type),
        "notice_doi": "",
        "notice_title": "",
        "notice_url": "",
        "notice_date": "",
        "work_doi": "",
        "work_title": "",
        "metadata_source": "crossref",
        "metadata_sources": [],
        "record_id": None,
        "evidence_roles": [role] if role else [],
        "reason_summary": "",
        "orientation_basis": "",
        "alternate_notices": [],
    }


def title_explicitly_marks_event(event_type: str, title: Any) -> bool:
    pattern = EXPLICIT_SINGLE_RECORD_TITLE_PATTERNS.get(event_type)
    return bool(pattern and pattern.search(plain_text(title)))


def single_record_event(
    *,
    event_type: str,
    role: str,
    item_doi: str,
    item_title: str,
    item_url: str,
    item_date: str,
    metadata_source: str,
    record_id: Any = None,
    orientation_basis: str,
) -> dict[str, Any]:
    """Conserva una obra marcada sin inventar un aviso editorial separado."""
    event = base_event(event_type, role)
    source = metadata_source or "crossref"
    event.update(
        {
            "work_doi": item_doi,
            "work_title": item_title,
            "notice_doi": "",
            "notice_title": "",
            "notice_url": item_url,
            "notice_date": item_date,
            "metadata_source": source,
            "metadata_sources": [source],
            "record_id": record_id,
            "orientation_status": "single_record_no_distinct_notice",
            "orientation_basis": orientation_basis,
            "single_record_event": True,
        }
    )
    return event


def normalized_events(item: dict[str, Any]) -> list[dict[str, Any]]:
    """Convierte un registro Crossref en eventos obra-aviso explícitos.

    Regla clave:
    - ``work_updated``: el ítem consultado es la obra; update-to apunta al aviso.
    - ``update_notice``/``retraction_notice``: el ítem es el aviso; update-to
      apunta a la obra afectada.
    """
    events: list[dict[str, Any]] = []
    item_doi = normalize_doi(item.get("doi"))
    item_title = str(item.get("title") or "")
    item_url = str(item.get("url") or "")
    item_date = iso_date(item.get("published")) or iso_date(item.get("created"))
    role = str(item.get("evidence_role") or "")

    for update in item.get("update_to") or []:
        event_type = normalize_event_type(update.get("type"), item_title, update.get("label"))
        if event_type not in RECOGNIZED_EVENTS:
            continue
        related_doi = normalize_doi(update.get("DOI") or update.get("doi"))
        event = base_event(event_type, role)
        event["metadata_source"] = str(update.get("source") or "crossref")
        event["metadata_sources"] = [event["metadata_source"]]
        event["record_id"] = update.get("record-id")

        if role == "work_updated":
            event.update(
                {
                    "work_doi": item_doi,
                    "work_title": item_title,
                    "notice_doi": related_doi,
                    "orientation_basis": "has-update: item=work, related=notice",
                }
            )
        else:
            event.update(
                {
                    "notice_doi": item_doi,
                    "notice_title": item_title,
                    "notice_url": item_url,
                    "notice_date": item_date,
                    "work_doi": related_doi,
                    "orientation_basis": "is-update/update-type: item=notice, related=work",
                }
            )
        if event["notice_doi"] and event["notice_doi"] == event["work_doi"]:
            if item_doi and title_explicitly_marks_event(event_type, item_title):
                events.append(
                    single_record_event(
                        event_type=event_type,
                        role=role,
                        item_doi=item_doi,
                        item_title=item_title,
                        item_url=item_url,
                        item_date=item_date,
                        metadata_source=str(update.get("source") or "crossref"),
                        record_id=update.get("record-id"),
                        orientation_basis=(
                            "Crossref devolvió una relación autorreferencial; "
                            "se conserva la obra marcada y no se infiere un aviso DOI distinto"
                        ),
                    )
                )
            continue
        events.append(event)

    relation = item.get("relation") or {}
    for relation_type, relations in relation.items():
        event_type = normalize_event_type(relation_type, item_title)
        if event_type not in RECOGNIZED_EVENTS:
            continue
        if not isinstance(relations, list):
            relations = [relations]
        for rel in relations:
            related_doi = normalize_doi((rel or {}).get("id"))
            event = base_event(event_type, role)
            event["metadata_source"] = "crossref_relation"
            event["metadata_sources"] = ["crossref_relation"]
            if role == "work_updated":
                event.update(
                    {
                        "work_doi": item_doi,
                        "work_title": item_title,
                        "notice_doi": related_doi,
                        "orientation_basis": "relation on work_updated",
                    }
                )
            else:
                event.update(
                    {
                        "notice_doi": item_doi,
                        "notice_title": item_title,
                        "notice_url": item_url,
                        "notice_date": item_date,
                        "work_doi": related_doi,
                        "orientation_basis": "relation on update notice",
                    }
                )
            if event["notice_doi"] and event["notice_doi"] == event["work_doi"]:
                if item_doi and title_explicitly_marks_event(event_type, item_title):
                    events.append(
                        single_record_event(
                            event_type=event_type,
                            role=role,
                            item_doi=item_doi,
                            item_title=item_title,
                            item_url=item_url,
                            item_date=item_date,
                            metadata_source="crossref_relation",
                            orientation_basis=(
                                "Crossref devolvió una relación autorreferencial; "
                                "se conserva la obra marcada y no se infiere un aviso DOI distinto"
                            ),
                        )
                    )
                continue
            events.append(event)

    if role == "retraction_notice" and not any(
        event["event_type"] == "retraction" for event in events
    ):
        event = base_event("retraction", role)
        event.update(
            {
                "notice_doi": item_doi,
                "notice_title": item_title,
                "notice_url": item_url,
                "notice_date": item_date,
                "metadata_source": "crossref_filter",
                "metadata_sources": ["crossref_filter"],
                "orientation_basis": "update-type:retraction without explicit relation",
            }
        )
        events.append(event)

    if not events and item_doi:
        inferred_type = normalize_event_type("", item_title)
        if (
            inferred_type in RECOGNIZED_EVENTS
            and title_explicitly_marks_event(inferred_type, item_title)
            and role in {"work_updated", "update_notice", "retraction_notice"}
        ):
            events.append(
                single_record_event(
                    event_type=inferred_type,
                    role=role,
                    item_doi=item_doi,
                    item_title=item_title,
                    item_url=item_url,
                    item_date=item_date,
                    metadata_source="crossref_filter",
                    orientation_basis=(
                        "El registro fue recuperado por un filtro de actualización y su título "
                        "marca explícitamente el evento, pero no existe un DOI de aviso distinto"
                    ),
                )
            )

    return events




def _date_key(value: str) -> tuple[int, int, int]:
    try:
        parts = [int(part) for part in str(value or "").split("-") if part]
        return tuple((parts + [0, 0, 0])[:3])  # type: ignore[return-value]
    except (TypeError, ValueError):
        return (0, 0, 0)


def build_doi_metadata(evidence: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Resume título, fecha, URL y roles observados para cada DOI del lote."""
    metadata: dict[str, dict[str, Any]] = {}
    for item in evidence:
        doi = normalize_doi(item.get("doi"))
        if not doi:
            continue
        entry = metadata.setdefault(
            doi, {"title": "", "date": "", "url": "", "roles": set()}
        )
        title = str(item.get("title") or "").strip()
        date = iso_date(item.get("published")) or iso_date(item.get("created"))
        url = str(item.get("url") or "").strip()
        role = str(item.get("evidence_role") or "").strip()
        if title and not entry["title"]:
            entry["title"] = title
        if date and (not entry["date"] or _date_key(date) < _date_key(entry["date"])):
            entry["date"] = date
        if url and not entry["url"]:
            entry["url"] = url
        if role:
            entry["roles"].add(role)
    return metadata


def notice_likelihood(
    doi: str, event_type: str, metadata: dict[str, dict[str, Any]]
) -> tuple[int, list[str]]:
    """Puntúa si un DOI parece ser el aviso editorial, no la obra original."""
    entry = metadata.get(normalize_doi(doi)) or {}
    title = plain_text(entry.get("title"))
    roles = set(entry.get("roles") or [])
    score = 0
    reasons: list[str] = []

    pattern = NOTICE_TITLE_PATTERNS.get(event_type)
    if pattern and pattern.search(title):
        score += 12
        reasons.append("titulo_especifico")
    elif ANY_NOTICE_TITLE_PATTERN.search(title):
        score += 7
        reasons.append("titulo_de_aviso")

    if event_type == "retraction" and "retraction_notice" in roles:
        score += 5
        reasons.append("filtro_retraction_notice")
    if "update_notice" in roles:
        score += 3
        reasons.append("filtro_is_update")
    if "work_updated" in roles:
        reasons.append("filtro_has_update")
    return score, reasons


def reconcile_event_orientation(
    event: dict[str, Any], metadata: dict[str, dict[str, Any]]
) -> dict[str, Any]:
    """Reorienta pares obra-aviso cuando el API los expone de forma recíproca.

    El título pesa más que el filtro que recuperó el registro. La fecha solo
    actúa como desempate débil, porque un aviso suele publicarse después de la
    obra, pero esa regla no es absoluta.
    """
    notice_doi = normalize_doi(event.get("notice_doi"))
    work_doi = normalize_doi(event.get("work_doi"))
    if event.get("single_record_event"):
        event["orientation_status"] = "single_record_no_distinct_notice"
        return event
    if not notice_doi or not work_doi or notice_doi == work_doi:
        event["orientation_status"] = "insufficient_identifiers"
        return event

    event_type = str(event.get("event_type") or "")
    notice_score, notice_reasons = notice_likelihood(notice_doi, event_type, metadata)
    work_score, work_reasons = notice_likelihood(work_doi, event_type, metadata)

    notice_date = str((metadata.get(notice_doi) or {}).get("date") or "")
    work_date = str((metadata.get(work_doi) or {}).get("date") or "")
    if _date_key(notice_date) > _date_key(work_date) and _date_key(work_date) != (0, 0, 0):
        notice_score += 2
        notice_reasons.append("fecha_posterior")
    elif _date_key(work_date) > _date_key(notice_date) and _date_key(notice_date) != (0, 0, 0):
        work_score += 2
        work_reasons.append("fecha_posterior")

    swapped = work_score >= notice_score + 3
    decisive = abs(work_score - notice_score) >= 3
    if swapped:
        notice_doi, work_doi = work_doi, notice_doi
        notice_score, work_score = work_score, notice_score
        notice_reasons, work_reasons = work_reasons, notice_reasons

    notice_meta = metadata.get(notice_doi) or {}
    work_meta = metadata.get(work_doi) or {}
    event["notice_doi"] = notice_doi
    event["work_doi"] = work_doi
    event["notice_title"] = str(notice_meta.get("title") or event.get("notice_title") or "")
    event["notice_url"] = str(notice_meta.get("url") or event.get("notice_url") or "")
    event["notice_date"] = str(notice_meta.get("date") or event.get("notice_date") or "")
    event["work_title"] = str(work_meta.get("title") or event.get("work_title") or "")
    event["orientation_status"] = "resolved_by_metadata" if decisive else "role_assumed"
    event["orientation_basis"] = (
        f"{event.get('orientation_basis') or 'crossref'}; "
        f"notice_score={notice_score}({','.join(notice_reasons) or 'sin_senales'}); "
        f"work_score={work_score}({','.join(work_reasons) or 'sin_senales'}); "
        f"swapped={str(swapped).lower()}"
    )
    return event


def derive_query_status(record: dict[str, Any], event_count: int) -> str:
    if record.get("status") == "no_issn":
        return "not_run"
    logs = record.get("query_log") or []
    if not logs:
        return "failed" if record.get("query_errors") else "not_run"
    completed = sum(log.get("status") == "complete" for log in logs)
    incomplete = any(log.get("status") != "complete" or log.get("truncated") for log in logs)
    if completed == 0:
        return "failed"
    if incomplete or record.get("query_errors"):
        return "partial"
    return "complete_with_findings" if event_count else "complete_no_findings"


def merge_event(current: dict[str, Any], event: dict[str, Any]) -> None:
    current_notice = normalize_doi(current.get("notice_doi"))
    event_notice = normalize_doi(event.get("notice_doi"))
    if current_notice and event_notice and current_notice != event_notice:
        alternative = {
            "doi": event_notice,
            "title": event.get("notice_title") or "",
            "url": event.get("notice_url") or "",
            "date": event.get("notice_date") or "",
        }
        existing = {
            normalize_doi(item.get("doi"))
            for item in current.get("alternate_notices") or []
        }
        if event_notice not in existing:
            current.setdefault("alternate_notices", []).append(alternative)
    current["evidence_roles"] = sorted(
        set((current.get("evidence_roles") or []) + (event.get("evidence_roles") or []))
    )
    current["metadata_sources"] = sorted(
        set((current.get("metadata_sources") or []) + (event.get("metadata_sources") or []))
    )
    for field in (
        "notice_doi",
        "notice_title",
        "notice_url",
        "notice_date",
        "work_doi",
        "work_title",
        "reason_summary",
        "record_id",
        "orientation_basis",
        "orientation_status",
        "single_record_event",
    ):
        if not current.get(field) and event.get(field):
            current[field] = event[field]
    source_rank = {
        "crossref_filter": 0,
        "crossref_relation": 1,
        "crossref": 1,
        "publisher": 2,
        "retraction-watch": 3,
    }
    if source_rank.get(str(event.get("metadata_source") or ""), 1) > source_rank.get(
        str(current.get("metadata_source") or ""), 1
    ):
        current["metadata_source"] = event.get("metadata_source")
    if event.get("severity") == "high_signal":
        current["severity"] = "high_signal"
        current["priority_level"] = "priority"
        current["review_status"] = "pending_human_review"


def deduplicate_events(raw_records: list[dict[str, Any]]) -> dict[str, Any]:
    clean_records: list[dict[str, Any]] = []
    totals: collections.Counter[str] = collections.Counter()
    query_status_totals: collections.Counter[str] = collections.Counter()

    for rec in raw_records:
        merged: dict[tuple[str, str], dict[str, Any]] = {}
        dropped_without_event = 0
        evidence = rec.get("evidence") or []
        doi_metadata = build_doi_metadata(evidence)

        for item in evidence:
            events = normalized_events(item)
            if not events:
                dropped_without_event += 1
            for event in events:
                event = reconcile_event_orientation(event, doi_metadata)
                key = event_identity(event)
                current = merged.get(key)
                if current is None:
                    merged[key] = event
                else:
                    merge_event(current, event)

        journal_id = str(rec.get("journal_id") or "")
        events = sorted(
            merged.values(),
            key=lambda item: (
                item.get("severity") != "high_signal",
                str(item.get("event_type") or ""),
                str(item.get("notice_date") or ""),
                str(item.get("notice_doi") or ""),
            ),
        )
        for event in events:
            event["event_id"] = stable_event_id(journal_id, event)

        counts = collections.Counter(str(event["event_type"]) for event in events)
        totals.update(counts)
        query_status = derive_query_status(rec, len(events))
        query_status_totals[query_status] += 1
        clean_records.append(
            {
                "journal_id": rec.get("journal_id"),
                "title": rec.get("title"),
                "issn_used": rec.get("issn_used"),
                "query_status": query_status,
                "query_log": rec.get("query_log") or [],
                "query_errors": rec.get("query_errors") or [],
                "events": events,
                "event_counts": dict(sorted(counts.items())),
                "high_signal_count": sum(
                    event.get("severity") == "high_signal" for event in events
                ),
                "informational_count": sum(
                    event.get("severity") == "informational" for event in events
                ),
                "raw_evidence_count": len(evidence),
                "dropped_without_explicit_event": dropped_without_event,
                "status": query_status,
            }
        )

    return {
        "version": "1.6",
        "schema_version": "1.1",
        "generated_at": utc_now(),
        "source": "Crossref REST API; eventos normalizados con orientación obra-aviso y deduplicación trazable",
        "scope": "pilot",
        "interpretation": (
            "Las correcciones, erratas, corrigendas y adendas son informativas. "
            "Retracciones, expresiones de preocupación, retiros y remociones "
            "ingresan a revisión humana prioritaria."
        ),
        "query_status_counts": dict(sorted(query_status_totals.items())),
        "totals_by_event_type": dict(sorted(totals.items())),
        "high_signal_total": sum(totals[event_type] for event_type in HIGH_SIGNAL_EVENTS),
        "records": clean_records,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default="config/pilot_journals.csv")
    parser.add_argument("--output", default="data/evidencias/crossref_updates.json")
    parser.add_argument("--clean-output", default="data/evidencias/crossref_events_clean.json")
    parser.add_argument("--max-journals", type=int, default=30)
    parser.add_argument("--max-items-per-query", type=int, default=MAX_ITEMS_PER_QUERY)
    parser.add_argument("--reason-overrides", default="config/editorial_event_reason_overrides.csv")
    args = parser.parse_args()

    records: list[dict[str, Any]] = []
    for index, row in enumerate(read_pilot_csv(args.config, args.max_journals), start=1):
        print(f"[{index}] Crossref: {row['title']}")
        issn = first_valid_issn(row)
        rec: dict[str, Any] = {
            "journal_id": row["journal_id"],
            "title": row["title"],
            "issn_used": issn,
            "evidence": [],
            "query_log": [],
            "query_errors": [],
        }
        if not issn:
            rec["status"] = "no_issn"
            records.append(rec)
            continue

        seen: set[tuple[str, str]] = set()
        for filter_name, role in QUERIES:
            try:
                result = crossref_items(issn, filter_name, args.max_items_per_query)
                log_status = "complete" if result["complete"] else "partial"
                rec["query_log"].append(
                    {
                        "filter": filter_name,
                        "evidence_role": role,
                        "status": log_status,
                        "item_count": result["item_count"],
                        "pages": result["pages"],
                        "truncated": result["truncated"],
                        "max_items": result["max_items"],
                        "total_results": result["total_results"],
                    }
                )
                if result["truncated"]:
                    rec["query_errors"].append(
                        {
                            "filter": filter_name,
                            "error": f"result_limit_reached:{result['max_items']}",
                        }
                    )
                for item in result["items"]:
                    key = (normalize_doi(item.get("DOI")) or str(item.get("URL") or ""), role)
                    if key in seen:
                        continue
                    seen.add(key)
                    rec["evidence"].append(compact(item, role))
            except urllib.error.HTTPError as exc:
                rec["query_log"].append(
                    {
                        "filter": filter_name,
                        "evidence_role": role,
                        "status": "failed",
                        "item_count": 0,
                        "pages": 0,
                        "truncated": False,
                    }
                )
                rec["query_errors"].append(
                    {"filter": filter_name, "error": f"HTTP {exc.code}"}
                )
            except Exception as exc:
                rec["query_log"].append(
                    {
                        "filter": filter_name,
                        "evidence_role": role,
                        "status": "failed",
                        "item_count": 0,
                        "pages": 0,
                        "truncated": False,
                    }
                )
                rec["query_errors"].append(
                    {"filter": filter_name, "error": f"{type(exc).__name__}: {exc}"}
                )
        records.append(rec)

    raw_payload = {
        "version": "1.6",
        "schema_version": "1.1",
        "generated_at": utc_now(),
        "source": (
            "Crossref REST API; puede incluir metadatos aportados por Retraction Watch "
            "cuando Crossref los expone"
        ),
        "scope": "pilot",
        "records": records,
    }
    write_json(args.output, raw_payload)

    clean_payload = deduplicate_events(records)
    apply_reason_overrides(clean_payload, read_reason_overrides(args.reason_overrides))
    write_json(args.clean_output, clean_payload)


if __name__ == "__main__":
    from pathlib import Path as _GuardPath
    from guard_productores import require_legacy
    require_legacy(_GuardPath(__file__).resolve().parents[1])
    main()
