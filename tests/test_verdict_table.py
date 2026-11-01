"""The verdict table (verdicts.py) and the evidence the platform check feeds it. Pure: no network, chain or database."""
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "apps", "api")))
os.environ.setdefault("CHAIN_DIR", tempfile.mkdtemp(prefix="artportal-test-chain-"))  # tests never touch the app's own chain

import cross_verifier
from cross_verifier import PlatformCrossVerifier, compare_scores
from blockchain import record_hash
from verdicts import RULES, VERDICT_STYLES, always, chain_verdict, decide, record_verdict

CHECKS = sorted({rule.id.split(".")[0] for rule in RULES})

# Evidence of a document whose platform record was found and compared, before any field disagrees
MATCHING_DOCUMENT = {
    "platform": "NPTEL", "cert_id": "NPTEL22CS00S0000000000000001", "official_status": "FOUND", "detail": "Official certificate image from NPTEL",
    "id_exact": True, "link_only": False, "owner": "Asha Rao", "course": "Programming in Java",
    "doc_name": "Asha Rao", "name_match": True, "course_match": True,
    "doc_score": "83%", "official_score": "83%", "score_match": True,
}


def platform(**changes):
    return decide("platform", **{**MATCHING_DOCUMENT, **changes})


class TableShapeTests(unittest.TestCase):
    def test_rule_ids_are_unique_and_named_after_their_check(self):
        ids = [rule.id for rule in RULES]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue(all(rule.id.count(".") == 1 for rule in RULES))

    def test_every_check_ends_with_a_rule_that_always_holds(self):
        for check in CHECKS:
            last = [rule for rule in RULES if rule.id.startswith(check + ".")][-1]
            self.assertIs(last.when, always, check)

    def test_fixed_verdicts_have_a_style(self):
        for rule in RULES:
            if "{" not in rule.verdict:
                self.assertIn(rule.verdict, VERDICT_STYLES, rule.id)

    def test_unknown_check_is_an_error(self):
        with self.assertRaises(ValueError):
            decide("nonexistent")

    def test_result_shape(self):
        result = decide("document", error=None)
        self.assertEqual(result, {
            "verdict": "UNVERIFIED", "verdict_code": 0, "verdict_color": "yellow", "rule": "document.unmatched",
            "message": "Document parsed but could not be matched against an authoritative registry.",
        })


class ChainAndRecordTests(unittest.TestCase):
    def test_chain(self):
        self.assertEqual(chain_verdict({"is_revoked": True, "on_chain_verdict": 1})["rule"], "chain.revoked")
        flagged = chain_verdict({"is_revoked": False, "on_chain_verdict": 3})
        self.assertEqual((flagged["verdict"], flagged["rule"], flagged["verdict_color"]), ("FAKE", "chain.flagged", "red"))
        self.assertEqual(chain_verdict({"on_chain_verdict": 2})["verdict"], "SUSPICIOUS")
        anchored = chain_verdict({"on_chain_verdict": 1, "cert_type": "FirstParty"})
        self.assertEqual((anchored["verdict"], anchored["rule"]), ("VERIFIED", "chain.anchored"))
        self.assertIn("FirstParty", anchored["message"])

    def test_revoked_wins_over_everything(self):
        on_chain = {"exists_on_chain": True, "is_revoked": False, "on_chain_verdict": 1}
        for cert, chain in [
            ({"status": "REVOKED"}, on_chain),
            ({"status": "ISSUED", "is_revoked": True}, on_chain),
            ({"status": "ISSUED"}, {**on_chain, "is_revoked": True}),
        ]:
            result = record_verdict(cert, chain)
            self.assertEqual((result["verdict"], result["rule"]), ("REVOKED", "record.revoked"))
        reason = record_verdict({"status": "REVOKED", "revocation_reason": "Issued in error"})["message"]
        self.assertIn("Issued in error", reason)

    def test_confirmed_records(self):
        anchored = record_verdict({"status": "ISSUED"}, {"exists_on_chain": True, "on_chain_verdict": 1})
        self.assertEqual((anchored["verdict"], anchored["rule"]), ("VERIFIED", "record.anchored"))
        self.assertEqual(record_verdict({"status": "verified"})["rule"], "record.confirmed")
        self.assertEqual(record_verdict({"status": "ISSUED"}, None)["rule"], "record.confirmed")

    def test_issued_record_counts_only_as_anchored(self):
        issued = {"cert_id": "ARTP-DEG-2026-A1B2C3", "certificate_type": "FirstParty", "status": "ISSUED", "student_name": "Asha Rao"}
        issued["cert_hash"] = record_hash(issued)
        on_chain = {"exists_on_chain": True, "on_chain_verdict": 1}
        self.assertEqual(record_verdict(issued, on_chain)["rule"], "record.anchored")
        altered = record_verdict({**issued, "student_name": "Rohan Rao"}, on_chain)
        self.assertEqual((altered["verdict"], altered["rule"]), ("SUSPICIOUS", "record.altered"))
        self.assertIn("ARTP-DEG-2026-A1B2C3", altered["message"])
        unanchored = record_verdict(issued, {"exists_on_chain": False})
        self.assertEqual((unanchored["verdict"], unanchored["rule"]), ("UNVERIFIED", "record.unanchored"))

    def test_on_chain_flag_counts_only_when_the_hash_is_on_chain(self):
        flagged = record_verdict({"status": "ISSUED"}, {"exists_on_chain": True, "on_chain_verdict": 2})
        self.assertEqual((flagged["verdict"], flagged["rule"]), ("SUSPICIOUS", "record.flagged"))
        self.assertEqual(record_verdict({"status": "ISSUED"}, {"exists_on_chain": False, "on_chain_verdict": 2})["rule"], "record.confirmed")

    def test_unconfirmed_records_keep_their_stored_verdict(self):
        for status in ("AI_EXTRACTED", "SUSPICIOUS", "UNVERIFIED"):
            result = record_verdict({"status": status})
            self.assertEqual((result["verdict"], result["rule"]), (status, "record.stored_verdict"))
        unknown = record_verdict({"status": "PENDING"})
        self.assertEqual((unknown["verdict"], unknown["rule"]), ("UNVERIFIED", "record.unconfirmed"))


class RegistryTests(unittest.TestCase):
    def registry(self, **evidence):
        return decide("registry", **{"cert_id": "ARTP-DEG-2026-A1B2C3", "mismatched": "", "name_mismatch": False, "name_compared": True, "course_compared": True,
                                     "matched": "name, course", "anchored": True, **evidence})

    def test_field_mismatch_is_tampering(self):
        result = self.registry(mismatched="grade")
        self.assertEqual((result["verdict"], result["rule"]), ("SUSPICIOUS", "registry.field_mismatch"))
        self.assertIn("ARTP-DEG-2026-A1B2C3", result["message"])
        self.assertIn("grade", result["message"])

    def test_someone_elses_name_is_forgery(self):
        result = self.registry(mismatched="name, grade", name_mismatch=True)
        self.assertEqual((result["verdict"], result["rule"]), ("FORGED", "registry.owner_mismatch"))

    def test_mismatch_is_reported_even_when_the_name_was_not_read(self):
        self.assertEqual(self.registry(mismatched="course", name_compared=False)["rule"], "registry.field_mismatch")

    def test_name_not_read(self):
        self.assertEqual(self.registry(name_compared=False)["verdict"], "UNVERIFIED")

    def test_match(self):
        self.assertEqual(self.registry()["rule"], "registry.match")
        self.assertIn("blockchain", self.registry()["message"])
        self.assertEqual(self.registry(anchored=False)["rule"], "registry.match_off_chain")


class PlatformTests(unittest.TestCase):
    def test_no_id_and_unsupported_platform(self):
        self.assertEqual(platform(cert_id=None, official_status=None)["rule"], "platform.no_id")
        self.assertEqual(platform(official_status=None)["rule"], "platform.unsupported")

    def test_not_found_is_fake_only_for_an_exactly_read_id(self):
        exact = platform(official_status="NOT_FOUND", detail="NPTEL has no certificate with this ID")
        self.assertEqual((exact["verdict"], exact["rule"]), ("FAKE", "platform.not_found_exact"))
        misread = platform(official_status="NOT_FOUND", id_exact=False)
        self.assertEqual((misread["verdict"], misread["rule"]), ("UNVERIFIED", "platform.not_found_ocr_id"))

    def test_platform_not_checked(self):
        self.assertEqual(platform(official_status="CANNOT_CHECK")["rule"], "platform.cannot_check")
        unreachable = platform(official_status="UNREACHABLE", detail="NPTEL could not be reached")
        self.assertEqual((unreachable["verdict"], unreachable["rule"]), ("UNVERIFIED", "platform.unreachable"))

    def test_link_only(self):
        found = platform(link_only=True)
        self.assertEqual((found["verdict"], found["rule"]), ("VERIFIED", "platform.link_only"))
        self.assertIn("Asha Rao", found["message"])
        self.assertEqual(platform(link_only=True, owner=None)["verdict"], "UNVERIFIED")

    def test_owner_mismatch_is_forgery_whatever_else_differs(self):
        result = platform(doc_name="Ravi Kumar", name_match=False, course_match=False, score_match=False)
        self.assertEqual((result["verdict"], result["verdict_code"], result["rule"]), ("FORGED", 3, "platform.owner_mismatch"))
        self.assertIn("CRITICAL FORGERY DETECTED", result["message"])
        self.assertIn("Ravi Kumar", result["message"])

    def test_owner_not_compared(self):
        self.assertEqual(platform(name_match=None)["rule"], "platform.owner_unread")

    def test_course_and_score_mismatch_are_suspicious(self):
        self.assertEqual(platform(course_match=False)["rule"], "platform.course_mismatch")
        score = platform(doc_score="98%", score_match=False)
        self.assertEqual((score["verdict"], score["rule"]), ("SUSPICIOUS", "platform.score_mismatch"))
        self.assertEqual(score["message"], "Tampering detected: score on document 98% differs from NPTEL record 83%.")

    def test_score_not_read_on_both_sides_does_not_count(self):
        self.assertEqual(platform(official_score=None, score_match=None)["rule"], "platform.match")

    def test_match(self):
        result = platform()
        self.assertEqual((result["verdict"], result["verdict_color"], result["rule"]), ("VERIFIED", "green", "platform.match"))


class LinkDocumentLookupTests(unittest.TestCase):
    def link(self, **evidence):
        return decide("link", **{"url": "https://issuer.example/badge/1", "supported_host": None, "error": None, "http_status": 200, "page": "Badge", **evidence})["rule"]

    def test_link(self):
        self.assertEqual(self.link(url=""), "link.missing")
        self.assertEqual(self.link(supported_host="credly.com"), "link.code_unreadable")
        self.assertEqual(self.link(error="ConnectTimeout"), "link.unreachable")
        self.assertEqual(self.link(http_status=404), "link.not_found")
        self.assertEqual(decide("link", url="x", supported_host=None, error=None, http_status=404, page="x")["verdict"], "FAKE")
        self.assertEqual(self.link(), "link.unsupported_issuer")

    def test_document(self):
        unreadable = decide("document", engine="RAPIDOCR", error="HTTP 503")
        self.assertEqual((unreadable["verdict"], unreadable["rule"]), ("UNVERIFIED", "document.unreadable"))
        self.assertEqual(decide("document", error=None)["rule"], "document.unmatched")

    def test_lookup(self):
        self.assertEqual(decide("lookup", query="id", government_document=False)["verdict"], "NOT_FOUND")
        self.assertEqual(decide("lookup", query="hash", government_document=False)["rule"], "lookup.hash_not_found")
        self.assertEqual(decide("lookup", query="hash", government_document=True)["verdict"], "VERIFIED")

    def test_unrecognized_qr_shows_its_payload(self):
        result = decide("qr", payload="WIFI:S:Library;T:WPA;;")
        self.assertEqual((result["verdict"], result["rule"]), ("UNVERIFIED", "qr.unrecognized"))
        self.assertIn("WIFI:S:Library", result["message"])


class ScoreComparisonTests(unittest.TestCase):
    def test_compare_scores(self):
        self.assertTrue(compare_scores("83%", "83%"))
        self.assertTrue(compare_scores("83 %", "83%"))
        self.assertFalse(compare_scores("98%", "83%"))
        self.assertIsNone(compare_scores(None, "83%"))
        self.assertIsNone(compare_scores("83%", None))


def nptel_record(**changes):
    return {
        "status": "FOUND", "student_name": "Asha Rao", "course_name": "Programming in Java", "issue_date": None, "score": "83%",
        "url": "https://archive.nptel.ac.in/noc/Ecertificate/?q=NPTEL22CS00S0000000000000001", "source": "NPTEL",
        "detail": "Official certificate image from NPTEL", **changes,
    }


class PlatformEvidenceTests(unittest.TestCase):
    """PlatformCrossVerifier.verify with the platform's answer stubbed: the evidence it collects reaches the right rule."""
    CERT_ID = "NPTEL22CS00S0000000000000001"
    DOCUMENT = {"name": "Asha Rao", "course": "Programming in Java", "score": "83%", "raw_text": "Asha Rao Programming in Java"}

    def verify(self, official, **document):
        with mock.patch.object(cross_verifier, "fetch_official_record", return_value=official):
            return PlatformCrossVerifier.verify("NPTEL", self.CERT_ID, {**self.DOCUMENT, **document})

    def test_genuine(self):
        result = self.verify(nptel_record())
        self.assertEqual((result["verdict"], result["rule"]), ("VERIFIED", "platform.match"))
        self.assertEqual(result["comparison"]["score"], {"document_value": "83%", "official_registry": "83%", "match": True})

    def test_edited_score(self):
        result = self.verify(nptel_record(), score="98%")
        self.assertEqual((result["verdict"], result["rule"]), ("SUSPICIOUS", "platform.score_mismatch"))
        self.assertIn("98%", result["reason"])
        self.assertIn("83%", result["reason"])
        self.assertFalse(result["comparison"]["score"]["match"])

    def test_score_compared_only_when_both_were_read(self):
        result = self.verify(nptel_record(score=None), score="98%")
        self.assertEqual(result["rule"], "platform.match")
        self.assertIsNone(result["comparison"]["score"]["match"])
        self.assertNotIn("score", self.verify(nptel_record(score=None), score=None)["comparison"])

    def test_edited_name(self):
        result = self.verify(nptel_record(), name="Ravi Kumar", raw_text="Ravi Kumar Programming in Java")
        self.assertEqual((result["verdict"], result["rule"]), ("FORGED", "platform.owner_mismatch"))
        self.assertLessEqual(result["match_score"], 0.25)

    def test_not_found(self):
        missing = nptel_record(status="NOT_FOUND", student_name=None, course_name=None, score=None, detail="NPTEL has no certificate with this ID")
        self.assertEqual(self.verify(missing, exact_text=self.CERT_ID)["rule"], "platform.not_found_exact")
        self.assertEqual(self.verify(missing, exact_text="")["rule"], "platform.not_found_ocr_id")


if __name__ == "__main__":
    unittest.main()
