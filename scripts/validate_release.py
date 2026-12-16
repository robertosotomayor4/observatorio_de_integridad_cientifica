#!/usr/bin/env python3
"""Contrato A14: lectura exclusiva, sin consultas externas."""
import gzip,json,hashlib,subprocess,shutil
from pathlib import Path
from collections import Counter
R=Path(__file__).resolve().parents[1]
def read(p):
 with gzip.open(R/p,'rt',encoding='utf8') as f:return json.load(f)
def need(ok,msg):
 if not ok:raise ValueError(msg)
c=read('data/catalog.json.gz'); m=read('data/openalex_full/manifest.json.gz'); rows=[dict(zip(c['fields'],x)) for x in c['rows']]; ids={x['journal_id'] for x in rows}; need(len(rows)==len(ids)==62715 and c['methodology_version']=='0.8','catalog'); chunks={f'{i:02x}' for i in range(256)}; need(set(m['core_chunks'])==set(m['enriched_chunks'])==chunks,'manifest chunks'); need(m['catalog_journals']==len(ids),'manifest count'); modes=Counter(); en=0
for ch in sorted(chunks):
 expected={x['journal_id'] for x in rows if x['detail_chunk']==ch}; d=read(f'data/details/{ch}.json.gz')['journals']; a=read(f'data/openalex_full/core/{ch}.json.gz')['records']; b=read(f'data/openalex_full/enriched/{ch}.json.gz')['records']; need(set(d)==set(a)==expected and set(b)<=expected,ch+' coverage'); modes.update(x['integration_mode'] for x in a.values()); en+=len(b)
 for k,v in b.items():
  need(a[k]['integration_mode']=='F6' and a[k]['source']['id']==v['source_id'],ch+' source '+k)
need(dict(modes)==m['integration_counts'] and en==m['enriched_journals'],'integration counts'); need(dict(modes)=={'F6':53791,'P':3592,'C':397,'R':99,'N':4836},'A14 counts')
for p in R.glob('data/**/*.json.gz'):
 need(not p.with_suffix('').exists(),str(p)+' stale plain');
 read(p.relative_to(R))
h=(R/'data/human_reviews.json').read_bytes(); need(hashlib.sha1(b'blob '+str(len(h)).encode()+b'\0'+h).hexdigest()=='178845e6cef65cffcca3fdec236fceaa85ff1a17','human review changed'); need(set(json.loads(h)['records'])<=ids,'human IDs')
node=shutil.which('node'); need(node,'Node required'); subprocess.run([node,'--check','assets/app.js'],cwd=R,check=True);subprocess.run([node,'tests/render_regression.test.js'],cwd=R,check=True); print('PASS',len(ids),dict(modes),en)
