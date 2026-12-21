"""Run with the real Flask dependency: python -m unittest discover -s tests -p 'test_*.py'."""
import unittest
from contextlib import closing

from api.index import (COMBOS, PRESET_REGIONS, PROVINCES, all_possible_results, app, combo_score, compute_rank,
                       get_conn, resolve_scope, summarize)


def sql_counts(column, codes, language=None):
    placeholders = ",".join("?" for _ in codes)
    extra = " AND MON_NN = ?" if language else ""
    with closing(get_conn()) as conn:
        return conn.execute(
            f"""SELECT COUNT({column}), COUNT(CASE WHEN {column} = 10 THEN 1 END),
                       COUNT(CASE WHEN {column} >= 8 THEN 1 END), COUNT(CASE WHEN {column} < 5 THEN 1 END)
                FROM candidates WHERE province_code IN ({placeholders}){extra}""",
            (*codes, *([language] if language else [])),
        ).fetchone()


class CatalogTests(unittest.TestCase):
    def test_presets_cover_every_province_once(self):
        regions = [key for key, value in PRESET_REGIONS.items() if value["group"] == "Vùng"]
        codes = [code for key in regions for code in PRESET_REGIONS[key]["codes"]]
        self.assertEqual(sorted(codes), sorted(PROVINCES))
        self.assertEqual(len(PROVINCES), 34)
        for macro in ("mien_bac", "mien_trung", "mien_nam"):
            self.assertTrue(set(PRESET_REGIONS[macro]["codes"]) <= set(PROVINCES))
        self.assertEqual(sum(len(PRESET_REGIONS[m]["codes"]) for m in ("mien_bac", "mien_trung", "mien_nam")), 34)

    def test_no_duplicate_combos(self):
        signatures = [(tuple(sorted(d["subjects"])), d.get("foreign")) for d in COMBOS.values()]
        self.assertEqual(len(signatures), len(set(signatures)))
        self.assertIn("B08", COMBOS["D08"]["aliases"])

    def test_scope_resolution(self):
        self.assertEqual(resolve_scope("p79")["codes"], ["79"])
        custom = resolve_scope("c:79,01")
        self.assertEqual((custom["key"], custom["codes"]), ("c:01,79", ["01", "79"]))
        for bad in ("", "p99", "c:", "c:01,01", "c:01,xx", "unknown", "province_01"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                resolve_scope(bad)


class SpectrumTests(unittest.TestCase):
    def setUp(self):
        self.c = app.test_client()

    def get(self, query, status=200):
        response = self.c.get("/api/spectrum?" + query)
        self.assertEqual(response.status_code, status, response.get_json())
        return response.get_json()

    def test_meta(self):
        data = self.c.get("/api/meta").get_json()
        self.assertEqual(data["dataset"]["candidate_count"], "1207803")
        self.assertEqual(len(data["provinces"]), 34)
        self.assertIn("N1", data["spectrumSubjects"])

    def test_subject_matches_database(self):
        data = self.get("kind=subject&item=TOAN&scope=all&scope=dong_nam_bo&scope=p01&scope=c:01,79")
        self.assertEqual(len(data["series"]), 4)
        for series in data["series"]:
            total, tens, eight_plus, below_five = sql_counts("TOAN", series["scope"]["codes"])
            freq = series["frequencies"]
            self.assertEqual(series["total"], total)
            self.assertEqual(sum(n for _, n in freq), total)
            self.assertEqual(sum(series["bins"]), total)
            self.assertEqual(len(series["bins"]), 41)
            self.assertEqual(series["bins"][-1], tens)
            self.assertEqual(sum(n for x, n in freq if x == 10), tens)
            self.assertEqual(sum(n for x, n in freq if x >= 8), eight_plus)
            self.assertEqual(sum(n for x, n in freq if x < 5), below_five)
            self.assertEqual(freq, sorted(freq))

    def test_custom_scope_is_sum_of_provinces(self):
        data = self.get("kind=combo&item=D01&scope=p01&scope=p79&scope=c:01,79")
        a, b, both = data["series"]
        self.assertEqual(a["total"] + b["total"], both["total"])
        self.assertEqual([x + y for x, y in zip(a["bins"], b["bins"])], both["bins"])

    def test_language_subject(self):
        series = self.get("kind=subject&item=N1&scope=p96")["series"][0]
        self.assertEqual(series["total"], sql_counts("NN", ["96"], "N1")[0])
        empty = self.get("kind=subject&item=N2&scope=p96")["series"][0]
        self.assertEqual((empty["total"], empty["summary"]), (0, None))

    def test_combo_matches_database(self):
        series = self.get("kind=combo&item=A00&scope=p96")["series"][0]
        with closing(get_conn()) as conn:
            expected = conn.execute("SELECT COUNT(*) FROM candidates WHERE province_code='96' AND TOAN IS NOT NULL AND LI IS NOT NULL AND HO IS NOT NULL").fetchone()[0]
        self.assertEqual(series["total"], expected)
        self.assertEqual(len(series["bins"]), 121)
        d04 = self.get("kind=combo&item=D04&scope=all")["series"][0]
        with closing(get_conn()) as conn:
            expected = conn.execute("SELECT COUNT(*) FROM candidates WHERE MON_NN='N4' AND TOAN IS NOT NULL AND VA IS NOT NULL").fetchone()[0]
        self.assertEqual(d04["total"], expected)

    def test_invalid_requests(self):
        for query in (
            "kind=subject",
            "kind=bogus&item=TOAN",
            "kind=subject&item=A00",
            "kind=combo&item=TOAN",
            "kind=subject&item=TOAN&scope=unknown",
            "kind=subject&item=TOAN&scope=all&scope=all",
            "kind=subject&item=TOAN&item=TOAN",
            "kind=subject&item=TOAN&item=LI&item=HO&scope=all&scope=p01&scope=p79",
        ):
            with self.subTest(query=query):
                self.get(query, 400)


class SummaryTests(unittest.TestCase):
    def test_summary(self):
        freq = ((500, 1), (600, 2), (700, 1))  # 5, 6, 6, 7
        s = summarize(freq)
        self.assertEqual((s["mean"], s["median"], s["modes"], s["min"], s["max"]), (6.0, 6.0, [6.0], 5.0, 7.0))
        self.assertEqual(s["tops"]["25"], 7.0)
        self.assertEqual(s["tops"]["50"], 6.0)
        self.assertIsNone(summarize(()))


class RankingTests(unittest.TestCase):
    def setUp(self):
        self.c = app.test_client()

    def test_invalid_score(self):
        for value in [-1, 11, "NaN", "Infinity", True, 8.001]:
            self.assertEqual(self.c.post("/api/manual-all", json={"scores": {"TOAN": value}}).status_code, 400)
        self.assertEqual(self.c.post("/api/manual-all", json={"scores": {"TOAN": 8}, "scope": "nope"}).status_code, 400)
        self.assertEqual(self.c.post("/api/manual-all", json={"scores": {}}).status_code, 400)

    def test_foreign_language(self):
        scores = {"TOAN": 8, "VA": 8, "NN": 8}
        self.assertEqual(combo_score(scores, "D01", "N1")[0], 24)
        self.assertIsNone(combo_score(scores, "D01", "N4")[0])
        self.assertEqual(combo_score(scores, "D04", "N4")[0], 24)
        self.assertEqual(self.c.post("/api/manual-all", json={"scores": scores}).status_code, 400)
        self.assertEqual(combo_score({"TOAN": 7.1, "LI": 8.35, "HO": 6.2}, "A00")[0], 21.65)

    def test_ranking(self):
        codes = tuple(PROVINCES)
        for score in (0, 24.1, 30):
            r = compute_rank("A00", codes, score)
            self.assertEqual(r["total"], r["higher"] + r["equal"] + r["lower"])
            self.assertLessEqual(r["topWorstPercent"], 100)
            self.assertLessEqual(r["rankWorst"], r["rankDenominator"])
        r = compute_rank("A00", codes, 0)
        self.assertTrue(r["isInsertion"])
        self.assertEqual(r["rankBest"], r["total"] + 1)
        results = all_possible_results({"TOAN": 10, "LI": 10, "HO": 10, "VA": 10, "NN": 10}, "N1", resolve_scope("all"))
        tops = [item["rank"]["topBestPercent"] for item in results]
        self.assertEqual(tops, sorted(tops))

    def test_manual(self):
        d = self.c.post("/api/manual-all", json={"scope": "c:01,79", "scores": {"TOAN": 8, "LI": 8, "HO": 8}}).get_json()
        self.assertTrue(d["ok"])
        self.assertEqual(d["scope"]["codes"], ["01", "79"])
        self.assertEqual(d["results"][0]["score"], 24)
        self.assertEqual(d["results"][0]["combo"]["code"], "A00")

    def test_candidate_not_cached_publicly(self):
        with closing(get_conn()) as conn:
            sbd = conn.execute("SELECT sbd FROM candidates WHERE province_code='01' LIMIT 1").fetchone()[0]
        response = self.c.get(f"/api/analyze-all?sbd={sbd}&scope=p01")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        self.assertEqual(self.c.get("/api/meta").headers["Cache-Control"].split(",")[0], "public")


if __name__ == "__main__":
    unittest.main()
