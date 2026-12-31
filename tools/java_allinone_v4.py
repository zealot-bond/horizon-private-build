import sys,json,zipfile,copy,struct,math,io

SRC=sys.argv[1]; DST=sys.argv[2]
WARMUP_MS=500; TAIL_MS=33

# (start_real_ms, end_real_ms, cam_start, cam_end, target_start, target_end, label)
CLIPS=[
 (422000,437000, [-489.7,105.6,-1091.5], [-491.7,106.4,-1092.1], [-486.5,104.2,-1090.5], [-486.5,104.2,-1090.5], 'C1 chatting over chair & crafting table - slow zoom out'),
 (478000,490000, [-485.5,104.8,-1094.5], [-486.5,105.5,-1092.5], [-487.0,103.5,-1099.5], [-487.0,103.5,-1099.5], 'C2 building with axe, Zyker watching - zoom out'),
 (535000,545000, [-485.5,104.8,-1096.8], [-487.2,104.0,-1098.0], [-488.5,103.2,-1100.0], [-488.5,103.2,-1100.0], 'C3 Zyker chopping tree - zoom in'),
 (736000,746000, [-469.5,100.5,-1032.5], [-470.5,98.0,-1031.0], [-464.0,107.0,-1035.0], [-467.0,97.0,-1033.5], 'C4 Zyker tree jump + mace hit - tracking closeup'),
 (965000,974000, [-33.8,66.0,210.5],     [-34.5,65.6,211.2],     [-31.5,65.6,214.1],     [-31.5,65.6,214.1],     'C5 Zyker gearing netherite armor - push in'),
 (974001,988000, [-27.5,68.5,209.0],     [-29.0,68.0,210.0],     [-31.0,65.0,213.8],     [-31.0,65.0,213.8],     'C6 villain shot: scared player jumping - arc'),
 (1061000,1076000,[-36.5,70.0,204.3],    [-37.0,69.8,204.8],     [-38.4,69.6,204.5],     [-38.4,69.6,204.5],     'C7 15s closeup chatting with viewers'),
 (1124000,1139000,[-18.2,105.8,174.0],   [-16.0,107.2,172.2],    [-20.5,104.5,176.0],    [-20.5,104.5,176.0],    'C8 gearing armor running toward viewers - pull back'),
 (1175000,1189000,[ 43.0,66.0,227.0],    [ 45.5,66.3,227.5],     [ 31.0,65.2,226.2],     [ 31.0,65.2,226.2],     'C9 running around spawn long shot'),
]

def aim(cam,subj):
 dx=subj[0]-cam[0]; dy=subj[1]-cam[1]; dz=subj[2]-cam[2]
 h=math.hypot(dx,dz)
 return [math.degrees(math.atan2(-dx,dz)), math.degrees(math.atan2(-dy,h)), 0.0]

def main():
 z=zipfile.ZipFile(SRC); meta=json.loads(z.read('metaData.json'))
 tid=next(iter(json.loads(z.read('timelines.json'))))
 spans=[(c[0],c[1]) for c in CLIPS]
 for a,b in zip(spans,spans[1:]): assert a[1]<b[0],(a,b)
 dur_sel=sum(e-s for s,e in spans)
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
 for s,e,cs,ce,ts_,te,label in CLIPS:
  n=max(2,int(round((e-s)/200)))
  first=last=None
  for k in range(n+1):
   u=k/n; rt=s+(e-s)*u
   cam=[cs[j]+(ce[j]-cs[j])*u for j in range(3)]
   tgt=[ts_[j]+(te[j]-ts_[j])*u for j in range(3)]
   rot=aim(cam,tgt)
   add_key(map_ts(rt),cam,rot)
   if first is None: first=(cam,rot)
   last=(cam,rot)
  prev=last
  print(f'  {label}: r{s/1000:.1f}-{e/1000:.1f}s yaw={first[1][0]:.1f}->{last[1][0]:.1f} pitch={first[1][1]:.1f}->{last[1][1]:.1f}',flush=True)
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
 print('wrote',DST,'frames',len(frames),'out ms',end_out,'cam keys',len(ckeys),'selected s',round(dur_sel/1000,2),flush=True)

if __name__=='__main__': main()
