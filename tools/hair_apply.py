#!/usr/bin/env python3
"""index.html'e kadın saç mesh'lerini ekler (eski kadın saçlarını kaldırır). Bir kez çalıştırılır:
    python3 tools/hair_apply.py
"""
import os
P = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'app/src/main/assets/www/index.html')
s = open(P, encoding='utf-8').read()
if 'FEMALE_MESH' in s:
    print('zaten uygulanmış'); raise SystemExit
def rep(old, new):
    global s
    assert s.count(old) == 1, old[:60]
    s = s.replace(old, new)
rep("female:[['none','Yok'],['bob','Bob'],['long','Uzun'],['ponytail','At kuyruğu'],['bun','Topuz'],['braid','Örgü'],['curly','Kıvırcık']]",
    "female:[['none','Yok'],['ashley','Katmanlı'],['daisy','Uzun dalgalı'],['bangbob','Küt bob'],['katherine','Kakülli uzun'],['hippy','Uzun düz'],['updo','Retro topuz'],['lara','Örgü']]")
rep("const HAIR_DEFAULT={male:'short',female:'long'};",
    "const HAIR_DEFAULT={male:'short',female:'ashley'};\nconst FEMALE_MESH=new Set(HAIR_STYLES.female.map(x=>x[0]).filter(k=>k!=='none'));")
rep("hairStyle:{male:'short',female:'long'},hairTex", "hairStyle:{male:'short',female:'ashley'},hairTex")
rep("hairShells.forEach(s=>{if(s.parent)s.parent.remove(s);s.geometry.dispose()});\n hairShells=[];",
    "hairShells.forEach(s=>{if(s.parent)s.parent.remove(s);s.geometry.dispose();if(s.userData.ownMat){if(s.material.map)s.material.map.dispose();s.material.dispose()}});\n hairShells=[];\n meshHairMat=null;")
rep("let hairShells=[];", "let hairShells=[],meshHairMat=null;")
rep("if(st==='none')return;\n const {a,b,d}=hairRoot.userData;",
    "if(st==='none')return;\n if(currentType==='female'&&FEMALE_MESH.has(st)){loadMeshHair(st,tag);return}\n const {a,b,d}=hairRoot.userData;")
LOADER = r'''
/* Kadın saçları: MakeHuman saç mesh'leri (hair/*.bin + *.webp; tools/build_hair.py üretir).
   Kıyafetler gibi gövdeyle AYNI iskeleti paylaşan SkinnedMesh'tir; doku gri tonlu + alfa, renk saç rengiyle çarpılır. */
let hairMeshManifest=null;
const hairMeshBin={};
async function loadMeshHair(id,tag){
 const mdl=model;
 try{
  if(!hairMeshManifest)hairMeshManifest=fetch('./hair/manifest.json').then(r=>{if(!r.ok)throw new Error('hair manifest');return r.json()});
  const man=await hairMeshManifest;
  const it=man.items.find(i=>i.id===id);if(!it)return;
  if(!hairMeshBin[id])hairMeshBin[id]=fetch('./hair/'+it.file).then(r=>{if(!r.ok)throw new Error(it.file);return r.arrayBuffer()});
  const buf=await hairMeshBin[id];
  if(mdl!==model||hairStyleNow!==tag)return;
  const src=bodyMeshes.filter(o=>o.isSkinnedMesh&&!o.userData.isEye&&o.skeleton).sort((a,b)=>b.geometry.attributes.position.count-a.geometry.attributes.position.count)[0];
  if(!src)return;
  const n=it.verts,t=it.tris;
  const pos=new Float32Array(buf.slice(0,n*12)),uv=new Float32Array(buf.slice(n*12,n*20));
  const J=new Uint8Array(buf,n*20,n*4),W=new Uint8Array(buf,n*24,n*4);
  const idx=new Uint32Array(buf.slice(n*28,n*28+t*12));
  const map=new Map();src.skeleton.bones.forEach((b,i)=>map.set(b.name,i));
  const san=nm=>nm.replace(/\s/g,'_').replace(/[\[\]\.:\/]/g,'');
  const lut=man.bones.map(nm=>{const k=san(nm);return map.has(k)?map.get(k):0});
  const si=new Uint16Array(n*4),sw=new Float32Array(n*4);
  for(let i=0;i<n*4;i++){si[i]=lut[J[i]];sw[i]=W[i]/255}
  const geo=new THREE.BufferGeometry();
  geo.setAttribute('position',new THREE.BufferAttribute(pos,3));
  geo.setAttribute('uv',new THREE.BufferAttribute(uv,2));
  geo.setAttribute('skinIndex',new THREE.BufferAttribute(si,4));
  geo.setAttribute('skinWeight',new THREE.BufferAttribute(sw,4));
  geo.setIndex(new THREE.BufferAttribute(idx,1));
  geo.computeVertexNormals();
  const tx=new THREE.TextureLoader().load('./hair/'+it.tex);
  tx.colorSpace=THREE.SRGBColorSpace;tx.anisotropy=4;
  const mat=new THREE.MeshStandardMaterial({color:ch.hair,map:tx,alphaTest:0.4,roughness:.75,side:THREE.DoubleSide});
  const sm=new THREE.SkinnedMesh(geo,mat);
  sm.position.copy(src.position);sm.quaternion.copy(src.quaternion);sm.scale.copy(src.scale);
  sm.frustumCulled=false;sm.name='hair_'+id;sm.userData.ownMat=true;
  sm.bindMode=src.bindMode;sm.bind(src.skeleton,src.bindMatrix);
  src.parent.add(sm);
  meshHairMat=mat;hairShells.push(sm);
 }catch(e){console.error(e);if(mdl===model&&hairStyleNow===tag)hairStyleNow='';showToast('Saç yüklenemedi')}
}
'''
rep("/* Her karede kafa kabuğunu kemiklerle yeniden hesaplar", LOADER + "/* Her karede kafa kabuğunu kemiklerle yeniden hesaplar")
rep("hairMat.color.set(ch.hair);hairMat.map=hairTexture(ch.hairTex);hairMat.needsUpdate=true;rebuildHair();",
    "hairMat.color.set(ch.hair);hairMat.map=hairTexture(ch.hairTex);hairMat.needsUpdate=true;rebuildHair();\n if(meshHairMat)meshHairMat.color.set(ch.hair);\n {const mh=currentType==='female'&&FEMALE_MESH.has(hairStyleKey()),ht=$('hairTex');ht.style.display=mh?'none':'';if(ht.previousElementSibling)ht.previousElementSibling.style.display=mh?'none':''}")
open(P, 'w', encoding='utf-8').write(s)
print('index.html güncellendi')
