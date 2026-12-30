import sys,os,json,zipfile,math,copy

def vi(b,i):
    v=0;s=0
    while i<len(b):
        x=b[i];i+=1;v|=(x&0x7f)<<s;s+=7
        if not x&0x80: return v,i
    return v,i

def cr(p0,p1,p2,p3,t,alpha=0.5):
    # centripetal Catmull-Rom (Barry-Goldman)
    def tj(ti,pa,pb):
        d=math.sqrt(sum((b-a)**2 for a,b in zip(pa,pb)))
        return ti+max(d,1e-4)**alpha
    t0=0.0; t1=tj(t0,p0,p1); t2=tj(t1,p1,p2); t3=tj(t2,p2,p3)
    tt=t1+(t2-t1)*t
    A1=[(t1-tt)/(t1-t0)*p0[i]+(tt-t0)/(t1-t0)*p1[i] for i in range(3)]
    A2=[(t2-tt)/(t2-t1)*p1[i]+(tt-t1)/(t2-t1)*p2[i] for i in range(3)]
    A3=[(t3-tt)/(t3-t2)*p2[i]+(tt-t2)/(t3-t2)*p3[i] for i in range(3)]
    B1=[(t2-tt)/(t2-t0)*A1[i]+(tt-t0)/(t2-t0)*A2[i] for i in range(3)]
    B2=[(t3-tt)/(t3-t1)*A2[i]+(tt-t1)/(t3-t1)*A3[i] for i in range(3)]
    return [(t2-tt)/(t2-t1)*B1[i]+(tt-t1)/(t2-t1)*B2[i] for i in range(3)]

def eval_cam(kfs,t):
    # kfs: [(time_ms, pos[3], rot[3])]
    if t<=kfs[0][0]: return kfs[0][1],kfs[0][2]
    if t>=kfs[-1][0]: return kfs[-1][1],kfs[-1][2]
    for i in range(len(kfs)-1):
        if kfs[i][0]<=t<=kfs[i+1][0]:
            t0,t1=kfs[i][0],kfs[i+1][0]
            u=(t-t0)/(t1-t0)
            p0=kfs[max(0,i-1)][1]; p1=kfs[i][1]; p2=kfs[i+1][1]; p3=kfs[min(len(kfs)-1,i+2)][1]
            pos=cr(p0,p1,p2,p3,u)
            r0=kfs[i][2]; r1=kfs[i+1][2]
            rot=[]
            for a,b in zip(r0,r1):
                d=(b-a+180)%360-180
                rot.append(a+d*u)
            return pos,rot
    raise RuntimeError('eval failed')

def main(src,outdir,shards=4,warmup=30,fps=60):
    os.makedirs(outdir,exist_ok=True)
    z=zipfile.ZipFile(src)
    tl=json.loads(z.read('timelines.json'))
    tid,timeline=next(iter(tl.items()))
    ts_track,cam_track=timeline[0],timeline[1]
    ts0=ts_track['keyframes'][0]['properties']['timestamp']
    tsk=[(k['time'],k['properties']['timestamp']) for k in ts_track['keyframes']]
    def real_of(time_ms):
        for i in range(len(tsk)-1):
            a,ta=tsk[i]; b,tb=tsk[i+1]
            if a<=time_ms<=b: return ta+(tb-ta)*(time_ms-a)/(b-a)
        return tsk[-1][1]+(time_ms-tsk[-1][0])
    cam=[(k['time'],k['properties']['camera:position'],k['properties']['camera:rotation']) for k in cam_track['keyframes']]
    start=real_of(cam[0][0]); end=real_of(cam[-1][0])
    total_frames=round((end-start)*fps/1000)+warmup*shards
    start=start-warmup*1000/fps
    print('keyframe real range',round(start),round(end),'frames',total_frames,'shards',shards,'warmup',warmup)
    per=math.ceil(total_frames/shards)
    plan=[]
    f=0
    for k in range(shards):
        n=min(per,total_frames-f)
        if n<=0: break
        plan.append((k,f,n)); f+=n
    for k,f0,n in plan:
        rs=start+f0*1000/fps; re=start+(f0+n)*1000/fps; dur=re-rs
        ckeys=[]
        ts_ms=list(range(0,int(dur),100))
        if not ts_ms or ts_ms[-1]!=round(dur): ts_ms.append(round(dur))
        for t in ts_ms:
            pos,rot=eval_cam(cam,rs+t)
            ckeys.append({'time':t,'properties':{'camera:position':pos,'camera:rotation':rot}})
        new_tl={tid:[
            {'keyframes':[{'time':0,'properties':{'timestamp':round(rs)}},{'time':round(dur),'properties':{'timestamp':round(re)}}],
             'segments':[0]*(1),'interpolators':[{'type':'linear','properties':['timestamp']}]},
            {'keyframes':ckeys,'segments':[0]*(len(ckeys)-1),
             'interpolators':copy.deepcopy(cam_track['interpolators'])}
        ]}
        name=f'shard_{k:02d}.mcpr' if shards>1 else 'clip.mcpr'
        out=os.path.join(outdir,name)
        with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as zo:
            for item in z.infolist():
                if item.filename=='timelines.json': data=json.dumps(new_tl,separators=(',',':')).encode()
                elif item.filename=='markers.json': data=b'[]'
                else: data=z.read(item.filename)
                zo.writestr(copy.copy(item),data)
        print('wrote',name,'real',round(rs),round(re),'frames',n,'ckeys',len(ckeys))
    z.close()

if __name__=='__main__':
    main(sys.argv[1],sys.argv[2],int(sys.argv[3]) if len(sys.argv)>3 else 4,int(sys.argv[4]) if len(sys.argv)>4 else 30)
