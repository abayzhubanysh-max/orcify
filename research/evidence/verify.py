from pathlib import Path
import types,json,sys,statistics as st,csv,collections,itertools,datetime
from decimal import Decimal
root=Path(sys.argv[1] if len(sys.argv)>1 else Path(__file__).resolve().parents[2]).resolve()
sys.path[:0]=[str(root/'backend'),str(root)]
from app.core.anonymizer import AnonymizationSession
from app.core.legal_service import LegalService
from app.schemas.legal import ContractEntitiesSchema
from app.schemas.finance import FinanceMetrics,ScenarioBaseline
from app.schemas.scenario import ScenarioChange
from app.core import experiments,futures,scenario
from app.schemas.lab import ExperimentDay
from mcp_servers.local_finance_server.analysis import analyze_csv
d=json.load(open('data.json',encoding='utf8'));a=json.load(open('base.json',encoding='utf8'));b=a['tool_selection']
s,f=[b[k]['records'] for k in ('scoped','full_context')]
for key in ['latency_ms','prompt_tokens','completion_tokens']:
 x,y=[[i[key] for i in arr] for arr in (s,f)]
 print(key,[(sum(t),st.mean(t),st.median(t),min(t),max(t)) for t in (x,y)],1-sum(x)/sum(y),sum(i<j for i,j in zip(x,y)))
print('route',collections.Counter(i['domain'] for i in d['routing']),st.median(i['latency_ms'] for i in a['routing']['records']))
print('archived pairs',[(i['expected'],i['latency_ms'],j['latency_ms']) for q,i,j in zip(d['tool_selection'],s,f,strict=True)])
assert all(i['expected']==j['expected'] for i,j in zip(s,f))
print('archived vs current',[(n,i['expected'],q['tool']) for n,(i,q) in enumerate(zip(s,d['tool_selection']),1) if i['expected']!=q['tool']])
print('catalog',collections.Counter(i['domain'] for i in d['tool_catalog']))
print('pii',a['pii']['regex_only']['per_item'])
for v in d['pii']:
 h=AnonymizationSession();h.detect(v['text']);out=h.anonymize(v['text']);print(len(v['values']),sum(x.lower() in out.lower() for x in v['values']))
service=LegalService(None,None,None,None,types.SimpleNamespace(tz_offset_hours=5))
base=dict(client_name='Demo',bin_iin='900101300017',contract_amount=85000,currency='KZT',deadline_date='2027-01-15',scope_of_work='Design')
cnt=collections.Counter()
mask_rows=[]
for mask in itertools.product([True,False],repeat=6):
 obj={k:v if m else None for (k,v),m in zip(base.items(),mask)}
 res=service.validate(ContractEntitiesSchema(**obj))
 assert bool(res.contract)==all(mask) and set(res.missing_fields)=={k for k in obj if obj[k] is None}
 cnt[mask.count(False)]+=1
 mask_rows.append([*map(int,mask),int(bool(res.contract)),",".join(res.missing_fields)])
with open('fields.csv','w',newline='') as fout:
 w=csv.writer(fout);w.writerow([*base,'accepted','missing']);w.writerows(mask_rows)
print('mask',cnt)
for k,v in [('bin_iin','900101300018'),('contract_amount',0),('client_name',''),('scope_of_work','')]:
 res=service.validate(ContractEntitiesSchema(**{**base,k:v}));print(k,res.invalid_fields);assert not res.contract
for vals in [[10]*7,[0]*7,[10,-10,10,-10,10,-10,0],[10]*6+[None]]:
 days=[ExperimentDay(day=datetime.date(2026,1,i+1),variant='A' if i<7 else 'B',value=100 if i<7 else (100+vals[i-7] if vals[i-7]!=None else None)) for i in range(14)]
 print(experiments.analyze(days))
path=root/'frontend/public/samples/transactions_demo.csv'
raw=path.read_text(encoding='utf-8-sig')
for txt in [raw,path.with_name('coffee_demo_12m.csv').read_text(encoding='utf-8-sig')]:
 m=FinanceMetrics.model_validate(analyze_csv(txt,500000).model_dump())
 print(m.rows,m.period_start,m.period_end,m.total_income,m.total_expense,m.net,m.closing_balance,m.forecast)
 vals=[Decimal(row[1].replace(',','.').replace(' ','')) for row in list(csv.reader(txt.splitlines(),delimiter=';'))[1:] if row]
 assert sum(vals)==Decimal(str(m.net)) and sum(v for v in vals if v>0)==Decimal(str(m.total_income)) and -sum(v for v in vals if v<0)==Decimal(str(m.total_expense))
 print(m.monthly)
 model=ScenarioBaseline.from_metrics(m)
 for delta in [0,10,20,30,40,50]:
  ch=[ScenarioChange(label='Test',target='income',direction='decrease',value=delta,frequency='monthly',unit='percent',category=None,start_month=None)] if delta else []
  z=futures.simulate(model,m.history,ch)
  print(delta,z.before.shortfalls,z.after.shortfalls,z.after.bands[-1],scenario.calculate(model,ch).after[-1].balance)
 if len(m.monthly)==4:Path('short.json').write_text(m.model_dump_json(),encoding='utf8')
 else:Path('long.json').write_text(m.model_dump_json(),encoding='utf8')



