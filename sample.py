import urllib.request as u
for k in ['VS','NO','UO','TI']:
 try:
  ids=','.join('A'+code+'S'+k for code in ['34','33','35','36'])
  url='https://fred.stlouisfed.org/graph/fredgraph.csv?id='+ids
  d=u.urlopen(url,timeout=22).read()
  print(k,d[:90],d[-88:],flush=True)
 except OSError as e: print(k,e,flush=True)
