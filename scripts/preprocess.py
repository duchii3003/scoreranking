"""Strict CSV -> SQLite. Never use Excel to rewrite the source."""
from __future__ import annotations
import argparse, ast, hashlib, json, os, sqlite3
from collections import Counter, defaultdict
from pathlib import Path
import pandas as pd
ROOT = Path(__file__).resolve().parents[1]
MAPPING = dict(SBD='sbd', Toan='TOAN', Van='VA', NgoaiNgu='NN', Mon_NgoaiNgu='MON_NN', VatLy='LI', HoaHoc='HO', SinhHoc='SI', LichSu='SU', DiaLy='DI', GDCD='KTPL', TinHoc='TI', CongNghe_CongNghiep='CNCN', CongNghe_NongNghiep='CNNN')
def constants():
    tree = ast.parse((ROOT/'api/index.py').read_text(encoding='utf-8'))
    out = {n.target.id: ast.literal_eval(n.value) for n in tree.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id in {'SUBJECTS','COMBOS','REGIONS','ADMIN_UNITS','FOREIGN_LANGUAGE_OPTIONS'}}
    out['REGIONS'].update({f'province_{code}':{'label':name,'codes':[code]} for code,name in out['ADMIN_UNITS'].items() if code not in {'99','75','79','80'}})
    return out
C=constants(); SUBJECTS=C['SUBJECTS']; COMBOS=C['COMBOS']; REGIONS=C['REGIONS']; SCORES=list(SUBJECTS); COLS=['sbd','province_code',*SCORES,'MON_NN']
def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--csv',required=True,type=Path); ap.add_argument('--out',type=Path,default=ROOT/'data/scores.db'); ap.add_argument('--expected-count',type=int,default=1207803); ap.add_argument('--year',type=int,default=2026); ap.add_argument('--split-dir',type=Path,help='Optional local-only provincial CSV export; must not already exist'); args=ap.parse_args()
    if args.split_dir and args.split_dir.exists(): raise ValueError('Split directory already exists')
    args.out.parent.mkdir(parents=True,exist_ok=True); tmp=args.out.with_suffix('.building.db'); tmp.unlink(missing_ok=True)
    with args.csv.open('rb') as f: source_hash=hashlib.file_digest(f,'sha256').hexdigest()
    conn=sqlite3.connect(tmp); conn.executescript(f'''PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF; PRAGMA temp_store=MEMORY;
    CREATE TABLE candidates(sbd TEXT PRIMARY KEY,province_code TEXT NOT NULL,{','.join(f'{s} REAL' for s in SCORES)},MON_NN TEXT) WITHOUT ROWID;
    CREATE TABLE stats(combo TEXT NOT NULL,region TEXT NOT NULL,score REAL NOT NULL,count INTEGER NOT NULL CHECK(count>0),PRIMARY KEY(combo,region,score)) WITHOUT ROWID;
    CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT NOT NULL) WITHOUT ROWID;''')
    counts=Counter(); languages=Counter(); subjects=Counter(); hist=defaultdict(Counter); total=0
    try:
        for raw in pd.read_csv(args.csv,dtype=str,keep_default_na=False,encoding='utf-8-sig',chunksize=100000):
            if set(raw.columns)!=set(MAPPING): raise ValueError(f'Unexpected schema: {list(raw.columns)}')
            df=raw.rename(columns=MAPPING); df['sbd']=df['sbd'].str.strip(); df['province_code']=df.sbd.str[:2]
            if not df.sbd.str.fullmatch(r'[0-9]{8}').all() or not df.province_code.isin(C['ADMIN_UNITS']).all(): raise ValueError('Invalid SBD/province')
            for col in SCORES:
                v=df[col].str.strip(); n=pd.to_numeric(v.mask(v==''),errors='coerce'); bad=(v!='') & (n.isna() | ~n.between(0,10) | ((n*100-(n*100).round()).abs()>1e-7))
                if bad.any(): raise ValueError(f'{col}: {int(bad.sum())} invalid scores')
                df[col]=n; subjects[col]+=int(n.notna().sum())
            nn=df.MON_NN.str.strip(); df.MON_NN=nn.mask(nn=='',None)
            if not nn[nn!=''].isin(C['FOREIGN_LANGUAGE_OPTIONS']).all() or not ((nn!='')==df.NN.notna()).all(): raise ValueError('Invalid/missing foreign language code')
            counts.update(df.province_code.value_counts().to_dict()); languages.update(nn[nn!=''].value_counts().to_dict())
            rows=df[COLS].astype(object).where(pd.notna(df[COLS]),None)
            conn.executemany(f"INSERT INTO candidates VALUES ({','.join('?' for _ in COLS)})",rows.itertuples(index=False,name=None))
            for combo,d in COMBOS.items():
                v=df.dropna(subset=d['subjects'])
                if d.get('foreign'): v=v[v.MON_NN==d['foreign']]
                if v.empty: continue
                cents=(v[d['subjects']].sum(axis=1)*100).round().astype(int)
                for (province,score),n in cents.groupby([v.province_code,cents]).size().items(): hist[combo,province][int(score)]+=int(n)
            total+=len(df); conn.commit(); print(f'{total:,} rows validated',flush=True)
        expected=set(C['ADMIN_UNITS'])-{'99'}
        if not expected.issubset(counts): raise ValueError(f'Missing provinces {expected-set(counts)}')
        if total!=args.expected_count: raise ValueError(f'Expected {args.expected_count}, got {total}')
        for combo in COMBOS:
            for region,d in REGIONS.items():
                counter=Counter()
                for code in d['codes']: counter.update(hist[combo,code])
                conn.executemany('INSERT INTO stats VALUES (?,?,?,?)',((combo,region,k/100,n) for k,n in sorted(counter.items())))
        metadata={'year':str(args.year),'source':'ketqua_diemthi.csv (user supplied; phuc khao unverified)','source_sha256':source_hash,'candidate_count':str(total),'province_count':str(len(expected)),'council_99_count':str(counts['99']),'coverage_note':'Dữ liệu tham khảo, có thể thiếu bản ghi; chưa xác minh điểm phúc khảo.','province_counts':json.dumps(dict(sorted(counts.items()))),'foreign_counts':json.dumps(dict(sorted(languages.items())))}
        conn.executemany('INSERT INTO metadata VALUES (?,?)',metadata.items()); conn.commit()
        assert conn.execute('PRAGMA integrity_check').fetchone()[0]=='ok'; assert conn.execute('SELECT COUNT(*) FROM candidates').fetchone()[0]==total
        conn.execute('VACUUM'); conn.close(); os.replace(tmp,args.out)
        manifest={**metadata,'province_counts':dict(sorted(counts.items())),'foreign_counts':dict(sorted(languages.items())),'subject_counts':dict(subjects),'combos':len(COMBOS),'regions':len(REGIONS),'database_bytes':args.out.stat().st_size}
        (args.out.parent/f'manifest_{args.year}.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8'); print(json.dumps(manifest,ensure_ascii=False),flush=True)
        if args.split_dir:
            args.split_dir.mkdir(parents=True)
            for df in pd.read_csv(args.csv,dtype=str,keep_default_na=False,chunksize=100000):
                for code,group in df.groupby(df.SBD.str[:2]):
                    f=args.split_dir/f'{code}.csv'; group.to_csv(f,index=False,mode='a',header=not f.exists(),encoding='utf-8')
    except Exception:
        conn.close(); tmp.unlink(missing_ok=True); raise
if __name__=='__main__': main()
