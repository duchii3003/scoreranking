"""Run with the real Flask dependency: python -m unittest discover -s tests -p 'test_*.py'."""
import unittest
from contextlib import closing
from api.index import app, compute_rank, get_chart_bins, combo_score, validated_score, all_possible_results, get_conn

class ApiTests(unittest.TestCase):
    def setUp(self): self.c=app.test_client()
    def test_meta(self):
        data=self.c.get('/api/meta').get_json(); self.assertEqual(data['dataset']['candidate_count'],'1207803'); self.assertEqual(len(data['regions']),39)
    def test_distribution(self):
        for combo in ('A00','A01','D01','C00','X07'):
            d=self.c.get(f'/api/distribution?combo={combo}&region=province_96').get_json(); self.assertTrue(d['ok']); self.assertEqual(d['total'],sum(b['count'] for b in d['chartBins']))
    def test_subject_distribution_matches_database(self):
        response = self.c.get('/api/subject-distribution?subject=TOAN&region=all&region=east_south&region=hcm')
        self.assertEqual(response.status_code, 200)
        distributions = response.get_json()['distributions']
        self.assertEqual([item['region']['code'] for item in distributions], ['all', 'east_south', 'hcm'])
        with closing(get_conn()) as conn:
            for item in distributions:
                codes = item['region']['codes']
                placeholders = ','.join('?' for _ in codes)
                expected = conn.execute(
                    f"""SELECT COUNT(TOAN), COUNT(CASE WHEN TOAN < 0.25 THEN 1 END),
                        COUNT(CASE WHEN TOAN = 10 THEN 1 END)
                        FROM candidates WHERE province_code IN ({placeholders})""",
                    codes,
                ).fetchone()
                bins = item['chartBins']
                self.assertEqual([b['score'] for b in bins], [i / 4 for i in range(41)])
                self.assertEqual((item['total'], bins[0]['count'], bins[-1]['count']), tuple(expected))
                self.assertEqual(item['total'], sum(b['count'] for b in bins))

    def test_subject_distribution_language_and_empty_region(self):
        payload = self.c.get('/api/subject-distribution?subject=N1&region=province_96').get_json()
        with closing(get_conn()) as conn:
            expected = conn.execute("SELECT COUNT(NN) FROM candidates WHERE province_code = '96' AND MON_NN = 'N1'").fetchone()[0]
        self.assertEqual(payload['distributions'][0]['total'], expected)
        empty = self.c.get('/api/subject-distribution?subject=N2&region=province_96').get_json()
        self.assertEqual(empty['distributions'][0]['total'], 0)

    def test_invalid_subject_comparison(self):
        for url in ('/api/subject-distribution?subject=TOAN&region=hcm', '/api/distribution?combo=A00&region=hcm'):
            payload = self.c.get(url).get_json()
            series = payload['distributions'][0] if 'distributions' in payload else payload
            self.assertEqual(sum(n for _, n in series['frequencies']), series['total'])
            self.assertEqual(sorted(series['frequencies']), series['frequencies'])
            self.assertEqual(sum(n for x,n in series['frequencies'] if 5 <= x < 5.25), series['chartBins'][20]['count'])
    def test_invalid_subject_queries(self):
        for query in (
            'subject=MON_NN',
            'subject=TOAN&region=unknown',
            'subject=TOAN&region=all&region=all',
            'subject=TOAN&region=all&region=province_04&region=hcm&region=south&region=east_south&region=tay_ninh&region=dong_nai',
        ):
            with self.subTest(query=query):
                self.assertEqual(self.c.get('/api/subject-distribution?' + query).status_code, 400)
    def test_invalid_score(self):
        for value in ['31','-1','nan','inf','20.001']:
            self.assertEqual(self.c.get(f'/api/rank?combo=A00&region=all&score={value}').status_code,400)
        for value in [-1,11,'NaN','Infinity',True,8.001]:
            self.assertEqual(self.c.post('/api/manual-all',json={'scores':{'TOAN':value}}).status_code,400)
    def test_foreign_language(self):
        scores={'TOAN':8,'VA':8,'NN':8}
        self.assertEqual(combo_score(scores,'D01','N1')[0],24)
        self.assertIsNone(combo_score(scores,'D01','N4')[0])
        self.assertEqual(self.c.post('/api/manual-all',json={'scores':scores}).status_code,400)
    def test_ranking(self):
        for score in (0,24.1,30):
            r=compute_rank('A00','all',score); self.assertEqual(r['total'],r['higher']+r['equal']+r['lower']); self.assertLessEqual(r['topWorstPercent'],100); self.assertLessEqual(r['rankWorst'],r['rankDenominator'])
        r=compute_rank('A00','all',0); self.assertTrue(r['isInsertion']); self.assertEqual(r['rankBest'],r['total']+1)
        results=all_possible_results({'TOAN':10,'LI':10,'HO':10,'VA':10,'NN':10},'N1','all'); self.assertEqual([r['rank']['topBestRaw'] for r in results],sorted(r['rank']['topBestRaw'] for r in results))
    def test_manual(self):
        d=self.c.post('/api/manual-all',json={'region':'all','scores':{'TOAN':8,'LI':8,'HO':8}}).get_json(); self.assertTrue(d['ok']); self.assertEqual(d['selected']['score'],24); self.assertEqual(d['selected']['combo']['code'],'A00')

if __name__=='__main__': unittest.main()
