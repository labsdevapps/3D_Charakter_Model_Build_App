import json, math, struct
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SRC=ROOT/"tools/character.glb"
OUT=ROOT/"app/src/main/assets/www/body_models"
I=[0.,0.,0.,1.]
MAP={
"Hips":(["root"],[1.]),
"Spine":(["spine05","spine04","spine03"],[.34,.33,.33]),
"Chest":(["spine02","spine01"],[.5,.5]),
"Neck":(["neck01","neck02","neck03"],[.25,.4,.35]),
"Head":(["head"],[1.]),
"UpperArm_L":(["shoulder01.L","upperarm01.L","upperarm02.L"],[.2,.45,.35]),
"UpperArm_R":(["shoulder01.R","upperarm01.R","upperarm02.R"],[.2,.45,.35]),
"LowerArm_L":(["lowerarm01.L","lowerarm02.L"],[.55,.45]),
"LowerArm_R":(["lowerarm01.R","lowerarm02.R"],[.55,.45]),
"UpperLeg_L":(["upperleg01.L","upperleg02.L"],[.65,.35]),
"UpperLeg_R":(["upperleg01.R","upperleg02.R"],[.65,.35]),
"LowerLeg_L":(["lowerleg01.L","lowerleg02.L"],[.65,.35]),
"LowerLeg_R":(["lowerleg01.R","lowerleg02.R"],[.65,.35]),
"Foot_L":(["foot.L"],[1.]),"Foot_R":(["foot.R"],[1.])}
def qm(a,b):
 x,y,z,w=a;X,Y,Z,W=b
 return [w*X+x*W+y*Z-z*Y,w*Y-x*Z+y*W+z*X,w*Z+x*Y-y*X+z*W,w*W-x*X-y*Y-z*Z]
def qi(q):
 x,y,z,w=q;d=sum(v*v for v in q)
 return [-x/d,-y/d,-z/d,w/d]
def qn(q):
 n=math.sqrt(sum(v*v for v in q));return [v/n for v in q] if n>1e-12 else I[:]
def qr(q,v):return qm(qm(q,[*v,0]),qi(q))[:3]
def qp(q,k):
 q=qn(q)
 if q[3]<0:q=[-v for v in q]
 a=math.acos(max(-1,min(1,q[3])));s=math.sin(a)
 if abs(s)<1e-8:return I[:]
 f=math.sin(a*k)/s
 return qn([q[0]*f,q[1]*f,q[2]*f,math.cos(a*k)])
def read(p):
 d=Path(p).read_bytes()
 if d[:4]!=b"glTF":raise ValueError("GLB degil: "+str(p))
 ver,total=struct.unpack_from("<II",d,4)
 if ver!=2 or total!=len(d):raise ValueError("Bozuk GLB: "+str(p))
 pos=12;j=None;b=bytearray()
 while pos+8<=len(d):
  n,t=struct.unpack_from("<I4s",d,pos);c=d[pos+8:pos+8+n]
  if t==b"JSON":j=json.loads(c.decode().rstrip(" \0"))
  elif t==b"BIN\0":b=bytearray(c)
  pos+=8+n
 if j is None:raise ValueError("JSON chunk yok")
 return j,b
def write(p,j,b):
 j.setdefault("buffers",[{"byteLength":0}]);j["buffers"][0]["byteLength"]=len(b)
 x=json.dumps(j,separators=(",",":"),ensure_ascii=False).encode();x+=b" "*(-len(x)%4)
 b=bytes(b)+b"\0"*(-len(b)%4);total=28+len(x)+len(b)
 with open(p,"wb") as f:
  f.write(struct.pack("<4sII",b"glTF",2,total));f.write(struct.pack("<I4s",len(x),b"JSON")+x);f.write(struct.pack("<I4s",len(b),b"BIN\0")+b)
CF={5120:("b",1),5121:("B",1),5122:("h",2),5123:("H",2),5125:("I",4),5126:("f",4)}
NW={"SCALAR":1,"VEC2":2,"VEC3":3,"VEC4":4,"MAT4":16}
def vals(j,b,idx):
 a=j["accessors"][idx]
 if "sparse" in a:raise ValueError("Sparse accessor desteklenmiyor")
 fmt,size=CF[a["componentType"]];w=NW[a["type"]];v=j["bufferViews"][a["bufferView"]]
 st=v.get("byteStride",size*w);off=v.get("byteOffset",0)+a.get("byteOffset",0)
 return a,[list(struct.unpack_from("<"+fmt*w,b,off+i*st)) for i in range(a["count"])]
def add(j,b,rows,typ,limits=False):
 b.extend(b"\0"*(-len(b)%4));off=len(b);flat=[v for r in rows for v in r]
 b.extend(struct.pack("<"+"f"*len(flat),*flat))
 j.setdefault("bufferViews",[]).append({"buffer":0,"byteOffset":off,"byteLength":len(flat)*4})
 a={"bufferView":len(j["bufferViews"])-1,"componentType":5126,"count":len(rows),"type":typ}
 if limits and rows:
  a["min"]=[min(r[k] for r in rows) for k in range(len(rows[0]))]
  a["max"]=[max(r[k] for r in rows) for k in range(len(rows[0]))]
 j.setdefault("accessors",[]).append(a);return len(j["accessors"])-1
def rig(j):
 ns=j["nodes"];pa={}
 for i,n in enumerate(ns):
  for c in n.get("children",[]):pa[c]=i
 lq=[qn(n.get("rotation",I)) for n in ns];wq=[None]*len(ns)
 def calc(i,seen=None):
  if wq[i] is not None:return wq[i]
  seen=seen or set()
  if i in seen:raise ValueError("Kemik dongusu")
  seen.add(i);p=pa.get(i);wq[i]=qn(qm(calc(p,seen),lq[i])) if p is not None else lq[i][:]
  seen.remove(i);return wq[i]
 for i in range(len(ns)):calc(i)
 return ns,pa,lq,wq
def convert(body,sd,sb):
 j,b=read(body);sn,sp,sl,sw=rig(sd);tn,tp,tl,tw=rig(j)
 si={n.get("name"):i for i,n in enumerate(sn) if n.get("name")}
 ti={n.get("name"):i for i,n in enumerate(tn) if n.get("name")}
 for s,(targets,weights) in MAP.items():
  if s not in si:raise ValueError("Kaynak kemik yok: "+s)
  for t in targets:
   if t not in ti:raise ValueError("Hedef kemik yok: "+t)
 strans=[n.get("translation",[0,0,0]) for n in sn]
 ttrans=[n.get("translation",[0,0,0]) for n in tn]
 clips=[];channels_total=0
 for clip in sd.get("animations",[]):
  chout=[];sout=[]
  for ch in clip["channels"]:
   idx=ch["target"].get("node");path=ch["target"].get("path")
   if idx is None or path not in ("rotation","translation"):continue
   name=sn[idx].get("name")
   if name not in MAP:continue
   samp=clip["samplers"][ch["sampler"]];interp=samp.get("interpolation","LINEAR")
   if interp not in ("LINEAR","STEP"):raise ValueError(f"{clip.get('name')}: interpolation {interp} desteklenmiyor")
   ia,times=vals(sd,sb,samp["input"]);oa,src=vals(sd,sb,samp["output"])
   if ia["componentType"]!=5126 or oa["componentType"]!=5126 or len(times)!=len(src):raise ValueError("Accessor yapisi beklenmiyor")
   targets,weights=MAP[name]
   if path=="translation":
    if name!="Hips":continue
    dst=ti["root"];ps=sp.get(idx);pt=tp.get(dst)
    basis=qn(qm(qi(tw[pt] if pt is not None else I),sw[ps] if ps is not None else I))
    rows=[]
    for r in src:
     d=[r[k]-strans[idx][k] for k in range(3)];v=qr(basis,d)
     rows.append([ttrans[dst][k]+v[k] for k in range(3)])
    outs=[add(j,b,rows,"VEC3")];dests=[dst];paths=["translation"]
   else:
    if oa["type"]!="VEC4":raise ValueError("Rotation VEC4 olmali")
    dests=[ti[n] for n in targets];sets=[[] for _ in dests]
    for r in src:
     delta=qn(qm(qi(sl[idx]),qn(r)))
     for k,dst in enumerate(dests):
      basis=qn(qm(qi(tw[dst]),sw[idx]))
      mapped=qn(qm(qm(basis,delta),qi(basis)))
      sets[k].append(qn(qm(tl[dst],qp(mapped,weights[k]))))
    outs=[add(j,b,r,"VEC4") for r in sets];paths=["rotation"]*len(dests)
   inp=add(j,b,times,"SCALAR",True)
   for dst,out,path2 in zip(dests,outs,paths):
    sout.append({"input":inp,"output":out,"interpolation":interp})
    chout.append({"sampler":len(sout)-1,"target":{"node":dst,"path":path2}})
    channels_total+=1
  if not chout:raise ValueError("Aktarilamayan klip: "+str(clip.get("name")))
  clips.append({"name":clip.get("name","Motion"),"channels":chout,"samplers":sout})
 if len(clips)!=len(sd.get("animations",[])):raise ValueError("Tum klipler aktarilmadi")
 j["animations"]=clips;out=OUT/(body.stem+"_animated.glb");out.parent.mkdir(parents=True,exist_ok=True);write(out,j,b)
 print(out.name,len(clips),"klip",channels_total,"kanal",out.stat().st_size,"byte")
 return out
def main():
 sd,sb=read(SRC)
 if len(sd.get("animations",[]))!=83:raise SystemExit("83 kaynak klip bekleniyordu")
 for name in ("male","female"):
  p=ROOT/f"tools/body_models/{name}.glb";out=convert(p,sd,sb);check,_=read(out)
  if len(check.get("animations",[]))!=83:raise SystemExit("Cikti dogrulamasi basarisiz")
 print("RETARGET BASARILI: erkek ve kadin modellerinde 83'er klip.")
if __name__=="__main__":main()
