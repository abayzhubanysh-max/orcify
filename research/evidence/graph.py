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
with open('graph.csv','w',newline='') as out:
 w=csv.writer(out)
 w.writerow(['Jul','Aug','Sep','Oct','depends','changed','max_error_KZT','closing','forecast_flow','B1','B2','B3'])
 for v in [*itertools.product([0,10000],repeat=4),(10000,-10000,0,0)]:
  ref=full(v)
  a=base.copy()
  for j,d in enumerate(v):
   if d:a[j]+=d
  if any(v):a[4]=D(500000)+sum(a[:4])
  avg=sum(a[:3])/3 if any(v[:3]) else base_avg
  if any(v[:3]):a[5]=round(avg,2)
  if any(v):
   for i in range(1,4):a[i+5]=round(a[4]+i*avg,2)
  err=max(abs(x-y) for x,y in zip(a,ref))
  count=sum(map(bool,v))+4*bool(any(v))+bool(any(v[:3]))
  w.writerow([*v,count,sum(x!=y for x,y in zip(base,ref)),err,*ref[4:]])
  assert not err

