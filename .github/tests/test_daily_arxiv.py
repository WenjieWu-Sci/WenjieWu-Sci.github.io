"""Exercise the production entry point without network or modifying the archive."""
import datetime
import json
import os
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch

import arxiv
import requests
import daily_arxiv

SCRIPT = Path(daily_arxiv.__file__).resolve()

class DailyArxivTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.previous_cwd = Path.cwd()
        self.addCleanup(os.chdir, self.previous_cwd)
        os.chdir(self.tmp.name)
        Path("_pages").mkdir()
        self.archive = Path("cv-arxiv-daily.json")
        self.page = Path("_pages/cv_arxiv_daily.md")
        self.archive.write_text(json.dumps({"neutrino": {"old": "historic paper\n"}}))

    def result(self, number, title, days_ago=0, version=1):
        date = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=days_ago)
        return arxiv.Result(
            entry_id=f"https://arxiv.org/abs/2612.{number:05d}v{version}",
            published=date, updated=date, title=title,
            authors=[arxiv.Result.Author("Fixture Author")],
            summary="A fixture | with_escaped text.", primary_category="hep-ex",
        )

    def fixture_results(self, search):
        self.assertIsInstance(search, arxiv.Search)
        self.assertEqual(search.max_results, 100)
        if search.query == "all:neutrino":
            return iter([self.result(99991, "new neutrino"),
                         self.result(99994, "too old", days_ago=10)])
        if search.query.startswith('all:"dark matter"'):
            return iter([self.result(99992, "new dark matter")])
        if search.query.startswith("all:supernova"):
            return iter([self.result(99993, "new supernova")])
        self.fail(f"Unexpected query: {search.query}")

    def run_entrypoint(self):
        with patch.object(arxiv.Client, "results", side_effect=self.fixture_results) as calls:
            runpy.run_path(str(SCRIPT), run_name="__main__")
            self.assertEqual(calls.call_count, 3)

    def test_entrypoint_preserves_archive_and_idempotency(self):
        self.run_entrypoint()
        first = json.loads(self.archive.read_text())
        self.assertEqual(first["neutrino"]["old"], "historic paper\n")
        self.assertEqual(set(first["neutrino"]), {"old", "2612.99991"})
        self.assertEqual(set(first["dark matter"]), {"2612.99992"})
        self.assertEqual(set(first["supernova"]), {"2612.99993"})
        markdown = self.page.read_text()
        for title in ("historic paper", "new neutrino", "new dark matter", "new supernova"):
            self.assertIn(title, markdown)
        self.assertNotIn("too old", markdown)
        self.run_entrypoint()
        self.assertEqual(json.loads(self.archive.read_text()), first)
        self.assertEqual(self.page.read_text(), markdown)

    def test_real_arxiv_client_parses_atom_response(self):
        now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        atom = f"""<?xml version="1.0" encoding="UTF-8"?>
        <feed xmlns="http://www.w3.org/2005/Atom"
              xmlns:opensearch="http://a9.com/-/spec/opensearch/1.1/">
          <title>fixture</title><id>http://arxiv.org/api/fixture</id><updated>{now}</updated>
          <opensearch:totalResults>1</opensearch:totalResults>
          <opensearch:startIndex>0</opensearch:startIndex>
          <opensearch:itemsPerPage>1</opensearch:itemsPerPage>
          <entry>
            <id>https://arxiv.org/abs/2612.99995v1</id>
            <updated>{now}</updated><published>{now}</published>
            <title>Atom fixture paper</title><summary>Test abstract</summary>
            <author><name>Fixture Author</name></author>
            <category term="hep-ex" />
          </entry>
        </feed>"""
        response = requests.Response()
        response.status_code = 200
        response._content = atom.encode("utf-8")
        with patch.object(requests.Session, "get", return_value=response) as get:
            result = daily_arxiv.get_daily_papers(
                "neutrino", "all:neutrino", max_results=1,
                client=arxiv.Client(delay_seconds=0, num_retries=0),
            )
            self.assertIn("Atom fixture paper", result["neutrino"]["2612.99995"])
            self.assertEqual(get.call_count, 1)

    def test_missing_archive_creates_file(self):
        self.archive.unlink()
        self.run_entrypoint()
        self.assertEqual(len(json.loads(self.archive.read_text())["neutrino"]), 1)

    def test_failed_query_does_not_modify_files(self):
        old = self.archive.read_bytes()
        self.page.write_text("old page")
        with patch.object(arxiv.Client, "results", side_effect=[
            self.fixture_results(arxiv.Search(query="all:neutrino", max_results=100)),
            RuntimeError("fixture failure"),
        ]):
            with self.assertRaisesRegex(RuntimeError, "fixture failure"):
                runpy.run_path(str(SCRIPT), run_name="__main__")
        self.assertEqual(self.archive.read_bytes(), old)
        self.assertEqual(self.page.read_text(), "old page")

    def test_corrupt_archive_remains_untouched(self):
        damaged = b"{broken"
        self.archive.write_bytes(damaged)
        with self.assertRaises(json.JSONDecodeError):
            daily_arxiv.update_json_file(str(self.archive), [])
        self.assertEqual(self.archive.read_bytes(), damaged)

    def test_serialization_error_preserves_archive(self):
        old = self.archive.read_bytes()
        with self.assertRaises(TypeError):
            daily_arxiv.update_json_file(str(self.archive), [{"neutrino": {"bad": object()}}])
        self.assertEqual(self.archive.read_bytes(), old)

if __name__ == "__main__":
    unittest.main()
