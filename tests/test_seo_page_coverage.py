"""Tests for snoozey-seo/scripts/page_coverage.py with a fake website (no network)."""
import contextlib, csv, importlib.util, io, shutil, tempfile, unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("page_coverage", ROOT / "snoozey-seo/scripts/page_coverage.py")
pc = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(pc)

SITE = "https://riverside.example"


def page(title, h1, body, h2="", nav="Home Drain Cleaning Springfield"):
    return (f"<html><head><title>{title}</title><meta name='description' content='About {title}'></head>"
            f"<body><nav>{nav}</nav><h1>{h1}</h1><h2>{h2}</h2><main><p>{body}</p></main>"
            "<script>var drain = 'cleaning';</script><footer>Springfield</footer></body></html>")


LONG = " ".join(["Friendly local plumbers fixing leaks and pipes."] * 12)
PAGES = {
    "/": page("Riverside Plumbing Co | Springfield plumbers", "Plumbers you can call any time",
              LONG + " We also do water heater repair.", h2="Drain cleaning"),
    "/drain-cleaning": page("Drain Cleaning in Springfield", "Drain cleaning", LONG),
    "/drains": page("Blocked drains cleared | Drain Cleaning", "Drain cleaning done fast", LONG),
    "/water-heaters": page("Hot water help", "Our services", LONG + " Water heater repairs too."),
    "/shelbyville": page("Plumber in Shelbyville", "Shelbyville plumbing", "Tiny page."),
    "/private/admin": page("Secret", "Secret", LONG),
}
SITEMAP_INDEX = f"""<?xml version="1.0"?><sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
<sitemap><loc>{SITE}/pages.xml</loc></sitemap></sitemapindex>"""
SITEMAP = ("<?xml version='1.0'?><urlset xmlns='http://www.sitemaps.org/schemas/sitemap/0.9'>"
           + "".join(f"<url><loc>{SITE}{p}</loc></url>" for p in PAGES)
           + f"<url><loc>{SITE}/brochure.pdf</loc></url><url><loc>https://other.example/x</loc></url></urlset>")
ROBOTS = "User-agent: *\nDisallow: /private/\n\nUser-agent: SomeBot\nDisallow: /\n\nSitemap: " + SITE + "/index.xml\n"


def fake_fetch(with_sitemap=True):
    calls = []

    def fetch(url, timeout=20):
        calls.append(url)
        path = url.replace(SITE, "") or "/"
        if path == "/robots.txt":
            text = ROBOTS if with_sitemap else "User-agent: *\nDisallow: /private/\n"
            return {"status": 200, "url": url, "type": "text/plain", "text": text}
        if with_sitemap and path == "/index.xml":
            return {"status": 200, "url": url, "type": "application/xml", "text": SITEMAP_INDEX}
        if with_sitemap and path == "/pages.xml":
            return {"status": 200, "url": url, "type": "application/xml", "text": SITEMAP}
        if path in PAGES:
            html = PAGES[path]
            if not with_sitemap and path == "/":
                html = html.replace("<main>", "<main><a href='/drain-cleaning'>d</a><a href='/drains#top'>x</a>"
                                    "<a href='/private/admin'>p</a><a href='https://other.example/'>o</a>")
            return {"status": 200, "url": url, "type": "text/html", "text": html}
        return {"status": 404, "url": url, "type": "text/html", "text": ""}

    return fetch, calls


class Matching(unittest.TestCase):
    def test_plural_and_whole_words(self):
        self.assertTrue(pc.contains("Blocked drains cleared", "drain"))
        self.assertTrue(pc.contains("Water Heater Repairs", "water heater repair"))
        self.assertFalse(pc.contains("drainage experts", "drain"))
        self.assertFalse(pc.contains("", "drain"))

    def test_placements(self):
        p = {"url": SITE + "/drain-cleaning", "title": "Drain Cleaning", "h1": ["Drain cleaning"], "h2": [],
             "main_text": ""}
        self.assertEqual(pc.placement(p, "drain cleaning")[0], "owned")
        p2 = {"url": SITE + "/x", "title": "Plumbing", "h1": ["Plumbing"], "h2": ["Drain cleaning"], "main_text": ""}
        self.assertEqual(pc.placement(p2, "drain cleaning")[0], "featured")
        p3 = {"url": SITE + "/x", "title": "Plumbing", "h1": [], "h2": [], "main_text": "we do drain cleaning"}
        self.assertEqual(pc.placement(p3, "drain cleaning")[0], "passing")
        self.assertEqual(pc.placement(p3, "roofing")[0], "absent")

    def test_robots(self):
        r = pc.Robots(ROBOTS + "User-agent: *\nAllow: /private/open\n")
        self.assertFalse(r.allowed(SITE + "/private/admin"))
        self.assertTrue(r.allowed(SITE + "/drains"))
        self.assertEqual(r.sitemaps, [SITE + "/index.xml"])
        w = pc.Robots("User-agent: *\nDisallow: /*.php$\n")
        self.assertFalse(w.allowed(SITE + "/a/b.php"))
        self.assertTrue(w.allowed(SITE + "/a/b.php5"))


class EndToEnd(unittest.TestCase):
    def run_main(self, with_sitemap=True):
        fetch, calls = fake_fetch(with_sitemap)
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        out = io.StringIO()
        with mock.patch.object(pc, "fetch", fetch), contextlib.redirect_stdout(out):
            code = pc.main(["--site", SITE, "--term", "drain cleaning", "--term", "water heater repair",
                            "--term", "roof repair", "--towns", "Springfield, Shelbyville, Capital City",
                            "--out", str(tmp)])
        return code, tmp, calls, out.getvalue()

    def test_sitemap_run(self):
        code, tmp, calls, printed = self.run_main()
        self.assertEqual(code, 0)
        for name in ("pages.csv", "coverage.csv", "towns.csv", "report.md"):
            self.assertTrue((tmp / name).is_file())
            self.assertIn(name, printed)
        self.assertNotIn(SITE + "/private/admin", calls)
        self.assertNotIn(SITE + "/brochure.pdf", calls)
        cov = {r["term"]: r for r in csv.DictReader(io.StringIO((tmp / "coverage.csv").read_text()))}
        self.assertEqual(cov["drain cleaning"]["placement"], "owned")
        self.assertEqual(cov["drain cleaning"]["owner_pages"], "2")
        self.assertEqual(cov["drain cleaning"]["best_page"], SITE + "/drain-cleaning")
        self.assertEqual(cov["water heater repair"]["placement"], "passing")
        self.assertEqual(cov["roof repair"]["placement"], "absent")
        towns = {r["town"]: r for r in csv.DictReader(io.StringIO((tmp / "towns.csv").read_text()))}
        self.assertEqual(towns["Capital City"]["pages"], "0")
        self.assertEqual(towns["Shelbyville"]["pages"], "1")
        report = (tmp / "report.md").read_text()
        self.assertIn("Overlap", report)
        self.assertIn("Towns never named in a title, H1 or URL: Capital City", report)
        self.assertIn("may be built in the browser, check in Chrome", report)
        self.assertIn("/shelbyville", report.split("Light HTML")[1])

    def test_nav_and_script_not_counted(self):
        p = pc.parse_page({"status": 200, "url": SITE, "type": "text/html", "text": PAGES["/water-heaters"]})
        self.assertNotIn("Drain", p["main_text"])
        self.assertNotIn("var drain", p["main_text"])

    def test_crawl_fallback(self):
        code, tmp, calls, _ = self.run_main(with_sitemap=False)
        self.assertEqual(code, 0)
        self.assertIn(SITE + "/drains", calls)
        self.assertNotIn(SITE + "/private/admin", calls)
        self.assertFalse(any("other.example" in c for c in calls))
        self.assertIn("crawl", (tmp / "report.md").read_text())

    def test_bad_input(self):
        with self.assertRaises(SystemExit) as ctx, contextlib.redirect_stderr(io.StringIO()):
            pc.main(["--site", SITE])
        self.assertNotEqual(ctx.exception.code, 0)


if __name__ == "__main__":
    unittest.main()
