"""Run with the real Flask dependency: python -m unittest discover -s tests -p 'test_*.py'."""
import unittest
from api.index import app, compute_rank, get_chart_bins, combo_score, validated_score, all_possible_results

class ApiTests(unittest.TestCase):
    def setUp(self): self.c=app.test_client()
    def test_meta(self):
        data=self.c.get('/api/meta').get_json(); self.assertEqual(data['dataset']['candidate_count'],'1207803'); self.assertEqual(len(data['regions']),39)
    def test_distribution(self):
        for combo in ('A00','A01','D01','C00','X07'):
            d=self.c.get(f'/api/distribution?combo={combo}&region=province_96').get_json(); self.assertTrue(d['ok']); self.assertEqual(d['total'],sum(b['count'] for b in d['chartBins']))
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
