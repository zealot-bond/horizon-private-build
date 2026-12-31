import sys,os,json,zipfile,copy,struct,math,io

SRC = sys.argv[1]
DST = sys.argv[2]
WARMUP_MS = 500
TAIL_MS = 33

# 9 user-described clips: (start_real_ms, end_real_ms, dolly_start, dolly_end, lateral_arc, subject_dist, label)
# dolly: distance along forward from anchor; positive = camera further back (zoom out), negative = closer (zoom in)
CLIPS = [
    (422000, 437000, -0.5,  2.5,  0.6,  6.0, 'C1 chatting over chair & crafting table - slow zoom out'),
    (478000, 490000, -0.5,  2.0, -0.8,  6.0, 'C2 building with axe, Zyker watching - cinematic zoom out'),
    (535000, 545000,  1.8, -1.0,  0.3,  5.5, 'C3 Zyker chopping tree - zoom in, keep framed'),
    (736000, 746000,  0.8, -0.8,  0.5,  5.0, 'C4 Zyker tree jump + mace hit - close up'),
    (965000, 974000,  1.2, -0.8, -0.5,  5.5, 'C5 Zyker gearing netherite armor - push in'),
    (974001, 988000, -0.5,  2.0,  0.7,  7.0, 'C6 villain shot: top of head, player jumping scared - arc'),
    (1060000,1075000, 1.5, -0.5,  0.5,  4.5, 'C7 15s closeup chatting with viewers - slow push in'),
    (1124000,1139000,-0.5,  2.5, -0.6,  6.0, 'C8 gearing armor running toward viewers - pull back'),
    (1168000,1180000, 2.0,  0.0,  0.8, 10.0, 'C9 running around spawn long shot - slow dolly'),
]

def poly(p0,p1,p2,p3,u,alpha=0.5):
    t0=alpha*(p2-p0); t1=alpha*(p3-p1)
    c0=2*p1-2*p2+t0+t1; c1=-3*p1+3*p2-2*t0-t1; c2=t0; c3=p1
    return ((c0*u+c1)*u+c2)*u+c3

def unwrap(vals,bound=None):
    if bound is None: return list(vals)
    out=[]; prev=vals[0]; half=bound/2
    for v in vals:
        while v-prev>half: v-=bound
        while v-prev<-half: v+=bound
        out.append(v); prev=v
    return out

def build_eval(kfs):
    times=[k['time'] for k in kfs]
    pos=[[k['properties']['camera:position'][j] for k in kfs] for j in range(3)]
    rot=[[k['properties']['camera:rotation'][j] for k in kfs] for j in range(3)]
    pos=[unwrap(p) for p in pos]; rot=[unwrap(r,360.0) for r in rot]
    def ev(t):
        tc=max(times[0],min(times[-1],t)); i=0
        for j in range(len(times)-1):
            if times[j]<=tc<=times[j+1]: i=j; break
        u=0 if times[i+1]==times[i] else (tc-times[i])/(times[i+1]-times[i])
        def val(a):
            p1,p2=a[i],a[i+1]; p0=a[i-1] if i>0 else p1; p3=a[i+2] if i<len(a)-2 else p2
            return poly(p0,p1,p2,p3,u)
        return [val(pos[j]) for j in range(3)],[val(rot[j]) for j in range(3)]
    return ev

def fwd(yaw_deg,pitch_deg):
    y=math.radians(yaw_deg); p=math.radians(pitch_deg)
    return [-math.sin(y)*math.cos(p), -math.sin(p), math.cos(y)*math.cos(p)]

def aim(cam,subj):
    dx=subj[0]-cam[0]; dy=subj[1]-cam[1]; dz=subj[2]-cam[2]
    h=math.hypot(dx,dz)
    return [math.degrees(math.atan2(-dx,dz)), math.degrees(math.atan2(-dy,h)), 0.0]

def main():
    z=zipfile.ZipFile(SRC)
    meta=json.loads(z.read('metaData.json'))
    tl=json.loads(z.read('timelines.json'))
    tid,timeline=next(iter(tl.items()))
    ts_track,cam_track=timeline[0],timeline[1]
    tskeys=[(k['time'],k['properties']['timestamp']) for k in ts_track['keyframes']]
    def ts_to_t(ts):
        for (t0,s0),(t1,s1) in zip(tskeys,tskeys[1:]):
            if s0<=ts<=s1: return t0+(ts-s0)*(t1-t0)/(s1-s0)
        return tskeys[0][0] if ts<tskeys[0][1] else tskeys[-1][0]
    ev=build_eval(cam_track['keyframes'])
    spans=[(c[0],c[1]) for c in CLIPS]
    # ensure sorted, non-overlapping
    for a,b in zip(spans,spans[1:]): assert a[1]<b[0],(a,b)
    dur_sel=sum(e-s for s,e in spans)
    total_out=WARMUP_MS+dur_sel+len(spans)+TAIL_MS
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
    # remap packet stream
    raw_in=z.open('recording.tmcpr')
    frames=[]
    while True:
        h=raw_in.read(8)
        if len(h)<8: break
        ts,ln=struct.unpack('>ii',h); body=raw_in.read(ln)
        if len(body)<ln: break
        frames.append((map_ts(ts),body))
    raw_in.close()
    out_ts=[]
    for t,_ in frames:
        it=int(round(t))
        if out_ts and it<out_ts[-1]: it=out_ts[-1]
        out_ts.append(it)
    end_out=max(out_ts)
    print('frames',len(frames),'out ms',end_out,'selected s',round(dur_sel/1000,2),flush=True)
    # author camera keys
    ckeys=[]
    def add_key(t,p,r):
        t=int(round(t))
        if ckeys and ckeys[-1]['time']==t:
            ckeys[-1]={'time':t,'properties':{'camera:position':p,'camera:rotation':r}}
        else:
            ckeys.append({'time':t,'properties':{'camera:position':p,'camera:rotation':r}})
    prev_pose=None
    for idx,(s,e,d0,d1,arc,dist,label) in enumerate(CLIPS):
        mid=(s+e)//2
        anchor_p,anchor_r=ev(ts_to_t(mid))
        f=fwd(anchor_r[0],anchor_r[1])
        subj=[anchor_p[j]+f[j]*dist for j in range(3)]
        right=[-math.cos(math.radians(anchor_r[0])),0.0,-math.sin(math.radians(anchor_r[0]))]
        # right vector perpendicular to horizontal forward (-sin y, 0, cos y) -> (cos y, 0, sin y)
        right=[math.cos(math.radians(anchor_r[0])),0.0,math.sin(math.radians(anchor_r[0]))]
        frames_n=max(2,int(round((e-s)/250)))
        first=None; last=None
        for k in range(frames_n+1):
            u=k/frames_n; rt=s+(e-s)*u
            dolly=d0+(d1-d0)*u
            lat=arc*math.sin(math.pi*u)
            cam=[anchor_p[j]+f[j]*dolly+right[j]*lat for j in range(3)]
            rot=aim(cam,subj)
            out_t=map_ts(rt)
            add_key(out_t,cam,rot)
            if first is None: first=(cam,rot)
            last=(cam,rot)
        prev_pose=last
        print(f'  {label}: r{s/1000:.1f}-{e/1000:.1f}s anchor={[round(v,1) for v in anchor_p]} yaw={anchor_r[0]:.1f}->{rot[0]:.1f} pits={anchor_r[1]:.1f}->{rot[1]:.1f}',flush=True)
    add_key(end_out,prev_pose[0],prev_pose[1])
    new_tl={tid:[
        {'keyframes':[{'time':0,'properties':{'timestamp':0}},{'time':end_out,'properties':{'timestamp':end_out}}],
         'segments':[0],'interpolators':copy.deepcopy(ts_track['interpolators'])},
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
    print('wrote',DST,'cam keys',len(ckeys),flush=True)

if __name__=='__main__': main()
