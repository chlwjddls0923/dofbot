# source 전용 (train/*.sh 가 자동으로 읽음). train 폴더로 이동하고 venv를 켠 뒤,
# 캐시·설정을 이 폴더 안에 둔다. 공용 계정(DGX)의 ~/.config, ~/.cache 를 건드리지 않기 위함.
# (auto_aim_turret/YOLO/scripts/env.sh 와 같은 방식)
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export ROOT
export YOLO_CONFIG_DIR="$ROOT/.cache/ultralytics" TORCH_HOME="$ROOT/.cache/torch" PIP_CACHE_DIR="$ROOT/.cache/pip" MPLCONFIGDIR="$ROOT/.cache/matplotlib"
mkdir -p "$YOLO_CONFIG_DIR" "$TORCH_HOME" "$PIP_CACHE_DIR" "$MPLCONFIGDIR" "$ROOT/logs"
[ -f "$ROOT/venv/bin/activate" ] && source "$ROOT/venv/bin/activate"
cd "$ROOT"
