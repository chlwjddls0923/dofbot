#!/usr/bin/env bash
# setup_dgx.sh — DGX 학습 환경 만들기. 다시 실행해도 안전.
#   bash setup_dgx.sh
# 하는 일: venv → 장비에 맞는 torch 를 먼저 설치 → ultralytics 등 → albumentations → GPU 확인
#   aarch64 (GB10, CUDA 13)             → cu130  (auto_aim_turret 에서 확인한 순서)
#   x86_64 + 드라이버 CUDA 12.x (A100)   → cu121  (드라이버 535 = CUDA 12.2 까지라 cu130 은 안 됨)
#   x86_64 + 드라이버 CUDA 13 이상       → cu130
# 공용 서버는 /data 아래만 유지되므로 dofbot 저장소를 /data 아래에 두고 실행
set -euo pipefail
cd "$(dirname "$0")"
# venv: python3 -m venv 가 안 되는 서버(python3-venv 없음)는 uv 로 (지금 DGX: /data/tools/uv/bin/uv)
UV=$(command -v uv || ls /data/tools/uv/bin/uv 2>/dev/null || true)
rm -rf venv.tmp
if [ ! -x venv/bin/python ]; then
  rm -rf venv
  if ! python3 -m venv venv 2>/dev/null; then
    [ -n "$UV" ] || { echo "python3-venv 도 uv 도 없음"; exit 1; }
    rm -rf venv
    UV_CACHE_DIR=${UV_CACHE_DIR:-/data/cache/uv} "$UV" venv -q --python 3.11 venv
  fi
fi
source ./env.sh
if [ -x venv/bin/pip ]; then PIP="python -m pip install"; python -m pip install -q --upgrade pip
else PIP="$UV pip install --python venv/bin/python"; export UV_CACHE_DIR=${UV_CACHE_DIR:-/data/cache/uv}; fi
# torch 를 반드시 먼저 (그냥 pip install ultralytics 하면 드라이버와 안 맞는 torch 가 깔릴 수 있음)
DRV_CUDA=$(nvidia-smi | sed -n 's/.*CUDA Version: \([0-9]*\)\..*/\1/p' | head -1)
if [ "$(uname -m)" = "aarch64" ] || [ "${DRV_CUDA:-0}" -ge 13 ]; then TORCH_CU=cu130; else TORCH_CU=cu121; fi
echo "== $(uname -m), 드라이버 CUDA ${DRV_CUDA:-?} → torch $TORCH_CU"
python -c "import torch; assert torch.cuda.is_available()" 2>/dev/null || \
  $PIP torch torchvision --index-url "https://download.pytorch.org/whl/$TORCH_CU"
# 최종 모델(v5d_c4_rb)을 학습·변환한 버전 (train/ncnn_wrist_seg_v5d_c4_rb/480x640_ncnn_model/metadata.yaml)
$PIP "ultralytics==8.4.227" pandas
$PIP ncnn pnnx || echo "⚠️  ncnn/pnnx 설치 실패 — NCNN 변환은 다른 PC 에서 (export_ncnn.py)"
# 화면 없는 서버(libGL 없음)는 opencv-python 이 import 안 됨 → headless 로 바꿈
if ! python -c "import cv2" 2>/dev/null; then
  echo "== libGL 없음 → opencv-python-headless 로 교체"
  if [ -x venv/bin/pip ]; then python -m pip uninstall -y -q opencv-python; else $UV pip uninstall --python venv/bin/python opencv-python; fi
  $PIP opencv-python-headless
fi
# label/train_robust.py(최종 모델 학습)가 import 함. 2.x 전용 인자(GaussNoise std_range 등)를 씀.
# 12/11 DGX 에 손으로 깐 버전(label/exp_seg_v5.sh 참고). 깔려 있으면 ultralytics 기본 Blur·MedianBlur·ToGray·CLAHE 증강도 켜지므로
# v5a_base 이후 학습을 같게 다시 하려면 꼭 필요. opencv-python-headless 를 같이 깔기 때문에 위 cv2 확인 다음에 설치
$PIP "albumentations==2.0.8"

python - <<'PY'
import platform, sys
import torch, torchvision, ultralytics, cv2, albumentations
print(f"python {sys.version.split()[0]} | {platform.machine()} | torch {torch.__version__} | "
      f"torchvision {torchvision.__version__} | ultralytics {ultralytics.__version__} | cv2 {cv2.__version__} | "
      f"albumentations {albumentations.__version__}")
assert torch.cuda.is_available(), "CUDA 사용 불가 — 드라이버 CUDA 버전에 맞는 torch 인덱스로 다시 설치"
p = torch.cuda.get_device_properties(0)
print(f"GPU {p.name} | {p.total_memory / 2**30:.1f} GB (MIG 면 나눠 받은 만큼)")
x = torch.randn(1, 3, 480, 640, device="cuda")      # 손목 카메라 크기
y = torch.nn.Conv2d(3, 16, 3, padding=1).cuda()(x)
print("conv 480x640 OK")
from ultralytics.utils import USER_CONFIG_DIR
print("ultralytics 설정 폴더:", USER_CONFIG_DIR, "(train 폴더 안이어야 함)")
PY
echo "✅ 준비 완료. 다음: README.md (최종 모델 다시 만들기: bash label/exp_seg_robust.sh)"
