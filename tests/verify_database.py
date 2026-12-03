"""Independent SQL aggregation of every combination and scope; no Flask required."""
from pathlib import Path
import sys, sqlite3, collections, json
ROOT=Path(__file__).resolve().parents[1]; sys.path.insert(0,str(ROOT/'scripts'))
from preprocess import C,COMBOS,REGIONS
conn=sqlite3.connect(ROOT/'data/scores.db'); assert conn.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
manifest=json.loads((ROOT/'data/manifest_2026.json').read_text()); total=conn.execute('SELECT COUNT(*) FROM candidates').fetchone()[0]; assert total==int(manifest['candidate_count']); assert dict(conn.execute('SELECT province_code,count(*) FROM candidates GROUP BY province_code'))==manifest['province_counts']; assert dict(conn.execute('SELECT MON_NN,count(*) FROM candidates WHERE MON_NN IS NOT NULL GROUP BY MON_NN'))==manifest['foreign_counts']
checked=0; bin_rows=0
for combo,d in COMBOS.items():
    columns=d['subjects']; clauses=' AND '.join(f'{x} IS NOT NULL' for x in columns); params=[]
    if d.get('foreign'): clauses+=' AND MON_NN=?'; params.append(d['foreign'])
    rows=conn.execute(f"SELECT province_code, CAST(ROUND(({'+'.join(columns)})*100) AS INTEGER), COUNT(*) FROM candidates WHERE {clauses} GROUP BY 1,2",params)
    provincial=collections.defaultdict(collections.Counter)
    for p,score,n in rows: provincial[p][score]=n
    for region,definition in REGIONS.items():
        expected=collections.Counter()
        for p in definition['codes']: expected.update(provincial[p])
        actual={round(s*100):n for s,n in conn.execute('SELECT score,count FROM stats WHERE combo=? AND region=?',(combo,region))}
        assert expected==actual,(combo,region)
        checked+=1; bin_rows+=len(actual)
    print(combo, 'PASS',flush=True)
print(json.dumps({'candidate_count':total,'combination_region_checks':checked,'stats_rows_verified':bin_rows,'integrity':'ok'},ensure_ascii=False))
