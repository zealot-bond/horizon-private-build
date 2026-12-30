import sys,os,json,zipfile,copy,math

def poly(p0,p1,p2,p3,u,alpha=0.5):
    t0=alpha*(p2-p0); t1=alpha*(p3-p1)
    c0=2*p1-2*p2+t0+t1; c1=-3*p1+3*p2-2*t0-t1; c2=t0; c3=p1
    return ((c0*u+c1)*u+c2)*u+c3

def unwrap(vals,bound=None):
    if bound is None: return list(vals)
    out=[]; last=None; off=0; half=bound/2
    for v in vals:
        m=v-math.floor(v/bound)*bound
        if last is None: off=math.floor(v/bound); out.append(m); last=m; continue
        if abs(m-last)>half:
            off += -1 if last<half else 1
        out.append(m+off*bound); last=m
    return out

def build_eval(orig_kfs):
    # orig_kfs: [(time_ms, pos[3], rot[3])]
    times=[k[0] for k in orig_kfs]
    pos=[[k[1][j] for k in orig_kfs] for j in range(3)]
    rot=[[k[2][j] for k in orig_kfs] for j in range(3)]
    pos=[unwrap(p) for p in pos]
    rot=[unwrap(r,360.0) for r in rot]
    def eval_at(t):
        # t in [times[0],times[-1]]; find segment
        tc=max(times[0],min(times[-1],t))
        i=0
        for j in range(len(times)-1):
            if times[j]<=tc<=times[j+1]: i=j; break
        u=(tc-times[i])/(times[i+1]-times[i])
        def val(arr):
            p1,p2=arr[i],arr[i+1]
            p0=arr[i-1] if i>0 else p1
            p3=arr[i+2] if i<len(arr)-2 else p2
            return poly(p0,p1,p2,p3,u)
        return [val(pos[j]) for j in range(3)], [val(rot[j]) for j in range(3)]
    return eval_at

def main(src,outdir,nshards=19,fps=60,pre=12,post=2,total_frames=604,sample_ms=50):
    os.makedirs(outdir,exist_ok=True)
    z=zipfile.ZipFile(src)
    tl=json.loads(z.read('timelines.json'))
    tid,timeline=next(iter(tl.items()))
    ts_track,cam_track=timeline[0],timeline[1]
    ts0=ts_track['keyframes'][0]['properties']['timestamp']
    orig=[(k['time'],k['properties']['camera:position'],k['properties']['camera:rotation']) for k in cam_track['keyframes']]
    ev=build_eval(orig)
    per=total_frames//nshards; rem=total_frames%nshards
    counts=[per+(1 if i<rem else 0) for i in range(nshards)]
    f0=0
    for k,n in enumerate(counts):
        rs=ts0+(f0-pre)*1000/fps; re=ts0+(f0+n+post)*1000/fps; dur=re-rs
        ts_ms=list(range(0,int(round(dur)),sample_ms))
        if not ts_ms or ts_ms[-1]!=round(dur): ts_ms.append(round(dur))
        ckeys=[]
        for t in ts_ms:
            p,r=ev(rs-ts0+t)
            ckeys.append({'time':t,'properties':{'camera:position':p,'camera:rotation':r}})
        new_ts=[{'time':0,'properties':{'timestamp':round(rs)}},{'time':round(dur),'properties':{'timestamp':round(re)}}]
        new_tl={tid:[
            {'keyframes':new_ts,'segments':[0],'interpolators':copy.deepcopy(ts_track['interpolators'])},
            {'keyframes':ckeys,'segments':[0]*(len(ckeys)-1),'interpolators':copy.deepcopy(cam_track['interpolators'])}
        ]}
        name=f'shard_{k:02d}.mcpr'; out=os.path.join(outdir,name)
        with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as zo:
            for item in z.infolist():
                if item.filename=='timelines.json': data=json.dumps(new_tl,separators=(',',':')).encode()
                elif item.filename=='markers.json': data=b'[]'
                else: data=z.read(item.filename)
                zo.writestr(copy.copy(item),data)
        print(name,'target',n,'render',n+pre+post,'dur',round(dur),'ckeys',len(ckeys))
        f0+=n
    z.close()

if __name__=='__main__':
    main(sys.argv[1],sys.argv[2])
