#!/usr/bin/env python3
"""Pruebas sintéticas para orientación, deduplicación y completitud Crossref."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))

import crossref_pilot as module  # noqa: E402


def date(year: int, month: int, day: int = 1) -> dict:
    return {"date-parts": [[year, month, day]]}


def raw_item(
    *,
    doi: str,
    title: str,
    role: str,
    related_doi: str,
    event_type: str = "correction",
) -> dict:
    return {
        "evidence_role": role,
        "doi": doi,
        "title": title,
        "url": f"https://doi.org/{doi}",
        "published": date(2020, 2, 1),
        "created": date(2020, 2, 1),
        "update_to": [
            {
                "DOI": related_doi,
                "type": event_type,
                "source": "publisher",
                "record-id": None,
            }
        ],
        "relation": {},
    }


def complete_logs() -> list[dict]:
    return [
        {
            "filter": filter_name,
            "evidence_role": role,
            "status": "complete",
            "item_count": 0,
            "pages": 1,
            "truncated": False,
        }
        for filter_name, role in module.QUERIES
    ]


class CrossrefPilotTests(unittest.TestCase):
    def test_reciprocal_records_produce_one_correctly_oriented_correction(self) -> None:
        original = "10.1234/original"
        notice = "10.1234/correction"
        record = {
            "journal_id": "JTEST0001",
            "title": "Revista de prueba",
            "issn_used": "1234-5678",
            "query_log": complete_logs(),
            "query_errors": [],
            "evidence": [
                raw_item(
                    doi=original,
                    title="Artículo original",
                    role="work_updated",
                    related_doi=notice,
                ),
                raw_item(
                    doi=notice,
                    title="Correction: Artículo original",
                    role="update_notice",
                    related_doi=original,
                ),
            ],
        }
        payload = module.deduplicate_events([record])
        clean = payload["records"][0]
        self.assertEqual(clean["query_status"], "complete_with_findings")
        self.assertEqual(len(clean["events"]), 1)
        event = clean["events"][0]
        self.assertEqual(event["work_doi"], original)
        self.assertEqual(event["notice_doi"], notice)
        self.assertEqual(event["review_status"], "not_prioritized")
        self.assertEqual(set(event["evidence_roles"]), {"work_updated", "update_notice"})

    def test_reciprocal_has_update_records_use_notice_title_to_orient(self) -> None:
        original = "10.1038/nrm974"
        notice = "10.1038/nrm1048"
        record = {
            "journal_id": "J14710072",
            "title": "Nature Reviews Molecular Cell Biology",
            "issn_used": "1471-0072",
            "query_log": complete_logs(),
            "query_errors": [],
            "evidence": [
                raw_item(
                    doi=original,
                    title="Sorting out the cellular functions of sorting nexins",
                    role="work_updated",
                    related_doi=notice,
                ),
                raw_item(
                    doi=notice,
                    title="Correction: Sorting out the cellular functions of sorting nexins",
                    role="work_updated",
                    related_doi=original,
                ),
            ],
        }
        events = module.deduplicate_events([record])["records"][0]["events"]
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["work_doi"], original)
        self.assertEqual(events[0]["notice_doi"], notice)
        self.assertEqual(events[0]["orientation_status"], "resolved_by_metadata")

    def test_reciprocal_erratum_records_are_also_oriented(self) -> None:
        original = "10.1038/nrm1526"
        notice = "10.1038/nrm1759"
        record = {
            "journal_id": "J14710072",
            "title": "Nature Reviews Molecular Cell Biology",
            "issn_used": "1471-0072",
            "query_log": complete_logs(),
            "query_errors": [],
            "evidence": [
                raw_item(
                    doi=original,
                    title="Artículo original de prueba",
                    role="work_updated",
                    related_doi=notice,
                    event_type="erratum",
                ),
                raw_item(
                    doi=notice,
                    title="Erratum: Artículo original de prueba",
                    role="work_updated",
                    related_doi=original,
                    event_type="erratum",
                ),
            ],
        }
        events = module.deduplicate_events([record])["records"][0]["events"]
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["event_type"], "erratum")
        self.assertEqual(events[0]["work_doi"], original)
        self.assertEqual(events[0]["notice_doi"], notice)

    def test_high_signal_event_enters_human_queue(self) -> None:
        record = {
            "journal_id": "JTEST0002",
            "title": "Revista de prueba",
            "issn_used": "1234-5678",
            "query_log": complete_logs(),
            "query_errors": [],
            "evidence": [
                raw_item(
                    doi="10.1234/retraction",
                    title="Retraction: artículo",
                    role="update_notice",
                    related_doi="10.1234/article",
                    event_type="retraction",
                )
            ],
        }
        event = module.deduplicate_events([record])["records"][0]["events"][0]
        self.assertEqual(event["event_type"], "retraction")
        self.assertEqual(event["priority_level"], "priority")
        self.assertEqual(event["review_status"], "pending_human_review")

    def test_complete_no_findings_is_explicit(self) -> None:
        record = {
            "journal_id": "JTEST0003",
            "title": "Revista sin eventos",
            "issn_used": "1234-5678",
            "query_log": complete_logs(),
            "query_errors": [],
            "evidence": [],
        }
        clean = module.deduplicate_events([record])["records"][0]
        self.assertEqual(clean["query_status"], "complete_no_findings")
        self.assertEqual(clean["events"], [])

    def test_failed_filter_makes_record_partial(self) -> None:
        logs = complete_logs()
        logs[1]["status"] = "failed"
        record = {
            "journal_id": "JTEST0004",
            "title": "Revista parcial",
            "issn_used": "1234-5678",
            "query_log": logs,
            "query_errors": [{"filter": "is-update:true", "error": "HTTP 503"}],
            "evidence": [],
        }
        clean = module.deduplicate_events([record])["records"][0]
        self.assertEqual(clean["query_status"], "partial")


    def test_multiple_retraction_notices_are_preserved_as_alternatives(self) -> None:
        original = "10.1234/article"
        record = {
            "journal_id": "JTEST0006",
            "title": "Revista con dos avisos",
            "issn_used": "1234-5678",
            "query_log": complete_logs(),
            "query_errors": [],
            "evidence": [
                raw_item(
                    doi="10.1234/retraction-a",
                    title="Retraction notice A",
                    role="update_notice",
                    related_doi=original,
                    event_type="retraction",
                ),
                raw_item(
                    doi="10.1234/retraction-b",
                    title="Retraction notice B",
                    role="update_notice",
                    related_doi=original,
                    event_type="retraction",
                ),
            ],
        }
        events = module.deduplicate_events([record])["records"][0]["events"]
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["work_doi"], original)
        self.assertEqual(len(events[0]["alternate_notices"]), 1)


    def test_self_referential_removed_record_is_preserved_without_fake_notice(self) -> None:
        doi = "10.1016/j.cpsurg.2023.101336"
        record = {
            "journal_id": "J00113840",
            "title": "Current Problems in Surgery",
            "issn_used": "0011-3840",
            "query_log": complete_logs(),
            "query_errors": [],
            "evidence": [
                raw_item(
                    doi=doi,
                    title="REMOVED: An Ecological Framework for Racial and Ethnic Disparities in Surgery",
                    role="update_notice",
                    related_doi=doi,
                    event_type="removed",
                )
            ],
        }
        events = module.deduplicate_events([record])["records"][0]["events"]
        self.assertEqual(len(events), 1)
        event = events[0]
        self.assertEqual(event["event_type"], "removal")
        self.assertEqual(event["work_doi"], doi)
        self.assertEqual(event["notice_doi"], "")
        self.assertTrue(event["single_record_event"])
        self.assertEqual(event["orientation_status"], "single_record_no_distinct_notice")
        self.assertEqual(event["review_status"], "pending_human_review")

    def test_current_problems_fixture_keeps_five_priority_events(self) -> None:
        retracted_work = "10.1016/s0011-3840(03)00035-2"
        evidence = [
            raw_item(
                doi="10.1016/j.cpsurg.2023.101336",
                title="REMOVED: An Ecological Framework for Racial and Ethnic Disparities in Surgery",
                role="update_notice",
                related_doi="10.1016/j.cpsurg.2023.101336",
                event_type="removed",
            ),
            raw_item(
                doi="10.1067/j.cpsurg.2013.12.002",
                title="WITHDRAWN: Current Problems in Surgery: Pancreatic Neuroendocrine Tumors",
                role="update_notice",
                related_doi="10.1067/j.cpsurg.2013.12.002",
                event_type="withdrawn",
            ),
            raw_item(
                doi="10.1067/j.cpsurg.2014.02.002",
                title="WITHDRAWN: In Brief",
                role="update_notice",
                related_doi="10.1067/j.cpsurg.2014.02.002",
                event_type="withdrawn",
            ),
            raw_item(
                doi="10.1067/j.cpsurg.2018.12.005",
                title="WITHDRAWN: In Brief",
                role="update_notice",
                related_doi="10.1067/j.cpsurg.2018.12.005",
                event_type="withdrawn",
            ),
            raw_item(
                doi="10.1067/j.cpsurg.2007.06.003",
                title="Retraction",
                role="retraction_notice",
                related_doi=retracted_work,
                event_type="retraction",
            ),
        ]
        record = {
            "journal_id": "J00113840",
            "title": "Current Problems in Surgery",
            "issn_used": "0011-3840",
            "query_log": complete_logs(),
            "query_errors": [],
            "evidence": evidence,
        }
        clean = module.deduplicate_events([record])["records"][0]
        self.assertEqual(clean["high_signal_count"], 5)
        self.assertEqual(clean["event_counts"], {"removal": 1, "retraction": 1, "withdrawal": 3})
        self.assertEqual(len(clean["events"]), 5)

    def test_no_issn_is_not_run(self) -> None:
        record = {
            "journal_id": "JTEST0005",
            "title": "Revista sin ISSN",
            "issn_used": "",
            "status": "no_issn",
            "query_log": [],
            "query_errors": [],
            "evidence": [],
        }
        clean = module.deduplicate_events([record])["records"][0]
        self.assertEqual(clean["query_status"], "not_run")


if __name__ == "__main__":
    unittest.main()
