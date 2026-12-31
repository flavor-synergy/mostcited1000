"""Offline regression tests for bounded summary repair and publication hold."""
import copy
import io
import json
import os
import tempfile
import unittest
from argparse import Namespace
from contextlib import redirect_stderr
from pathlib import Path
from unittest.mock import patch
import mostcited as m
from test_mostcited import DAY, work


class ValidationRepairTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.history = Path(self.tmp.name) / "history.json"
        m.save_json(self.history, [])
        self.args = Namespace(history=self.history, date=DAY.isoformat(),
                              preview_only=False, out=Path(self.tmp.name)/"post")
        self.work = work(42, 100)
        self.paper = m.parse_work(self.work, DAY, 1)
        self.evidence = {"mode": "full_text", "urls": ["https://example.com/first.pdf"],
                         "source_ref": "https://example.com/first.pdf",
                         "chunks": [{"id": "page_1", "text": "The trial included 40 volunteers. The authors measured a change of 20 units."}]}
        self.alternative = {"mode": "full_text", "urls": ["https://example.com/body"],
                            "source_ref": "https://example.com/body",
                            "chunks": [{"id": "xml_1", "text": "The measured change was 20 units among the volunteers."}]}
        self.good = {section: [] for section in m.SECTIONS}
        self.good["results"] = [{"text": "The measured change was 20 units.",
                                 "source_id": "page_1", "evidence": "measured a change of 20 units"}]
        self.bad = copy.deepcopy(self.good)
        self.bad["results"][0]["evidence"] = "FAKE_PRIVATE_MARKER is not in the paper."
        self.bad["methods"] = [{"text": "x"*191, "source_id": "fake_id", "evidence": "short"}]

    @staticmethod
    def response(summary):
        return {"status": "completed", "output": [{"type": "message", "content":
                [{"type": "output_text", "text": json.dumps(summary)}]}]}

    def test_all_issues_specific_and_no_raw_text(self):
        with self.assertRaises(m.SummaryValidationFailed) as err:
            m.validate_summary(self.bad, self.evidence)
        msg = str(err.exception)
        self.assertIn("methods bullet 1: bullet has 191", msg)
        self.assertIn("methods bullet 1: unknown source_id", msg)
        self.assertIn("methods bullet 1: evidence has 5", msg)
        self.assertIn("results bullet 1: evidence is not a contiguous exact match", msg)
        self.assertNotIn("FAKE_PRIVATE_MARKER", msg)
        self.assertNotIn("fake_id", msg)

    def test_valid_first_attempt_only_one_call(self):
        with patch.dict(os.environ, {"OPENAI_API_KEY":"test-secret"}), patch.object(m, "request_json", return_value=self.response(self.good)) as api:
            result = m.summarize(self.paper, self.evidence)
        self.assertEqual(api.call_count, 1)
        self.assertNotIn("evidence", result["results"][0])

    def test_retry_receives_specific_feedback_and_draft(self):
        logs = io.StringIO()
        with redirect_stderr(logs), patch.dict(os.environ, {"OPENAI_API_KEY":"test-secret"}), patch.object(m, "request_json", side_effect=[self.response(self.bad), self.response(self.good)]) as api:
            result = m.summarize(self.paper, self.evidence)
        second = json.loads(api.call_args_list[1].kwargs["payload"]["input"])
        self.assertIn("methods bullet 1: bullet has 191", " ".join(second["validation_feedback"]))
        self.assertEqual(second["previous_draft"], self.bad)
        self.assertNotIn("FAKE_PRIVATE_MARKER", logs.getvalue())
        self.assertNotIn("test-secret", logs.getvalue())
        self.assertEqual(result["results"][0]["source_id"], "page_1")

    def test_invalid_types_do_not_pass(self):
        for v in [None, [], {"questions": []}]:
            with self.assertRaises(m.SummaryValidationFailed):
                m.validate_summary(v, self.evidence)
        draft = copy.deepcopy(self.good)
        draft["results"][0]["text"] = 25
        with self.assertRaises(m.SummaryValidationFailed):
            m.validate_summary(draft, self.evidence)

    def run_generation(self, responses, alternate):
        with patch.dict(os.environ, {"OPENAI_API_KEY":"test-secret"}), patch.object(m, "select_top", return_value=(self.paper,self.work)), patch.object(m, "get_evidence", side_effect=[self.evidence,alternate]) as get, patch.object(m, "request_json", side_effect=[self.response(x) for x in responses]) as api, patch.object(m, "package_post") as package, patch.object(m, "find_social_accounts", return_value=[]):
            try:
                m.generate(self.args)
                held = False
            except m.FullTextRequired:
                held = True
            return held, get, api, package

    def test_alternative_uses_different_verified_full_text(self):
        good_alt = copy.deepcopy(self.good)
        good_alt["results"][0].update(source_id="xml_1", evidence="measured change was 20 units")
        held, get, api, package = self.run_generation([self.bad,self.bad,good_alt], self.alternative)
        self.assertFalse(held)
        self.assertEqual(api.call_count,3)
        self.assertEqual(get.call_args.kwargs["exclude_urls"],(self.evidence["source_ref"],))
        final = json.loads(api.call_args.kwargs["payload"]["input"])
        self.assertNotIn("previous_draft", final)
        self.assertEqual(final["excerpts"], self.alternative["chunks"])
        self.assertEqual(package.call_args.args[3], self.alternative["urls"])
        self.assertEqual(m.history_records(self.history), [])

    def test_no_complete_alternative_retries_original_with_feedback(self):
        partial = {**self.alternative, "mode":"partial_full_text"}
        held, get, api, package = self.run_generation([self.bad,self.bad,self.good], partial)
        self.assertFalse(held)
        self.assertEqual(api.call_count,3)
        self.assertEqual(json.loads(api.call_args.kwargs["payload"]["input"])["excerpts"],self.evidence["chunks"])
        self.assertEqual(package.call_args.args[3], self.evidence["urls"])

    def test_three_failures_hold_and_persist_only_safe_diagnostics(self):
        held, get, api, package = self.run_generation([self.bad]*3,self.alternative)
        self.assertTrue(held)
        self.assertEqual(api.call_count,3)
        package.assert_not_called()
        req = m.read_json(m.review_request_path(self.history))
        self.assertEqual(req["reason"],"summary_validation_failed")
        self.assertIn("results bullet 1", " ".join(req["validation_issues"]))
        self.assertNotIn("FAKE_PRIVATE_MARKER",json.dumps(req))
        self.assertNotIn("chunks",req)
        self.assertFalse(m.pending_path(self.history).exists())
        self.assertEqual(m.history_records(self.history), [])

    def test_alternative_excludes_primary_url_and_duplicate_pdf_text(self):
        self.work.update(open_access={"is_oa":True},has_content={"pdf":True})
        self.work["locations"] = [{"is_oa": True, "pdf_url": "https://example.com/mirror.pdf"},
                                  {"is_oa": True, "pdf_url": "https://example.com/different.pdf"}]
        first = [{"id":"page_1","text":self.work["title"]+" Same PDF text."}]
        second = [{"id":"page_1","text":self.work["title"]+" Cleaner PDF text."}]
        cache = "https://content.openalex.org/works/W42.pdf"
        with patch.dict(os.environ,{"OPENALEX_API_KEY":"test-secret"}), patch.object(m,"europe_pmc_fulltext",return_value=None), patch.object(m,"download_public",return_value=b"%PDF") as download, patch.object(m,"extract_pdf",side_effect=[(first,False),(second,False)]):
            e=m.get_evidence(self.work,exclude_urls=(cache,),exclude_chunks=first)
        self.assertEqual(e["source_ref"],"https://example.com/different.pdf")
        self.assertEqual(download.call_count,2)
        self.assertEqual(e["chunks"],second)

    def test_without_optional_attribution_files(self):
        with patch.object(m,"ROOT",Path(self.tmp.name)):
            self.assertEqual(m.find_social_accounts(self.work),[])
        # A normal untagged manifest should not import the optional social module.
        out=self.args.out
        out.mkdir()
        m.save_json(out/"manifest.json",{"sample":False,"paper":self.paper,"evidence_mode":"full_text"})
        (out/"caption.txt").write_text("Research paper")
        for i in range(1,8):
            (out/f"slide_{i:02}.jpg").write_bytes(b"image")
        self.args.image_base_url="https://example.com"
        with patch.object(m,"ROOT",Path(self.tmp.name)), patch.object(m,"today",return_value=DAY), patch.object(m,"ig_account",return_value="123"), patch.object(m,"download_public",return_value=b"image"), patch.object(m,"instagram_call",return_value={"id":"456"}) as api, patch.object(m,"poll_container"):
            m.prepare_publish(self.args)
        self.assertEqual(api.call_count,8)
        self.assertTrue(m.pending_path(self.history).exists())
        self.assertFalse(any("user_tags" in c.kwargs["payload"] for c in api.call_args_list))

if __name__=="__main__":
    unittest.main()
