import json, os, sys, urllib.request, concurrent.futures
ROOT=sys.argv[1] if len(sys.argv)>1 else "mc"
def get(url):
    with urllib.request.urlopen(url,timeout=60) as f: return f.read()
def dl(job):
    url,path=job
    if os.path.exists(path) and os.path.getsize(path)>0: return 0
    os.makedirs(os.path.dirname(path),exist_ok=True)
    data=get(url)
    with open(path,"wb") as f: f.write(data)
    return len(data)
# Horizon 12-23 knows this exact 26.4.1 manifest; current Mojang manifest republished it.
VER=sys.argv[2] if len(sys.argv)>2 else "26.4.1"
if VER=="26.4.1":
    vj=json.loads(get("https://piston-meta.mojang.com/v1/packages/2e78ccd27d8b41f8450ba452a9d47689ee544578/26.4.1.json"))
else:
    man=json.loads(get("https://piston-meta.mojang.com/mc/game/version_manifest_v2.json"))
    vj=json.loads(get(next(x for x in man["versions"] if x["id"]==VER)["url"]))
vid=vj["id"]
os.makedirs(f"{ROOT}/versions/{vid}",exist_ok=True)
open(f"{ROOT}/versions/{vid}/{vid}.json","wb").write(json.dumps(vj).encode())
jobs=[(vj["downloads"]["client"]["url"],f"{ROOT}/versions/{vid}/{vid}.jar"),(vj["downloads"]["server"]["url"],f"{ROOT}/server.jar")]
for lib in vj["libraries"]:
    rules=lib.get("rules",[])
    ok=True
    for r in rules:
        if r.get("action")=="allow" and "os" in r and r["os"].get("name")!="linux": ok=False
        if r.get("action")=="disallow" and "os" in r and r["os"].get("name")=="linux": ok=False
    if not ok: continue
    a=lib.get("downloads",{}).get("artifact")
    if a: jobs.append((a["url"],f"{ROOT}/libraries/{a['path']}"))
    for cl in lib.get("downloads",{}).get("classifiers",{}).values():
        if "natives-linux" in cl.get("path",""): jobs.append((cl["url"],f"{ROOT}/libraries/{cl['path']}"))
ai=vj["assetIndex"]; idx=json.loads(get(ai["url"]))
os.makedirs(f"{ROOT}/assets/indexes",exist_ok=True)
open(f"{ROOT}/assets/indexes/{ai['id']}.json","wb").write(json.dumps(idx).encode())
for name,meta in idx["objects"].items():
    h=meta["hash"]; jobs.append((f"https://resources.download.minecraft.net/{h[:2]}/{h}",f"{ROOT}/assets/objects/{h[:2]}/{h}"))
print("fetching",len(jobs),"files",flush=True)
total=0
with concurrent.futures.ThreadPoolExecutor(max_workers=16) as ex:
    for n,size in enumerate(ex.map(dl,jobs),1):
        total+=size
        if n%200==0: print("done",n,"/",len(jobs),"MB",round(total/1e6),flush=True)
print("MC_READY",round(total/1e6),"MB",flush=True)
