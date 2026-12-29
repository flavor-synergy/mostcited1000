import json
import os
from argparse import Namespace
from datetime import date, timedelta
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from PIL import Image

import mostcited as m


DAY = date(2026, 12, 28)
ROOT = Path(__file__).resolve().parents[1]


def work(n, citations, doi=None, published="2026-06-01", title=None, author="Example Author"):
    return {
        "id": f"https://openalex.org/W{n}", "doi": doi or f"https://doi.org/10.1111/example.{n}",
        "title": title or f"Example scholarly paper {n}", "publication_date": published,
        "cited_by_count": citations, "type": "article", "is_retracted": False,
        "authorships": [{"author": {"display_name": author}, "institutions": [{"display_name": "Example University"}]}],
        "primary_topic": {"display_name": "Example topic", "field": {"display_name": "Medicine", "id": "https://openalex.org/fields/27"}},
    }


class SelectionTests(unittest.TestCase):
    def test_window_inclusive_1000_days(self):
        start, end = m.window(DAY)
        self.assertEqual(start.isoformat(), "2024-04-03")
        self.assertEqual((end - start).days + 1, 1000)
        self.assertIn("from_publication_date:2024-04-03", m.eligible_filter(DAY))
        self.assertIn("to_publication_date:2026-12-28", m.eligible_filter(DAY))
        self.assertIn("is_retracted:false", m.eligible_filter(DAY))

    def test_first_unseen_and_field_rank(self):
        a = work(1, 100)
        b = work(2, 99)
        seen = [m.identity(m.parse_work(a, DAY, 1))]
        def query(params):
            if "primary_topic.field.id" in params["filter"]:
                return {"meta": {"count": 5}}
            return {"results": [a, b], "meta": {"next_cursor": None}}
        selected, raw = m.select_top(DAY, seen, query=query)
        self.assertEqual(selected["openalex_id"], "W2")
        self.assertEqual(selected["overall_order"], 2)
        self.assertEqual(selected["field_rank"], 6)
        self.assertEqual(raw["title"], b["title"])

    def test_pagination_and_doi_alias(self):
        a = work(1, 100)
        alias = work(2, 90, doi="https://DOI.org/10.1111/EXAMPLE.1")
        b = work(3, 80)
        seen = [m.identity(m.parse_work(a, DAY, 1))]
        def query(params):
            if "primary_topic.field.id" in params["filter"]:
                return {"meta": {"count": 0}}
            if params["cursor"] == "*":
                return {"results": [a, alias], "meta": {"next_cursor": "page2"}}
            return {"results": [b], "meta": {"next_cursor": None}}
        selected, _ = m.select_top(DAY, seen, query=query)
        self.assertEqual(selected["openalex_id"], "W3")
        self.assertEqual(selected["overall_order"], 3)

    def test_title_and_first_author_dedup(self):
        old = m.parse_work(work(1, 10, title="A Shared Study: Results"), DAY, 1)
        new = m.parse_work(work(2, 9, title="A shared study results"), DAY, 2)
        self.assertTrue(m.is_featured(new, [m.identity(old)]))
        other = m.parse_work(work(3, 8, title="A shared study results", author="Other Author"), DAY, 3)
        self.assertFalse(m.is_featured(other, [m.identity(old)]))

    def test_first_day_accepted_but_outside_rejected(self):
        for value in ["2024-04-03", DAY.isoformat()]:
            r = work(1, 10, published=value)
            selected, _ = m.select_top(DAY, [], query=lambda q: {"meta": {"count":0}} if "primary_topic.field.id" in q["filter"] else {"results": [r], "meta": {}})
            self.assertEqual(selected["publication_date"], value)
        for value in ["2024-04-02", "2026-12-29"]:
            with self.assertRaises(RuntimeError):
                m.select_top(DAY, [], query=lambda q: {"results": [work(1, 10, published=value)], "meta": {}})

    def test_no_eligible_unseen(self):
        a = work(1, 10)
        history = [m.identity(m.parse_work(a, DAY, 1))]
        self.assertEqual(m.select_top(DAY, history, query=lambda q: {"results": [a], "meta": {}}), (None, None))

    def test_sort_anomaly_rejected(self):
        a, b = work(1, 10), work(2, 20)
        history = [m.identity(m.parse_work(a, DAY, 1))]
        with self.assertRaises(RuntimeError):
            m.select_top(DAY, history, query=lambda q: {"results": [a,b], "meta": {}})


class SummaryTests(unittest.TestCase):
    def setUp(self):
        self.source = {"chunks": [{"id": "abstract", "text": "The study estimated 20 cases in the region during the year."}]}
        self.summary = {s: [] for s in m.SECTIONS}
        self.summary["results"] = [{"text": "The authors estimated 20 cases.", "source_id": "abstract", "evidence": "estimated 20 cases in the region"}]

    def test_abstract_index(self):
        self.assertEqual(m.unpack_abstract({"Hello": [0], "research": [1], "world": [2]}), "Hello research world")

    def test_valid_summary_and_no_quotes_in_public_output(self):
        out = m.validate_summary(self.summary, self.source)
        self.assertEqual(out["limitations"], [])
        self.assertNotIn("evidence", out["results"][0])
        self.assertEqual(out["results"][0]["source_id"], "abstract")

    def test_fabricated_support_rejected(self):
        self.summary["results"][0]["evidence"] = "This exact phrase does not exist."
        with self.assertRaises(ValueError):
            m.validate_summary(self.summary, self.source)

    def test_empty_results_rejected(self):
        self.summary["results"] = []
        with self.assertRaises(ValueError):
            m.validate_summary(self.summary, self.source)

    def test_mocked_api_response_generates_live_draft(self):
        candidate = work(8, 150)
        candidate["abstract_inverted_index"] = {"The": [0], "study": [1], "estimated": [2], "20": [3], "cases": [4], "in": [5], "the": [6, 9], "region": [7], "during": [8], "year.": [10]}
        paper = m.parse_work(candidate, DAY, 1)
        response = {"status": "completed", "output": [{"type": "message", "content": [{"type": "output_text", "text": json.dumps(self.summary)}]}]}
        with tempfile.TemporaryDirectory() as d:
            history = Path(d) / "history.json"
            m.save_json(history, [])
            out = Path(d) / "post"
            with patch.object(m, "select_top", return_value=(paper,candidate)), patch.object(m, "get_evidence", return_value={"mode":"full_text","chunks":self.source["chunks"],"urls":[]}), patch.object(m, "request_json", return_value=response), patch.dict(os.environ, {"OPENAI_API_KEY": "mock-key"}):
                m.generate(Namespace(history=history,date=DAY.isoformat(),preview_only=False,out=out))
            manifest = m.read_json(out/"manifest.json")
            self.assertFalse(manifest["sample"])
            self.assertEqual(manifest["evidence_mode"], "full_text")
            self.assertEqual(manifest["summary"]["results"][0]["text"], "The authors estimated 20 cases.")
            self.assertEqual(m.history_records(history), [])
            self.assertEqual(len(list(out.glob("slide_*.jpg"))), 7)

    def test_missing_full_text_uses_abstract(self):
        with patch.object(m, "europe_pmc_fulltext", return_value=None):
            e = m.get_evidence({"doi": "10.1234/test", "abstract_inverted_index":{"Result": [0], "reported.": [1]}})
        self.assertEqual(e["mode"], "abstract_only")
        self.assertEqual(e["chunks"][0]["text"], "Result reported.")


class FullTextReviewTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.history = self.root / "history.json"
        m.save_json(self.history, [])
        self.work = work(27, 900)
        self.paper = m.parse_work(self.work, DAY, 1)
        self.summary = {s: [] for s in m.SECTIONS}
        self.summary["results"] = [{"text": "A supported result from the paper.", "source_id": "page_2"}]
        self.args = Namespace(history=self.history, date=DAY.isoformat(), preview_only=False, out=self.root/"post")

    def tearDown(self):
        self.tmp.cleanup()

    def test_missing_or_partial_fulltext_stops_and_requests(self):
        for mode in ["abstract_only", "partial_full_text", "unavailable"]:
            with patch.object(m, "select_top", return_value=(self.paper, self.work)), patch.object(m, "get_evidence", return_value={"mode":mode,"chunks":[],"urls":[]}), patch.object(m, "summarize") as summarize:
                with self.assertRaises(m.FullTextRequired):
                    m.generate(self.args)
                summarize.assert_not_called()
                self.assertFalse((self.args.out/"manifest.json").exists())
                self.assertEqual(m.history_records(self.history), [])
                req=m.read_json(m.review_request_path(self.history))
                self.assertEqual(req["reason"], mode)
                self.assertEqual(req["paper"]["openalex_id"], self.paper["openalex_id"])
                self.assertEqual(req["source_url"], m.source_url(self.paper))
                self.assertNotIn("chunks", req)

    def test_review_and_resume_with_fresh_ranking(self):
        m.review_request(self.paper, "abstract_only", self.history)
        pdf=self.root/"private.pdf"
        pdf.write_bytes(b"%PDF-test")
        pages=[{"id":"page_1","text":self.paper["title"]}, {"id":"page_2","text":"Private paper text."}]
        draft=self.root/"review"
        args=Namespace(history=self.history,pdf=pdf,confirm_authorized=True,accept_partial=False,out=draft)
        with patch.object(m,"extract_pdf",return_value=(pages,False)), patch.object(m,"summarize",return_value=self.summary):
            m.manual_pdf_review(args)
        self.assertTrue(m.read_json(draft/"manifest.json")["sample"])
        safe=draft/"reviewed_summary.json"
        self.assertNotIn("Private paper text", safe.read_text())
        with self.assertRaises(RuntimeError):
            m.approve_review(Namespace(history=self.history,draft=safe,confirm=False))
        m.approve_review(Namespace(history=self.history,draft=safe,confirm=True))
        fresh=m.parse_work(work(27, 950), DAY+timedelta(days=1), 2)
        self.args.date=fresh["selected_date"]
        with patch.object(m,"select_top",return_value=(fresh,self.work)), patch.object(m,"get_evidence") as retrieve, patch.object(m,"summarize") as summarize:
            m.generate(self.args)
            retrieve.assert_not_called()
            summarize.assert_not_called()
        manifest=m.read_json(self.args.out/"manifest.json")
        self.assertEqual(manifest["paper"]["selected_date"],fresh["selected_date"])
        self.assertEqual(manifest["paper"]["citations"],950)
        self.assertEqual(manifest["evidence_mode"],"manual_full_text")
        self.assertFalse(m.review_request_path(self.history).exists())
        self.assertEqual(m.history_records(self.history), [])

    def test_different_top_paper_is_not_replaced_with_old_review(self):
        m.review_request(self.paper,"abstract_only",self.history)
        m.save_json(m.reviewed_path(self.history,self.paper["openalex_id"]), {"identity":m.identity(self.paper),"evidence_mode":"manual_full_text","summary":self.summary})
        different=work(29,1000)
        new=m.parse_work(different,DAY,1)
        with patch.object(m,"select_top",return_value=(new,different)), patch.object(m,"get_evidence",return_value={"mode":"abstract_only","chunks":[],"urls":[]}):
            with self.assertRaises(m.FullTextRequired):
                m.generate(self.args)
        self.assertEqual(m.read_json(m.review_request_path(self.history))["paper"]["openalex_id"], "W29")

    def test_wrong_pdf_and_unapproved_partial_are_rejected(self):
        m.review_request(self.paper,"abstract_only",self.history)
        pdf=self.root/"private.pdf"
        pdf.write_bytes(b"%PDF-test")
        args=Namespace(history=self.history,pdf=pdf,confirm_authorized=True,accept_partial=False,out=self.root/"review")
        for pages,incomplete in [([{"id":"page_1","text":"Wrong paper"}],False), ([{"id":"page_1","text":self.paper["title"]}],True)]:
            with patch.object(m,"extract_pdf",return_value=(pages,incomplete)), patch.object(m,"summarize") as summarize:
                with self.assertRaises(RuntimeError):
                    m.manual_pdf_review(args)
                summarize.assert_not_called()

    def test_unauthorized_pdf_and_raw_evidence_rejected(self):
        with self.assertRaises(RuntimeError):
            m.manual_pdf_review(Namespace(history=self.history,confirm_authorized=False))
        self.summary["results"][0]["evidence"]="verbatim source excerpt"
        with self.assertRaises(ValueError):
            m.validate_review_record({"identity":m.identity(self.paper),"evidence_mode":"manual_full_text","summary":self.summary},self.paper)

    def test_abstract_only_package_cannot_be_prepared(self):
        self.args.out.mkdir()
        m.save_json(self.args.out/"manifest.json",{"sample":False,"paper":self.paper,"evidence_mode":"abstract_only"})
        with self.assertRaisesRegex(RuntimeError,"Publishing requires"):
            m.prepare_publish(self.args)

    def test_full_pdf_preferred_over_partial(self):
        candidate=work(27,900)
        candidate["locations"]=[{"is_oa":True,"pdf_url":"https://example.com/partial.pdf"},{"is_oa":True,"pdf_url":"https://example.com/full.pdf"}]
        with patch.object(m,"europe_pmc_fulltext",return_value=None), patch.object(m,"download_public",return_value=b"%PDF"), patch.object(m,"extract_pdf",side_effect=[([{"id":"page_1","text":candidate["title"]+" partial"}],True),([{"id":"page_1","text":candidate["title"]+" complete"}],False)]):
            evidence=m.get_evidence(candidate)
        self.assertEqual(evidence["mode"],"full_text")
        self.assertIn("https://example.com/full.pdf",evidence["urls"])


class RetrievalTests(unittest.TestCase):
    def setUp(self):
        self.paper = work(42, 100)
        self.paragraph = "This fictional experiment describes the protocol and the observed outcome in a simulated sample. " * 15

    def jats(self, doi="10.1111/example.42", body=True):
        p = self.paragraph
        content = f"<body><sec><title>Methods</title><p>{p}</p><p>{p}</p></sec><sec><title>Results</title><p>{p}</p><p>{p}</p></sec></body>" if body else ""
        return f"<article><front><article-meta><article-id pub-id-type='doi'>{doi}</article-id><title-group><article-title>{self.paper['title']}</article-title></title-group><abstract><p>Abstract only.</p></abstract></article-meta></front>{content}<back><ref-list><p>Excluded reference</p></ref-list></back></article>".encode()

    def html(self, doi="10.1111/example.42", full=True):
        p = self.paragraph
        content = ("<h2>Methods</h2>" + f"<p>{p}</p>"*3 + "<h2>Results</h2>" + f"<p>{p}</p>"*3) if full else ""
        return f"<html><head><meta name='citation_doi' content='{doi}'><meta name='citation_title' content='{self.paper['title']}'><meta name='citation_pdf_url' content='/article.pdf'></head><body><article><section class='abstract'><h2>Abstract</h2><h3>Methods</h3><p>{p}</p><h3>Results</h3><p>{p}</p></section>{content}<section class='references'><p>Excluded reference.</p></section></article></body></html>".encode()

    def test_cached_pdf_key_not_saved(self):
        self.paper.update(open_access={"is_oa":True},has_content={"pdf":True})
        pages=[{"id":"page_1","text":self.paper["title"]+" article text"}]
        with patch.dict(os.environ, {"OPENALEX_API_KEY":"test-secret"}), patch.object(m,"download_public",return_value=b"%PDF") as download, patch.object(m,"extract_pdf",return_value=(pages,False)), patch.object(m,"europe_pmc_fulltext") as pmc:
            evidence=m.get_evidence(self.paper)
        self.assertEqual(evidence["mode"],"full_text")
        download.assert_called_once_with("https://content.openalex.org/works/W42.pdf?api_key=test-secret")
        pmc.assert_not_called()
        self.assertNotIn("test-secret",json.dumps(evidence))

    def test_wrong_pdf_cannot_be_used(self):
        self.paper["locations"]=[{"is_oa":True,"pdf_url":"https://example.com/wrong.pdf"}]
        with patch.object(m,"europe_pmc_fulltext",return_value=None), patch.object(m,"download_public",return_value=b"%PDF"), patch.object(m,"extract_pdf",return_value=([{"id":"page_1","text":"A different article"}], False)):
            self.assertEqual(m.get_evidence(self.paper)["mode"],"unavailable")

    def test_europe_pmc_only_exact_open_access(self):
        self.paper["open_access"]={"is_oa": False}
        result={"resultList":{"result":[{"doi":"10.1111/example.99","isOpenAccess":"Y","pmcid":"PMC1"},{"doi":"10.1111/example.42","isOpenAccess":"N","pmcid":"PMC2"},{"doi":"10.1111/example.42","isOpenAccess":"Y","pmcid":"PMC42"}]}}
        with patch.object(m,"request_json",return_value=result), patch.object(m,"download_public",return_value=self.jats()) as download:
            evidence=m.get_evidence(self.paper)
        self.assertEqual(evidence["mode"],"full_text")
        self.assertIn("https://europepmc.org/articles/PMC42", evidence["urls"])
        self.assertIn("PMC42/fullTextXML", download.call_args.args[0])
        self.assertNotIn("Excluded reference",json.dumps(evidence))

    def test_xml_wrong_doi_or_missing_body_rejected(self):
        for data in [self.jats(doi="10.1111/example.99"), self.jats(body=False)]:
            with self.assertRaises(ValueError):
                m.extract_xml_fulltext(data,self.paper,"jats")

    def test_structured_openalex_fallback(self):
        self.paper.update(open_access={"is_oa":True},has_content={"grobid_xml":True})
        p=self.paragraph
        xml=f"<TEI xmlns='http://www.tei-c.org/ns/1.0'><teiHeader><fileDesc><titleStmt><title>{self.paper['title']}</title></titleStmt></fileDesc></teiHeader><text><body><div><head>Methods</head><p>{p}</p><p>{p}</p></div><div><head>Results</head><p>{p}</p></div></body></text></TEI>".encode()
        with patch.dict(os.environ,{"OPENALEX_API_KEY":"test-secret"}), patch.object(m,"europe_pmc_fulltext",return_value=None), patch.object(m,"download_public",return_value=xml) as download:
            evidence=m.get_evidence(self.paper)
        self.assertEqual(evidence["mode"],"full_text")
        self.assertIn("W42.grobid-xml?api_key=",download.call_args.args[0])
        self.assertNotIn("test-secret",json.dumps(evidence))

    def test_verified_publisher_body(self):
        self.paper["locations"]=[{"is_oa":True,"landing_page_url":"https://example.com/paper"}]
        with patch.object(m,"europe_pmc_fulltext",return_value=None), patch.object(m,"download_public",side_effect=[self.html(),RuntimeError("PDF unavailable")]):
            evidence=m.get_evidence(self.paper)
        self.assertEqual(evidence["mode"],"full_text")
        self.assertIn("html_1",json.dumps(evidence))
        self.assertNotIn("Excluded reference",json.dumps(evidence))

    def test_html_abstract_only_and_wrong_doi(self):
        pages, incomplete, links=m.extract_html_fulltext(self.html(full=False),self.paper,"https://example.com/paper")
        self.assertEqual(pages,[])
        self.assertFalse(incomplete)
        self.assertEqual(links,["https://example.com/article.pdf"])
        with self.assertRaises(ValueError):
            m.extract_html_fulltext(self.html(doi="10.1111/example.99"),self.paper,"https://example.com/paper")

    def test_body_truncation_not_full_text(self):
        with patch.object(m,"MAX_TEXT",4000):
            chunks,incomplete=m.extract_xml_fulltext(self.jats(),self.paper,"jats")
        self.assertTrue(incomplete)
        self.assertTrue(chunks)

    def test_public_get_retries_503(self):
        from io import BytesIO
        from unittest.mock import MagicMock
        from urllib.error import HTTPError
        response=BytesIO(b"image bytes")
        response.headers={}
        opener=MagicMock()
        opener.open.side_effect=[HTTPError("https://example.com/?key=secret",503,"busy",{},None),response]
        with patch.object(m,"validate_public_url"), patch.object(m,"build_opener",return_value=opener), patch.object(m.time,"sleep"):
            self.assertEqual(m.download_public("https://example.com/image"),b"image bytes")
        self.assertEqual(opener.open.call_count,2)


class RenderingTests(unittest.TestCase):
    def test_offline_sample_generates_seven_jpegs(self):
        sample = m.read_json(ROOT / "examples/sample.json")
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory)
            m.package_post(sample["paper"], sample["summary"], sample["evidence_mode"], sample["evidence_urls"], out, sample=True)
            for i in range(1,8):
                with Image.open(out/f"slide_{i:02}.jpg") as im:
                    self.assertEqual(im.size,(1080,1350))
                    self.assertEqual(im.format,"JPEG")
            self.assertIn("DESIGN PREVIEW", (out/"caption.txt").read_text(encoding="utf-8"))
            self.assertLess(len((out/"caption.txt").read_text(encoding="utf-8")),2200)
            self.assertTrue(m.read_json(out/"manifest.json")["sample"])

    def test_editorial_order_and_long_metadata(self):
        import render
        sample = m.read_json(ROOT / "examples/sample.json")
        sample["paper"]["title"] = ("A long original research title exploring relationships among observations, "
            "computational models, environmental exposures, uncertainty, longitudinal predictions, "
            "international comparisons and methodological assumptions for assessing population health outcomes "
            "in heterogeneous populations across multiple regions")
        sample["paper"]["journal"] = "International Journal of Interdisciplinary Research in Environmental and Population Health and Scientific Methods"
        sample["paper"]["authors"] = [f"Researcher With a Long Name {i}" for i in range(100)]
        sample["paper"]["institutions"] = [f"Institute for Interdisciplinary Research and Advanced Scientific Methods {i}" for i in range(42)]
        sample["paper"]["taxonomy"]["topic"] = "Large scale international environmental population health epidemiology and quantitative research methods"
        for k in sample["summary"]:
            sample["summary"][k] = [{"text": "The study examined measurements across international regions, assessing multiple factors and interpreting results in light of uncertainty and limitations of the data."}]*3
        order = []
        cover, content, metadata = render.cover, render.content_slide, render.metadata
        def first(manifest):
            order.append("cover")
            return cover(manifest)
        def middle(manifest, index, section, heading):
            order.append(section)
            return content(manifest, index, section, heading)
        def last(manifest):
            order.append("metadata")
            return metadata(manifest)
        with tempfile.TemporaryDirectory() as d, patch.object(render, "cover", first), patch.object(render, "content_slide", middle), patch.object(render, "metadata", last):
            render.render_carousel(sample, d)
            self.assertEqual(len(list(Path(d).glob("slide_*.jpg"))), 7)
        self.assertEqual(order, ["cover", "questions", "methods", "results", "conclusions", "limitations", "metadata"])

    def test_caption_hashtags_change_by_topic(self):
        from render import caption_hashtags, make_caption
        sample = m.read_json(ROOT / "examples/sample.json")
        fixed = "#research #academia #phd #science"
        self.assertTrue(make_caption(sample).endswith(fixed + " #GlobalCancerIncidenceAndScreening"))
        sample["paper"]["taxonomy"]["topic"] = "Flood Risk & Climate Adaptation"
        self.assertTrue(make_caption(sample).endswith(fixed + " #FloodRiskAndClimateAdaptation"))
        sample["paper"]["taxonomy"]["topic"] = "Not indexed"
        self.assertEqual(caption_hashtags(sample["paper"]), fixed + " #Oncology")
        self.assertEqual(caption_hashtags({"taxonomy": {}}), fixed)
        sample["paper"]["taxonomy"]["topic"] = "Machine Learning"
        sample["paper"]["title"] = "A long paper title " * 60
        self.assertTrue(make_caption(sample).endswith(fixed + " #MachineLearning"))

    def test_large_author_list_is_explicit(self):
        from render import bounded_list
        names = [f"Person With Quite A Long Name {i}" for i in range(100)]
        text = bounded_list(names, 150)
        self.assertIn("indexed", text)
        self.assertIn("full list in original paper", text)


class PublishTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.history = Path(self.tmp.name) / "history.json"
        m.save_json(self.history, [])
        self.paper = m.parse_work(work(1, 100), DAY, 1)
        self.pending = m.pending_path(self.history)
        m.save_json(self.pending, {"paper": self.paper, "container_id":"456", "account_id":"123"})
        self.args = Namespace(history=self.history, confirm=True)

    def tearDown(self):
        self.tmp.cleanup()

    @patch.object(m, "today", return_value=DAY)
    @patch.object(m, "ig_account", return_value="123")
    def test_success_records_history(self, a, b):
        calls = []
        def call(path, method="GET", **kwargs):
            calls.append((path, method))
            return {"status_code": "FINISHED"} if method=="GET" else {"id": "789"}
        with patch.object(m, "instagram_call", side_effect=call):
            m.publish(self.args)
        self.assertFalse(self.pending.exists())
        self.assertEqual(m.history_records(self.history)[0]["instagram_media_id"], "789")
        self.assertEqual(calls, [("456","GET"),("123/media_publish","POST")])

    @patch.object(m, "today", return_value=DAY)
    @patch.object(m, "ig_account", return_value="123")
    def test_uncertain_publish_does_not_retry(self, a, b):
        def call(path, method="GET", **kwargs):
            if method=="GET":
                return {"status_code": "FINISHED"}
            raise RuntimeError("timeout")
        with patch.object(m, "instagram_call", side_effect=call) as ig:
            with self.assertRaisesRegex(RuntimeError,"outcome uncertain"):
                m.publish(self.args)
            self.assertTrue(self.pending.exists())
            self.assertIn("attempted_at",m.read_json(self.pending))
            self.assertEqual(m.history_records(self.history),[])
            with self.assertRaisesRegex(RuntimeError,"already occurred"):
                m.publish(self.args)
            self.assertEqual(ig.call_count,2)

    def test_pending_blocks_new_generation(self):
        with self.assertRaisesRegex(RuntimeError,"unresolved"):
            m.generate(Namespace(history=self.history,date=DAY.isoformat(),preview_only=False,out="unused"))

    def test_sample_cannot_be_prepared_for_publication(self):
        self.pending.unlink()
        out=Path(self.tmp.name)/"demo"
        out.mkdir()
        m.save_json(out/"manifest.json",{"sample":True,"paper":self.paper})
        with self.assertRaisesRegex(RuntimeError,"demonstration"):
            m.prepare_publish(Namespace(history=self.history,out=out,image_base_url="https://example.com"))
