"""Tests for snoozey-seo/scripts/map_grid.py with mocked Places API calls."""
import contextlib, importlib.util, io, json, math, os, shutil, tempfile, unittest, urllib.error
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("map_grid", ROOT / "snoozey-seo/scripts/map_grid.py")
mg = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(mg)

LAT, LNG = 39.78, -89.65
TARGET = "place-riverside"


def miles_between(a_lat, a_lng, b_lat, b_lng):
    p1, p2 = math.radians(a_lat), math.radians(b_lat)
    dp, dl = p2 - p1, math.radians(b_lng - a_lng)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * mg.EARTH_RADIUS_M * math.asin(math.sqrt(h)) / mg.METRES_PER_MILE


class FakeResponse:
    def __init__(self, data):
        self.body = json.dumps(data).encode()

    def read(self, *a):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def places_for(lat, lng):
    """Target is 1st near the centre, 8th a bit further out, missing at the far corners."""
    d = miles_between(LAT, LNG, lat, lng)
    others = [{"id": f"other-{i}"} for i in range(19)]
    if d < 0.1:
        return {"places": [{"id": TARGET}] + others}
    if d < 3:
        return {"places": others[:7] + [{"id": TARGET}] + others[7:]}
    return {"places": others}


class Geometry(unittest.TestCase):
    def test_grid_spacing_with_cos_correction(self):
        points, step = mg.grid_points(LAT, LNG, 5, 4)
        self.assertEqual(len(points), 25)
        centre = [p for p in points if p["row"] == 2 and p["col"] == 2][0]
        self.assertAlmostEqual(centre["lat"], LAT, places=6)
        self.assertAlmostEqual(centre["lng"], LNG, places=6)
        east = [p for p in points if p["row"] == 2 and p["col"] == 4][0]
        north = [p for p in points if p["row"] == 0 and p["col"] == 2][0]
        self.assertAlmostEqual(miles_between(LAT, LNG, east["lat"], east["lng"]), 4, delta=0.01)
        self.assertAlmostEqual(miles_between(LAT, LNG, north["lat"], north["lng"]), 4, delta=0.01)
        self.assertGreater(north["lat"], LAT)
        self.assertGreater(abs(east["lng"] - LNG), abs(north["lat"] - LAT))  # longitude degrees are shorter
        self.assertAlmostEqual(step, 2 * mg.METRES_PER_MILE)

    def test_rank_of(self):
        self.assertEqual(mg.rank_of("b", {"places": [{"id": "a"}, {"id": "b"}]}), 2)
        self.assertIsNone(mg.rank_of("z", {"places": [{"id": "a"}]}))
        self.assertIsNone(mg.rank_of("z", {}))


class Scan(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        patcher = mock.patch.dict(os.environ, {"GOOGLE_MAPS_API_KEY": "fake-maps-key"})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.requests = []

    def urlopen(self, req, timeout=None):
        self.requests.append(req)
        body = json.loads(req.data)
        c = body["locationBias"]["circle"]["center"]
        return FakeResponse(places_for(c["latitude"], c["longitude"]))

    def run_main(self, args, urlopen=None):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch("urllib.request.urlopen", urlopen or self.urlopen), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = mg.main(args)
        return code, out.getvalue(), err.getvalue()

    def scan_args(self, *extra):
        return ["scan", "--place-id", TARGET, "--center-lat", str(LAT), "--center-lng", str(LNG),
                "--grid-size", "3", "--radius-miles", "4", "--query", "plumber", "--out", str(self.tmp),
                "--pause", "0", *extra]

    def test_dry_run_and_plan_send_nothing(self):
        code, out, _ = self.run_main(self.scan_args("--dry-run"))
        self.assertEqual(code, 0)
        self.assertEqual(self.requests, [])
        self.assertIn("9 Places API call(s)", out)
        self.assertIn("estimate, check current pricing", out)
        code, out, _ = self.run_main(["plan", "--center-lat", str(LAT), "--center-lng", str(LNG),
                                      "--grid-size", "5", "--query", "a", "--query", "b"])
        self.assertIn("50 Places API call(s)", out)
        self.assertEqual(self.requests, [])

    def test_scan_render_and_reuse(self):
        code, _, _ = self.run_main(self.scan_args())
        self.assertEqual(code, 0)
        self.assertEqual(len(self.requests), 9)
        req = self.requests[0]
        self.assertEqual(req.full_url, mg.SEARCH_URL)
        self.assertEqual(req.get_header("X-goog-fieldmask"), "places.id")
        self.assertEqual(req.get_header("X-goog-api-key"), "fake-maps-key")
        body = json.loads(req.data)
        self.assertEqual(body["textQuery"], "plumber")
        self.assertEqual(body["pageSize"], 20)
        self.assertLessEqual(body["locationBias"]["circle"]["radius"], 50000)

        result = json.loads((self.tmp / "plumber.json").read_text())
        self.assertEqual(result["grid_size"], 3)
        ranks = {(p["row"], p["col"]): p["rank"] for p in result["points"]}
        self.assertEqual(ranks[(1, 1)], 1)
        self.assertEqual(ranks[(0, 1)], None)  # 4 miles out: absent
        summary = (self.tmp / "summary.md").read_text()
        self.assertIn("| plumber | 9 | 1 | 1 | 8 | 1.0 | 11% |", summary)
        self.assertIn("floor", summary)
        self.assertIn("Reach", summary)
        for f in (self.tmp / "raw").rglob("*.json"):
            self.assertNotIn("fake-maps-key", f.read_text())

        self.requests.clear()
        code, out, _ = self.run_main(self.scan_args())
        self.assertEqual(self.requests, [])
        self.assertIn("reused for free", out)

        code, out, _ = self.run_main(["render", str(self.tmp / "plumber.json"), "--html", "--accent", "#123456"])
        self.assertEqual(code, 0)
        svg = (self.tmp / "plumber.svg").read_text()
        root = ET.fromstring(svg)
        ns = "{http://www.w3.org/2000/svg}"
        circles = root.findall(f".//{ns}circle")
        self.assertEqual(len(circles), 9 + 1 + 4)  # points, centre ring, legend
        self.assertIn("#123456", svg)
        self.assertIn("plumber", svg)
        self.assertNotIn("http://", svg.replace("http://www.w3.org/2000/svg", ""))
        self.assertIn("<svg", (self.tmp / "plumber.html").read_text())

    def test_403_explains(self):
        def denied(req, timeout=None):
            raise urllib.error.HTTPError(req.full_url, 403, "Forbidden", {}, io.BytesIO(b'{"error":{"message":"x"}}'))

        code, _, err = self.run_main(self.scan_args(), denied)
        self.assertEqual(code, 1)
        self.assertIn("not enabled", err)

    def test_bad_input(self):
        for bad in (["--grid-size", "4"], ["--depth", "30"]):
            with self.assertRaises(SystemExit) as ctx:
                self.run_main(self.scan_args(*bad))
            self.assertNotEqual(ctx.exception.code, 0)
        with self.assertRaises(SystemExit):
            self.run_main(["render", str(self.tmp / "missing.json")])


if __name__ == "__main__":
    unittest.main()
