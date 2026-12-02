#!/bin/sh
# model.glb'yi orijinal sablondan uretir: tek kok kemik + el/parmak + ayak parmagi + kuru kafa (cene) kemikleri.
# Kullanim (repo kokunden):  sh tools/build_model.sh
set -e
cd "$(dirname "$0")"
python3 fix_model.py    model_original.glb /tmp/model_root.glb
python3 add_fingers.py  /tmp/model_root.glb /tmp/model_fingers.glb
python3 add_toes.py     /tmp/model_fingers.glb /tmp/model_toes.glb
python3 add_skull.py    /tmp/model_toes.glb ../app/src/main/assets/www/model.glb
