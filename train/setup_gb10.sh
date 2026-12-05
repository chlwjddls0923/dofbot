#!/usr/bin/env bash
# setup_gb10.sh — DGX(GB10, aarch64, CUDA 13)에 학습 환경 만들기. 다시 실행해도 안전.
#   bash setup_gb10.sh
# 하는 일: venv 만들기 → torch(cu130)를 먼저 설치 → ultralytics 등 설치 → GPU 동작 확인
# (auto_aim_turret 에서 GB10 으로 학습했을 때 확인된 순서)
set -euo pipefail
cd "$(dirname "$0")"
[ -d venv ] || python3 -m venv venv
source ./env.sh

pip install --upgrade pip
# torch 를 반드시 먼저, cu130 인덱스로 (그냥 pip install ultralytics 하면 CUDA 없는 torch 가 깔릴 수 있음)
python -c "import torch; assert torch.cuda.is_available()" 2>/dev/null || \
  pip install torch torchvision --index-url https://download.pytorch.org/whl/cu130
pip install ultralytics pandas
pip install ncnn pnnx || echo "⚠️  ncnn/pnnx 설치 실패 — NCNN 변환은 x86 PC 에서 (export_ncnn.py)"

python - <<'PY'
import platform, sys
import torch, torchvision, ultralytics, cv2
print(f"python {sys.version.split()[0]} | {platform.machine()} | torch {torch.__version__} | "
      f"torchvision {torchvision.__version__} | ultralytics {ultralytics.__version__} | cv2 {cv2.__version__}")
assert torch.cuda.is_available(), "CUDA 사용 불가 — torch 를 cu130 인덱스로 다시 설치"
print("GPU", torch.cuda.get_device_name(0), torch.cuda.get_device_capability(0))
x = torch.randn(1, 3, 960, 1280, device="cuda")
y = torch.nn.Conv2d(3, 16, 3, padding=1).cuda()(x)
print("conv 960x1280 OK")
from ultralytics.utils import USER_CONFIG_DIR
print("ultralytics 설정 폴더:", USER_CONFIG_DIR, "(train 폴더 안이어야 함)")
PY
echo "✅ 준비 완료. 다음: python build_dataset.py --raw <촬영 폴더>"
