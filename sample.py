import openpyxl,io,urllib.request as u
for code in ["vs","no","uo","inv"]:
 d=u.urlopen(f"https://www.census.gov/manufacturing/m3/prel/historical_data/histshts/naics/naics{code}p.xlsx",timeout=35).read()
 w=openpyxl.load_workbook(io.BytesIO(d),read_only=True,data_only=True)
 print(code,len(d),w.sheetnames[:16],flush=True)
 if code=="vs":
  for sheet in w.worksheets[:2]:
   rows=[r[:9] for r in sheet.values]
   print("DATA",len(rows),rows[:10],rows[-3:],flush=True)
