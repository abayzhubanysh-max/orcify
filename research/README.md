# Зерттеу материалдары

Ғылыми жұмыстағы тәжірибелерді қайталауға арналған код пен деректер. Барлық деректер синтетикалық.

| Бума | Не бар | Жұмыстағы орны |
| --- | --- | --- |
| [`gamo_ca`](gamo_ca) | Агенттік тапсырмалардың тәуелділік графы, өзгерісті жоспарлағыш, R1.1 және R1.3 тәжірибелері, тесттер | 1-тарау (облыстық кезеңдегі зерттеу) |
| [`evidence`](evidence) | 25.12.2026 тексеру хаттамасының скрипттері мен кестелері, қаржы графының 1 104 нұсқасы, формулалары бар электрондық кесте | 3-тарау |

Қаржы графының қолданбадағы нұсқасы («Графтық жады»): [`backend/app/core/graph_memory.py`](../backend/app/core/graph_memory.py).

## Қаржы графы: 1 104 нұсқа

Backend ортасы орнатылғаннан кейін репозиторий түбірінен:

```powershell
backend\.venv\Scripts\python research\evidence\finance_graph_1104.py
```

Скрипт әр түзетуді `coffee_demo_12m.csv` төлеміне енгізеді, қолданбаның `analyze_csv` есебін толық орындайды және графтық жадының таңдамалы есебімен салыстырады. Күтілетін шығыс:

```text
cases 1104 node totals {'full': 18768, 'general': 7680, 'exact': 7068, 'intermediate': 6600, 'horizon': 6546}
kept forecasts 522 | balance-only rule kept 792 wrong 324
max error KZT 0.0
```

`spreadsheet_1104.py` (openpyxl қажет) сол нұсқаларды формулалары бар `spreadsheet_1104.xlsx` кестесіне жазады. Кесте Excel немесе LibreOffice Calc ішінде ашылғанда 3 312 болжамды қайта есептеп, `V2` ұяшығында сәйкес келген санын көрсетеді.

## Графтық жоспарлағыш тесттері

`backend` ортасында `hypothesis` кітапханасы жоқ, сондықтан бөлек орнатыңыз:

```powershell
backend\.venv\Scripts\python -m pip install hypothesis
```

```powershell
backend\.venv\Scripts\python -m pytest --rootdir research\gamo_ca research\gamo_ca
```
