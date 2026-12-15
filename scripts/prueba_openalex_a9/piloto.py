"""Piloto de solo lectura. Usa exclusivamente el catálogo público del commit."""
import sys,json,os,gzip,sqlite3,tempfile,collections
from pathlib import Path
sys.path.insert(0,str(Path('scripts').resolve()))
import openalex_full_core as core
import openalex_full_enrich as enrich
import openalex_full_common as common
from adaptador import Client,HTTPS,Stop

class Cap:
 def __init__(self,transport):self.t=transport;self.n=0
 def __call__(self,path,params):
  if path!='rate-limit':
   if self.n>=50:raise Stop('límite')
   self.n+=1
  return self.t(path,params)

def data(kind,chunk):
 p=Path('data/openalex_full')/kind/(chunk+'.json')
 return json.loads(p.read_text(encoding='utf8'))['records']
def main():
 # ID explícitos del catálogo publicado. Seleccionar restantes de los antecedentes publicados.
 rows=common.catalog_records('data/catalog.json')
 js={r['journal_id']:r for r in rows}
 fixed=['J00015385','J00010197','J00010340','J00010782','J00010847','J00015393','J00015954','J00011096','J00012459']
 ids=[k for k in fixed if k in js and js[k]['_issns']]
 for k in sorted(js):
  if k not in ids and js[k]['_issns']:ids.append(k)
  if len(ids)==12:break
 if len(ids)!=12:raise Stop('muestra')
 overrides=common.read_overrides('config/openalex_overrides.csv')
 result=collections.Counter()
 with tempfile.TemporaryDirectory() as tmp:
  t=Cap(HTTPS(permitido=True))
  c=Client(Path(tmp)/'private.sqlite',t,'github-free-A9',mode='gratis')
  c.initialize()
  initial=c.balance
  if initial[0]<850:raise Stop('cuota gratuita insuficiente')
  print('PREFLIGHT_OK: cuota gratuita suficiente; modo gratuito; límite 50.',flush=True)
  def request(url,params):
   if url!=common.BASE+'/works':raise Stop('endpoint')
   return c.query('works',{k:v for k,v in params.items() if k!='api_key'}),{}
  enrich.request_json=request
  for k in ids:
   j=js[k];chunk=common.detail_chunk(j)
   prev=data('core',chunk).get(k) or {}
   prior=(prev.get('source') or {}).get('id')
   sel,m=core.resolve_source(j,c.sources(j['_issns'],core.SELECT_FIELDS),overrides.get(k))
   sid=(sel or {}).get('id')
   if not sel:result['sin_coincidencia']+=1;continue
   if prior!=sid or (k in overrides and common.source_key(sid)!=common.source_key(overrides[k]['openalex_source_id'])):
    result['revision_identidad']+=1;continue
   current=common.compact_core_openalex(sel,m,'matched_manual_override' if k in overrides else 'matched')
   _,_,record=enrich.enrich_one((chunk,k,current),'simulado')
   if c.db.execute("select count(*) from requests where state='incierto'").fetchone()[0]:raise Stop('consumo incierto')
   if record.get('complete') and record['source_id']==current['source']['id'] and record['source_updated_date']==current['source']['updated_date']:
    result['agrupaciones_completas']+=1
   else:result['agrupaciones_parciales']+=1
  # Aggregate only; no balances, identifiers, rows, logs or credentials.
  print('PILOT_RESULT '+json.dumps({'revistas':len(ids),'solicitudes_intentadas':t.n,'confirmadas':c.db.execute("select count(*) from requests where state='ok'").fetchone()[0],'prepago_sin_cambio':initial[1]==c.balance[1],'resultados':dict(result)},sort_keys=True),flush=True)
  if initial[1]!=c.balance[1]:raise Stop('prepago distinto')
if __name__=='__main__':
 try:main()
 except Exception:
  print('PILOT_STOP: no se completó; revisar contrato o saldo sin repetir automáticamente.',flush=True)
  sys.exit(1)
