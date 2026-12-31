import sys,json,zipfile,copy,math,os
sys.path.insert(0,os.path.dirname(__file__))
import java_allinone_v7 as V7

SRC=sys.argv[1]; DST=sys.argv[2]
z=zipfile.ZipFile(SRC)
orig_tl=json.loads(z.read('timelines.json'))
orig_id=next(iter(orig_tl))
timelines={orig_id:orig_tl[orig_id]}

def aim(cam,subj):
 dx=subj[0]-cam[0]; dy=subj[1]-cam[1]; dz=subj[2]-cam[2]
 h=math.hypot(dx,dz)
 return [math.degrees(math.atan2(-dx,dz)), math.degrees(math.atan2(-dy,h)), 0.0]

names=['C1_chat_craft','C2_build_axe','C3_chop_tree','C4_mace_jump','C5_netherite_gear',
       'C6_villain_jump','C7_face_closeup','C8_armor_run','C9_spawn_long']
for (s,e,cs,ce,ts_,te,label),name in zip(V7.CLIPS,names):
 dur=e-s
 n=max(2,int(round(dur/200)))
 camkeys=[]
 for k in range(n+1):
  u=k/n
  cam=[cs[j]+(ce[j]-cs[j])*u for j in range(3)]
  tgt=[ts_[j]+(te[j]-ts_[j])*u for j in range(3)]
  camkeys.append({'time':int(round(dur*u)),'properties':{'camera:position':cam,'camera:rotation':aim(cam,tgt)}})
 timelines[name]=[
  {'keyframes':[{'time':0,'properties':{'timestamp':s}},{'time':dur,'properties':{'timestamp':e}}],
   'segments':[0],'interpolators':[{'type':'linear','properties':['timestamp']}]},
  {'keyframes':camkeys,'segments':[0]*(len(camkeys)-1),
   'interpolators':[{'type':'linear','properties':['camera:rotation','camera:position']}]}
 ]
 print(name,'real',s/1000,'-',e/1000,'keys',len(camkeys))

with zipfile.ZipFile(DST,'w',zipfile.ZIP_DEFLATED) as zo:
 for item in z.infolist():
  if item.filename=='timelines.json': data=json.dumps(timelines,separators=(',',':')).encode()
  else: data=z.read(item.filename)
  zo.writestr(copy.copy(item),data)
z.close()
print('wrote',DST,'timelines',list(timelines))
