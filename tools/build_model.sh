#!/bin/sh
# model.glb'yi orijinal sablondan uretir: tek kok kemik + el/parmak + ayak parmagi + kuru kafa (cene)
# + govde (omurga, kaburga, gogus kemigi) + kalca (sakrum, kuyruk sokumu, pelvis) kemikleri,
# sonunda iskelet disi her sey (cilt, sac, kiyafet) temizlenir.
# Son adim: tools/character.glb varsa (uygulamadan disa aktarilmis animasyonlar) klipler model.glb'ye eklenir.
# Kullanim (repo kokunden):  sh tools/build_model.sh      (numpy gerekir; Termux: pkg install python-numpy)
set -e
T="${TMPDIR:-/tmp}"
cd "$(dirname "$0")"
python3 fix_model.py    model_original.glb $T/model_root.glb
python3 add_fingers.py  $T/model_root.glb $T/model_fingers.glb
python3 add_toes.py     $T/model_fingers.glb $T/model_toes.glb
python3 add_skull.py    $T/model_toes.glb $T/model_skull.glb
python3 add_torso.py    $T/model_skull.glb $T/model_torso.glb
python3 add_pelvis.py   $T/model_torso.glb $T/model_full.glb
# kol oranlarini standarda cek (ust kol / on kol / el)
python3 fix_proportions.py $T/model_full.glb $T/model_prop.glb
# cilt/sac/kiyafet mesh'lerini ve kullanilmayan veriyi at: sadece iskelet kalir
python3 strip_non_skeleton.py $T/model_prop.glb $T/model_skel.glb
# animasyonlari birlestir (character.glb yoksa atlanir; ayni isimli kliplerde kodun versiyonu gecerli)
if [ -f character.glb ]; then
  python3 merge_anims.py $T/model_skel.glb character.glb ../app/src/main/assets/www/model.glb
else
  echo "character.glb yok: animasyon birlestirme atlandi"
  cp $T/model_skel.glb ../app/src/main/assets/www/model.glb
fi
