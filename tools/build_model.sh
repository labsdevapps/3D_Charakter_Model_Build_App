#!/bin/sh
# model.glb'yi orijinal sablondan uretir: tek kok kemik + el/parmak + ayak parmagi + kuru kafa (cene) + govde (omurga, kaburga, gogus kemigi) kemikleri.
# Kullanim (repo kokunden):  sh tools/build_model.sh
set -e
T="${TMPDIR:-/tmp}"
cd "$(dirname "$0")"
python3 fix_model.py    model_original.glb $T/model_root.glb
python3 add_fingers.py  $T/model_root.glb $T/model_fingers.glb
python3 add_toes.py     $T/model_fingers.glb $T/model_toes.glb
python3 add_skull.py    $T/model_toes.glb $T/model_skull.glb
python3 add_torso.py    $T/model_skull.glb ../app/src/main/assets/www/model.glb
