import csv, tempfile
from pathlib import Path
from unittest import mock
from django.test import TestCase, override_settings
from desk import collector, importer, sharing
from desk.models import Source, Update

HEAD = ["type", "source", "date", "title", "pdf_url", "file", "status"]

@override_settings(MEDIA_ROOT=tempfile.mkdtemp())
class ImportTests(TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        (self.root / "a.pdf").write_bytes(sharing.make_pdf("a", "Notification text long enough to read " * 5))
        (self.root / "circulars").mkdir()
        (self.root / "circulars" / "b.pdf").write_bytes(sharing.make_pdf("b", "Circular text long enough to read " * 5))
        self.write([["notification", "notifications", "2026-12-04", "Notification No. 164/2026 [F. No. 1]", "", "a.pdf", "Already present"],
                    ["circular", "circulars", "2026-09-01", "Circular No. 7/2026: Extension", "https://evil.example/x", "circulars\\b.pdf", "Downloaded"],
                    ["notification", "notifications", "2026-12-04", "Outside", "", "../x.pdf", "Downloaded"],
                    ["press release", "press_releases", "", "Source collection", "", "", "Source failed: boom"]])

    def write(self, rows):
        with (self.root / "manifest.csv").open("w", newline="", encoding="utf-8-sig") as f:
            csv.writer(f).writerows([HEAD] + rows)

    def run_import(self):
        with mock.patch.object(importer, "folder", return_value=self.root), \
             mock.patch.object(collector, "fetch", side_effect=AssertionError("no web requests")):
            return importer.run_once()

    def test_import_once_and_report_problems(self):
        added, errors, _ = self.run_import()
        self.assertEqual(sorted(u.number for u in added), ["164/2026", "7/2026"])
        self.assertTrue(all(u.pdf and collector.official(u.official_link) for u in added))
        self.assertEqual(len(errors), 1)  # press release failure is not an error
        self.assertTrue(Source.objects.get(name="Income Tax").failed)
        self.assertEqual(self.run_import()[0], [])
        self.assertEqual(Update.objects.count(), 2)

    def test_changed_file_is_marked_amended(self):
        self.run_import()
        (self.root / "a.pdf").write_bytes(sharing.make_pdf("a", "Corrected text long enough to read " * 5))
        self.run_import()
        self.assertEqual(Update.objects.get(number="164/2026").state, "amended")
        self.assertEqual(Update.objects.count(), 2)

    def test_missing_folder_is_reported(self):
        self.root = self.root / "missing"
        self.assertIn("manifest", self.run_import()[1][0])

    def test_broken_characters_are_replaced_and_flagged(self):
        page = mock.Mock(**{"extract_text.return_value": "Readable notification text " * 5 + "\ud83d"})
        with mock.patch("pypdf.PdfReader", return_value=mock.Mock(pages=[page])):
            added, _, _ = self.run_import()
        self.assertEqual(len(added), 2)
        self.assertTrue(all(u.needs_manual_review for u in Update.objects.all()))

    def test_gst_is_marked_in_development(self):
        from django.contrib.auth.models import User
        self.run_import()
        self.client.force_login(User.objects.create_user("a", password="x", is_staff=True))
        for url in ("/?tab=gst", "/?authority=CBIC"):
            page = self.client.get(url, follow=True)
            self.assertEqual(page.redirect_chain[-1][0], "/")
            self.assertContains(page, "development phase")
        page = self.client.get("/")
        self.assertNotContains(page, "GSTN:")
        self.assertNotContains(page, "ALERT: CBIC")
        self.assertNotContains(page, "could not download all press releases")
        self.assertNotContains(page, "upload them manually")
        self.assertContains(self.client.get("/?type=Press+release"), "upload them manually")
