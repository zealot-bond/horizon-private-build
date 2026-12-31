import sys,os,json,zipfile,copy,struct,math

SRC = sys.argv[1]
DST = sys.argv[2]
WARMUP_MS = 500  # 30 frames @ 60 fps
TAIL_MS = 33     # 2 frames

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

def build_eval(camera_keyframes):
    times=[k['time'] for k in camera_keyframes]
    pos=[[k['properties']['camera:position'][j] for k in camera_keyframes] for j in range(3)]
    rot=[[k['properties']['camera:rotation'][j] for k in camera_keyframes] for j in range(3)]
    pos=[unwrap(p) for p in pos]
    rot=[unwrap(r,360.0) for r in rot]
    def eval_at(t):
        tc=max(times[0],min(times[-1],t))
        i=0
        for j in range(len(times)-1):
            if times[j]<=tc<=times[j+1]: i=j; break
        u=0 if times[i+1]==times[i] else (tc-times[i])/(times[i+1]-times[i])
        def val(arr):
            p1,p2=arr[i],arr[i+1]
            p0=arr[i-1] if i>0 else p1
            p3=arr[i+2] if i<len(arr)-2 else p2
            return poly(p0,p1,p2,p3,u)
        return [val(pos[j]) for j in range(3)], [val(rot[j]) for j in range(3)]
    return eval_at

def main():
    z=zipfile.ZipFile(SRC)
    meta=json.loads(z.read('metaData.json'))
    tl=json.loads(z.read('timelines.json'))
    tid,timeline=next(iter(tl.items()))
    ts_track,cam_track=timeline[0],timeline[1]
    tskeys=[(k['time'],k['properties']['timestamp']) for k in ts_track['keyframes']]
    def t_to_ts(tt):
        for (t0,s0),(t1,s1) in zip(tskeys,tskeys[1:]):
            if t0<=tt<=t1: return s0+(tt-t0)*(s1-s0)/(t1-t0)
        return tskeys[0][1] if tt<tskeys[0][0] else tskeys[-1][1]
    def ts_to_t(ts):
        for (t0,s0),(t1,s1) in zip(tskeys,tskeys[1:]):
            if s0<=ts<=s1: return t0+(ts-s0)*(t1-t0)/(s1-s0)
        return tskeys[0][0] if ts<tskeys[0][1] else tskeys[-1][0]
    # 9 exact point pairs from the timestamp track; expand to full camera-keyframe coverage
    pairs=[(t_to_ts(0),t_to_ts(10514)),
           (t_to_ts(97939),t_to_ts(108450)),
           (t_to_ts(204044),t_to_ts(225671)),
           (t_to_ts(414881),t_to_ts(427445)),
           (t_to_ts(647318),t_to_ts(654619)),
           (t_to_ts(746156),t_to_ts(759585)),
           (t_to_ts(807560),t_to_ts(823714)),
           (t_to_ts(854468),t_to_ts(875963)),
           (t_to_ts(875963),t_to_ts(880421))]
    spans=[]
    for s,e in pairs:
        s=int(round(s)); e=int(round(e))
        if spans and s<=spans[-1][1]: spans[-1]=(spans[-1][0],max(spans[-1][1],e))
        else: spans.append((s,e))
    print('spans',[(round(s/1000,3),round(e/1000,3),round((e-s)/1000,3)) for s,e in spans])
    dur_sel=sum(e-s for s,e in spans)
    total_out=WARMUP_MS+dur_sel+len(spans)+TAIL_MS
    def map_ts(ts):
        if ts<=spans[0][0]: return WARMUP_MS*ts/spans[0][0]
        out=WARMUP_MS; prev_e=spans[0][0]
        for idx,(s,e) in enumerate(spans):
            if ts<=e: return out+max(0,ts-s)
            out+=e-s
            if idx+1<len(spans):
                ns=spans[idx+1][0]
                if ts<=ns: return out+(ts-e)/(ns-e) if ns>e else out
                out+=1  # compress gap to 1 ms
            prev_e=e
        return out+min(TAIL_MS,(ts-prev_e)*TAIL_MS/5000.0)
    # stream recording.tmcpr with remapped timestamps
    raw_in=z.open('recording.tmcpr')
    frames=[]
    while True:
        h=raw_in.read(8)
        if len(h)<8: break
        ts,ln=struct.unpack('>ii',h)
        body=raw_in.read(ln)
        if len(body)<ln: break
        frames.append((map_ts(ts),body))
    raw_in.close()
    frames.sort(key=lambda x:x[0])
    # stable sort preserves original order within same timestamp; ensure monotonic
    out_ts=[]
    for t,_ in frames:
        it=int(round(t))
        if out_ts and it<out_ts[-1]: it=out_ts[-1]
        out_ts.append(it)
    print('frames',len(frames),'out duration ms',max(out_ts),'expected',round(total_out))
    # exact camera spline in original timeline time
    ev=build_eval(cam_track['keyframes'])
    def pose_at_real(real_ts):
        return ev(ts_to_t(real_ts))
    # camera keys in output time (50 ms sampling inside each span)
    ckeys=[]
    first_p,first_r=pose_at_real(spans[0][0])
    ckeys.append({'time':0,'properties':{'camera:position':first_p,'camera:rotation':first_r}})
    def add_key(out_t,p,r):
        out_t=int(round(out_t))
        if ckeys and ckeys[-1]['time']==out_t:
            ckeys[-1]={'time':out_t,'properties':{'camera:position':p,'camera:rotation':r}}
        else:
            ckeys.append({'time':out_t,'properties':{'camera:position':p,'camera:rotation':r}})
    prev_pose=None
    for s,e in spans:
        p,r=pose_at_real(s)
        add_key(map_ts(s),p,r)
        t=s
        while t<e:
            p,r=pose_at_real(t)
            add_key(map_ts(t),p,r)
            t+=50
        p,r=pose_at_real(e)
        add_key(map_ts(e),p,r)
        prev_pose=(p,r)
    end_out=max(out_ts)
    add_key(end_out,prev_pose[0],prev_pose[1])
    # use linear interpolator on dense 50ms keys (no spline overshoot across 1ms gaps)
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
                import io
                bio=io.BytesIO()
                for t,body in zip(out_ts,[b for _,b in frames]):
                    bio.write(struct.pack('>ii',t,len(body)))
                    bio.write(body)
                data=bio.getvalue()
            else: data=z.read(item.filename)
            zo.writestr(copy.copy(item),data)
    z.close()
    print('wrote',DST,'cam keys',len(ckeys),'selected sec',round(dur_sel/1000,3),'total sec',round(end_out/1000,3))

if __name__=='__main__': main()
