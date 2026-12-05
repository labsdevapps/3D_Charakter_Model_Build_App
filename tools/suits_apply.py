#!/usr/bin/env python3
"""index.html'e dokulu kıyafet desteğini ekler (tools/build_suits.py'nin yazdığı uv/tex alanları için). Tekrar çalıştırılabilir."""
import os
p = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app/src/main/assets/www/index.html')
s = open(p, encoding='utf-8').read()
if 'g.uv' in s:
    print('index.html zaten güncel')
    raise SystemExit
def rep(a, b):
    global s
    assert s.count(a) == 1, a[:70]
    s = s.replace(a, b)
rep(" const hide=new Uint32Array(buf.slice(n*20+t*12,n*20+t*12+(g.hide||0)*4));\n",
    " const hide=new Uint32Array(buf.slice(n*20+t*12,n*20+t*12+(g.hide||0)*4));\n"
    " let uv=null;if(g.uv){const o=n*20+t*12+(g.hide||0)*4;uv=new Float32Array(buf.slice(o,o+n*8))}\n")
rep(" geo.setIndex(new THREE.BufferAttribute(idx,1));\n geo.computeVertexNormals();\n const mat=new THREE.MeshStandardMaterial({color,roughness:.8,side:THREE.DoubleSide});\n",
    " geo.setIndex(new THREE.BufferAttribute(idx,1));\n if(uv)geo.setAttribute('uv',new THREE.BufferAttribute(uv,2));\n geo.computeVertexNormals();\n"
    " const mo={color,roughness:.8,side:THREE.DoubleSide};\n"
    " if(g.tex){const tx=new THREE.TextureLoader().load('./clothes/'+g.tex);tx.colorSpace=THREE.SRGBColorSpace;tx.anisotropy=4;mo.map=tx;mo.roughness:.9;if(g.alpha)mo.alphaTest=.5}\n"
    " const mat=new THREE.MeshStandardMaterial(mo);\n".replace("mo.roughness:.9","mo.roughness=.9"))
rep("function defaultClothColor(id){let h=0;",
    "function defaultClothColor(id){const it=clothManifestData&&clothManifestData.items.find(i=>i.id===id),gg=it&&it[clothTypeKey()];if(gg&&gg.tex)return '#ffffff';let h=0;")
open(p, 'w', encoding='utf-8').write(s)
print('index.html güncellendi (dokulu kıyafet)')
