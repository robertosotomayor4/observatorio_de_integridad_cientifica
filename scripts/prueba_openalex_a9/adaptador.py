"""Candidato A6. Sin ejecución por defecto; transporte inyectable y diario privado."""
import json,sqlite3,time,os,hashlib,re,urllib.request,urllib.parse,urllib.error
from decimal import Decimal
from datetime import datetime,timezone
class Stop(Exception):pass
def units(value):
 try:
  n=Decimal(str(value))*10000
  if not n.is_finite() or n<0 or n!=n.to_integral_value():raise ValueError()
  return int(n)
 except Exception:raise Stop('importe desconocido o precisión inesperada') from None
def utc():return datetime.now(timezone.utc)
def clean_headers(h):return {str(k).lower():v for k,v in h.items()}
def headers(h):
 h=clean_headers(h)
 return tuple(units(h.get(k)) for k in ('x-ratelimit-remaining-usd','x-ratelimit-prepaid-remaining-usd','x-ratelimit-cost-usd'))
def status(payload,now):
 try:
  r=payload['rate_limit']; free=units(r['daily_remaining_usd']); paid=units(r['prepaid_balance_usd'])
  reset=datetime.fromisoformat(r['resets_at'].replace('Z','+00:00'))
  rate=r['per_second_limits']['all_requests']; cost=units(r['endpoint_costs_usd']['list'])
  if type(rate)!=int or rate<1 or cost!=1 or not now<reset or reset.utcoffset()!=timezone.utc.utcoffset(now) or (reset.hour,reset.minute,reset.second,reset.microsecond)!=(0,0,0,0):raise ValueError()
  return free,paid,reset,min(10,rate)
 except Exception:raise Stop('contrato de saldo no verificable') from None
class NoRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,*args,**kw):return None
class HTTPS:
 """Solo se construye por decisión explícita; no usar para un ensayo."""
 def __init__(self,permitido=False):
  if not permitido:raise Stop('tráfico real deshabilitado')
  self.key=os.environ.get('OPENALEX_API_KEY')
  if not self.key:raise Stop('falta secreto local')
  self.opener=urllib.request.build_opener(NoRedirect())
 def __call__(self,path,params):
  req=urllib.request.Request('https://api.openalex.org/'+path+'?'+urllib.parse.urlencode(params),headers={'Authorization':'Bearer '+self.key,'Accept':'application/json'})
  try:
   with self.opener.open(req,timeout=60) as r:return r.status, dict(r.headers),json.load(r)
  except urllib.error.HTTPError as e:
   try:return e.code,dict(e.headers),json.load(e)
   except Exception:raise Stop('respuesta HTTP no interpretable') from None
  except Exception:raise Stop('transporte incierto') from None
class Client:
 def __init__(self,db,transport,cycle,mode='gratis',cap=0,authorized=False,clock=utc,sleep=time.sleep,mono=time.monotonic):
  if not cycle or mode not in ('gratis','prepago') or type(cap)!=int or (mode=='gratis' and cap!=0) or (mode=='prepago' and (not authorized or not 0<cap<=250000)):raise Stop('política inválida')
  self.db=sqlite3.connect(db);self.transport=transport;self.cycle=cycle;self.mode=mode;self.cap=cap
  self.clock=clock;self.sleep=sleep;self.mono=mono;self.last=None;self.rate=1;self.balance=None
  self.db.executescript("""CREATE TABLE IF NOT EXISTS policy(id INTEGER PRIMARY KEY CHECK(id=1),cycle TEXT,mode TEXT,cap INTEGER);
  CREATE TABLE IF NOT EXISTS requests(k TEXT PRIMARY KEY,state TEXT,attempt INTEGER,paid INTEGER,payload TEXT);
  CREATE TABLE IF NOT EXISTS pauses(k TEXT PRIMARY KEY,until_utc TEXT);
  """)
  with self.db as b:
   b.execute('insert or ignore into policy values(1,?,?,?)',(cycle,mode,cap))
   if b.execute('select cycle,mode,cap from policy').fetchone()!=(cycle,mode,cap):raise Stop('política del ciclo distinta')
 def send(self,path,p):
  if self.last is not None:self.sleep(max(0,1/self.rate-(self.mono()-self.last)))
  self.last=self.mono()
  return self.transport(path,p)
 def initialize(self):
  if self.db.execute("select count(*) from requests where state='incierto'").fetchone()[0]:raise Stop('conciliación pendiente')
  code,h,p=self.send('rate-limit',{})
  if code!=200:raise Stop('saldo no disponible')
  self.balance=status(p,self.clock());self.rate=self.balance[3]
 def allowed(self,path,p):
  if not isinstance(p,dict) or set(p)-{'filter','per_page','select','cursor','group_by'}:raise Stop('parámetros fuera de alcance')
  if path=='sources':
   f=p.get('filter','')
   if not f.startswith('issn:') or not all(re.fullmatch(r'[0-9]{4}-[0-9]{3}[0-9X]',x) for x in f[5:].split('|')) or len(f[5:].split('|'))>50 or not 1<=p.get('per_page',0)<=100 or 'group_by' in p:raise Stop('filtro ISSN')
   if 'select' in p and any(not re.fullmatch('[a-z_]+',s) for s in p['select'].split(',')):raise Stop('select')
  elif path=='works':
   if not re.fullmatch(r'primary_location.source.id:S[0-9]+',p.get('filter','')) or p.get('group_by') not in ('primary_topic.id','authorships.countries','authorships.institutions.id') or p.get('per_page')!=5 or set(p)!={'filter','group_by','per_page'}:raise Stop('agrupación fuera de alcance')
  else:raise Stop('endpoint')
 def query(self,path,p):
  self.allowed(path,p);k=hashlib.sha256(json.dumps([self.cycle,path,p],sort_keys=True).encode()).hexdigest()
  old=self.db.execute('select state,attempt,payload from requests where k=?',(k,)).fetchone()
  if old and old[0]=='ok':return json.loads(old[2])
  if old and old[0] in ('incierto','agotado'):raise Stop(old[0])
  if old and old[0]=='aplazado':
   until=self.db.execute('select until_utc from pauses where k=?',(k,)).fetchone()
   if not until or self.clock()<datetime.fromisoformat(until[0]):raise Stop('aplazado hasta reinicio UTC')
   old=None
  if self.balance is None or self.clock()>=self.balance[2]:self.initialize()
  if self.db.execute("select count(*) from requests where state='incierto'").fetchone()[0]:raise Stop('conciliación pendiente')
  n=old[1] if old else 0
  while n<3:
   free,paid,reset,rate=self.balance
   if (reset-self.clock()).total_seconds()<65:raise Stop('cambio de día cercano')
   charge=int(free<1)
   if self.mode=='gratis' and free<801:raise Stop('reserva gratuita')
   with self.db as b:
    b.execute('begin immediate')
    spent=b.execute('select coalesce(sum(paid),0) from requests').fetchone()[0]
    if charge and (self.mode!='prepago' or paid<1 or spent+1>self.cap):raise Stop('tope prepago')
    # Reserva persistente ANTES del transporte. Un timeout queda incierto.
    n+=1;b.execute("insert or replace into requests values(?, 'incierto',?,?,NULL)",(k,n,charge))
   code,h,body=self.send(path,p)
   f2,p2,cost=headers(h)
   if code==200:
    if cost!=1 or units(body.get('meta',{}).get('cost_usd'))!=1 or f2!=free-(1-charge) or p2!=paid-charge:raise Stop('consumo no conciliado')
    if path=='sources':
     r=body.get('results'); count=body.get('meta',{}).get('count')
     if type(count)!=int or count<0 or not isinstance(r,list) or len(r)>p['per_page'] or any(not re.fullmatch(r'https://openalex.org/S[0-9]+',x.get('id','')) or not isinstance(x.get('issn'),list) for x in r):raise Stop('respuesta de fuentes inválida')
    else:
     r=body.get('group_by')
     if not isinstance(r,list) or any(type(x.get('count'))!=int or x['count']<0 or not x.get('key_display_name') for x in r):raise Stop('agrupación inválida')
    with self.db as b:b.execute("update requests set state='ok',payload=? where k=?",(json.dumps(body),k))
    self.balance=(f2,p2,reset,rate);return body
   if cost!=0 or f2!=free or p2!=paid:raise Stop('error no conciliado')
   if code==429 and body.get('reason')=='daily_budget':
    with self.db as b:
     b.execute("update requests set state='aplazado',paid=0 where k=?",(k,))
     b.execute('insert or replace into pauses values(?,?)',(k,reset.isoformat()))
    self.balance=None
    raise Stop('aplazado hasta reinicio UTC')
   retry=code in (429,503)
   with self.db as b:b.execute("update requests set state=?,paid=0 where k=?",('reintentar' if retry and n<3 else 'agotado',k))
   if not retry or n==3:raise Stop('HTTP '+str(code))
   try:delay=float(clean_headers(h).get('retry-after',2**n))
   except Exception:raise Stop('espera desconocida') from None
   if not 0<=delay<=60:raise Stop('espera aplazada')
   self.sleep(max(1,delay))
   if self.clock()>=reset:self.initialize()
  raise Stop('reintentos agotados')
 def sources(self,issns,select):
  cursor='*';seen=set();result={};total=None
  while cursor:
   if cursor in seen:raise Stop('cursor repetido')
   seen.add(cursor)
   body=self.query('sources',{'filter':'issn:'+'|'.join(issns),'per_page':100,'cursor':cursor,'select':select})
   meta=body['meta'];n=meta['count']
   if total is None:total=n
   elif total!=n:raise Stop('universo cambió')
   for row in body['results']:
    if row['id'] in result:raise Stop('ID duplicado')
    result[row['id']]=row
   cursor=meta.get('next_cursor')
   if len(result)>total or (cursor and not body['results']):raise Stop('paginación incoherente')
  if len(result)!=total:raise Stop('truncamiento')
  return list(result.values())
