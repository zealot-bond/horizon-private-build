import sys,os,json,zipfile,copy
src,dst=sys.argv[1],sys.argv[2]
warmup_ms=500  # 30 frames @60fps
z=zipfile.ZipFile(src)
tl=json.loads(z.read('timelines.json'))
tid,timeline=next(iter(tl.items()))
ts_track,cam_track=timeline[0],timeline[1]
new_ts=[{'time':0,'properties':{'timestamp':ts_track['keyframes'][0]['properties']['timestamp']-warmup_ms}}]
for k in ts_track['keyframes']:
    new_ts.append({'time':k['time']+warmup_ms,'properties':copy.deepcopy(k['properties'])})
new_cam=[{'time':0,'properties':copy.deepcopy(cam_track['keyframes'][0]['properties'])}]
for k in cam_track['keyframes']:
    nk=copy.deepcopy(k); nk['time']+=warmup_ms; new_cam.append(nk)
new_tl={tid:[
    {'keyframes':new_ts,'segments':[0]*(len(new_ts)-1),'interpolators':copy.deepcopy(ts_track['interpolators'])},
    {'keyframes':new_cam,'segments':[0]*(len(new_cam)-1),'interpolators':copy.deepcopy(cam_track['interpolators'])}
]}
with zipfile.ZipFile(dst,'w',zipfile.ZIP_DEFLATED) as zo:
    for item in z.infolist():
        if item.filename=='timelines.json': data=json.dumps(new_tl,separators=(',',':')).encode()
        elif item.filename=='markers.json': data=b'[]'
        else: data=z.read(item.filename)
        zo.writestr(copy.copy(item),data)
z.close()
print('wrote',dst,'cam keys',[k['time'] for k in new_cam],'ts',[k['properties']['timestamp'] for k in new_ts])
