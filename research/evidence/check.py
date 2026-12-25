"""ORCIFY. Recalculate published figures with Python 3.11+ (standard library)."""
import json, csv, statistics, itertools, math, random
from pathlib import Path
from decimal import Decimal as D
from collections import defaultdict
folder=Path(__file__).resolve().parent
def read(name):
    return json.loads((folder/name).read_text(encoding="utf-8"))
def rows(name):
    with (folder/name).open(encoding="utf-8-sig",newline="") as file:
        return list(csv.DictReader(file))
if not __debug__:
    raise RuntimeError("Run without -O")
b=read('base.json')
s,f=[b['tool_selection'][k]['records'] for k in ('scoped','full_context')]
assert len(s)==len(f)==16
assert all(i['expected']==j['expected']==i['got']==j['got'] and i['first_attempt_valid'] and j['first_attempt_valid'] for i,j in zip(s,f))
assert all(i['latency_ms']<j['latency_ms'] for i,j in zip(s,f))
for k in ['latency_ms','prompt_tokens','completion_tokens']:
    x,y=[[i[k] for i in arr] for arr in (s,f)]
    print(k, 'scoped/full',sum(x),sum(y),'drop %',round(100*(1-sum(x)/sum(y)),2),'medians',statistics.median(x),statistics.median(y))
print("Different target labels", [i for i,(a,c) in enumerate(zip(s,read("data.json")["tool_selection"],strict=True),1) if a['expected']!=c['tool']])
assert len(b['routing']['records'])==20 and all(x['got']==x['expected'] for x in b['routing']['records'])
for k in ('regex_only','regex_llm'):
    items=b['pii'][k]['per_item']
    print(k,sum(x['leaked'] for x in items),'/',sum(x['values'] for x in items))
for n,name in enumerate(['transactions_demo.csv','coffee_demo_12m.csv']):
    months=defaultdict(lambda:[D(0),D(0)])
    with (folder/name).open(encoding='utf-8-sig',newline='') as file:
        lines=list(csv.reader(file,delimiter=';'))[1:]
    for row in lines:
        v=D(row[1].replace(' ','').replace(',','.'))
        months[row[0][6:10]+row[0][3:5]][int(v<0)]+=abs(v)
    values=[months[k] for k in sorted(months)]
    orig=[i-e for i,e in values]
    close=D(500000)+sum(orig)
    assert close==[D('6649401.90'),D('2292760')][n]
    print(name,len(lines),'net',sum(orig),'closing balance',close)
    if n==0:
        first3=orig[:3]
        recs=rows('graph.csv')
        assert len(recs)==17
        assert {tuple(int(r[k]) for k in ('Jul','Aug','Sep','Oct')) for r in recs[:16]}==set(itertools.product([0,10000],repeat=4))
        for r in recs:
            delta=[D(r[k]) for k in ('Jul','Aug','Sep','Oct')]
            net=[x+y for x,y in zip(orig,delta)]
            closing=D(500000)+sum(net)
            avg=sum(net[:3])/3
            assert int(r['depends'])==sum(bool(x) for x in delta)+4*bool(any(delta))+bool(any(delta[:3]))
            assert D(r['closing'])==closing and D(r['forecast_flow'])==round(avg,2)
            assert all(D(r['B'+str(j)])==round(closing+j*avg,2) for j in range(1,4))
            assert D(r['max_error_KZT'])==0
        assert sum(int(r['depends']) for r in recs[1:16])==106
        print('Graph 106/135, reduction %',round(100*29/135,2))
        values=values[:3]
    # Reproduce futures.py's order of random draws, shared across six scenarios.
    rng=random.Random(20261225)
    def sample(series):
        count=len(series)
        center=round(sum(series[-3:])/3,2)
        sigma=statistics.stdev(series)*math.sqrt((count-1)/rng.gammavariate((count-1)/2,2))
        offset=rng.gauss(0,sigma/math.sqrt(3))
        return [max(0.,center+offset+rng.gauss(0,sigma)) for _ in range(3)]
    hits=[0]*6
    for _ in range(1000):
        inc,exp=[sample([float(v[q]) for v in values]) for q in [0,1]]
        for j in range(6):
            balances=list(itertools.accumulate((i*(1-j/10)-e for i,e in zip(inc,exp)),initial=float(close)))
            hits[j]+=int(min(balances)<0)
    print("Shortfalls per 1000",hits)
    assert hits==[[144,175,234,299,377,483],[0,16,227,821,996,1000]][n]
masks=rows('fields.csv')
assert len(masks)==64 and sum(int(x['accepted']) for x in masks)==1
for x in masks:
    missing={k for k,v in x.items() if k not in ('accepted','missing') and v=='0'}
    assert missing==set(filter(None,x['missing'].split(',')))
    assert bool(int(x['accepted']))==bool(not missing)
print('64 masks verified')
t=rows('tests.csv')
assert len(t)==180 and all(r['status']=='passed' for r in t)
print("Tests",len(t),"passed. OK")


for name,radius,totals,broken in [('signed.csv',1,[720,616,614,596,596],54),('wide.csv',2,[5616,5120,5116,5062,5026],500)]:
    grid=rows(name)
    vlist=list(itertools.product(range(-10000*radius,10000*radius+1,10000),repeat=4))
    assert len(grid)==len(vlist)
    fail=0
    for rec,v in zip(grid,vlist,strict=True):
        assert tuple(int(rec[k]) for k in ('Jul','Aug','Sep','Oct'))==v
        C=sum(v)
        S=sum(v[:3])
        a=sum(x!=0 for x in v)
        b=a+5*bool(a)
        e=b-int(not any(v[:3]) and bool(v[3]))
        n=e-3*int(bool(a) and C==S==0)
        ex=e-sum(bool(a) and 3*C+k*S==0 for k in (1,2,3))
        assert [9*bool(a),b,e,n,ex,e]==[int(rec[k]) for k in ('full','broad','edges','stop','exact','broken')]
        assert D(rec['broken_error'])==abs(v[3])
        fail+=int(bool(v[3]))
        closing=D('6649401.9')+C
        avg=(sum(first3)+S)/3
        assert D(rec['closing'])==closing and D(rec['mean'])==round(avg,2)
        assert all(D(rec['B'+str(j)])==round(closing+j*avg,2) for j in (1,2,3))
    assert [sum(int(rec[k]) for rec in grid) for k in ('full','broad','edges','stop','exact')]==totals
    assert fail==broken
    print(name,totals,'broken cases',fail)
for field,values in [('latency_ms',[75481,42185]),('prompt_tokens',[6421,2683])]:
    assert [sum(item[field] for i,item in enumerate(group,1) if i not in (5,7)) for group in (f,s)]==values
print('14 retained pairs OK')
