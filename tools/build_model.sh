#!/bin/sh
# model.glb'yi orijinal sablondan uretir: tek kok kemik + el/parmak kemikleri + ayak parmagi kemikleri.
# Kullanim (repo kokunden):  sh tools/build_model.sh
set -e
cd "$(dirname "$0")"
python3 fix_model.py    model_original.glb /tmp/model_root.glb
python3 add_fingers.py  /tmp/model_root.glb /tmp/model_fingers.glb
python3 add_toes.py     /tmp/model_fingers.glb ../app/src/main/assets/www/model.glb
