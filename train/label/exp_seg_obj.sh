#!/usr/bin/env bash
# exp_seg_obj.sh — 라벨 체계만 바꿔서 비교 (records/exp_obj_design.md)
#   cd train && setsid nohup bash label/exp_seg_obj.sh > logs/exp_seg_obj.out 2>&1 < /dev/null &
#   PAR=1 이면 세 모델을 GPU 하나에서 동시에 학습 (결과는 순서대로 출력)
#   주의: v5d 에서 시험해 보니 모델당 epoch ~100초로, 하나씩(~31초)×3 보다 느렸다. 쓰지 않는다.
#   점검용: V=v5bvk EPOCHS=1 RUNS=$ROOT/runs_smoke LOGS=$ROOT/logs_smoke STRESS=$ROOT/stress_smoke bash label/exp_seg_obj.sh
# 설정(데이터셋 이름, 평가 환경 접두어 등)은 exp_config.sh
# 세 모델 모두 v5a_base 에서 시작, 같은 사진·나눔·설정, seed 0, $EPOCHS epoch / patience $PATIENCE
#   ${V}_c3 : paper / vinyl / plastic (초코파이도 vinyl)
#   ${V}_c4 : paper / vinyl / plastic / other (초코파이 = other)
#   ${V}_o7 : 물건 7종
# 체계별 데이터셋은 build_obj_dataset.py --objects 로 만듦 (사진은 하드링크)
# (12/12 첫 시도 v5b_c4 는 폴더 심볼릭 링크 때문에 옛 3종 라벨을 읽어 무효 → logs/v5b_c4_wrong_labels.log)
set -uo pipefail
source "$(dirname "$0")/../env.sh"
source "$(dirname "$0")/exp_config.sh"
echo "설정: V=$V EPOCHS=$EPOCHS RUNS=$RUNS ENVPFX=$ENVPFX"

for sch in cls4 obj7; do
  [ -f "${DS3}_$sch/data.yaml" ] || python label/build_obj_dataset.py --src "$DS3" --objects "$OBJS" --scheme $sch --out "${DS3}_$sch"
done

run() {   # 이름 데이터셋
  local name=$1 ds=$2
  [ -f "$RUNS/$name/weights/best.pt" ] && { echo "건너뜀: $name (이미 있음)"; return; }
  echo "=== $name  $(date)"
  yolo segment train model=$START data="$ds/data.yaml" epochs=$EPOCHS patience=$PATIENCE seed=0 $BASE \
       project="$RUNS" name=$name exist_ok=True > "$LOGS/$name.log" 2>&1
  grep -a -o "Scanning [^ ]*labels" "$LOGS/$name.log" | sort -u      # 라벨을 맞는 폴더에서 읽었는지 기록
  yolo segment val model="$RUNS/$name/weights/best.pt" data="$ds/data.yaml" split=val imgsz=640 batch=16 \
       project="$RUNS/eval" name=${name}_val exist_ok=True 2>&1 | grep -E "^\s+(all|paper|vinyl|plastic|other|crumpled|juice|folded|orange|chocopie|yogurt|white)" | tail -8
}

if [ "${PAR:-0}" = 1 ]; then
  run ${V}_c3 "$DS3" > "$LOGS/${V}_c3.sum" 2>&1 &
  run ${V}_c4 "${DS3}_cls4" > "$LOGS/${V}_c4.sum" 2>&1 &
  run ${V}_o7 "${DS3}_obj7" > "$LOGS/${V}_o7.sum" 2>&1 &
  wait
  cat "$LOGS/${V}_c3.sum" "$LOGS/${V}_c4.sum" "$LOGS/${V}_o7.sum"
else
  run ${V}_c3 "$DS3"
  run ${V}_c4 "${DS3}_cls4"
  run ${V}_o7 "${DS3}_obj7"
fi
M="--model v5b_base:cls3:$ROOT/runs/v5b_base/weights/best.pt --model ${V}_c3:cls3:$RUNS/${V}_c3/weights/best.pt --model ${V}_c4:cls4:$RUNS/${V}_c4/weights/best.pt --model ${V}_o7:obj7:$RUNS/${V}_o7/weights/best.pt"
for c in 0.4 0.25; do
  echo "=== 행동 단위 평가: val 전체, conf $c $(date)"
  python label/act_eval.py --objects $OBJS --ds "$DS3" --split val --conf $c $M --out "$LOGS/act_eval_${V}_val_c$c.csv"
done
echo "=== 행동 단위 평가: val 중 평가 환경 사진만 ($ENVPFX), conf 0.4"
python label/act_eval.py --objects $OBJS --ds "$DS3" --split val --conf 0.4 --prefix "$ENVPFX" $M --out "$LOGS/act_eval_${V}_val_env.csv"
echo "=== 끝 $(date)"
