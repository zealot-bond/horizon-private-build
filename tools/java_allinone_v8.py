import sys,json,zipfile,copy,struct,io
SRC=sys.argv[1]; DST=sys.argv[2]
WARMUP_MS=500; TAIL_MS=33
CLIPS=[
 (422000,437000,'C1 chat/craft'),(478000,490000,'C2 build/axe'),
 (535000,545000,'C3 chop tree'),(736000,746000,'C4 mace jump'),
 (965000,974000,'C5 netherite'),(974001,988000,'C6 villain jump'),
 (1059000,1075000,'C7 face closeup'),(1124000,1139000,'C8 armor run'),
 (1175000,1189000,'C9 spawn long')]

def main():
 z=zipfile.ZipFile(SRC); meta=json.loads(z.read('metaData.json'))
 tl=json.loads(z.read('timelines.json'))
 tid,timeline=next(iter(tl.items()))
 tskeys=[(k['time'],k['properties']['timestamp']) for k in timeline[0]['keyframes']]
 camkeys=[(k['time'],k['properties']['camera:position'],k['properties']['camera:rotation']) for k in timeline[1]['keyframes']]
 print('user cam keys',len(camkeys),'interps',timeline[1]['interpolators'],flush=True)
 def ts_to_t(ts):
  for (t0,s0),(t1,s1) in zip(tskeys,tskeys[1:]):
   if s0<=ts<=s1: return t0+(ts-s0)*(t1-t0)/(s1-s0)
  return tskeys[0][0] if ts<tskeys[0][1] else tskeys[-1][0]
 def eval_cam(t):
  # piecewise linear in timeline time, linear extrapolation at both ends
  if t<=camkeys[0][0]:
   t1,p1,r1=camkeys[0]; t2,p2,r2=camkeys[1]; u=(t-t1)/(t2-t1)
  elif t>=camkeys[-1][0]:
   t1,p1,r1=camkeys[-2]; t2,p2,r2=camkeys[-1]; u=(t-t1)/(t2-t1)
  else:
   for i in range(len(camkeys)-1):
    if camkeys[i][0]<=t<=camkeys[i+1][0]:
     t1,p1,r1=camkeys[i]; t2,p2,r2=camkeys[i+1]; u=(t-t1)/(t2-t1); break
  p=[p1[j]+(p2[j]-p1[j])*u for j in range(3)]
  r=[r1[j]+(r2[j]-r1[j])*u for j in range(3)]
  return p,r
 spans=[(c[0],c[1]) for c in CLIPS]
 def map_ts(ts):
  if ts<=spans[0][0]: return WARMUP_MS*ts/spans[0][0]
  out=WARMUP_MS
  for idx,(s,e) in enumerate(spans):
   if ts<=e: return out+max(0,ts-s)
   out+=e-s
   if idx+1<len(spans):
    ns=spans[idx+1][0]
    if ts<=ns: return out+(ts-e)/(ns-e) if ns>e else out
    out+=1
  return out+min(TAIL_MS,(ts-spans[-1][1])*TAIL_MS/5000.0)
 raw=z.open('recording.tmcpr'); frames=[]
 while True:
  h=raw.read(8)
  if len(h)<8: break
  ts,ln=struct.unpack('>ii',h); body=raw.read(ln)
  if len(body)<ln: break
  frames.append((map_ts(ts),body))
 raw.close()
 out_ts=[]
 for t,_ in frames:
  it=int(round(t))
  if out_ts and it<out_ts[-1]: it=out_ts[-1]
  out_ts.append(it)
 end_out=max(out_ts)
 ckeys=[]
 def add_key(t,p,r):
  t=int(round(t))
  if ckeys and ckeys[-1]['time']==t: ckeys[-1]={'time':t,'properties':{'camera:position':p,'camera:rotation':r}}
  else: ckeys.append({'time':t,'properties':{'camera:position':p,'camera:rotation':r}})
 prev=None
 for s,e,label in CLIPS:
  n=max(2,int(round((e-s)/200)))
  first=last=None
  for k in range(n+1):
   u=k/n; rt=s+(e-s)*u
   p,r=eval_cam(ts_to_t(rt))
   add_key(map_ts(rt),p,r)
   if first is None: first=(p,r)
   last=(p,r)
  prev=last
  print(f'  {label}: r{s/1000:.1f}-{e/1000:.1f} pos={[round(v,1) for v in first[0]]}->{[round(v,1) for v in last[0]]} rot={[round(v,1) for v in first[1]]}->{[round(v,1) for v in last[1]]}',flush=True)
 add_key(end_out,prev[0],prev[1])
 new_tl={tid:[
  {'keyframes':[{'time':0,'properties':{'timestamp':0}},{'time':end_out,'properties':{'timestamp':end_out}}],
   'segments':[0],'interpolators':[{'type':'linear','properties':['timestamp']}]},
  {'keyframes':ckeys,'segments':[0]*(len(ckeys)-1),
   'interpolators':[{'type':'linear','properties':['camera:rotation','camera:position']}]}
 ]}
 meta['duration']=end_out
 with zipfile.ZipFile(DST,'w',zipfile.ZIP_DEFLATED) as zo:
  for item in z.infolist():
   if item.filename=='timelines.json': data=json.dumps(new_tl,separators=(',',':')).encode()
   elif item.filename=='markers.json': data=b'[]'
   elif item.filename=='metaData.json': data=json.dumps(meta,separators=(',',':')).encode()
   elif item.filename=='recording.tmcpr':
    bio=io.BytesIO()
    for t,body in zip(out_ts,[b for _,b in frames]):
     bio.write(struct.pack('>ii',t,len(body))); bio.write(body)
    data=bio.getvalue()
   else: data=z.read(item.filename)
   zo.writestr(copy.copy(item),data)
 z.close()
 print('wrote',DST,'cam keys',len(ckeys),'out ms',end_out,flush=True)
if __name__=='__main__': main()
