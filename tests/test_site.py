import http.client
from html.parser import HTMLParser
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from urllib.parse import unquote, urlsplit
from unittest.mock import patch

from tools import serve


EXPECTED_PAGES = (
    "index.html",
    "ayarlar.html",
    "gizlilik.html",
    "nasil-calisir.html",
    "404.html",
    "en/index.html",
    "en/settings.html",
    "en/privacy.html",
    "en/how-it-works.html",
)
LOCAL_ASSET_SUFFIXES = {
    ".css", ".js", ".svg", ".png", ".jpg", ".jpeg", ".webp", ".gif",
    ".ico", ".woff", ".woff2", ".ttf",
}


class LocalAssetParser(HTMLParser):
    """Collect local asset URLs without treating navigation routes as assets."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.references = []

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        for attribute in ("href", "src"):
            value = attributes.get(attribute)
            if not value:
                continue
            value = value.strip()
            parsed = urlsplit(value)
            if parsed.scheme or parsed.netloc or not parsed.path:
                continue
            path = unquote(parsed.path)
            if attribute == "href" and Path(path).suffix.lower() not in LOCAL_ASSET_SUFFIXES:
                continue
            self.references.append((tag, attribute, value))


class BuildTest(unittest.TestCase):
    def build_site(self, out):
        subprocess.run(
            [sys.executable, "tools/build.py"],
            check=True,
            cwd=serve.ROOT,
            env={**os.environ, "NX_OUT": str(out), "PYTHONUTF8": "1"},
            capture_output=True,
            text=True,
        )

    def test_build(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "preview"
            self.build_site(out)
            for path in ("index.html", "en/index.html", "404.html"):
                self.assertIn("<html", (out / path).read_text(encoding="utf-8"))
            self.assertTrue((out / "assets/app.js").is_file())

    def test_expected_turkish_and_english_pages_exist_and_are_nonempty(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "preview"
            self.build_site(out)
            for relative_path in EXPECTED_PAGES:
                with self.subTest(page=relative_path):
                    page = out / relative_path
                    self.assertTrue(page.is_file(), f"Missing generated page: {relative_path}")
                    self.assertTrue(page.read_text(encoding="utf-8").strip(), f"Empty generated page: {relative_path}")

    def test_built_pages_reference_existing_local_assets(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "preview"
            self.build_site(out)
            root = out.resolve()
            html_pages = sorted(out.rglob("*.html"))
            self.assertTrue(html_pages, "The build did not produce any HTML pages.")

            for page in html_pages:
                parser = LocalAssetParser()
                parser.feed(page.read_text(encoding="utf-8"))
                for tag, attribute, value in parser.references:
                    parsed_path = unquote(urlsplit(value).path)
                    target = (root / parsed_path.lstrip("/")) if parsed_path.startswith("/") else (page.parent / parsed_path)
                    target = target.resolve()
                    with self.subTest(page=page.relative_to(root), tag=tag, attribute=attribute, reference=value):
                        try:
                            target.relative_to(root)
                        except ValueError:
                            self.fail(f"Local asset escapes build output: {value!r} in {page.relative_to(root)}")
                        self.assertTrue(target.is_file(), f"Missing local asset {value!r} referenced by {page.relative_to(root)}")


class PreviewTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "site"
        self.root.mkdir()
        self.outside = self.root.parent / "outside.html"
        self.outside.write_text("outside")
        self.enterContext(patch.object(serve, "SITE", self.root))
        server = serve.http.server.ThreadingHTTPServer(("127.0.0.1", 0), serve.H)
        self.addCleanup(server.server_close)
        thread = threading.Thread(target=server.serve_forever, args=(0.02,))
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        self.address = server.server_address

    def request(self, path, method="GET"):
        conn = http.client.HTTPConnection(*self.address, timeout=3)
        try:
            conn.request(method, path)
            response = conn.getresponse()
            return response.status, response.read()
        finally:
            conn.close()

    def test_preview(self):
        (self.root / "index.html").write_text("home")
        (self.root / "404.html").write_text("missing")
        (self.root / "page.html").write_text("page")
        (self.root / "en").mkdir()
        (self.root / "en/index.html").write_text("english")
        self.assertEqual(self.request("/"), (200, b"home"))
        self.assertEqual(self.request("/page?q=test"), (200, b"page"))
        self.assertEqual(self.request("/en"), (200, b"english"))
        self.assertEqual(self.request("/en/"), (200, b"english"))
        self.assertEqual(self.request("/unknown"), (404, b"missing"))
        self.assertEqual(self.request("/unknown", "HEAD"), (404, b""))
        for path in ["/../outside", "/%2e%2e/outside.html", "/..%5coutside.html"]:
            self.assertEqual(self.request(path)[0], 400)

    def test_links_outside_preview(self):
        try:
            (self.root / "link.html").symlink_to(self.outside)
        except OSError as error:
            self.skipTest(str(error))
        for path in ["/link", "/link.html"]:
            self.assertEqual(self.request(path)[0], 403)
        (self.root / "404.html").symlink_to(self.outside)
        self.assertEqual(self.request("/unknown")[0], 404)
        self.assertNotIn(b"outside", self.request("/unknown")[1])
