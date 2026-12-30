import os,sys,json,subprocess,urllib.request,shutil,argparse
ap=argparse.ArgumentParser()
ap.add_argument('--mc',required=True); ap.add_argument('--profile',required=True)
ap.add_argument('--game',required=True); ap.add_argument('--java',required=True)
ap.add_argument('--width',type=int,default=1920); ap.add_argument('--height',type=int,default=1080)
a=ap.parse_args()
mc=a.mc; game=a.game
prof=json.load(open(a.profile))
mcj=json.load(open(os.path.join(mc,'versions/1.20.1/1.20.1.json')))
libs=[]
def collect(d):
    for lib in d.get('libraries',[]):
        rules=lib.get('rules',[])
        ok=True
        for r in rules:
            if r.get('action')=='allow' and r.get('os') and r['os'].get('name')!='linux': ok=False
            if r.get('action')=='disallow' and r.get('os') and r['os'].get('name')=='linux': ok=False
        if not ok: continue
        dl=lib.get('downloads',{})
        art=dl.get('artifact')
        if art: libs.append(os.path.join(mc,'libraries',art['path']))
        elif ':' in lib.get('name',''):
            g,a,v=lib['name'].split(':')[:3]
            libs.append(os.path.join(mc,'libraries',g.replace('.','/'),a,v,a+'-'+v+'.jar'))
        for cl in dl.get('classifiers',{}).values():
            if 'natives-linux' in cl.get('path',''): libs.append(os.path.join(mc,'libraries',cl['path']))
collect(mcj); collect(prof)
cp=[os.path.join(mc,'versions/1.20.1/1.20.1.jar')]+libs
missing=[p for p in cp if not os.path.isfile(p)]
if missing: raise SystemExit('missing libraries: '+repr(missing[:10]))
os.makedirs(game,exist_ok=True)
cmd=[a.java,'-Xmx2048M','-XX:+UseG1GC','-XX:+ParallelRefProcEnabled','-XX:MaxGCPauseMillis=200',
     '-Dfml.ignoreInvalidMinecraftCertificates=true','-cp',':'.join(cp),prof['mainClass'],
     '--username','Qyaleee','--uuid','1fd7a1dbc74946ab8681b829759f3365',
     '--accessToken','00000000000000000000000000000000','--gameDir',game,
     '--assetsDir',os.path.join(mc,'assets'),'--assetIndex',mcj.get('assets','1.20'),
     '--version','1.20.1','--width',str(a.width),'--height',str(a.height)]
print('LAUNCH',prof['mainClass'],len(cp),'cp entries',flush=True)
sys.exit(subprocess.call(cmd))
