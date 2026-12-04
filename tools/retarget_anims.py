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
"Foot_L":(["foot.L"],[1.]),"Foot_R":(["foot.R"],[1.]),
"Hand_L":(["wrist.L"],[1.]),"Hand_R":(["wrist.R"],[1.])}
# Hedef modelin dinlenme durusu (A-pose, kollar one acik, bacaklar aralik) animasyon kaynagindan (kollar asagida,
# bacaklar dikey) farkli. Animasyon uygulanmadan once hedef kemikler kaynagin durusuna hizalanir.
# (kaynak_baslangic, kaynak_bitis, dondurulecek_hedef_kemik, hedef_baslangic, hedef_bitis)  -> yalnizca yon hizalama
ALIGN_DIR=[]
for _k,_s in (("L","L"),("R","R")):
 ALIGN_DIR+=[
  ("UpperArm_"+_s,"LowerArm_"+_s,"upperarm01."+_k,"upperarm01."+_k,"lowerarm01."+_k),
  ("LowerArm_"+_s,"Hand_"+_s,"lowerarm01."+_k,"lowerarm01."+_k,"wrist."+_k),
  ("UpperLeg_"+_s,"LowerLeg_"+_s,"upperleg01."+_k,"upperleg01."+_k,"lowerleg01."+_k),
  ("LowerLeg_"+_s,"Foot_"+_s,"lowerleg01."+_k,"lowerleg01."+_k,"foot."+_k)]
# (dondurulecek_hedef, kaynak_yon_a, kaynak_yon_b, kaynak_yan_a, kaynak_yan_b, hedef_yon_a, hedef_yon_b, hedef_yan_a, hedef_yan_b) -> yon + yuvarlanma (el, ayak)
ALIGN_FRAME=[]
for _k in ("L","R"):
 ALIGN_FRAME+=[
  ("wrist."+_k,"Hand_"+_k,"Middle1_"+_k,"Index1_"+_k,"Pinky1_"+_k,"wrist."+_k,"finger3-1."+_k,"finger2-1."+_k,"finger5-1."+_k),
  ("foot."+_k,"Foot_"+_k,"ThirdToe1_"+_k,"BigToe1_"+_k,"LittleToe1_"+_k,"foot."+_k,"toe3-1."+_k,"toe1-1."+_k,"toe5-1."+_k)]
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

def vsub(a,b):return [a[0]-b[0],a[1]-b[1],a[2]-b[2]]
def vadd(a,b):return [a[0]+b[0],a[1]+b[1],a[2]+b[2]]
def vdot(a,b):return a[0]*b[0]+a[1]*b[1]+a[2]*b[2]
def vcross(a,b):return [a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]]
def vnorm(a):
 n=math.sqrt(vdot(a,a))
 if n<1e-9:raise ValueError("Sifir uzunluklu yon")
 return [v/n for v in a]
def q_from_to(a,b):
 a=vnorm(a);b=vnorm(b);d=vdot(a,b)
 if d<-0.999999:
  ax=vcross(a,[1,0,0])
  if vdot(ax,ax)<1e-6:ax=vcross(a,[0,1,0])
  ax=vnorm(ax);return [ax[0],ax[1],ax[2],0.]
 c=vcross(a,b);return qn([c[0],c[1],c[2],1+d])
def mat_from_frame(d,s):
 d=vnorm(d);s=vnorm(vsub(s,[v*vdot(s,d) for v in d]));u=vcross(d,s)
 return [d,s,u]  # satirlar = ortonormal eksenler
def q_from_mat(m):
 # m: satirlar x,y,z eksenleri -> donusum matrisi sutunlari bunlar
 r=[[m[0][0],m[1][0],m[2][0]],[m[0][1],m[1][1],m[2][1]],[m[0][2],m[1][2],m[2][2]]]
 t=r[0][0]+r[1][1]+r[2][2]
 if t>0:
  s=math.sqrt(t+1)*2;return qn([(r[2][1]-r[1][2])/s,(r[0][2]-r[2][0])/s,(r[1][0]-r[0][1])/s,s/4])
 if r[0][0]>r[1][1] and r[0][0]>r[2][2]:
  s=math.sqrt(1+r[0][0]-r[1][1]-r[2][2])*2;return qn([s/4,(r[0][1]+r[1][0])/s,(r[0][2]+r[2][0])/s,(r[2][1]-r[1][2])/s])
 if r[1][1]>r[2][2]:
  s=math.sqrt(1+r[1][1]-r[0][0]-r[2][2])*2;return qn([(r[0][1]+r[1][0])/s,s/4,(r[1][2]+r[2][1])/s,(r[0][2]-r[2][0])/s])
 s=math.sqrt(1+r[2][2]-r[0][0]-r[1][1])*2;return qn([(r[0][2]+r[2][0])/s,(r[1][2]+r[2][1])/s,s/4,(r[1][0]-r[0][1])/s])
def world_pose(nodes):
 pa={}
 for i,n in enumerate(nodes):
  for c in n.get("children",[]):pa[c]=i
 wq=[None]*len(nodes);wp=[None]*len(nodes)
 def calc(i):
  if wq[i] is not None:return
  lq=qn(nodes[i].get("rotation",I));t=nodes[i].get("translation",[0,0,0]);p=pa.get(i)
  if p is None:wq[i]=lq;wp[i]=list(t);return
  calc(p);wq[i]=qn(qm(wq[p],lq));wp[i]=vadd(wp[p],qr(wq[p],t))
 for i in range(len(nodes)):calc(i)
 return wq,wp,pa
def rotate_world(nodes,idx,F):
 wq,wp,pa=world_pose(nodes);p=pa.get(idx)
 new=qn(qm(F,wq[idx]));nodes[idx]["rotation"]=qn(qm(qi(wq[p]),new)) if p is not None else new
def align_rest(j,sd):
 tn=j["nodes"];ti={n.get("name"):i for i,n in enumerate(tn) if n.get("name")}
 sn=sd["nodes"];si={n.get("name"):i for i,n in enumerate(sn) if n.get("name")}
 _,sp,_=world_pose(sn)
 def spos(n):
  if n not in si:raise ValueError("Kaynak kemik yok: "+n)
  return sp[si[n]]
 def tpos(n,wp):
  if n not in ti:raise ValueError("Hedef kemik yok: "+n)
  return wp[ti[n]]
 # sira onemli: ust kemikler once (kol -> on kol -> el), cunku her adim alt kemiklerin yerini degistirir
 for sa,sb_,tb,ta,tc in ALIGN_DIR:
  if ta.startswith("lowerarm") or ta.startswith("lowerleg"):pass
  _,wp,_=world_pose(tn)
  F=q_from_to(vsub(tpos(tc,wp),tpos(ta,wp)),vsub(spos(sb_),spos(sa)))
  rotate_world(tn,ti[tb],F)
 for tb,sa,sb_,ssa,ssb,ta,tc,tsa,tsb in ALIGN_FRAME:
  _,wp,_=world_pose(tn)
  Ms=mat_from_frame(vsub(spos(sb_),spos(sa)),vsub(spos(ssb),spos(ssa)))
  Mt=mat_from_frame(vsub(tpos(tc,wp),tpos(ta,wp)),vsub(tpos(tsb,wp),tpos(tsa,wp)))
  F=qm(q_from_mat(Ms),qi(q_from_mat(Mt)))
  rotate_world(tn,ti[tb],F)
def prune(times,rows,path,interp,eps_rot=0.0008,eps_pos=0.0002):
 """Dogrusal (LINEAR) kanallardan, aradaki degerleri gorsel fark yaratmadan yeniden uretilebilen anahtar kareleri atar."""
 n=len(rows)
 if interp!="LINEAR" or n<3:return times,rows
 def fits(a,e,m):
  ta,te,tm=times[a][0],times[e][0],times[m][0]
  if te<=ta:return False
  f=(tm-ta)/(te-ta)
  if path=="rotation":
   qa,qe=rows[a],rows[e]
   if sum(x*y for x,y in zip(qa,qe))<0:qe=[-v for v in qe]
   q=qn([x+(y-x)*f for x,y in zip(qa,qe)])
   d=abs(sum(x*y for x,y in zip(q,rows[m])))
   return 2*math.acos(min(1.,d))<eps_rot
  return all(abs(x+(y-x)*f-z)<eps_pos for x,y,z in zip(rows[a],rows[e],rows[m]))
 keep=[0];a=0;e=2
 while e<n:
  if all(fits(a,e,m) for m in range(a+1,e)):e+=1
  else:keep.append(e-1);a=e-1;e=a+2
 keep.append(n-1)
 return [times[i] for i in keep],[rows[i] for i in keep]
def add_raw(j,b,data,count,comp,typ,normalized=False):
 b.extend(b"\0"*(-len(b)%4));off=len(b);b.extend(data)
 j.setdefault("bufferViews",[]).append({"buffer":0,"byteOffset":off,"byteLength":len(data),"target":34962})
 a={"bufferView":len(j["bufferViews"])-1,"componentType":comp,"count":count,"type":typ}
 if normalized:a["normalized"]=True
 j.setdefault("accessors",[]).append(a);return len(j["accessors"])-1
def quantize_meshes(j,b):
 """WEIGHTS_0 float->ubyte(normalized), TEXCOORD_0 float->ushort(normalized): gorsel fark yok, dosya ~1.2 MB kucuk."""
 for m in j.get("meshes",[]):
  for pr in m["primitives"]:
   at=pr["attributes"]
   if "WEIGHTS_0" in at and j["accessors"][at["WEIGHTS_0"]]["componentType"]==5126:
    _,rows=vals(j,b,at["WEIGHTS_0"]);out=bytearray()
    for r in rows:
     t=sum(r) or 1.;q=[int(round(v/t*255)) for v in r];q[q.index(max(q))]+=255-sum(q);out+=bytes(q)
    at["WEIGHTS_0"]=add_raw(j,b,out,len(rows),5121,"VEC4",True)
   if "TEXCOORD_0" in at and j["accessors"][at["TEXCOORD_0"]]["componentType"]==5126:
    _,rows=vals(j,b,at["TEXCOORD_0"])
    if all(0<=v<=1 for r in rows for v in r):
     out=bytearray()
     for r in rows:out+=struct.pack("<HH",*[int(round(v*65535)) for v in r])
     at["TEXCOORD_0"]=add_raw(j,b,out,len(rows),5123,"VEC2",True)
def gc(j,b):
 """Hicbir yerden kullanilmayan accessor ve bufferView verilerini dosyadan atar."""
 used=set()
 for m in j.get("meshes",[]):
  for pr in m["primitives"]:
   used.update(pr["attributes"].values())
   if "indices" in pr:used.add(pr["indices"])
 for sk in j.get("skins",[]):
  if "inverseBindMatrices" in sk:used.add(sk["inverseBindMatrices"])
 for an in j.get("animations",[]):
  for sm in an["samplers"]:used.add(sm["input"]);used.add(sm["output"])
 order=sorted(used);amap={o:i for i,o in enumerate(order)}
 for m in j.get("meshes",[]):
  for pr in m["primitives"]:
   pr["attributes"]={k:amap[v] for k,v in pr["attributes"].items()}
   if "indices" in pr:pr["indices"]=amap[pr["indices"]]
 for sk in j.get("skins",[]):
  if "inverseBindMatrices" in sk:sk["inverseBindMatrices"]=amap[sk["inverseBindMatrices"]]
 for an in j.get("animations",[]):
  for sm in an["samplers"]:sm["input"]=amap[sm["input"]];sm["output"]=amap[sm["output"]]
 accs=[j["accessors"][o] for o in order]
 vorder=sorted({a["bufferView"] for a in accs if "bufferView" in a});vmap={}
 nb=bytearray();nv=[]
 for v in vorder:
  bv=j["bufferViews"][v];nb.extend(b"\0"*(-len(nb)%4));off=len(nb)
  o=bv.get("byteOffset",0);nb.extend(b[o:o+bv["byteLength"]])
  n=dict(bv);n["byteOffset"]=off;vmap[v]=len(nv);nv.append(n)
 for a in accs:
  if "bufferView" in a:a["bufferView"]=vmap[a["bufferView"]]
 j["accessors"]=accs;j["bufferViews"]=nv
 return nb
def convert(body,sd,sb):
 j,b=read(body);align_rest(j,sd);sn,sp,sl,sw=rig(sd);tn,tp,tl,tw=rig(j)
 si={n.get("name"):i for i,n in enumerate(sn) if n.get("name")}
 ti={n.get("name"):i for i,n in enumerate(tn) if n.get("name")}
 for s,(targets,weights) in MAP.items():
  if s not in si:raise ValueError("Kaynak kemik yok: "+s)
  for t in targets:
   if t not in ti:raise ValueError("Hedef kemik yok: "+t)
 strans=[n.get("translation",[0,0,0]) for n in sn]
 ttrans=[n.get("translation",[0,0,0]) for n in tn]
 clips=[];channels_total=0;tcache={}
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
    data=[rows];dests=[dst];paths=["translation"]
   else:
    if oa["type"]!="VEC4":raise ValueError("Rotation VEC4 olmali")
    dests=[ti[n] for n in targets];sets=[[] for _ in dests]
    for r in src:
     delta=qn(qm(qi(sl[idx]),qn(r)))
     for k,dst in enumerate(dests):
      basis=qn(qm(qi(tw[dst]),sw[idx]))
      mapped=qn(qm(qm(basis,delta),qi(basis)))
      sets[k].append(qn(qm(tl[dst],qp(mapped,weights[k]))))
    data=sets;paths=["rotation"]*len(dests)
   for dst,rws,path2 in zip(dests,data,paths):
    tt,rr=prune(times,rws,path2,interp)
    key=tuple(t[0] for t in tt)
    if key not in tcache:tcache[key]=add(j,b,tt,"SCALAR",True)
    out=add(j,b,rr,"VEC3" if path2=="translation" else "VEC4")
    sout.append({"input":tcache[key],"output":out,"interpolation":interp})
    chout.append({"sampler":len(sout)-1,"target":{"node":dst,"path":path2}})
    channels_total+=1
  if not chout:raise ValueError("Aktarilamayan klip: "+str(clip.get("name")))
  clips.append({"name":clip.get("name","Motion"),"channels":chout,"samplers":sout})
 if len(clips)!=len(sd.get("animations",[])):raise ValueError("Tum klipler aktarilmadi")
 j["animations"]=clips;quantize_meshes(j,b);b=gc(j,b);out=OUT/(body.stem+"_animated.glb");out.parent.mkdir(parents=True,exist_ok=True);write(out,j,b)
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
