#!/usr/bin/env bash
# exp_seg_rot90.sh — 비닐이 있는 train 사진을 90° 돌려 더해 학습 (records/rot90_v5d.md)
#   cd train && setsid nohup bash label/exp_seg_rot90.sh > logs/exp_seg_rot90_v5d.out 2>&1 < /dev/null &
# 12/12 로봇 시험에서 세로 방향 비닐·누운 요구르트병을 잘 못 잡음 → 방향을 늘리는 데이터
# 기준 ${V}_c4 와 같은 설정(v5a_base 에서 시작, BASE, seed 0), 사진만 다름
# 비교: over2(같은 비닐 사진을 돌리지 않고 한 번 더, exp_seg_follow.sh)와 사진 수가 같음 → 방향 효과만 가름
set -uo pipefail
source "$(dirname "$0")/../env.sh"
source "$(dirname "$0")/exp_config.sh"
DS="${DS3}_cls4"; VAR="$ROOT/variants_${V}_cls4"
[ -f "$VAR/rot90/rot90.yaml" ] || python label/make_rot90.py --ds "$DS" --cls 1 --out "$VAR/rot90"
name=${V}_c4_rot90
if [ ! -f "$RUNS/$name/weights/best.pt" ]; then
  echo "=== $name  $(date)"
  yolo segment train model=$START data="$VAR/rot90/rot90.yaml" epochs=$EPOCHS patience=$PATIENCE seed=0 $BASE \
       project="$RUNS" name=$name exist_ok=True > "$LOGS/$name.log" 2>&1
  grep -a -o "Scanning [^ ]*labels" "$LOGS/$name.log" | sort -u
fi
yolo segment val model="$RUNS/$name/weights/best.pt" data="$DS/data.yaml" split=val imgsz=640 batch=16 \
     project="$RUNS/eval" name=${name}_val exist_ok=True 2>&1 | grep -E "^\s+(all|paper|vinyl|plastic|other)" | tail -5
M="--model ${V}_c4:cls4:$RUNS/${V}_c4/weights/best.pt --model $name:cls4:$RUNS/$name/weights/best.pt"
echo "=== 행동 단위 평가: val 전체 conf 0.4 $(date)"
python label/act_eval.py --objects $OBJS --ds "$DS3" --split val --conf 0.4 $M --out "$LOGS/act_rot90_${V}_val.csv"
echo "=== 행동 단위 평가: val 평가 환경 사진 ($ENVPFX) conf 0.4"
python label/act_eval.py --objects $OBJS --ds "$DS3" --split val --conf 0.4 --prefix "$ENVPFX" $M --out "$LOGS/act_rot90_${V}_env.csv"
echo "=== 자세별 진단 (원본 / 90° 돌림)"
python label/pose_check.py --objects $OBJS --ds "$DS3" --split val $M --out "$ROOT/pose_rot90_${V}"
echo "=== 끝 $(date)"
