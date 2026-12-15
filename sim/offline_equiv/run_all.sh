#!/bin/bash
# 사용: DOFBOT_IMG_DIR=사진폴더 [PY=파이썬] ./run_all.sh 이름 로봇코드폴더 [시나리오...]  → out/이름/시나리오.json
# 시나리오마다 로봇 코드를 run/이름/시나리오/robot 으로 복사해 동시에 돌림 (results/ 가 섞이지 않게)
E="$(cd "$(dirname "$0")" && pwd)"
PY=${PY:-python3}
MODEL="$E/../../train/ncnn_wrist_seg_v5d_c4_rb"
NAME=$1; SRC=$2; shift 2
SCENS=${@:-$($PY -c "import json;print(' '.join(json.load(open('$E/scenarios.json'))))")}
mkdir -p "$E/out/$NAME"
for s in $SCENS; do
  D="$E/run/$NAME/$s"; rm -rf "$D"; mkdir -p "$D/robot/models"
  rsync -a --exclude results --exclude models --exclude __pycache__ "$SRC"/ "$D/robot/"
  ln -s "$MODEL" "$D/robot/models/ncnn_wrist_seg_v5d_c4_rb"
  (PYTHONHASHSEED=0 COV=$COV $PY "$E/harness.py" "$D/robot" $s "$E/out/$NAME/$s.json" 2>"$E/out/$NAME/$s.err" | tail -1) &
done
wait
