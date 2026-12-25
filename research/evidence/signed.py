from pathlib import Path
import sys,csv,itertools
from decimal import Decimal as D
root=Path(sys.argv[1] if len(sys.argv)>1 else Path(__file__).resolve().parents[2]).resolve()
sys.path.insert(0,str(root))
from mcp_servers.local_finance_server.analysis import analyze_csv
lines=(root/'frontend/public/samples/transactions_demo.csv').read_text(encoding='utf-8-sig').splitlines()
def full(changes):
 copy=lines.copy()
 for month,delta in enumerate(changes,7):
  if delta:
   for i,line in enumerate(lines[1:],1):
    row=line.split(';')
    if int(row[0][3:5])==month and D(row[1].replace(',','.'))>abs(delta):
     row[1]=str(D(row[1].replace(',','.'))+delta).replace('.',',')
     copy[i]=';'.join(row)
     break
   else:raise AssertionError(month)
 m=analyze_csv('\n'.join(copy),500000)
 return [D(str(v)) for v in [*[x.net for x in m.monthly],m.closing_balance,m.forecast[0].net,*[x.balance for x in m.forecast]]]
base=full([0]*4)
base_avg=sum(base[:3])/3
import json
def partial(v,policy):
    z=base.copy()
    if not any(v):return z,0
    cost=0
    for i,d in enumerate(v):
        if d:
            z[i]+=d
            cost+=1
    z[4]=D(500000)+sum(z[:4])-(v[3] if policy=='broken' else 0)
    cost+=1
    avg=base_avg
    if any(v[:3]) or policy=='broad':
        avg=sum(z[:3])/3
        z[5]=round(avg,2)
        cost+=1
    s=sum(v[:3])
    c=sum(v)
    for k in (1,2,3):
        if policy=='stop' and c==0 and s==0:continue
        if policy=='exact' and 3*c+k*s==0:continue
        cost+=1
        z[5+k]=round(z[4]+k*avg,2)
    return z,cost
policies=['broad','edges','stop','exact','broken']
totals={k:[0,0,0,0] for k in policies}
with open('signed.csv','w',newline='') as handle:
    w=csv.writer(handle)
    w.writerow(['Jul','Aug','Sep','Oct','full',*policies,'broken_error','closing','mean','B1','B2','B3'])
    for v in itertools.product((-10000,0,10000),repeat=4):
        expected=full(v)
        costs=[]
        for key in policies:
            got,cost=partial(v,key)
            dif=[abs(x-y) for x,y in zip(got,expected,strict=True)]
            err=max(dif)
            assert bool(err)==(key=='broken' and v[3]!=0)
            costs.append(cost)
            t=totals[key]
            t[0]+=cost
            t[1]+=int(err>0)
            t[2]+=sum(x>0 for x in dif)
            t[3]=max(t[3],int(err))
        w.writerow([*v,9*int(any(v)),*costs,err,*expected[4:]])
print(totals)
b=json.load(open('base.json',encoding='utf8'))['tool_selection']
cur=json.load(open('data.json',encoding='utf8'))['tool_selection']
pairs=[(u,v) for u,v,q in zip(b['full_context']['records'],b['scoped']['records'],cur,strict=True) if q['tool']==u['expected']==v['expected']]
for key in ('latency_ms','prompt_tokens'):
    f,s=[sum(row[i][key] for row in pairs) for i in [0,1]]
    print(key,len(pairs),f,s,100*(1-s/f),sum(u[key]>v[key] for u,v in pairs))

v=(10000,0,0,-20000)
ref=full(v)
for key in policies[:4]:
    got,cost=partial(v,key)
    assert got==ref
    print('target',key,cost,[x-y for x,y in zip(got,base)])
