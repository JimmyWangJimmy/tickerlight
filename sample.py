from concurrent.futures import ThreadPoolExecutor
import urllib.request as u,gzip,zipfile,io,json,openpyxl
urls={
 'oecd':'https://sdmx.oecd.org/public/rest/data/OECD.SDD.TPS,DSD_IMTS@DF_IMTS,1.0/..M+X..M.USD_EXC.N.?startPeriod=2024-01&format=csvfile',
 'grain':'https://apps.fas.usda.gov/psdonline/downloads/psd_grains_pulses_csv.zip',
 'oil':'https://apps.fas.usda.gov/psdonline/downloads/psd_oilseeds_csv.zip',
 'price':'https://thedocs.worldbank.org/en/doc/74e8be41ceb20fa0da750cda2f6b9e4e-0050012026/related/CMO-Historical-Data-Monthly.xlsx',
 'sec':'https://data.sec.gov/api/xbrl/companyfacts/CIK0001045810.json',
 'tw':'https://openapi.twse.com.tw/v1/opendata/t187ap05_L',
 'tsmc':'https://data.sec.gov/api/xbrl/companyfacts/CIK0001046179.json',
 'census':'https://www.census.gov/foreign-trade/balance/c0004.html',
}
def go(k):
 try:
  with u.urlopen(u.Request(urls[k],headers={'User-Agent':'TickerLight Research https://github.com/JimmyWangJimmy/tickerlight/issues','Accept-Encoding':'gzip'}),timeout=35) as r:
   d=r.read()
   if r.headers.get('Content-Encoding')=='gzip':d=gzip.decompress(d)
  s=d[:340]
  if k in ('grain','oil') and d[:2]==b'PK':
   with zipfile.ZipFile(io.BytesIO(d)) as z:
    s=z.namelist(),z.open(z.namelist()[0]).read(600)
  if k=='price':
   w=openpyxl.load_workbook(io.BytesIO(d),read_only=True,data_only=True)
   s=w.sheetnames,[(i,str(row)[:450]) for i,row in enumerate(list(w.worksheets[0].values)[:8])]
  if k in ('sec','tsmc'):
   t=json.loads(d);s=t['entityName'],{l:[a for a in v if a in ('Revenues','Revenue','RevenueFromContractWithCustomerExcludingAssessedTax','NetIncomeLoss','ProfitLoss','InventoryNet','Inventories','OperatingIncomeLoss')] for l,v in t['facts'].items()}
  if k=='oecd':s=d[:360],d[-260:]
  if k=='tw':s=str(json.loads(d)[0])[:480]
  print(k,len(d),s,flush=True)
 except Exception as e:print(k,str(e)[:130],flush=True)
with ThreadPoolExecutor(4) as ex:list(ex.map(go,urls))
