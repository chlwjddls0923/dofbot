#!/usr/bin/env python3
"""
모델 없이(규칙만으로) 책상 위 물체를 찾아서 잡기

11/27~11/30에 Claude가 사진을 보며 손으로 한 과정을 그대로 규칙으로 옮긴 것.
  ① 관찰 자세 [1번, 120, 0, 1]에서 1번을 45~135도로 돌리며 물체 찾기 (책상 색과 다른 영역 + 윤곽선)
  ② 가장 가까운 물체를 화면 가운데로 (1번 1도 ≈ 화면 17px)
  ③ 화면 y 위치 → 거리 r (기준점 표, 보정으로 늘릴 수 있음)
  ④ 최소 외접 사각형으로 짧은 변 방향 → 손목 = 90 + 짧은 변 각도, 폭 → 그리퍼 닫는 각도
     벌리는 폭 = 물체 폭 + 양쪽 1cm, 단 옆 물체에 손가락이 닿지 않는 만큼까지만 (안 되면 다른 물체)
  ⑤ grasp.py: 8cm부터 닿는지 확인하며 내려가다가 수직 고정 → 닿으면 닫고 들어올리기
  ⑥ 잡혔는지 확인: 들어올린 뒤에도 그리퍼가 덜 닫혀 있으면 성공. 끝까지 닫혔으면 팔을 10도 돌려 사진 두 장을 비교
     (쥔 물체는 화면 제자리에 남음. check_held)
  ⑦ 실패하면 다시 찾아서 한 번 더 (높은 물체였으면 거리 보정)

실행:
  python3 auto_grasp.py                    # 찾기 → 잡기 → 확인 (실패하면 1번 더)
  python3 auto_grasp.py --place-back       # 잡은 뒤 그 자리에 다시 내려놓기
  python3 auto_grasp.py --base 110         # 둘러보지 않고 1번 110 방향만 보기
  python3 auto_grasp.py --close-px 21      # 물체가 하나뿐이고 흰 물체가 조각나서 보일 때
  python3 auto_grasp.py --plan-only        # 찾고 계산만 하고 잡지 않음 (처음 시험할 때 추천)
  python3 auto_grasp.py --image a.jpg      # 로봇 없이: 관찰 자세에서 찍은 사진 한 장으로 계산만
  python3 auto_grasp.py --model train/ncnn_wrist_v4/480x640_ncnn_model   # 물체 고르기를 YOLO로 (종류도 표시)
  python3 auto_grasp.py --model ... --image a.jpg --base 90                # 로봇 없이 YOLO로 계산만
  python3 auto_grasp.py calib 13.0         # 거리 보정: 납작한 물체를 로봇 중심에서 13.0cm에 두고 실행
결과: results/auto/ep_날짜시간/ (둘러본 사진, 목표 표시 사진, 확인 사진, result.json)
      results/auto_grasp_log.jsonl (시도마다 한 줄)
"""
import argparse
import json
import math
import os
import time
from datetime import datetime

import cv2
import numpy as np

from arm_ik import fk, ik_fixed
from grasp import ROLL_DZ_MAX, plan_descent, side_reachable

HERE = os.path.dirname(os.path.abspath(__file__))
CALIB_FILE = os.path.join(HERE, 'calib_y_to_r.json')
OUT_DIR = os.path.join(HERE, 'results', 'auto')

# ================= 설정 (근거는 대화 기록 11/27~11/30) =================
OBS = (120, 0, 1)            # 관찰 자세 2·3·4번. 그리퍼 끝은 약 12cm 앞, 7cm 높이
OBS_WRIST, OBS_GRIP = 90, 10
# 앞 보기 자세: 관찰 자세와 높이·카메라 각도는 같고 FWD_DR 만큼 앞으로 (12/11, 긴 물체의 먼 끝이 화면 위로 잘릴 때)
# 두 사진에 같이 보이는 물체 무늬로 좌표를 맞춤 (merge_far_view)
_OBS_R, _OBS_Z, _OBS_A = fk(*OBS)
FWD = tuple(ik_fixed(_OBS_R + 4.0, _OBS_Z, _OBS_A))   # 8cm 는 두 사진이 거의 안 겹쳐 무늬 대응 실패 (12/11)
FAR_MIN_MATCH = 10
FWD_DR = fk(*FWD)[0] - _OBS_R
SCAN_BASES = list(range(45, 136, 15))   # 135도 넘으면 다른 책상이 보임
# 12/13 사용자: "탐색은 왼쪽 위부터 오른쪽 아래로 ㄹ 모양" (가운데 한 줄만 좌우로 돌아 같은 곳만 보고, 먼 물체는 화면 위 끝이라
#   거리가 표 밖 연장으로 계산됨) → 먼 줄(앞 보기 자세) 1번 135(왼쪽)→45, 가까운 줄(관찰 자세) 45→135. False 면 예전처럼 한 줄
SCAN_ROWS = True
VIEW_DR = 0.0                # 지금 계획하는 사진이 앞 보기 자세에서 찍혔으면 FWD_DR (px_per_cm·correct_height 의 카메라 위치가 그만큼 앞)
BASE_RANGE = (30, 150)       # capture_sweep.LIMITS[1]
FRAME_W, FRAME_H = 640, 480
PX_PER_DEG = 17.0            # 1번 1도 ≈ 화면 17px (11/27 스캔)
CENTER_TOL_PX = 15
CENTER_ITERS = 3

# 관찰 자세에서 화면 y(px) → 로봇 회전축에서 거리 r(cm). 납작한 물체 기준
#   (458, 12.5) USB 성공 11/27 / (400, 15.0) 종이 상자 성공 11/27 / (286, 20.7) USB 위치(사용자 관찰)
# calib_y_to_r.json에 기준점이 2개 이상 있으면 그것을 대신 씀
Y_TO_R = [(286, 20.7), (400, 15.0), (458, 12.5)]
# 높이 h인 물체의 윗면은 실제보다 멀리 계산됨 → r = r_평면 - (r_평면 - CAM_R) * h / CAM_Z
# (종이: 화면 가운데 y=240, 높이 약 4cm, 실제 18cm로 맞춘 값)
CAM_R, CAM_Z = 6.0, 13.0
R_MAX = 16.0                 # 그리퍼를 수직으로 세워 내릴 수 있는 가장 먼 거리 (참고용. 실제 판단은 grasp.plan_descent)
TABLE_Z = -4.0               # 모델 높이에서 책상 (처짐·링크 오차로 -4 ~ -4.5). 실측 표가 있으면 table_at(r) 이 그 값을 씀


def table_at(r):
    """거리 r 에서 책상(우드락 판) 높이, 모델 기준 cm. table_floor.json(12/13 실측: 10cm -3.5 ~ 18cm 부터 -2.1)이 있으면 그 값,
    없으면 TABLE_Z. 닿은 높이로 물체 높이를 잴 때 씀 (-4 로 두면 먼 곳의 얇은 비닐을 높이 2cm 물체로 봄)"""
    from grasp import table_floor
    t = table_floor(r)
    return TABLE_Z if t is None else t
PX_PER_CM_K = 635.0          # 화면 px/cm ≈ K / r  (USB 2cm ≈ 100px @ r 12.5)
NARROW_CM, MAX_WIDTH_CM = 3.0, 6.5   # 그리퍼 최대로 벌리면 약 6cm
CLOSE_NARROW, CLOSE_NORMAL = 165, 120
# 종류별 닫기 각도 (클수록 더 꽉). 12/11 사용자: "플라스틱 병은 그리퍼가 더 많이 닫혀야 함"
# (페트병 120 명령 → 116 에서 멈췄다 들어올리며 빠짐 2번)
CLOSE_BY_CLS = {'plastic': 150, 'vinyl': 170, 'paper': 170}
#   vinyl 170: 12/12 사용자 "비닐로 인식되면 그리퍼를 최대한 닫아" (170 = 서보 한계)
#   paper 170: 12/12 사용자 "끝까지 안 닫혀서 놓침" (종이 뭉치 120 명령 → 114 에서 멈췄다 들어올리며 빠짐).
#              명령을 크게 주면 서보가 더 세게 쥠. 빈손이면 170 까지 가서 잡힘 판정도 쉬워짐
ROUND_FWD_CM = 0.15          # 둥근 물체(구긴 종이·비닐)는 '아래 끝 + 반폭'보다 이만큼 더 앞(먼 쪽)을 잡음
                             # 12/12 사용자: "너무 로봇 쪽을 잡았어, 조금 더 앞을" → 1.5. 이어서 "너무 앞, 그 변화의 10%만" → 0.15
                             # (아래 끝이 그림자·불룩한 앞면 때문에 실제보다 가깝게 재지는 것으로 추정). 눈으로 보고 조정
STALL_DEG = 4                # 닫는 순간 닫기 명령보다 이만큼 덜 닫히면 무언가 닿음 (기록용)
SQUEEZE_DEG = 12             # 12/13 단단한 물체(멈춘 각도 + 5 로 쥠)는 명령과 실제 차이가 작아 HELD_DEG 로 못 가림 → 그리퍼만 이만큼 더 닫아 봄
HELD_DEG = 4                 # 들어올린 뒤에도 닫기 명령보다 이만큼 덜 닫혀 있으면 쥐고 있음 (빈손이면 명령값 -1 정도까지 닫힘)
STAY_PX = 50                 # 팔을 돌려도 물체 상자의 네 변이 이만큼 안으로 그대로면 그리퍼에 쥐인 물체
                             # (12/12 사진 25쌍: 쥔 물체 2~39px, 책상에 남은 물체 124px 이상)
ELONGATED = 1.3              # 긴 변/짧은 변 비율이 이보다 크면 먼 끝이 잘렸을 때 앞 보기로 전체를 봄 (needs_far_view)
ROUND_RATIO = 1.4            # 비율이 이보다 작으면 '둥근 물체'(구긴 종이·비닐 뭉치, 컵), 크면 '긴 물체'(병·팩·봉지)
                             # 12/12: 종이 뭉치 비율 1.14~1.33, 팩·병 1.41 이상. 1.3 기준일 때 뭉치(1.33)를 긴 물체로 보고
                             # 손가락을 앞뒤로 돌려 잡다 놓침
# 전체가 보이는 긴 물체의 높이 가정 (cm, 종류별). 잡을 점(긴 축 중간)은 물체 윗면 위의 점이라, 높이를 0 으로 보면
# 실제보다 멀게 계산됨 (12/12 누운 병: 중간이 17~18cm 인데 22.4cm 로 계산 → 먼 쪽 끝을 잡아 놓을 때 색종이 밖으로 나감).
# 내려가다 닿은 높이가 가정보다 높으면 그 높이로 다시 계산하고(run_wrist_task recheck), 실패하면 잰 높이를 다음에 씀
#   paper 4.0: 12/12 음료팩이 높이 0 으로 23.5cm 실패 → 잰 높이 4cm 로 19.5cm 성공
#   plastic 3.5: 누운 병(지름 약 4.5cm). 4.5 로 두면 16.7cm(로봇 쪽 끝), 3.5 면 12/12 2번 성공 자리(19.4cm)와 같고 22번은 18.0cm
DEFAULT_H = {'plastic': 3.5, 'paper': 4.0, 'vinyl': 2.0}
# 둥근 물체의 거리 = 판에 닿는 로봇 쪽 끝 + 반폭. 반폭(cm) = 짧은 변(px) / SIZE_PX_PER_CM / 2, 최대 HALF_MAX_CM
#   예전엔 px_per_cm(거리) = 635/거리 로 나눴는데, 가까운 물체일수록 반폭이 작게 나와 로봇 쪽 끝을 잡음:
#   같은 과자 봉지를 13.4cm 에서 +3.1cm(16.6cm, 실패), 15.9cm 에서 +3.9cm(19.9cm, 성공). 컵도 +4.3cm(18.7cm)에서 성공 (12/12)
#   → 거리와 상관없이 같은 값으로 나눔 (물체가 화면에 보이는 크기는 카메라까지 거리로 정해지고, 그 거리는 조금만 변함)
SIZE_PX_PER_CM = 40.0
HALF_MAX_CM = 4.3
EDGE_STRAIGHT_PX = 15        # 물체의 로봇 쪽 가장자리(열마다 가장 아래 픽셀)에 직선을 맞췄을 때 어긋남이 이보다 작으면 '곧은 가장자리'
                             # (12/12 컵 사진 7장: 옆으로 누운 컵 9px, 바닥·입구가 로봇 쪽인 컵 24~49px)
CUP_CENTER = True            # 12/13: 둥근 플라스틱(컵)은 보이는 몸통 가운데를 잡음 (사용자 표시). False 면 예전 규칙
CUP_AXIS_RATIO = 1.4         # 컵 윤곽의 긴 변/짧은 변이 이 이상이면 짧은 변 방향으로 닫음. 12/13 1.05 → 1.4:
                             #   위에서 비스듬히 보면 누운 컵 앞뒤가 길게 비쳐 1.2~1.3 (거의 정사각형) → 손목 90 으로 길이 방향을 잡음 (135626, 보정 2번)
CUP_GRIP_UP = 1.0            # 12/13 사용자: 2.0 은 높아서 헛잡음(134721) → 1cm 낮춤. 닫히며 손끝이 약 3cm 내려옴
                             #   (12/13 1번 시도: 지름 방향으로 닫았는데 145(간격 2.7cm)까지 닫히며 빠짐). 높이면 손끝이 가운데보다 조금 위에서 닿음
CUP_R = 2.5                  # 누운 컵 반지름 (사용자 실측 지름 5cm)
CUP_FAR_EDGE = True          # 12/13: 손가락이 앞뒤로 닫히는 누운 컵은 사각형 먼 쪽 변(컵 뒤쪽 윤곽)에서 축 거리를 계산
CUP_REACH_ADD = 0.3          # 팔이 모델보다 0.2~0.5cm 덜 나감 (12/13 자 실측 13.73→13.5, 14.48→14) → 컵은 이만큼 더 멀리
STAND_SIDE = True            # 12/13 사용자: 세운 병은 바로 위에서 내려오면 그리퍼에 걸려 넘어짐 → 조금 뒤에서 목을 옆으로 잡음
STAND_R = 1.8                # 세운 야구르트 몸통 반지름 (사용자 실측 지름 3.6cm, 높이 8, 목 높이 5.5, 목 지름 2.3)
STAND_NECK_H = 5.5           # 판에서 목 가운데까지 (cm)
STAND_REACH_ADD = 0.3        # 팔이 모델보다 0.2~0.5cm 덜 나감
STAND_MAX_W = 8.3            # 세운 병으로 보는 최대 폭 (사진 폭 기준: 야구르트 7.0~7.9, 누운 컵 8.6~11.0). 142949: 멀리 누운 컵(11.0)을 세운 병으로 봄
STAND_MAX_TRUE_W = 5.2       # 세운 병으로 보는 최대 실제 폭(cm). 야구르트 지름 3.6, 뒤집힌 컵 6~7
STAND_SA_MAX = 30            # 긴 물체로 보여도 긴 축이 앞뒤(±30도)면 세운 병으로 봄 (멀리 세운 병은 앞뒤로 길게 찍힘, 141523)
CUP_CENTER_H = 4.0           # 12/13 놓아서 잰 값(results/place_calib): 보이는 윤곽 무게중심은 판 위 약 4cm 높이의 점으로 보면 맞음
                             #   (누운 컵 16cm → 16.0, 18cm → 17.9, 세운 야구르트 약 21.6 → 21.2). 5.3 이면 1.5~2cm 앞을 잡음
CUP_TOP_H = 5.3              # 누운 컵 윗면 높이 (12/13 사용자 실측: 지름 가로 5, 세로 5.3cm)
CUP_HALF_CM = 3.0            # 옆으로 누운 컵: 곧은 가장자리에서 이만큼 안쪽이 컵의 축 (지름 약 6cm)
CUT_MAX_PX = 50              # 화면 아래로 잘린 양을 이만큼(약 2cm)까지만 인정 (타원 짐작이 크게 나올 때. 12/12 종이 뭉치 72px → 12.9cm,
                             # 14.2cm 에서 성공했던 물체)
GRIP_MARGIN_CM = 1.5         # 긴 물체의 끝을 잡을 때 끝에서 이만큼 안쪽
END_INSET_CM = 5.0           # 긴 물체: 로봇 쪽 끝에서 이만큼 안쪽(먼 쪽)을 잡음. 12/11 3cm(사용자 "3cm 앞") → 5cm(사용자 "중간 잡아봐", 190ml 팩 길이 약 10cm)
BOTTOM_PICK_Y = 455          # 화면 아래로 잘린 물체는 이 높이(로봇 쪽 끝 근처)를 잡음
DET_THR = 28                 # 책상 색과의 차이 기준 (Lab). 흰 물체를 못 찾으면 낮추기
MIN_AREA = 2500
CLOSE_PX = 11                # 윤곽 잇기 크기. 21이면 흰 상자가 안 갈라지지만 0.6cm 간격 물체가 합쳐짐
NEAR_Y = 245                 # 물체 아래끝이 이보다 위(먼 곳)면 무시 (책상 밖 배경 제거). 12/13 300 → 245:
                             #   평가 구역은 반지름 23cm 인데 300 은 약 20.4cm → 구긴 종이·과자봉지(앞 변 20cm 넘음)를 끝까지 못 봄 (142949)
R_KEEP_MAX = 31.0            # 물체 아래끝(판에 닿는 곳)이 이 거리(모델 cm)보다 멀 때만 판 밖으로 보고 뺌 (12/13 거리 표를 다시 잰 뒤)
                             #   NEAR_Y(245)는 옛 표 기준이라 먼 줄에서 25cm 넘는 곳을 다 버림 → 160732 요구르트병(plastic 0.98)을 못 보고 끝냄
                             #   23cm 선(색종이 가운데를 잇는 네임펜 선)은 먼 줄 사진 y 10~30 ≈ 31.5cm. 색종이 위 물체는 in_bin 이 뺌
NEAR_Y_CENTER = 215          # 가운데로 맞출 때와 그 뒤 계획은 이만큼까지 봄. 둘러볼 때 아래끝 y≈305 로 경계에 걸친
                             # 요구르트병이 돌리면 300 밖으로 빠져 '놓침'을 10라운드 반복 (12/12)
EDGE_PX = 10                 # 상자가 화면 좌우 끝에서 이만큼 안이면 '끝에 걸침' (일부만 보여 위치·폭이 틀림)
MATCH_PX = 150               # 돌린 뒤 예상 위치에서 이만큼 넘게 떨어진 물체는 다른 물체 (12/12: 99→113→95 로 두 물체 사이를 오감)
# 그리퍼 각도 → 두 손가락 사이 간격(cm). 작을수록 넓게 벌어짐
#   (101, 5.5) 상자 5.5cm를 잡고 멈춘 각도 / (157, 2.0) USB 2cm를 잡고 멈춘 각도 (11/27)
#   (10, 6.0) "최대로 벌려도 약 6cm"는 추정값. (170, 0.5)도 추정. → 자로 재서 고칠 것
GRIP_GAP = [(10, 6.0), (101, 5.5), (157, 2.0), (170, 0.5)]
OPEN_MARGIN_CM = 1.0         # 물체 양쪽에 두는 여유 (내려가다 물체를 밀지 않게)
MIN_MARGIN_CM = 0.3          # 옆 물체 때문에 여유가 이보다 작아지면 그 물체는 건너뜀
FINGER_CM = 0.8              # 손가락 한 개 두께 (닫히는 방향). 추정값
NEIGHBOR_SAFE_CM = 0.5       # 손가락 바깥면과 옆 물체 사이에 남길 거리
FINGER_BAND_CM = 1.0         # 손가락 폭의 절반 (긴 변 방향으로 이만큼 범위의 옆 물체를 봄)
HOLD_IOU = 0.5
HOLD_X = (160, 480)          # 잡힌 물체로 볼 화면 x 범위
CHECK_ROT = 10               # 잡혔는지 확인할 때 1번을 돌리는 각도
MAX_ATTEMPTS = 2
# =====================================================================


# ---------- 거리 환산 ----------
def load_table():
    if os.path.exists(CALIB_FILE):
        with open(CALIB_FILE) as f:
            pts = [tuple(p) for p in json.load(f)]
        if len(pts) >= 2:
            return sorted(pts)
    return sorted(Y_TO_R)


def y_to_r(y, table):
    """화면 y → 거리. 표 사이는 직선으로 잇고, 표 밖은 끝 구간의 기울기로 연장."""
    ys = [p[0] for p in table]
    i = 0 if y < ys[0] else len(table) - 2 if y >= ys[-1] else max(j for j in range(len(ys) - 1) if ys[j] <= y)
    (y0, r0), (y1, r1) = table[i], table[i + 1]
    return r0 + (r1 - r0) * (y - y0) / (y1 - y0)


def r_to_y(r, table):
    """y_to_r 의 역 (같은 직선 구간, 표 밖은 끝 구간 연장). 화면 밖이면 음수/480 이상."""
    rs = [p[1] for p in table]                   # y 가 커질수록 r 은 작아짐
    n = len(table)
    i = 0 if r > rs[0] else n - 2 if r <= rs[-1] else max(j for j in range(n - 1) if rs[j] >= r)
    (y0, r0), (y1, r1) = table[i], table[i + 1]
    return y0 + (r - r0) * (y1 - y0) / (r1 - r0)


def correct_height(r_flat, h):
    return r_flat - (r_flat - CAM_R - VIEW_DR) * h / CAM_Z if h > 0 else r_flat


def px_per_cm(r):
    return PX_PER_CM_K / max(r - VIEW_DR, 5.0)     # 화면 크기는 카메라에서의 거리로 정해짐 (앞 보기면 카메라가 VIEW_DR 앞)


def grip_gap(angle):
    """그리퍼 각도 → 손가락 사이 간격(cm)."""
    a = [p[0] for p in GRIP_GAP]
    g = [p[1] for p in GRIP_GAP]
    return float(np.interp(angle, a, g))


def grip_angle(gap):
    """원하는 손가락 간격(cm) → 그리퍼 각도. 표 범위 밖이면 끝값."""
    a = [p[0] for p in GRIP_GAP][::-1]
    g = [p[1] for p in GRIP_GAP][::-1]
    return int(round(np.interp(gap, g, a)))


# ---------- 물체 찾기 (모델 없음) ----------
def detect_objects(img, thr=DET_THR, near_y=NEAR_Y):
    """책상 색과 다른 영역 + 윤곽선 → 구멍 메우기 → 덩어리별 볼록 껍질."""
    h, w = img.shape[:2]
    blur = cv2.GaussianBlur(img, (7, 7), 0)
    lab = cv2.cvtColor(blur, cv2.COLOR_BGR2LAB).astype(np.float32)
    ref = np.median(lab[h // 3:].reshape(-1, 3), axis=0)          # 화면 아래 2/3의 중앙값 = 책상 색
    d = lab - ref
    dist = np.sqrt((0.5 * d[..., 0]) ** 2 + d[..., 1] ** 2 + d[..., 2] ** 2)   # 밝기 차이는 절반만 (그림자, 조명)
    m = (dist > thr).astype(np.uint8)
    edges = cv2.Canny(cv2.cvtColor(blur, cv2.COLOR_BGR2GRAY), 50, 130)
    m |= (edges > 0).astype(np.uint8)
    # 끊긴 윤곽 잇기. 크게 하면 흰 물체가 덜 갈라지지만, 1cm 안에 붙은 물체끼리 합쳐짐 (21 → 11로 줄임)
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((CLOSE_PX, CLOSE_PX), np.uint8))
    if m[0, 0] == 0:                                              # 구멍 메우기 (흰 물체 안쪽)
        ff = m.copy()
        cv2.floodFill(ff, np.zeros((h + 2, w + 2), np.uint8), (0, 0), 1)
        m |= (1 - ff).astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((11, 11), np.uint8))
    objs = []
    for c in cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]:
        area = cv2.contourArea(c)
        x, y, bw, bh = cv2.boundingRect(c)
        if area < MIN_AREA or area > 0.6 * h * w or y + bh < near_y:
            continue
        hull = cv2.convexHull(c)
        mask = np.zeros((h, w), np.uint8)
        cv2.drawContours(mask, [hull], -1, 1, -1)
        mo = cv2.moments(hull)
        objs.append({'hull': hull, 'mask': mask, 'area': float(area), 'bbox': (x, y, bw, bh),
                     'cx': mo['m10'] / mo['m00'], 'cy': mo['m01'] / mo['m00'],
                     'bottom': y + bh, 'touches_bottom': y + bh >= h - 2})
    return objs


# ---------- 물체 찾기 (YOLO, --model) ----------
# 손목 사진 test에서 규칙 방식은 흰 종이·투명 비닐을 절반 넘게 놓치고 색 시트를 물체로 봄
# (train/label/records/compare_v1.md). --model을 주면 물체 고르기는 YOLO, 각도·폭은 상자 안 윤곽으로.
DETECTOR = None
NAME_MAP = {}                # 모델 종류 이름 → 로봇이 쓰는 이름 (run_wrist_task: Task 1 은 other → vinyl)
YOLO_CONF = 0.4
SHAPE_MIN_COVER = 0.35       # 상자 안 윤곽이 상자 면적의 이보다 작으면 다른 방법(GrabCut → 상자 자체)


class YoloDetector:
    def __init__(self, path, conf=YOLO_CONF, agnostic=True):
        from ultralytics import YOLO
        # seg 모델(12/11 seg_v1)이면 물체 윤곽도 모델이 줌.
        # NCNN 폴더는 metadata.yaml 의 task 를 직접 읽어 넘김. 파이의 ultralytics 8.3.253 은 폴더만 주면 detect 로 열어
        # seg 모델의 종류 번호가 깨짐 (12/13 시험: KeyError 17, train/label/records/pi_compat_v5d_c4_rb.md)
        task = None
        meta = os.path.join(path, 'metadata.yaml')
        if os.path.isdir(path) and os.path.exists(meta):
            import yaml
            with open(meta) as f:
                task = (yaml.safe_load(f) or {}).get('task')
        self.m = YOLO(path, task=task)
        self.conf = conf
        # 종류를 가리지 않고 겹친 상자를 합침 (12/13: 한 물체에 other 0.43 + vinyl 0.48 처럼 두 상자 → other 를 비닐로 바꾸면 비닐 두 개가 됨.
        #  Task 1 사진 46장은 결과 같음, 처음 보는 물건 사진 2장에서만 겹친 상자 하나씩 빠짐)
        self.agnostic = agnostic
        # NCNN은 변환할 때 입력 크기가 고정됨 (train/export_ncnn.py: 480x640_ncnn_model)
        # NCNN 은 폴더. 'ncnn' 글자로 보면 models/ncnn_wrist_seg_v5d_c3/best.pt 도 NCNN 으로 봄 (12/12)
        self.imgsz = (480, 640) if os.path.isdir(path) else 640
        self.names = self.m.names

    def __call__(self, img, conf=None):
        """[(상자, 클래스, 신뢰도, 윤곽 다각형 또는 None)]. 다각형은 원본 화면 좌표."""
        r = self.m.predict(img, imgsz=self.imgsz, conf=conf or self.conf, agnostic_nms=self.agnostic, verbose=False)[0]
        polys = r.masks.xy if r.masks is not None else [None] * len(r.boxes)
        return [(tuple(int(round(v)) for v in b), int(c), float(p), poly) for b, c, p, poly in
                zip(r.boxes.xyxy.cpu().numpy(), r.boxes.cls.cpu().numpy(), r.boxes.conf.cpu().numpy(), polys)]


class ClaudeDetector:
    """YOLO 대신 Claude 가 사진을 보고 물체 상자와 종류를 알려줌 (12/11 사용자: "인식·분류는 Claude, 움직임만 코드").
    사진을 CLAUDE_DIR/req_NNN_K.jpg (눈금 그린 것) 로 저장하고 req_NNN.json 답을 기다림.
    답 형식: {"0": [{"box": [x1, y1, x2, y2], "cls": "paper"}], "1": [], ...}  (K 번 사진별 목록, 원본 640x480 좌표)"""
    names = {0: 'paper', 1: 'vinyl', 2: 'plastic'}

    def __init__(self, timeout=900):
        self.dir = os.path.join(HERE, 'results', 'claude_req')
        os.makedirs(self.dir, exist_ok=True)
        self.n = len([f for f in os.listdir(self.dir) if f.endswith('.json')])
        self.timeout = timeout
        self.pre = {}

    @staticmethod
    def grid(img):
        g = img.copy()
        for x in range(0, FRAME_W, 40):
            cv2.line(g, (x, 0), (x, FRAME_H), (0, 255, 255) if x % 80 == 0 else (200, 200, 200), 1)
        for y in range(0, FRAME_H, 40):
            cv2.line(g, (0, y), (FRAME_W, y), (0, 255, 255) if y % 80 == 0 else (200, 200, 200), 1)
        for x in range(0, FRAME_W, 80):
            cv2.putText(g, str(x), (x + 2, 12), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0, 0, 255), 1)
        for y in range(80, FRAME_H, 80):
            cv2.putText(g, str(y), (2, y - 2), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0, 0, 255), 1)
        return g

    def ask(self, imgs, labels):
        self.n += 1
        tag = f'req_{self.n:03d}'
        for k, (img, lab) in enumerate(zip(imgs, labels)):
            cv2.imwrite(os.path.join(self.dir, f'{tag}_{k}.jpg'), self.grid(img))
        ans = os.path.join(self.dir, tag + '.json')
        print(f'CLAUDE_REQ {tag} n={len(imgs)} ' + ' | '.join(labels), flush=True)
        t0 = time.time()
        while not os.path.exists(ans):
            if time.time() - t0 > self.timeout:
                raise SystemExit(f'{tag}: 답을 {self.timeout}s 동안 못 받음')
            time.sleep(0.3)
        time.sleep(0.2)
        with open(ans) as f:
            a = json.load(f)
        ids = {v: k for k, v in self.names.items()}
        out = []
        for k in range(len(imgs)):
            out.append([(tuple(int(v) for v in d['box']), ids[d['cls']], 1.0, None) for d in a.get(str(k), [])])
        return out

    def prefill(self, imgs, labels):
        for img, res in zip(imgs, self.ask(imgs, labels)):
            self.pre[id(img)] = (img, res)

    def __call__(self, img):
        e = self.pre.pop(id(img), None)
        if e is not None and e[0] is img:
            return e[1]
        return self.ask([img], ['한 장'])[0]


def sheet_mask(img):
    """책상 위 색 시트: 채도 높고 무늬 없는 빨강/초록/파랑 면 (train/label/filter.py와 같은 규칙)."""
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    h, s, v = cv2.split(hsv)
    hue = (h < 8) | (h > 170) | ((h > 40) & (h < 90)) | ((h > 95) & (h < 135))
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).astype(np.float32)
    mu = cv2.blur(g, (15, 15))
    sd = np.sqrt(np.maximum(cv2.blur(g * g, (15, 15)) - mu * mu, 0))
    m = (hue & (s > 110) & (v > 40) & (sd < 9)).astype(np.uint8)
    return cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((7, 7), np.uint8))


def hull_from_mask(m, min_area):
    pts = [c for c in cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]
           if cv2.contourArea(c) >= min_area]
    return cv2.convexHull(np.vstack(pts)) if pts else None


def box_shape(img, box, fg, sheet):
    """YOLO 상자 안에서 물체 윤곽(볼록 껍질). 상자 밖(시트, 옆 물체)은 보지 않음.
    ① 책상 색과 다른 곳 + 윤곽선 (detect_objects와 같은 규칙, 시트 제외)
    ② 흰 책상 위 흰 종이·투명 비닐처럼 ①이 일부만 찾으면 GrabCut
    ③ 그래도 안 되면 상자 자체 → (hull, 방법)"""
    h, w = img.shape[:2]
    x1, y1, x2, y2 = max(0, box[0]), max(0, box[1]), min(w, box[2]), min(h, box[3])
    barea = max(1, (x2 - x1) * (y2 - y1))
    inside = np.zeros((h, w), np.uint8)
    inside[y1:y2, x1:x2] = 1
    m = fg & inside & (1 - sheet)
    hull = hull_from_mask(m, 0.03 * barea)
    if hull is not None and cv2.contourArea(hull) >= SHAPE_MIN_COVER * barea:
        return hull, 'rule'
    # GrabCut: 상자 둘레 여백을 배경 예시로 씀. 속도 때문에 긴 변 160px로 줄여서
    pad = 15
    X1, Y1, X2, Y2 = max(0, x1 - pad), max(0, y1 - pad), min(w, x2 + pad), min(h, y2 + pad)
    crop = img[Y1:Y2, X1:X2]
    s = min(1.0, 160.0 / max(crop.shape[:2]))
    small = cv2.resize(crop, None, fx=s, fy=s) if s < 1 else crop
    rect = (int((x1 - X1) * s), int((y1 - Y1) * s), max(2, int((x2 - x1) * s)), max(2, int((y2 - y1) * s)))
    if rect[0] > 0 or rect[1] > 0 or X2 > x2 or Y2 > y2:                  # 배경 예시가 있어야 GrabCut이 됨
        gm = np.zeros(small.shape[:2], np.uint8)
        try:
            cv2.grabCut(small, gm, rect, np.zeros((1, 65)), np.zeros((1, 65)), 4, cv2.GC_INIT_WITH_RECT)
            g = ((gm == cv2.GC_FGD) | (gm == cv2.GC_PR_FGD)).astype(np.uint8)
            g = cv2.resize(g, (X2 - X1, Y2 - Y1), interpolation=cv2.INTER_NEAREST)
            full = np.zeros((h, w), np.uint8)
            full[Y1:Y2, X1:X2] = g
            hull = hull_from_mask(full & inside & (1 - sheet), 0.03 * barea)
            if hull is not None and cv2.contourArea(hull) >= SHAPE_MIN_COVER * barea:
                return hull, 'grabcut'
        except cv2.error:
            pass
    return np.array([[[x1, y1]], [[x2 - 1, y1]], [[x2 - 1, y2 - 1]], [[x1, y2 - 1]]], np.int32), 'box'


def fg_mask(img, thr=DET_THR):
    """detect_objects 앞부분과 같은 '책상과 다른 곳' 마스크 (구멍 메우기 전)."""
    h, w = img.shape[:2]
    blur = cv2.GaussianBlur(img, (7, 7), 0)
    lab = cv2.cvtColor(blur, cv2.COLOR_BGR2LAB).astype(np.float32)
    d = lab - np.median(lab[h // 3:].reshape(-1, 3), axis=0)
    dist = np.sqrt((0.5 * d[..., 0]) ** 2 + d[..., 1] ** 2 + d[..., 2] ** 2)
    m = (dist > thr).astype(np.uint8) | (cv2.Canny(cv2.cvtColor(blur, cv2.COLOR_BGR2GRAY), 50, 130) > 0).astype(np.uint8)
    return cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((CLOSE_PX, CLOSE_PX), np.uint8))


def detect_objects_yolo(img, det, near_y=NEAR_Y):
    """YOLO 상자 → detect_objects와 같은 모양의 dict (+ cls, name, conf, box, shape)."""
    h, w = img.shape[:2]
    boxes = [d for d in det(img) if d[0][3] >= near_y]                    # 책상 밖 배경 제거 (규칙 방식과 같은 기준)
    if not boxes:
        return []
    fg, sheet = fg_mask(img), sheet_mask(img)
    objs = []
    for (x1, y1, x2, y2), c, p, poly in boxes:
        hull, src = None, None
        if poly is not None and len(poly) >= 3:                           # seg 모델: 모델이 준 윤곽을 그대로 씀
            hull = cv2.convexHull(np.round(poly).astype(np.int32).reshape(-1, 1, 2))
            src = 'seg'
            if cv2.contourArea(hull) < 0.1 * max(1, (x2 - x1) * (y2 - y1)):
                hull = None
        if hull is None:
            hull, src = box_shape(img, (x1, y1, x2, y2), fg, sheet)
        mask = np.zeros((h, w), np.uint8)
        cv2.drawContours(mask, [hull], -1, 1, -1)
        mo = cv2.moments(hull)
        if mo['m00'] <= 0:
            continue
        objs.append({'hull': hull, 'mask': mask, 'area': float(cv2.contourArea(hull)),
                     'bbox': (x1, y1, x2 - x1, y2 - y1), 'cx': mo['m10'] / mo['m00'], 'cy': mo['m01'] / mo['m00'],
                     'bottom': y2, 'touches_bottom': y2 >= h - 2,
                     'cls': c, 'name': NAME_MAP.get(det.names[c], det.names[c]), 'conf': round(p, 2), 'box': (x1, y1, x2, y2), 'shape': src})
    return objs


_LAST_FIND = [None, None, None]


def find_objects(img, near_y=NEAR_Y, dr=0.0):
    """--model을 주면 YOLO, 아니면 규칙 방식. 같은 사진을 다시 물으면 앞 결과를 돌려줌 (YOLO 0.75s 절약).
    near_y: 아래끝이 이보다 위(먼 곳)인 물체는 뺌.
    dr: 사진을 찍은 카메라가 관찰 자세보다 앞으로 간 거리 (앞 보기 자세 = FWD_DR). 물체에 'dr' 로 적음 → 거리 = y_to_r + dr
    판 밖 기준은 거리로: 아래끝이 R_KEEP_MAX 안이면 near_y 보다 위라도 남김 (가운데 맞출 때는 1cm 더)"""
    if not _TAB:
        _TAB.append(load_table())
    lim = R_KEEP_MAX + (1.0 if near_y == NEAR_Y_CENTER else 0.0)
    near_y = min(near_y, int(r_to_y(lim - dr, _TAB[0])))
    if _LAST_FIND[0] is img and _LAST_FIND[1] == near_y:
        objs = _LAST_FIND[2]
    else:
        objs = detect_objects_yolo(img, DETECTOR, near_y) if DETECTOR is not None else detect_objects(img, near_y=near_y)
        _LAST_FIND[:] = [img, near_y, objs]
    for o in objs:
        o['dr'] = dr
    return objs


def at_edge(o):
    """상자가 화면 좌우 끝에 걸쳤나 (일부만 보임)."""
    x1, _, bw, _ = o['bbox']
    return x1 <= EDGE_PX or x1 + bw >= FRAME_W - EDGE_PX


def needs_far_view(obj):
    """긴 물체인데 먼 끝이 화면 위로 잘렸나 → 앞 보기로 전체를 봐야 중간을 알 수 있음."""
    if obj.get('dr'):                            # 이미 앞 보기 자세에서 찍은 사진 (ㄹ 둘러보기 먼 줄)
        return False
    _, _, lp, sp = rect_angles(obj['hull'])
    return lp / max(sp, 1) >= ELONGATED and obj['hull'][:, 0, 1].min() <= 2


def merge_far_view(obj, img_obs, img_fwd):
    """앞 보기 사진에서 같은 물체를 찾아 윤곽을 관찰 사진 좌표로 옮겨 합침 → (합친 물체 dict, 설명) 또는 (None, 이유).
    두 사진에 같이 보이는 물체 무늬(SIFT)로 두 사진 사이 변환(호모그래피)을 구함. 물체 윗면이 평면이라
    물체 높이·팔 처짐과 상관없이 맞음 (12/11: 판 기준 계산은 팩 높이 4cm 때문에 먼 끝을 화면 안 y 69 로 잘못 옮김)."""
    fobjs = find_objects(img_fwd)
    if not fobjs:
        return None, '앞 보기에서 물체를 못 찾음'
    sift = cv2.SIFT_create(1500)
    m_obs = cv2.dilate(obj['mask'], np.ones((15, 15), np.uint8))
    m_fwd = np.zeros((FRAME_H, FRAME_W), np.uint8)
    for o in fobjs:
        m_fwd |= o['mask']
    m_fwd = cv2.dilate(m_fwd, np.ones((15, 15), np.uint8))
    ka, da = sift.detectAndCompute(cv2.cvtColor(img_obs, cv2.COLOR_BGR2GRAY), m_obs * 255)
    kb, db = sift.detectAndCompute(cv2.cvtColor(img_fwd, cv2.COLOR_BGR2GRAY), m_fwd * 255)
    if da is None or db is None or len(ka) < 8 or len(kb) < 8:
        return None, '무늬 특징점이 부족함'
    good = [p[0] for p in cv2.BFMatcher(cv2.NORM_L2).knnMatch(db, da, k=2)
            if len(p) == 2 and p[0].distance < 0.75 * p[1].distance]
    if len(good) < FAR_MIN_MATCH:
        return None, f'두 사진 무늬 대응 {len(good)}개 (최소 {FAR_MIN_MATCH})'
    src = np.float32([kb[g.queryIdx].pt for g in good])
    dst = np.float32([ka[g.trainIdx].pt for g in good])
    H, inl = cv2.findHomography(src, dst, cv2.RANSAC, 4.0)
    n_in = int(inl.sum()) if inl is not None else 0
    if H is None or n_in < FAR_MIN_MATCH:
        return None, f'두 사진 변환 실패 (맞는 대응 {n_in}개)'
    # 앞 보기는 카메라가 앞으로 간 것뿐 → 화면이 아래로 밀린 모양이어야 함. 이상하면 버림 (잘못된 대응)
    probe = cv2.perspectiveTransform(np.float32([[[320, 100]], [[320, 400]], [[100, 250]], [[540, 250]]]), H)[:, 0, :]
    if not (probe[1, 1] - probe[0, 1] > 100 and probe[3, 0] - probe[2, 0] > 150 and probe[0, 1] < probe[1, 1]):
        return None, '두 사진 변환이 이상함 (잘못된 대응)'
    sp = src[inl.ravel() == 1]
    o = max(fobjs, key=lambda q: sum(cv2.pointPolygonTest(q['hull'], (float(x), float(y)), False) >= 0 for x, y in sp))
    mapped = cv2.perspectiveTransform(o['hull'].astype(np.float32), H)[:, 0, :]
    hull = cv2.convexHull(np.vstack([obj['hull'][:, 0, :].astype(np.float32), mapped]).round().astype(np.int32)
                          .reshape(-1, 1, 2))
    fx, fy = o['hull'][:, 0, 0], o['hull'][:, 0, 1]
    far_ok = fy.min() > 2 and fx.min() > 2 and fx.max() < FRAME_W - 3
    # 먼 끝이 보이면 중간을 잡음. 로봇 쪽 끝이 화면 아래로 조금 잘린 건 보이는 부분의 중간으로 (조금 먼 쪽으로 치우침)
    _, _, lp0, sp0 = rect_angles(obj['hull'])
    m = dict(obj, hull=hull, whole=bool(far_ok), far_view=True, ratio0=lp0 / max(sp0, 1))   # ratio0: 합치기 전 긴 변/짧은 변
    return m, ('먼 끝까지 보임' if far_ok else '앞 보기에서도 먼 끝이 잘림') + \
        f' (무늬 대응 {n_in}개, 먼 끝 y {mapped[:, 1].min():.0f})'


def describe(o):
    s = f"물체 중심 ({o['cx']:.0f},{o['cy']:.0f}) 아래끝 y={o['bottom']}"
    return s + (f" {o['name']} {o['conf']:.2f} (윤곽: {o['shape']})" if 'name' in o else '')


def nearest(objs):
    """로봇에 가장 가까운(화면 아래쪽) 물체."""
    return max(objs, key=lambda o: (o['bottom'], o['area'])) if objs else None


# ---------- 잡기 계획 ----------
def rect_angles(hull):
    """최소 외접 사각형 → (긴 변 각도, 짧은 변 각도, 긴 변 px, 짧은 변 px). 각도는 화면 가로 기준, -90~90."""
    (cx, cy), (w, h), a = cv2.minAreaRect(hull)
    la = a if w >= h else a + 90
    la = ((la + 90) % 180) - 90
    sa = ((la + 180) % 180) - 90
    return la, sa, max(w, h), min(w, h)


def side_clearance(p, sa, la, others, scale):
    """잡을 지점 p에서 손가락이 닫히는 방향(짧은 변 방향) 양쪽으로, 가장 가까운 다른 물체까지 거리(cm).
    손가락 폭만큼(긴 변 방향 ±FINGER_BAND_CM) 띠 안을 봄. 화면 밖으로 나가면 그쪽은 막힌 것 없음으로 봄."""
    if not others:
        return float('inf'), float('inf')
    occ = np.zeros((FRAME_H, FRAME_W), np.uint8)
    for o in others:
        occ |= o['mask']
    u = np.array([math.cos(math.radians(sa)), math.sin(math.radians(sa))])
    v = np.array([math.cos(math.radians(la)), math.sin(math.radians(la))])
    band = int(FINGER_BAND_CM * scale)
    out = []
    for sgn in (1, -1):
        dist = float('inf')
        for t in range(0, int(10 * scale), 2):                  # 최대 10cm까지 봄
            hit = False
            for k in range(-band, band + 1, 3):
                x, y = p + sgn * t * u + k * v
                if 0 <= x < FRAME_W and 0 <= y < FRAME_H and occ[int(y), int(x)]:
                    hit = True
                    break
            if hit:
                dist = t / scale
                break
        out.append(dist)
    return out[0], out[1]


def near_edge_line(mask, cx, table):
    """물체 윤곽의 로봇 쪽 가장자리 (열마다 가장 아래 픽셀, 양 끝 10%씩 뺌)에 직선을 맞춤.
    → (곧은가, 책상 위에서 본 가장자리 방향(도), cx 열에서 가장자리 거리 cm) 또는 None (화면 아래로 많이 잘렸거나 너무 짧음).
    방향: 0 = 로봇을 마주 보고 가로(좌우)로 놓임, + = 오른쪽 끝이 로봇에 더 가까움.
    화면은 비스듬히 봐서 세로가 가로의 절반쯤으로 눌려 보임 → 화면 기울기를 책상 위 각도로 바꿔서 돌려줌
    (12/12 옆으로 누운 컵: 화면에서는 26도, 책상 위에서는 약 48도 대각선).
    가장자리는 책상에 닿아 있어 높이 때문에 생기는 오차가 없음. 윤곽 전체의 가로세로 비율은 높이가 있는 물체에서 믿을 수 없음
    (같은 컵: 윤곽은 세로로 긴 것으로 나와 손목 90 → 컵의 긴 방향을 집음)."""
    cols = np.nonzero(mask.any(axis=0))[0]
    if len(cols) < 60:
        return None
    xs = cols[int(len(cols) * 0.1):int(len(cols) * 0.9)]
    yb = (mask.shape[0] - 1 - np.argmax(mask[::-1, xs], axis=0)).astype(float)
    ok = yb < FRAME_H - 3
    if ok.mean() < 0.6 or ok.sum() < 60:
        return None
    cf = np.polyfit(xs[ok], yb[ok], 1)
    res = float(np.sqrt(np.mean((np.polyval(cf, xs[ok]) - yb[ok]) ** 2)))
    y_e = float(np.polyval(cf, cx))
    r_e = y_to_r(y_e, table)
    cm_per_px_y = abs(y_to_r(y_e - 10, table) - y_to_r(y_e + 10, table)) / 20
    alpha = math.degrees(math.atan(cf[0] * cm_per_px_y * px_per_cm(r_e)))
    return res <= EDGE_STRAIGHT_PX, alpha, r_e


# 12/13 사용자: "판 위에 보이는 건 모두 범위 안에 있고 모두 잡아야 돼" → 계획이 안 되는 경우 건너뛰지 않고 마지막 수단으로
LAST_DZ_MAX = 5.0            # 기울여 잡을 때 두 손가락 높이 차를 이만큼까지 허용 (원래 1.5, 둥근 병·팩 3.0)
PULL_MAX_CM = 3.0            # 팔이 안 닿으면 로봇 쪽으로 당겨 잡는 최대 거리 (가장자리를 모르면)
SLIVER_PX = 60               # 화면 아래 끝에 닿은 물체가 이만큼보다 낮게 보이면(대부분 화면 밖 = 로봇 바로 앞)
SLIVER_IN_CM = 2.5           #   보이는 먼 쪽 끝에서 이만큼 안쪽을 수직으로 잡음 (카메라는 관절 한계라 더 숙이거나 뒤로 못 뺌)
R_MIN_GRASP = 9.5            # 가장 가까이 잡는 거리
VINYL_MIN_IN = 1.0           # 비닐이 팔에 안 닿으면 로봇 쪽으로 당겨 잡되, 가장자리에서 최소 이만큼 안쪽 (12/13 사용자 "과자봉지 더 앞에서 잡아야 함")
CUP_AXIS_SIDES = True        # 12/13 자른 컵: 축 방향 = 양쪽 옆선이 둘 다 곧은 방향 (아래 cup_axis)
CUP_RADIAL_DEG = 45          # 컵 축이 책상 위에서 로봇 쪽으로 이 각도보다 서 있으면(앞뒤로 누움) 축에 직각으로(좌우로) 닫음
CUP_LEN = 5.3                # 자른 컵 길이 (입구~바닥, 사용자 실측 세로 5.3cm)
CUP_AXIS_MARGIN = 2.0        # 축 방향 판정: 직각 방향 점수와 이만큼(px) 이상 차이 나야 믿음
CUP_AXIS_MAX_RES = 6.0       # 옆선 직선 잔차가 이보다 크면 곧은 옆선이 없는 것으로 봄
CUP_CUT_LW = 0.8             # 화면 아래로 잘린 컵이 '앞뒤로 누움'으로 나와도 축 방향 길이/폭이 이보다 작으면 옆으로 누운 컵
                             # (잘린 컵은 두 방향 모두 사각형으로 보임. 옆으로 누운 컵은 윗부분 띠만 보여 0.42~0.56, 앞뒤로 누운 컵 1.11)
CUP_AXIS_ONE_SIDE = 3.0      # 옆선이 한쪽만 보이는 방향의 벌점 px. 12/13 150632: 앞이 잘린 컵에서 양 옆선(0.2px) 대 위 변 하나(0.5+1.0) → 불확실로 예전 규칙(손목 0) → 손가락이 입구에 걸림


def cup_axis(mask, table):
    """누운 컵의 축 방향 → dict(alpha=책상 위 축 방향(도, near_edge_line 과 같은 기준: 0 = 로봇 앞에 가로, + = 오른쪽 끝이 가까움),
    th=화면 각도, res=옆선 잔차 px, perp=직각 방향 잔차, sides=쓴 옆선 수) 또는 None.
    12/13 자른 컵(run_20261213_144906): 입구가 로봇 쪽인 컵의 아래 가장자리(입구 테의 호)가 곧게 보여 옆으로 누운 것으로 봄
      → 손목 9 = 컵 길이 방향으로 닫아 한 손가락이 입구 구멍으로 들어감 (사용자 "자른 후에는 반드시 지름 방향으로 잡아야 돼").
    컵 축을 따라가는 두 옆선(몸통의 직선)은 원근이 있어도 사진에서 곧은 선 → 화면 각도를 5도씩 돌려 가며
    그 방향을 따라 윤곽의 양쪽 경계(가운데 60% 구간)에 직선을 맞추고, 둘 다 가장 곧은 방향을 축으로 봄.
    직각 방향은 입구 테(옆에서 보면 곧음)와 둥근 바닥이라 둘 다 곧지는 않음. 화면 끝에 걸린 경계는 뺌."""
    cs, _ = cv2.findContours(mask.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    if not cs:
        return None
    p = max(cs, key=cv2.contourArea)[:, 0, :].astype(float)
    border = (p[:, 0] <= 2) | (p[:, 0] >= FRAME_W - 3) | (p[:, 1] <= 2) | (p[:, 1] >= FRAME_H - 3)
    scores = {}
    for th in range(0, 180, 5):
        u = np.array([math.cos(math.radians(th)), math.sin(math.radians(th))])
        t, s = p @ u, p @ np.array([-u[1], u[0]])
        t0, L = t.min(), t.max() - t.min()
        if L < 40:
            continue
        edges = np.arange(t0 + 0.2 * L, t0 + 0.8 * L, 4.0)
        b = np.digitize(t, edges) - 1
        res = []
        for pick in (np.argmin, np.argmax):
            ts, ss = [], []
            for k in range(len(edges) - 1):
                idx = np.nonzero(b == k)[0]
                if len(idx) == 0:
                    continue
                j = idx[pick(s[idx])]
                if not border[j]:
                    ts.append(edges[k] + 2.0)
                    ss.append(s[j])
            if len(ts) >= max(6, 0.6 * (len(edges) - 1)):
                cf = np.polyfit(ts, ss, 1)
                res.append(float(np.sqrt(np.mean((np.polyval(cf, ts) - np.array(ss)) ** 2))))
        if res:
            scores[th] = (max(res) + (0.0 if len(res) == 2 else CUP_AXIS_ONE_SIDE), len(res))   # 한쪽만 보이면 불리하게
    if not scores:
        return None
    th = min(scores, key=lambda a: scores[a][0])
    res, n = scores[th]
    perp = scores.get((th + 90) % 180, (float('inf'), 0))[0]
    # 화면 축 → 책상 위 각도: 축 위 두 점을 판 좌표(가로 cm, 거리 cm)로 바꿔 방향을 잼
    ys, xs = np.nonzero(mask)
    c = np.array([xs.mean(), ys.mean()])
    d = 30 * np.array([math.cos(math.radians(th)), math.sin(math.radians(th))])
    pts = []
    for q in (c - d, c + d):
        rr = y_to_r(float(q[1]), table)
        pts.append(((q[0] - FRAME_W / 2) / px_per_cm(rr), rr))
    (xa, ra), (xb, rb) = sorted(pts)                       # 왼쪽 점, 오른쪽 점
    alpha = math.degrees(math.atan2(ra - rb, xb - xa))     # 오른쪽 끝이 가까우면(rb 작음) +
    if alpha > 90:
        alpha -= 180
    elif alpha <= -90:
        alpha += 180
    u = np.array([math.cos(math.radians(th)), math.sin(math.radians(th))])
    lw = float(np.ptp(p @ u) / max(np.ptp(p @ np.array([-u[1], u[0]])), 1))   # 축 방향 길이 / 직각 폭 (사진 px)
    return dict(alpha=alpha, th=th, res=round(res, 1), perp=round(perp, 1), sides=n, c=c, lw=round(lw, 2))


# ---- Task 2 (12/13): 각진 물체의 손목 방향 ----
BOX_WRIST = True
SQUAT_KEEP_WRIST = 25        # 키 큰 뭉툭한 물체: 예전 규칙이 앞뒤로 닫으라고 했으면(손목이 0·180 에서 이 안) 그 방향 유지 (옆으로 누운 컵의 지름 방향)
AVOID_WRIST = None           # run_wrist_task 가 정함: 이 자리에서 지난번에 실패한 손목 각도 (다음 계획은 다른 방향으로)
CAM_FIT_F, CAM_FIT_R, CAM_FIT_H = 1604.0, -1.7, 27.7   # 실측 거리 표에 맞춘 카메라: 초점(px), 관찰 자세에서 카메라 거리·판 위 높이(cm)
CHORD_FIT_CM = 0.8           # 그리퍼 최대 간격보다 이만큼 넓은 폭까지는 '들어감'으로 봄
CHORD_KEEP_CM = 0.8          # 지금 방향의 폭이 (최대 간격 - 이만큼) 이하면 방향을 바꾸지 않음
AVOID_DEG = 20               # 실패한 손목 각도와 이만큼 안이면 같은 방향으로 봄
BOX_RATIO = 0.85             # 가장 좁은 방향의 폭이 지금 방향 폭의 이 비율 이하일 때만 방향을 바꿈 (구긴 종이처럼 둥근 물체는 그대로)
BIG_OVER_CM = 1.0            # 가장 좁은 방향의 폭이 그리퍼 최대 간격보다 이만큼 넘게 크면 '그리퍼보다 큰 물체' → 가운데를 잡음
BOX_H = 4.0                  # 가운데를 잡을 때 가정하는 물체 높이(cm, 담배갑 2.2 ~ 우유팩 7 사이). 닿은 높이가 1.5cm 넘게 다르면 다시 계산 (recheck)


def ground_scale(r):
    """거리 r 의 판 위 점 → (가로 방향 px/cm, 광선이 수직과 이루는 각 rad). 앞뒤 방향은 cos(각) 만큼 줄어 보임.
    (px_per_cm 의 635/거리 는 실제보다 1.4~1.6배 작아 담배갑 5.5cm 가 7.9~10.6cm 로 재짐)"""
    dx = r - (CAM_FIT_R + VIEW_DR)
    return CAM_FIT_F / math.hypot(dx, CAM_FIT_H), math.atan2(dx, CAM_FIT_H)


def chord_dirs(mask, px, py, r, step=5, h=0.0):
    """점 (px,py) 를 지나는 방향별 물체 폭 [(화면 각도, 판 위 길이 cm, 판 위 각도, 화면 밖으로 잘렸나, 그 폭의 가운데 점)]. 화면 각도는 가로 기준 -90~85."""
    s, al = ground_scale(r)
    hh, ww = mask.shape[:2]
    out = []
    for th in range(-90, 90, step):
        c, sn = math.cos(math.radians(th)), math.sin(math.radians(th))
        L, cut, ts = 0.0, False, []
        for sg in (1, -1):
            t = 0
            while True:
                x, y = px + sg * (t + 1) * c, py + sg * (t + 1) * sn
                if not (0 <= x < ww and 0 <= y < hh):
                    cut = True
                    break
                if not mask[int(y), int(x)]:
                    break
                t += 1
            L += t
            ts.append(t)
        gx, gy = L * c / s, L * sn / (s * math.cos(al))
        if h > 0:
            # 윤곽의 먼 쪽 끝은 물체 윗면(높이 h)의 가장자리라 판 위로는 h*tan(각) 만큼 멀리 보이고, 가까운 쪽 끝은 판에 닿은 옆면 아래.
            # → 앞뒤 방향 길이에서 그만큼 뺌 (윗면 + 로봇 쪽 옆면이 합쳐져 폭이 크게 재지는 것 보정)
            gy = math.copysign(max(0.0, abs(gy) - h * math.tan(al)), gy)
        mid = (px + (ts[0] - ts[1]) / 2 * c, py + (ts[0] - ts[1]) / 2 * sn)
        out.append((th, math.hypot(gx, gy), math.degrees(math.atan2(gy, gx)), cut, mid))
    return out


def wrist_diff(a, b):
    d = abs(a - b) % 180
    return min(d, 180 - d)


def plan_grasp(obj, base, table, h_hint=0.0, force=False, others=(), rot=False):
    """rot: 둥근 플라스틱(컵)을 지난번 방향으로 닫았더니 물체 위에서 닿고 아무것도 안 잡혔음 → 손목을 90도 돌려 계획."""
    la, sa, long_px, short_px = rect_angles(obj['hull'])
    ratio = long_px / max(short_px, 1)
    mask = obj['mask']
    # 긴 물체(병·팩·봉지)인가, 둥근 물체(구긴 종이·비닐 뭉치, 컵)인가
    #   - 앞 보기로 합친 윤곽은 합치기 전 비율도 봄 (12/12 옆으로 누운 두유팩: 원래 1.78 인데 합친 뒤 1.4 아래로 내려가 둥근 물체로 봄)
    #   - 화면 아래로 가장 넓은 곳이 잘렸고 가로로 길면 (아래 줄 폭이 최대 폭의 90% 이상) 반쯤만 보이는 것이라 비율을 믿을 수 없음
    #     → 둥근 물체로 봄 (12/12 뒤집힌 컵: 윗부분만 보여 비율 1.42 → 긴 물체로 보고 6cm 먼 곳을 잡으러 감)
    rows_ = mask.sum(axis=1)
    cut_wide = bool(obj['touches_bottom'] and rows_[-4:].max() >= 0.9 * max(rows_.max(), 1) and abs(la) < 30)
    long_obj = (ratio >= ROUND_RATIO or obj.get('ratio0', 0) >= ROUND_RATIO) and not cut_wide
    # 잡을 지점: 둥근 물체는 윤곽 무게중심.
    # 긴 물체는 최소 외접 사각형(하늘색)의 가운데 선 위, 로봇 쪽 끝에서 END_INSET_CM 안쪽.
    #   - 가운데 선 위라서 대각선으로 놓여도 폭 방향 가운데를 잡음
    #     (12/11 종이팩 대각선: 예전엔 y=455 줄의 마스크 평균을 써서 모서리로 치우침, 사용자 "오른쪽 2cm")
    #   - 화면 아래에 닿든 안 닿든 같은 규칙 (12/11: 안 닿으면 3cm 규칙이 빠져 팩 끝을 잡음)
    #   - 화면 아래로 잘렸으면 실제 끝은 더 아래 → BOTTOM_PICK_Y 를 끝으로 봄 (11/27 USB 성공 기준 유지)
    #   - 단, 물체 전체가 화면 안에 보이면 긴 축 중간을 잡음 (12/11 사용자 요청)
    #   - 그 점이 수직으로 못 내려가는 거리면 기울여 잡는데, 두 손가락 높이 차가 허용(arm_ik dz_max) 안일 때만.
    #     넘으면 아래에서 로봇 쪽으로 허용될 때까지만 당김
    hx, hy = obj['hull'][:, 0, 0], obj['hull'][:, 0, 1]
    whole = hx.min() > 2 and hy.min() > 2 and hx.max() < FRAME_W - 3 and hy.max() < FRAME_H - 3
    whole = obj.get('whole', whole)          # 앞 보기로 합친 윤곽이면 merge_far_view 가 정함 (윤곽이 화면 위로 나감)
    mid = long_obj and whole
    # 물체 높이 h: 지난 시도에서 잰 값(h_hint)이 있으면 그것. 없으면 전체가 보이는 긴 물체만 종류별 기본 높이를 가정
    h_assumed = bool(mid and not h_hint > 0 and obj.get('name') in DEFAULT_H)
    h = DEFAULT_H[obj['name']] if h_assumed else h_hint

    def inside(q):                           # 윤곽 안인가 (합친 윤곽은 화면 밖까지 있어서 마스크 대신 다각형으로 봄)
        return cv2.pointPolygonTest(obj['hull'], (float(q[0]), float(q[1])), False) >= 0
    # 손목: 긴 물체는 짧은 변을 잡게 돌림. 둥근 물체는 항상 90 (손가락이 좌우로 닫힘)
    #   거리(앞뒤) 계산은 1~2cm 틀릴 수 있고 좌우는 가운데로 맞춰 정확함 → 좌우로 닫으면 앞뒤로 틀려도 물체가 손가락 사이에 있음
    #   (12/12 같은 종이 뭉치: 손목 137·153 으로 2번 놓치고 90 으로 잡음. 예전엔 16cm 안에서 비율 1.1 넘으면 돌렸음)
    #   비닐도 항상 90: 모양이 없는 얇은 물체라 어느 방향으로 집어도 되고, 좌우로 닫으면 기울어도 두 손가락 높이가 같음
    #   (12/12: 손목 0·158 로 앞뒤로 집다 2번 놓침 / 손가락 높이 차 때문에 2번 건너뜀)
    soft = obj.get('name') == 'vinyl'
    wrist_est = max(0, min(180, int(round(90 + sa)))) if long_obj and not soft else 90

    def reachable(rr):                       # 두 손가락 수평으로 책상 근처까지 내려갈 수 있나 (벌림 최대 폭 기준, 보수적)
        dp_ = plan_descent(rr, wrist_est, grip_gap(10))
        return dp_['mode'] is not None and (dp_['floor'] is None or dp_['floor'] <= table_at(rr) + 1.0)
    if mid:
        (rcx, rcy), _, _ = cv2.minAreaRect(obj['hull'])
        px, py = float(rcx), float(rcy)
    elif long_obj:
        (rcx, rcy), _, _ = cv2.minAreaRect(obj['hull'])
        c = np.array([rcx, rcy])
        d = np.array([math.cos(math.radians(la)), math.sin(math.radians(la))])
        if d[1] < 0:
            d = -d                                                   # 화면 아래쪽 = 로봇 쪽
        end_y = BOTTOM_PICK_Y if obj['touches_bottom'] else FRAME_H - 1
        end = c.copy()
        for _ in range(1000):                                        # 가운데 선을 따라 로봇 쪽 끝까지
            q = end + d * 2
            if q[1] > end_y or not inside(q):
                break
            end = q
        # 끝에서 가운데 쪽으로 실제 END_INSET_CM 만큼 (가로는 px_per_cm, 세로는 Y_TO_R 로 원근 반영). 가운데를 넘지 않음
        # 물체 윗면 높이(h)만큼 거리 보정한 값으로 잼 (판 기준으로 재면 높은 물체에선 3cm 가 실제보다 짧아짐)
        r0, p = correct_height(y_to_r(end[1], table), h), end.copy()
        for _ in range(1000):
            if np.dot(p - c, d) <= 0:                                # 가운데까지 왔으면 가운데에서 멈춤
                p = c.copy()
                break
            p = p - d * 2
            if math.hypot((p[0] - end[0]) / px_per_cm(r0),
                          correct_height(y_to_r(p[1], table), h) - r0) >= END_INSET_CM:
                break
        px, py = float(p[0]), float(p[1])
    else:
        px, py = obj['cx'], obj['cy']
    r_flat = y_to_r(py, table)
    r = correct_height(r_flat, h)
    notes = []
    if mid:
        notes.append('긴 물체 전체가 보임' + (' (앞 보기로 합침)' if obj.get('far_view') else '') + ' → 긴 축 중간을 잡음'
                     + (f' (높이 {h:.1f}cm 가정: {r_flat:.1f} → {r:.1f}cm)' if h_assumed else
                        f' (잰 높이 {h:.1f}cm: {r_flat:.1f} → {r:.1f}cm)' if h > 0 else ''))
    elif long_obj:
        notes.append('한쪽 끝이 화면 밖 → 로봇 쪽 끝에서 %.0fcm 안쪽을 잡음' % END_INSET_CM)
    anchored = False
    soft_edge = None                         # 비닐의 로봇 쪽 가장자리 거리 (팔이 안 닿을 때 당겨 잡는 한계)
    if not long_obj:
        # 둥근 물체: 거리 = 판에 닿는 로봇 쪽 끝 + 반폭. 화면 중심으로 재면 키 큰 물체 윗부분 때문에 멀게 나옴
        # (12/11 구긴 종이: 아래 끝 18cm인데 중심으로 27.2cm, 폭 9cm → 건너뜀)
        y_b = float(obj['bottom'])
        if obj['touches_bottom']:
            # 아래가 화면 밖으로 잘림: 윤곽을 타원으로 보고, 화면 맨 아래 줄의 폭(c)과 가장 넓은 줄의 폭(W)으로 잘린 끝을 짐작
            #   (거의 안 잘렸으면 c 가 작아 화면 아래 끝 그대로, 많이 잘렸으면 그만큼 아래)
            # 12/12: 높이로 보정하던 방식은 컵 14.2cm·비닐 13.4cm 로 너무 로봇 쪽이 나옴 (사용자 "너무 뒤") → 같은 규칙으로 통일
            rows = mask.sum(axis=1)
            top = int(np.nonzero(rows)[0].min())
            k_cut = math.sqrt(max(0.0, 1 - (float(rows[-4:].max()) / max(float(rows.max()), 1)) ** 2))
            y_c = top + (FRAME_H - 1 - top) / (1 + k_cut)           # 타원 중심 줄
            y_b = max(float(FRAME_H - 1), min(2 * y_c - top, FRAME_H - 1 + CUT_MAX_PX))
        r_bottom = y_to_r(y_b, table)
        half = min(short_px / SIZE_PX_PER_CM / 2, HALF_MAX_CM)
        r_round = r_bottom + half + ROUND_FWD_CM
        # 12/13: 비닐은 크기와 상관없이 보이는 부분의 가운데. 과자봉지(폭 8.5cm, 기준 8.6 에 0.1 모자람)가 앞뒤로 길어서
        #   '로봇 쪽 끝 + 반폭(짧은 변 기준)' = 17.5cm 가장자리를 집다 2번 놓침. 사용자 표시 자리는 약 21.5~22.9cm (가운데 20.2)
        if soft and not obj['touches_bottom']:
            soft_edge = r_bottom
        if soft:
            # 그리퍼보다 훨씬 큰 비닐봉지: 로봇 쪽 끝 + 반폭은 봉지 가장자리라 얇은 끝만 집힘 → 보이는 부분의 가운데를 집음
            # (12/12 1번: 큰 봉지를 13.4cm 가장자리에서 집다 놓침. 가운데는 높이 2cm 로 보고 계산)
            # 화면 아래로 절반 넘게 잘린 비닐도 같음: 안 보이는 쪽을 짐작하지 않고 보이는 부분을 집음
            # (12/12: 화면 아래에 걸친 봉지를 11.9·11.6cm 로 짐작해 책상 위 3cm 에서 닿고 얇은 끝만 집힘)
            r = correct_height(r_flat, DEFAULT_H['vinyl'])
            notes.append(f'거리: 큰 비닐·반쯤 보이는 비닐 → 가장자리({r_round:.1f}cm) 대신 보이는 부분의 가운데 {r:.1f}cm')
            py = float(r_to_y(r, table))
        elif r_round < r_flat:
            notes.append(f'거리: 중심 {r_flat:.1f}cm 대신 로봇 쪽 끝 {r_bottom:.1f}'
                         + (f' (화면 아래로 {y_b - FRAME_H + 1:.0f}px 잘린 것으로 봄)' if obj['touches_bottom'] else '')
                         + f' + 반폭 {half:.1f} + {ROUND_FWD_CM} = {r_round:.1f}cm')
            r = r_round
            py = float(r_to_y(r, table))     # 표시(빨간 점)와 옆 물체 검사를 실제로 잡는 자리에서 (예전엔 윤곽 중심에 그려 4~5cm 어긋나 보임)
        else:
            r = r_flat
        cup_rad = False
        if obj.get('name') == 'plastic':
            # 둥근 플라스틱(컵): 어느 쪽으로 누웠는지에 따라 손가락 방향이 달라야 함 (컵 지름 방향으로 닫아야 쥐어짐)
            #   - 로봇 쪽 가장자리가 곧으면 옆으로 누운 것(옆면이 로봇 쪽) → 가장자리에 직각으로 닫고, 가장자리에서 컵 반지름만큼 안쪽
            #   - 가장자리가 둥글면 바닥·입구가 로봇 쪽 → 손목 90 (좌우로 닫음. 12/12 18.7cm 에서 성공한 방식)
            #   - rot: 그렇게 닫았는데 물체 위에서 닿고 아무것도 안 잡혔으면 다음엔 90도 돌려서
            edge = near_edge_line(mask, obj['cx'], table)
            cup_edge = False
            ax = cup_axis(mask, table) if CUP_AXIS_SIDES and not rot else None
            if ax is not None and not (ax['res'] <= CUP_AXIS_MAX_RES and ax['perp'] - ax['res'] >= CUP_AXIS_MARGIN):
                notes.append(f"컵 축 방향 불확실 (옆선 잔차 {ax['res']}px, 직각 {ax['perp']}px) → 예전 규칙")
                ax = None
            if ax is not None and abs(ax['alpha']) > CUP_RADIAL_DEG and obj['touches_bottom'] and ax['lw'] < CUP_CUT_LW:
                al0 = ax['alpha']
                ax['alpha'] = al0 - 90 if al0 > 0 else al0 + 90
                notes.append(f"컵이 화면 아래로 잘림, 보이는 길이/폭 {ax['lw']} < {CUP_CUT_LW} (윗부분 띠만 보임) → 옆으로 누운 컵으로 봄 "
                             f"(축 {al0:.0f} → {ax['alpha']:.0f}도)")
            if ax is not None and abs(ax['alpha']) > CUP_RADIAL_DEG:
                # 앞뒤로 누운 컵 (입구나 바닥이 로봇 쪽): 아래 가장자리는 입구·바닥 원의 호인데 곧게 보일 수 있음 (12/13 144906)
                #   → 축에 직각(지름 방향)으로 닫고, 컵 길이의 가운데를 잡음. 로봇 쪽 끝(판에 닿음)이 보이면 거기서, 잘렸으면 먼 끝에서 잼
                cup_rad = True
                al = ax['alpha']
                wrist_est = int(round(al)) % 180
                half_r = CUP_LEN / 2 * abs(math.sin(math.radians(al))) + CUP_R * abs(math.cos(math.radians(al)))
                if not obj['touches_bottom']:
                    r_n = y_to_r(float(obj['bottom']), table)
                    r = r_n + half_r + CUP_REACH_ADD
                    how = f'로봇 쪽 끝 {r_n:.1f} + {half_r:.1f} + 팔 보정 {CUP_REACH_ADD}'
                else:
                    y_top = float(np.nonzero(mask.any(axis=1))[0].min())
                    r_f = correct_height(y_to_r(y_top, table), 2 * CUP_R)
                    r = r_f - half_r + CUP_REACH_ADD
                    how = f'로봇 쪽이 화면 밖 → 먼 끝 윗면(y {y_top:.0f}, 높이 {2 * CUP_R:.0f}cm 보정 {r_f:.1f}) - {half_r:.1f} + {CUP_REACH_ADD}'
                py = float(r_to_y(r, table))
                th = math.radians(ax['th'])
                if abs(math.sin(th)) > 0.3:                     # 화면에서 비스듬한 축: 잡을 줄(py)에서 축 위의 가로 위치
                    px = float(ax['c'][0] + (py - ax['c'][1]) * math.cos(th) / math.sin(th))
                notes.append(f"앞뒤로 누운 컵: 축이 책상 위 {al:.0f}도 (옆선 잔차 {ax['res']}/{ax['perp']}px) → 손목 {wrist_est} 로 지름 방향, "
                             f"길이 가운데 {how} = {r:.1f}cm")
                anchored = True
            elif edge is not None and edge[0] and abs(edge[1]) <= 60 and not rot:
                cup_edge = True     # 12/13 보정 2번: 이 규칙(가장자리 + 3.0/cos)이 18.1cm (실제 18.0), 손목도 지름 방향 → 그대로 씀
                _, alpha, r_e = edge
                wrist_est = int(round(alpha)) % 180
                r = r_e + CUP_HALF_CM / math.cos(math.radians(alpha))
                notes.append(f'옆으로 누운 컵: 로봇 쪽 가장자리가 곧음 (책상 위에서 {alpha:.0f}도) → 손목 {wrist_est} 로 지름 방향을 잡음, '
                             f'가장자리 {r_e:.1f}cm + {CUP_HALF_CM / math.cos(math.radians(alpha)):.1f}cm = {r:.1f}cm')
                py = float(r_to_y(r, table))
                anchored = True
            elif rot:
                wrist_est = 0
                r = r_bottom + CUP_HALF_CM
                notes.append(f'지난번에 손목 90 으로 못 잡음 → 손목 0 (앞뒤로 닫음), 로봇 쪽 끝 {r_bottom:.1f}cm + {CUP_HALF_CM}cm = {r:.1f}cm')
                py = float(r_to_y(r, table))
                anchored = True
        if obj.get('name') == 'plastic' and CUP_CENTER:
            # 12/13 컵 시험(run_20261213_134213): 가장자리가 곧게 안 잡히면 손목 90 → 손가락이 컵 긴 방향(입구~바닥 8.5cm)으로 닫혀 2번 빈손.
            #   사용자: "파란색(하늘색) 사각형을 따라 잡아야" → 사각형 짧은 변 방향(컵 지름 방향)으로 닫음. 거의 정사각형(선 컵)이면 90 그대로
            if not rot and not cup_edge and not cup_rad and ax is not None:   # 12/13 자른 컵: 옆선으로 찾은 축 방향
                wrist_est = int(round(ax['alpha'])) % 180
                notes.append(f"컵: 옆선으로 찾은 축 {ax['alpha']:.0f}도 → 손목 {wrist_est} (지름 방향)")
            elif not rot and not cup_edge and not cup_rad and ratio >= CUP_AXIS_RATIO:   # 곧은 가장자리가 보이면 그 방향이 더 정확 (보정 2번)
                wrist_est = max(0, min(180, int(round(90 + sa))))
                notes.append(f'컵: 하늘색 사각형 짧은 변 방향으로 닫음 (손목 {wrist_est}, 긴 변/짧은 변 {ratio:.2f})')
            # 12/13 사용자 표시 (컵 사진 4장, 노란 점): 컵은 보이는 몸통의 가운데를 잡아야 함.
            #   예전 규칙(로봇 쪽 가장자리 + 반폭 또는 + 3cm)은 빨간 점이 컵 앞쪽 가장자리 근처 → 손가락이 컵 앞에서 닫혀 빈손 3번
            #   윤곽 무게중심은 누운 컵 윗면(판 위 약 지름 높이)의 점 → 그 높이로 보정한 거리가 컵 축 바로 위. 손목은 위에서 정한 대로
            r_c = correct_height(r_flat, CUP_TOP_H)
            note_c = f'컵: 보이는 몸통 가운데 (윗면 높이 {CUP_TOP_H}cm 로 보정 {r_flat:.1f} → {r_c:.1f}cm, 예전 규칙 {r:.1f}cm)'
            # 12/13 run_20261213_135034: 위 방식은 사각형 가운데 화소(컵 앞쪽 윗비탈, 약 11.9cm·높이 4.7cm)를 잡을 자리로 써서
            #   축(13.2cm)보다 약 1.8cm 앞 → 한 손가락은 몸통 가운데, 다른 손가락은 컵 밖 앞쪽 (사용자 관찰).
            #   먼 쪽 변 = 카메라에서 컵 뒤쪽 윗면을 스치는 선 → 판에 닿는 점 rf 에서 거리 CUP_R 인 원의 중심(축)을 계산.
            #   앞쪽은 화면 아래로 잘려도 먼 쪽 변은 보임
            side_c = abs(math.sin(math.radians(wrist_est - 90)))      # 1 = 손가락이 앞뒤로 닫힘
            if cup_edge or cup_rad:
                pass
            elif CUP_FAR_EDGE and side_c > 0.7 and obj['touches_bottom']:   # 앞쪽이 잘린 가까운 컵만 (보정 1번 14cm → 13.9). 먼 컵은 먼 쪽 변이 표 밖
                cols = mask[:, max(0, int(px) - 12):int(px) + 13]
                ys_c = np.nonzero(cols.any(axis=1))[0]
                if len(ys_c) and ys_c.min() > 3:
                    rf = y_to_r(float(ys_c.min()), table)
                    cam_r = CAM_R + VIEW_DR
                    L = math.hypot(rf - cam_r, CAM_Z)
                    r_axis = cam_r + ((rf - cam_r) * (CAM_Z - CUP_R) - CUP_R * L) / CAM_Z
                    note_c = (f'컵: 먼 쪽 변(y {int(ys_c.min())} → 판 {rf:.1f}cm)에서 반지름 {CUP_R}cm 원의 중심 {r_axis:.1f}cm'
                              f' + 팔 보정 {CUP_REACH_ADD} = {r_axis + CUP_REACH_ADD:.1f}cm (예전: 가운데 윗면 보정 {r_c:.1f}cm)')
                    r_c = r_axis + CUP_REACH_ADD
            if not cup_edge and not cup_rad and r_c == correct_height(r_flat, CUP_TOP_H):
                r_c = correct_height(r_flat, CUP_CENTER_H)
                note_c = f'컵: 보이는 윤곽 무게중심을 판 위 {CUP_CENTER_H}cm 로 보고 {r_flat:.1f} → {r_c:.1f}cm (놓아서 잰 값에 맞춤)'
            if cup_edge or cup_rad:
                r_c = r
                note_c = f'컵: {"곧은 가장자리" if cup_edge else "앞뒤로 누운 컵"} 규칙 거리 {r:.1f}cm 그대로'
            notes.append(note_c)
            r = r_c
            py = float(r_to_y(r, table))
            anchored = True
    else:
        # 긴 물체: 잡을 점(px) 세로줄에서 물체의 로봇 쪽 가장자리가 보이면 (화면 아래로 안 잘림) 그 가장자리 기준으로 거리를 정함.
        # 가장자리는 판에 닿아 있어 거리가 믿을 만함. 물체 윗면 위의 점은 높이만큼 멀게 계산됨
        #   (12/12 옆으로 누운 두유팩: 가장자리 13.8cm 인데 21.6cm 로 계산 → 손가락 높이 차 3.2cm 로 '못 잡음')
        side = abs(math.sin(math.radians(wrist_est - 90)))         # 1 = 손가락이 앞뒤로 닫힘, 0 = 좌우로 닫힘
        cols = mask[:, max(0, int(px) - 12):int(px) + 13]
        ys = np.nonzero(cols.any(axis=1))[0]
        if len(ys) and ys.max() < FRAME_H - 3 and (soft or side > 0.7):
            r_edge = y_to_r(float(ys.max()), table)
            if soft:
                # 비닐 (손목 90): 가장자리에서 3cm 안쪽. 좌우로 집으니 앞뒤 위치는 덜 중요하고, 가장자리만 피하면 됨
                half = 3.0
                soft_edge = r_edge
                notes.append(f'비닐: 로봇 쪽 가장자리 {r_edge:.1f}cm + {half:.1f}cm = {r_edge + half:.1f}cm')
            else:
                # 옆으로 누운 병·팩 (손가락이 앞뒤로 닫힘): 앞뒤 위치가 1cm만 틀려도 한 손가락이 물체 위에 내려앉음
                # → 가까운 손가락이 가장자리 0.5cm 밖에 내려오게. 그리퍼가 기울면 두 손가락의 앞뒤 간격이 cos(기울기)만큼 줄어듦
                dz_lim = ROLL_DZ_MAX if obj.get('name') == 'plastic' else None
                half = (grip_gap(10) / 2 - 0.5) / side
                tilt0 = plan_descent(r_edge + half, wrist_est, grip_gap(10), dz_lim)['tilt'] or 0
                half = (grip_gap(10) / 2 * math.cos(math.radians(tilt0)) - 0.5) / side
                notes.append(f'옆으로 누운 긴 물체: 로봇 쪽 가장자리 {r_edge:.1f}cm + {half:.1f}cm = {r_edge + half:.1f}cm '
                             f'(가까운 손가락이 가장자리 밖에 내려오게)')
            r = r_edge + half
            py = float(r_to_y(r, table))
            anchored = True
    # 너무 먼 긴 물체(병, 팩): 긴 축을 따라 로봇 쪽으로 옮겨서 끝부분을 잡음 (11/27 음료 팩, 11/30 병)
    # 기울여 잡을 수 있으면 당기지 않고, 못 하면 기울여 잡을 수 있게 될 때까지만 당김
    # (12/11: 무조건 16cm 까지 당기다 팩 끝을 잡음 / 손목 65 대각선 팩은 중간에서 높이 차 0.9cm 로 포기)
    if long_obj and not anchored and not reachable(r):
        d = np.array([math.cos(math.radians(la)), math.sin(math.radians(la))])
        if d[1] < 0:
            d = -d
        p = np.array([px, py])
        while True:
            q = p + d * 5
            margin = GRIP_MARGIN_CM * px_per_cm(y_to_r(q[1], table))
            end = q + d * margin
            if end[1] >= FRAME_H or not inside(end):
                break
            p = q
            rp = correct_height(y_to_r(p[1], table), h)
            if reachable(rp):
                break
        if p[1] != py:
            notes.append(f'두 손가락 수평으로 책상까지 내려갈 수 있게 로봇 쪽으로 당김 (y {py:.0f} → {p[1]:.0f}, '
                         f'{r:.1f} → {correct_height(y_to_r(p[1], table), h):.1f}cm)')
        px, py = float(p[0]), float(p[1])
        r = correct_height(y_to_r(py, table), h)
    # 12/13 세운 플라스틱 병(야구르트): 바닥이 판에 닿는 앞 변(둥근 선)이 보이고, 둥글거나 앞뒤로 긴 모양
    #   → 바닥 앞 변 + 반지름이 병 축. 위에서 내려오지 않고 뒤에서 목을 옆으로 잡음 (grasp.grasp_side)
    #   (141018·141523: 위에서 내려가다 그리퍼에 걸려 넘어짐 4번. 곧은 앞 변 = 옆으로 누운 컵은 제외)
    stand = None
    if STAND_SIDE and obj.get('name') == 'plastic' and not obj['touches_bottom'] and not soft:
        e2 = near_edge_line(mask, obj['cx'], table)
        straight2 = bool(e2 is not None and e2[0] and abs(e2[1]) <= 60)
        ys_a, xs_a = np.nonzero(mask)
        yb = int(ys_a.max())
        r_near = y_to_r(float(yb), table)
        r_axis = r_near + STAND_R + STAND_REACH_ADD
        w_st = short_px / px_per_cm(r_axis)
        # 실제 폭: 윤곽 아래 30%(판에 닿은 쪽)의 좌우 폭을 판 위 좌표로 (사진 폭 환산은 실제보다 1.4~1.6배 커서 컵과 병을 못 가름)
        import box_plan as _bp
        band_s = ys_a >= yb - 0.3 * (yb - int(ys_a.min()))
        _, gs_s = _bp.pix_to_ground(xs_a[band_s], ys_a[band_s], FWD if VIEW_DR else OBS)
        w_true_st = float(gs_s.max() - gs_s.min())
        if w_true_st > STAND_MAX_TRUE_W and w_st <= STAND_MAX_W:
            notes.append(f'세운 병 모양이지만 실제 폭 {w_true_st:.1f}cm > {STAND_MAX_TRUE_W} → 병이 아님 (컵 등)')
            w_st = STAND_MAX_W + 1
        if not straight2 and (not long_obj or abs(sa) <= STAND_SA_MAX) and w_st > STAND_MAX_W:
            notes.append(f'세운 병 모양이지만 폭 {w_st:.1f}cm > {STAND_MAX_W} → 누운 컵으로 봄')
        if not straight2 and (not long_obj or abs(sa) <= STAND_SA_MAX) and w_st <= STAND_MAX_W:
            xb = float(xs_a[ys_a >= yb - 6].mean())
            notes.append(f'세운 병으로 봄: 바닥 앞 변 y {yb} → {r_near:.1f}cm + 반지름 {STAND_R} + 팔 보정 {STAND_REACH_ADD} = {r_axis:.1f}cm, '
                         f'뒤에서 목({STAND_NECK_H}cm)을 옆으로 잡음 (이전 계획 {r:.1f}cm 손목 {wrist_est})')
            px, py, r = xb, float(r_to_y(r_axis, table)), r_axis
            wrist_est = 90
            stand = {'r_axis': round(r_axis, 1), 'neck_h': STAND_NECK_H}
            if not side_reachable(r_axis, STAND_NECK_H):
                # 12/13 160732: 23cm 선 옆 요구르트병 축 28.3cm → 옆으로 잡는 자세가 안 닿음 (27.7 까지). 사용자 "모두 잡아야 돼"
                #   → 목을 축보다 최대 1cm 앞(로봇 쪽)에서 쥠 (닫으면서 병이 조금 끌려옴)
                for d in (0.5, 1.0):
                    if side_reachable(r_axis - d, STAND_NECK_H):
                        notes.append(f'세운 병 옆 잡기가 {r_axis:.1f}cm 는 안 닿음 → {d}cm 당겨 {r_axis - d:.1f}cm')
                        r = r_axis = r_axis - d
                        py = float(r_to_y(r, table))
                        stand['r_axis'] = round(r_axis, 1)
                        break
    sliver = bool(obj.get('touches_bottom') and obj['bbox'][3] < SLIVER_PX)
    if sliver:
        # 12/13 151346: 이런 조각을 컵 규칙으로 계산해 요구르트병에 그리퍼가 들어감 → 그 뒤 제외했더니 155435 에서 구긴 종이를 남기고 끝냄
        ys_s, xs_s = np.nonzero(mask)
        r_top = y_to_r(float(ys_s.min()), table)
        r = max(R_MIN_GRASP, r_top - SLIVER_IN_CM)
        notes.append(f"화면 아래 끝에 조금만 보임 (높이 {obj['bbox'][3]:.0f}px, 로봇 바로 앞): 먼 쪽 끝 {r_top:.1f}cm - {SLIVER_IN_CM} = {r:.1f}cm 를 손가락 좌우로 수직으로 잡음")
        px, py = float(xs_s.mean()), float(r_to_y(r, table))
        wrist_est, stand, mid, h = 90, None, False, 0.0
    # Task 2 (12/13): 모든 물체를 가운데 기준으로 잡음 — 사용자 "짧은 쪽을 잡아야 하고 긴 쪽의 중간을 잡는 게 가장 좋아",
    #   "플라스틱 컵은 처음에 너무 끝을 잡아서 안 잡혔어. 다른 물건도 종이팩처럼 중간을 잡는 게 가장 정확해"
    #   예전 규칙(로봇 쪽 끝 + 반폭, 끝에서 5cm, 가장자리 + 3cm)은 가까운 쪽 거리 표 오차(최대 3.3cm)와 겹쳐 물체의 끝을 집음.
    #   1) 길쭉한 물체(종이팩·상자·누운 컵·병): box_plan — 긴 변 방향의 직각으로 닫고, 긴 쪽은 보이는 부분의 중간,
    #      짧은 쪽은 로봇 쪽 가장자리(판에 닿은 변) 기준
    #   2) 그 밖(구긴 종이·비닐·둥글게 보이는 컵): 윤곽 전체를 판 위 좌표로 바꾼 가운데. 손목은 위에서 정한 대로
    #   거리는 실측 카메라 모델로 직접 계산. 세운 병(옆에서 잡기)·화면 아래 조각은 그대로
    box_dir, true_w, box_mid, box_base = None, None, False, None
    if BOX_WRIST and stand is None and not sliver:
        import box_plan as _bp
        jv = FWD if VIEW_DR else OBS
        # 플라스틱은 세운 컵처럼 높이 때문에 앞뒤로 길어 보이는 경우를 확인 (tall). 종이는 앞뒤로 누운 종이팩과 구별이 안 돼 그대로
        bp = None if soft else _bp.box_plan(mask, base, jv, grip_gap(10), tall=obj.get('name') == 'plastic')
        if bp is not None:
            w_old = wrist_est
            r, wrist_est, box_base = bp['r'], bp['wrist'], bp['base']
            px, py = bp['img_pt']
            box_dir = (bp['img_angle'], bp['width'])
            if bp.get('squat') and not bp['near_cut'] and min(w_old, 180 - w_old) <= SQUAT_KEEP_WRIST:
                # 로봇 쪽 가장자리가 곧은 물체(옆으로 누운 컵): 예전 규칙대로 지름 방향(앞뒤)으로 닫음. 거리만 새 규칙
                #   (12/13 191432 6번: 넘어진 컵을 손목 5 · 22.9cm 로 잡음. 좌우로 닫으면 컵 길이 5.3cm 에 간격 6cm 라 여유 0.35cm)
                wrist_est, box_dir = w_old, (float(w_old - 90), bp['width'])
                notes.append(f'로봇 쪽 가장자리가 곧음 → 손목은 예전 규칙대로 {w_old} (앞뒤로 닫음)')
            true_w = None if bp['near_cut'] else bp['width']
            h, h_assumed, mid = 0.0, False, False
            notes.extend(bp['notes'])
        else:
            ys_v, xs_v = np.nonzero(mask)
            kv = max(1, len(xs_v) // 6000)
            gx_v, gs_v = _bp.pix_to_ground(xs_v[::kv], ys_v[::kv], jv)
            xc, sc = float(gx_v.mean()), float(gs_v.mean())
            r_v = math.hypot(xc, sc)
            h_c = DEFAULT_H.get(obj.get('name'), 3.0)
            r_v -= (r_v - _bp.cam_pose(jv)[0][0]) * (h_c / 2) / _bp.CAM_H_ABOVE     # 윗면이 멀리 보이는 만큼 (높이의 절반)
            notes.append(f'가운데: 윤곽 전체를 판 위 좌표로 바꾼 가운데 (높이 {h_c}cm 의 절반 보정) → {r_v:.1f}cm (예전 규칙 {r:.1f}cm)')
            ic = int(np.argmin((gx_v - xc) ** 2 + (gs_v - sc) ** 2))
            r, box_base = r_v, base - math.degrees(math.atan2(sc, xc))
            px, py = float(xs_v[::kv][ic]), float(ys_v[::kv][ic])
    grasp_base = int(round(base - (px - FRAME_W / 2) / PX_PER_DEG))
    if box_base is not None:
        grasp_base = int(round(box_base))
    wrist = wrist_est
    # 손가락이 닫히는 화면 방향과 그 직각 방향 (둥근 물체는 손목 90 = 화면 가로로 닫힘)
    grip_dir, across = (sa, la) if long_obj and not soft else (float(wrist - 90), float(wrist))
    width = short_px / px_per_cm(r)
    if box_dir is not None:                                       # 방향을 바꿨으면 그 방향의 폭·화면 방향으로
        grip_dir, across, width = float(box_dir[0]), float(box_dir[0]) + 90.0, box_dir[1]
    wrist_box = wrist
    close = CLOSE_NARROW if width < NARROW_CM else CLOSE_NORMAL
    # 벌리는 폭: 물체 폭 + 양쪽 여유, 단 옆 물체에 손가락이 닿지 않는 만큼까지만
    cl = side_clearance(np.array([px, py]), grip_dir, across, others, px_per_cm(r))
    room = 2 * (min(cl) - FINGER_CM - NEIGHBOR_SAFE_CM)          # 옆 물체 기준 최대 간격
    # (force: 옆 물체와 가까워도 시도할 때는 벌림을 줄이지 않음. 줄이면 손가락이 물체 위에 내려앉아 못 잡음)
    # 12/12: 물체 폭에 맞춰 벌리던 것을 항상 최대로 (옆 물체가 가까울 때만 줄임). 화면에 일부만 보이는 물체는 폭이 작게 재져서
    #   큰 비닐봉지에 4.9·5.5cm 만 벌리고 내려가 봉지 위에 얹힘. 넓게 벌려서 손해 볼 것이 없음
    gap = min(grip_gap(10), float('inf') if force else room)
    open_angle = max(10, min(170, grip_angle(gap)))
    if close - open_angle < 20:                                  # 너무 조금 닫히지 않게
        close = min(170, open_angle + 40)
    if room < grip_gap(10) and not force:
        notes.append(f'옆 물체 때문에 덜 벌림 (양쪽 여유 {min(cl):.1f}cm → 간격 {gap:.1f}cm)')
    # 내려가는 방법: 수직(약 10~16cm), 아니면 손가락이 좌우로 닫힐 때만 기울여서 (arm_ik.descent_plan)
    # 옆으로 누운 플라스틱(병): 단면이 둥글어 기운 채로 지름을 가로질러 쥘 수 있음 → 높이 차 허용을 ROLL_DZ_MAX 까지
    dz_max = ROLL_DZ_MAX if anchored and obj.get('name') == 'plastic' else None
    # 12/13 142949: 비스듬히 누운 음료팩(19.1cm 손목 0)이 '수직 안 됨 + 앞뒤로 닫으면 기울일 수 없음' → 5라운드 건너뜀.
    #   팩은 높이 약 4cm 상자라 앞뒤 손가락 높이 차 2cm 여도 옆면을 쥠 → 긴 종이(팩)도 ROLL_DZ_MAX 까지 허용
    if (long_obj or box_dir is not None) and obj.get('name') == 'paper':
        dz_max = ROLL_DZ_MAX
    dp = plan_descent(r, wrist, gap, dz_max)
    if soft and dp['mode'] is None and soft_edge is not None:
        # 12/13 151957: 투명 봉지 가장자리 25.5cm + 3 = 28.5cm → 팔이 안 닿아 건너뜀 (그 회차 종이는 27.8cm 에서 잡음)
        #   비닐은 얇고 커서 가장자리 가까이를 집어도 끌려옴 → 가장자리 + VINYL_MIN_IN 까지 로봇 쪽으로 당기며 닿는 거리를 찾음
        rr = round(r - 0.5, 1)
        while rr >= soft_edge + VINYL_MIN_IN:
            d2 = plan_descent(rr, wrist, gap, dz_max)
            if d2['mode'] is not None:
                notes.append(f'비닐: {r:.1f}cm 는 팔이 안 닿음 → 로봇 쪽으로 당겨 {rr:.1f}cm (가장자리 {soft_edge:.1f} + {rr - soft_edge:.1f}cm)')
                r, dp = rr, d2
                py = float(r_to_y(r, table))
                break
            rr = round(rr - 0.5, 1)
    long_cm = long_px / px_per_cm(r)
    grip_deg = grip_dir                                           # 손가락이 닫히는 화면 방향
    cl2 = side_clearance(np.array([px, py]), la, sa, others, px_per_cm(r))   # 긴 축 방향의 옆 물체
    room2 = 2 * (min(cl2) - FINGER_CM - NEIGHBOR_SAFE_CM)
    if long_obj and not soft and dp['mode'] is None and long_cm + 2 * MIN_MARGIN_CM <= min(grip_gap(10), room2):
        # 짧은 변으로 잡으면 손가락이 앞뒤로 닫혀 기울기 때문에 못 잡음 → 긴 변이 그리퍼에 들어가면 긴 변으로
        w2 = max(0, min(180, int(round(90 + la))))
        g2 = min(long_cm + 2 * OPEN_MARGIN_CM, grip_gap(10), room2)
        dp2 = plan_descent(r, w2, g2)
        if dp2['mode'] is not None:
            notes.append(f'짧은 변은 기울기 때문에 안 돼서 긴 변({long_cm:.1f}cm)으로 잡음 (손목 {wrist} → {w2})')
            wrist, gap, width, dp, cl, room = w2, g2, long_cm, dp2, cl2, room2
            grip_deg = la
            open_angle = max(10, min(170, grip_angle(gap)))
            close = CLOSE_NARROW if width < NARROW_CM else CLOSE_NORMAL
            if close - open_angle < 20:
                close = min(170, open_angle + 40)
    if dp['mode'] is None and stand is None:
        # 12/13 155435: 주스팩 21.5cm 손목 0 → 손가락 높이 차 3.2cm 로 건너뛰고 남긴 채 끝냄. 사용자 "모두 잡아야 돼"
        d2 = plan_descent(r, wrist, gap, LAST_DZ_MAX)
        if d2['mode'] is not None:
            notes.append(f"건너뛰지 않음: 손가락 높이 차 {d2['dz']}cm 까지 허용하고 기울여 잡음 (마지막 수단)")
            dp, dz_max = d2, LAST_DZ_MAX
    if dp['mode'] is None and stand is None:
        edge = soft_edge if soft_edge is not None else r - PULL_MAX_CM
        rr = round(r - 0.5, 1)
        while rr >= max(R_MIN_GRASP, edge + VINYL_MIN_IN):
            d2 = plan_descent(rr, wrist, gap, LAST_DZ_MAX)
            if d2['mode'] is not None:
                notes.append(f"건너뛰지 않음: {r:.1f}cm 는 팔이 안 닿음 → 로봇 쪽으로 당겨 {rr:.1f}cm")
                r, dp, dz_max = rr, d2, LAST_DZ_MAX
                py = float(r_to_y(r, table))
                break
            rr = round(rr - 0.5, 1)
    if dp['mode'] in ('tilt', 'tilt_var'):
        notes.append(f"수직이 안 되는 거리 → {dp['tilt']}도 기울여 잡음 (두 손가락 높이 차 {dp['dz']}cm"
                     + (f', 둥근 병이라 {ROLL_DZ_MAX}cm 까지 허용' if dz_max and dp['dz'] > 1.5 else '') + ')')
    if dp['floor'] is not None and dp['floor'] > table_at(r) + 0.5:
        notes.append(f"이 거리에서는 모델 높이 {dp['floor']}cm까지만 내려감 (책상 {table_at(r):.1f}) → 아주 납작한 물체는 놓칠 수 있음")
    if obj.get('name') in CLOSE_BY_CLS and close < CLOSE_BY_CLS[obj['name']]:
        notes.append(f"{obj['name']}: 닫기 {close} → {CLOSE_BY_CLS[obj['name']]} (더 꽉)")
        close = CLOSE_BY_CLS[obj['name']]
    # 넓이 판정용 폭: 병처럼 누운 원통은 가장 넓은 곳이 책상 위 (폭/2) 높이라 카메라에 가까워 넓게 보임 → 그만큼 줄임
    # (12/11 페트병 6.6cm 로 재져 건너뜀. 높이 반영하면 약 5.3cm). 벌림 폭 계산은 그대로 (넉넉하게)
    width_h = width / (1 + width / (2 * CAM_Z))
    skip = None
    if width_h > MAX_WIDTH_CM:
        # 12/12 사용자: 시험 물체는 전부 잡히는 크기로 재서 둠 → 폭으로는 건너뛰지 않고 최대로 벌려 시도
        # (구긴 봉지·종이는 눌려서 잡힘. 폭 측정은 높이·원근 때문에 실제보다 크게 나오기 쉬움)
        notes.append(f'폭 약 {width:.1f}cm로 재짐: 그리퍼(최대 약 6cm)보다 넓지만 최대로 벌려 시도')
    if dp['mode'] is None:
        skip = f'거리 {r:.1f}cm 손목 {wrist}: {dp["why"]}'
    elif room < min(width + 2 * MIN_MARGIN_CM, grip_gap(10)) and not force:   # 옆 물체 때문에 손가락 들어갈 자리가 없음
        # 그리퍼는 최대 약 6cm 까지만 벌어지므로 그보다 넓게 재진 물체도 6cm 자리만 있으면 됨
        # (12/12 사과팩: 양쪽 6.6cm 여유인데 폭 10.8cm 로 재져 '옆 물체와 너무 가까움')
        skip = f'옆 물체와 너무 가까움 (손가락이 들어갈 자리 부족, 여유 {min(cl):.1f}cm)'
    if stand is not None and skip is not None and skip.startswith('거리'):
        skip = None                           # 위에서 내려가는 자세는 안 돼도 옆으로 잡는 자세는 grasp_side 가 따로 확인
    return {'base': grasp_base, 'r': round(r, 1), 'wrist': wrist, 'mode': 'side' if stand else dp['mode'], 'tilt': dp['tilt'],
            'stand': stand,
            'open': open_angle, 'gap_cm': round(gap, 1),
            'clear_cm': [round(c, 1) if c != float('inf') else None for c in cl],
            'close': close, 'width_cm': round(width, 1),
            'width_true_cm': round(true_w, 1) if true_w is not None and wrist == wrist_box else None,   # 닫는 방향의 폭 (실측 카메라 환산)
            'box_dir': bool(box_dir),
            'long_deg': round(la), 'short_deg': round(sa), 'grip_deg': round(grip_deg), 'ratio': round(ratio, 2), 'point': (round(px), round(py)),
            'grip_up': CUP_GRIP_UP if (not long_obj and obj.get('name') == 'plastic' and CUP_CENTER) else 0.0,
            'h_hint': h_hint, 'h_used': round(float(h), 1), 'h_assumed': h_assumed, 'mid': bool(mid or box_mid), 'dz_max': dz_max,
            'skip': skip, 'notes': notes,
            'cls': obj.get('name'), 'conf': obj.get('conf'), 'shape': obj.get('shape', 'rule')}


def choose_plan(objs, base, table, h_hint=0.0, force=False, first=None, rot=False):
    """가까운 물체부터 계획해 보고, 잡을 수 있는 첫 물체를 고름. 없으면 맨 앞 물체의 계획(건너뛴 이유 포함).
    first: 이 물체(가운데로 맞춘 목표)와 가장 가까운 물체를 맨 앞에 둠."""
    order = sorted(objs, key=lambda o: (o['bottom'], o['area']), reverse=True)
    if first is not None and order:
        f = min(order, key=lambda o: abs(o['cx'] - first['cx']) + abs(o['bottom'] - first['bottom']))
        order = [f] + [o for o in order if o is not f]
    first = None
    for o in order:
        others = [q for q in objs if q is not o]
        plan = plan_grasp(o, base, table, h_hint, force, others, rot=rot and o is order[0])
        if first is None:
            first = (o, plan)
        if plan['skip'] is None:
            if o is not order[0]:
                plan['notes'].append(f"가장 가까운 물체는 건너뜀: {first[1]['skip']}")
            return o, plan
    return first if first else (None, None)


def draw_plan(img, obj, plan):
    vis = img.copy()
    if obj is not None:
        if 'box' in obj:
            x1, y1, x2, y2 = obj['box']
            cv2.rectangle(vis, (x1, y1), (x2, y2), (0, 200, 255), 2)
            cv2.putText(vis, f"{obj['name']} {obj['conf']:.2f} [{obj['shape']}]", (x1 + 3, max(y1 - 6, 64)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 200, 255), 2)
        cv2.drawContours(vis, [obj['hull']], -1, (0, 255, 0), 2)
        box = cv2.boxPoints(cv2.minAreaRect(obj['hull'])).astype(int)
        cv2.drawContours(vis, [box], -1, (255, 200, 0), 1)
    cv2.line(vis, (FRAME_W // 2, 0), (FRAME_W // 2, FRAME_H), (255, 0, 255), 1)
    if plan:
        cv2.circle(vis, plan['point'], 6, (0, 0, 255), -1)
        txt = (f"base {plan['base']}  r {plan['r']}cm  wrist {plan['wrist']}  open {plan['open']}"
               f"({plan['gap_cm']}cm)  close {plan['close']}  w {plan['width_cm']}cm")
        g = math.radians(plan.get('grip_deg', plan['short_deg']))
        u = np.array([math.cos(g), math.sin(g)])
        half = plan['gap_cm'] / 2 * px_per_cm(plan['r'])
        p = np.array(plan['point'], float)
        for sgn in (1, -1):                                       # 벌린 손가락 위치 표시
            f = (p + sgn * half * u).astype(int)
            cv2.circle(vis, tuple(int(c) for c in f), 5, (255, 0, 0), -1)
        cv2.putText(vis, txt, (8, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 0, 255), 2)
        if plan['skip']:
            cv2.putText(vis, 'SKIP', (8, 48), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)
    return vis


# ---------- 잡혔는지 확인 ----------
def hold_iou(img_a, img_b):
    """팔을 돌리기 전후 사진에서, 같은 자리에 겹쳐 남은 물체의 IoU 최댓값.
    책상 위 물체는 돌린 만큼(약 170px) 밀려나고, 그리퍼에 잡힌 물체는 카메라와 함께 움직여 제자리."""
    best = 0.0
    # 잡힌 물체는 그리퍼 위치(화면 가운데 아래)에 보임. 화면 구석에 늘 보이는 것(그리퍼 끝·케이블)은 제외
    # (11/27 스캔 사진 오른쪽 아래 구석 조각이 팔을 돌려도 제자리 → 잡힌 것으로 잘못 판정했었음)
    for a in [o for o in detect_objects(img_a) if HOLD_X[0] <= o['cx'] <= HOLD_X[1]]:
        for b in detect_objects(img_b):
            inter = int((a['mask'] & b['mask']).sum())
            union = int((a['mask'] | b['mask']).sum())
            best = max(best, inter / union if union else 0.0)
    return best


# ---------- 로봇 ----------
class Robot:
    def __init__(self):
        from capture_sweep import Arm
        from detect_yolo import open_camera
        self.arm = Arm()
        self.cam = open_camera()
        self.cur = None

    def go(self, q, ms=None, settle=0.2):
        if ms is None:
            jump = max(abs(a - b) for a, b in zip(q, self.cur)) if self.cur else 60
            ms = max(400, int(jump * 15))                # 12/11 600/25 → 400/15 (속도 올림)
        self.cur = self.arm.write6(list(q), ms)
        time.sleep(ms / 1000 + settle)

    def look(self, base, ms=None, fwd=False):
        """fwd: 앞 보기 자세 (관찰 자세와 높이·카메라 각도 같고 FWD_DR 앞).
        둘러보기 칸 사이(1번 15도, 줄 바꿈 관절 25도)는 LOOK_MS_MIN·LOOK_SETTLE_S 로 빠르게
        (12/13 사용자: "ㄹ 경로로 탐색 너무 오래 걸려. 더 빨리 움직여" — 한 칸 0.9초 → 약 0.6초)."""
        q = [base, *(FWD if fwd else OBS), OBS_WRIST, OBS_GRIP]
        if ms is None:
            jump = max(abs(a - b) for a, b in zip(q, self.cur)) if self.cur else 60
            self.go(q, max(LOOK_MS_MIN, int(jump * LOOK_MS_PER_DEG)), LOOK_SETTLE_S)
        else:
            self.go(q, ms)
        return self.frame()

    def frame(self):
        f = None
        for _ in range(5):                      # 이동 중에 쌓인 흔들린 프레임 버림
            ok, f = self.cam.read()
        if f is None:
            raise SystemExit('카메라 프레임 읽기 실패')
        return f

    def close(self):
        self.cam.release()


def clamp_base(b):
    return int(max(BASE_RANGE[0], min(BASE_RANGE[1], round(b))))


LOOK_MS_MIN, LOOK_MS_PER_DEG, LOOK_SETTLE_S = 280, 12, 0.1   # 둘러보기 이동 (예전 go 기본 400ms·15ms/도·0.2초)
EARLY_CX_PX = 200             # 바로 잡으러 가는 물체: 화면 끝에 안 걸치거나, 중심이 화면 가운데에서 이만큼 안


def scan_order(start):
    """12/13 사용자: 한 바퀴 다 돌지 말고 첫 화면에 물체가 있으면 바로 잡음, 없으면 한 칸·두 칸 옆으로.
    start 에 가장 가까운 둘러보기 각도부터 좌우로 번갈아 넓혀 감."""
    s = min(SCAN_BASES, key=lambda b: abs(b - start))
    i = SCAN_BASES.index(s)
    out = [s]
    for d in range(1, len(SCAN_BASES)):
        for j in (i + d, i - d):
            if 0 <= j < len(SCAN_BASES):
                out.append(SCAN_BASES[j])
    return out


def scan_path():
    """ㄹ 모양 둘러보기 순서 [(1번, 먼 줄인가)]: 먼 줄 왼쪽(1번 135)→오른쪽(45), 가까운 줄 오른쪽→왼쪽.
    1번 각도가 클수록 화면(로봇이 보는 방향)의 왼쪽. SCAN_ROWS 가 False 면 가까운 줄만."""
    if not SCAN_ROWS:
        return [(b, False) for b in SCAN_BASES]
    return [(b, True) for b in reversed(SCAN_BASES)] + [(b, False) for b in SCAN_BASES]


def scan_cycle(start=None):
    """start=(1번, 먼 줄인가) 에서 가장 가까운 칸부터 ㄹ 순서로 한 바퀴 (끝까지 가면 처음으로). None 이면 왼쪽 위부터.
    물체를 잡은 다음 라운드는 그 칸부터 봄 (물체가 모여 있는 쪽, 잡은 물체 옆 물체가 같은 화면에 있는 경우가 많음)."""
    path = scan_path()
    if start is None:
        return path
    b0, f0 = start
    i = min(range(len(path)), key=lambda k: (path[k][1] != (bool(f0) and SCAN_ROWS), abs(path[k][0] - b0)))
    return path[i:] + path[:i]


def view_name(b, fwd=False):
    return (f"{'먼 줄' if fwd else '가까운 줄'} 1번 {b:3d}") if SCAN_ROWS else f'1번 {b:3d}'


_TAB = []


def est_r(o):
    """물체 아래 끝(판에 닿는 곳) 거리 대략값 — 다른 자세에서 찍은 사진끼리 '가까운 물체'를 비교할 때."""
    if not _TAB:
        _TAB.append(load_table())
    return y_to_r(o['bottom'], _TAB[0]) + o.get('dr', 0.0)


def find_and_center(robot, ep, bases, try_no, keep=None, rank=None, why=None, early=False):
    """둘러보며 가장 가까운 물체를 찾고 화면 가운데로 맞춤 → (base, 물체, 사진).
    keep(물체, 1번 각도) → False면 그 물체는 무시 (run_wrist_task: 이미 수거 위치에 놓은 물체).
    rank(물체, 1번 각도) → 숫자, 작을수록 먼저 (run_wrist_task: 처음 보는 물체 0, 포기했던 물체는 실패 횟수). 같으면 가까운 물체.
    why(물체, 1번 각도) → keep 이 뺀 이유 (출력용. 12/12 사용자: 건너뛴 병이 '물체 없음'으로 나와 인식이 안 된 줄 앎)."""
    # bases: 1번 각도 목록(예전, 관찰 자세만) 또는 (1번, 먼 줄인가) 목록 (scan_cycle, 12/13 ㄹ 둘러보기)
    views = [v if isinstance(v, tuple) else (v, False) for v in bases]
    cache = {}                                       # 같은 사진을 YOLO 에 여러 번 넣지 않음 (예전: 찾기·고르기·이유 출력에 2~3번)

    def detect(img, near_y, fwd):
        k = (id(img), near_y, fwd)
        if k not in cache:
            cache[k] = (img, find_objects(img, near_y, FWD_DR if fwd else 0.0))   # img 를 같이 둬서 id 가 재사용되지 않게
        return cache[k][1]

    def objects_at(img, b, near_y=NEAR_Y, fwd=False):
        return [o for o in detect(img, near_y, fwd) if keep is None or keep(o, b)]
    shots = []
    early = early and not hasattr(DETECTOR, 'prefill')   # Claude 인식은 사진을 한 번에 물어보므로 다 찍음
    for i, (b, fwd) in enumerate(views):
        img = robot.look(b, 1000 if i == 0 else None, fwd=fwd)
        ep.save(f"try{try_no}_scan_{'f' if fwd else ''}b{b:03d}.jpg", img)
        shots.append((b, img, fwd))
        if early:
            # 처음 보는 물체가 화면 끝에 걸치지 않고 보이면 더 돌지 않음 (끝에 걸친 것만 보이면 옆 칸에서 온전히 보일 수 있어 계속)
            # 12/13 142949: 큰 음료팩은 어느 화면에서나 좌우 끝에 걸쳐 7칸을 다 돎 → 중심이 화면 가운데 근처면 끝에 걸쳐도 됨
            fresh = [o for o in objects_at(img, b, fwd=fwd) if (rank is None or rank(o, b) == 0)
                     and (not at_edge(o) or abs(o['cx'] - FRAME_W / 2) <= EARLY_CX_PX)]
            if fresh:
                if i == 0:
                    print(f'  첫 화면({view_name(b, fwd).strip()})에 물체 있음 → 바로 잡으러 감')
                else:
                    print(f'  {i + 1}번째 화면({view_name(b, fwd).strip()})에서 물체 찾음 → 더 돌지 않음')
                break
    if hasattr(DETECTOR, 'prefill'):                 # Claude 인식: 둘러본 사진을 한 번에 물어봄
        DETECTOR.prefill([s[1] for s in shots], [view_name(b, f).strip() for b, _, f in shots])
    def skipped_at(img, b, fwd=False):               # keep 이 뺀 물체와 이유 (출력용)
        return [(o, why(o, b)) for o in detect(img, NEAR_Y, fwd) if why is not None and why(o, b)]
    best = pick_target(shots, objects_at, rank, skipped_at)
    if best is None:
        return None
    b, o, img, fwd = best                            # 가운데 맞추기도 찾은 자세(줄) 그대로. 물체의 'dr' 로 부르는 쪽이 앎

    lost_why = [None]                                # 돌린 화면에 같은 물체가 있는데 keep 이 뺐으면 그 이유 (예: 색종이 위)

    def match(nb):
        """1번 nb 로 돌려 찍고, 돌린 만큼 옮겨진 자리 근처의 물체 → (사진, 물체) 또는 (사진, None)."""
        img2 = robot.look(nb, fwd=fwd)
        expect = o['cx'] + (nb - b) * PX_PER_DEG

        def nearest(objs):
            q = min(objs, key=lambda q: abs(q['cx'] - expect) + abs(q['bottom'] - o['bottom'])) if objs else None
            return q if q is not None and abs(q['cx'] - expect) <= MATCH_PX else None
        allo = find_objects(img2, NEAR_Y_CENTER, FWD_DR if fwd else 0.0)
        q = nearest([x for x in allo if keep is None or keep(x, nb)])
        if q is None and why is not None:
            sk = nearest(allo)
            if sk is not None:
                lost_why[0] = why(sk, nb)
        return img2, q
    for _ in range(CENTER_ITERS):
        dx = o['cx'] - FRAME_W / 2
        if abs(dx) <= CENTER_TOL_PX:
            break
        nb = clamp_base(b - dx / PX_PER_DEG)
        if nb == b:
            break
        img2, q = match(nb)
        if q is None:                           # 반만 돌려서 다시 봄 (12/11: 팩이 화면 위를 크게 덮으면 seg 모델이 못 찾음)
            half = clamp_base((b + nb) / 2)
            if half not in (b, nb):
                nb = half
                img2, q = match(nb)
        if q is None:
            if not at_edge(o) and abs(o['cx'] - FRAME_W / 2) < 160:
                # 가운데로 돌리면 모델이 못 찾지만 (12/12 투명 비닐: 화면 가운데에 크게 보이면 신뢰도 0.05 로도 검출 안 됨)
                # 지금 화면에 물체 전체가 보이면 여기서 계획함. 잡을 때 1번 각도는 화면 위치로 계산하므로 가운데가 아니어도 됨
                print(f'  가운데로 돌리면 못 찾음 → 지금 화면(물체 중심 x={o["cx"]:.0f})에서 계획')
                return b, o, img
            # 라운드를 버리지 않고 마지막으로 찾은 화면을 돌려줌. 부르는 쪽이 lost 를 보고 이 물체를 실패로 적어 다음 물체로 넘어감
            print('  가운데로 맞추다가 물체를 놓침' + (f' (돌린 화면에서는 {lost_why[0]})' if lost_why[0] else ''))
            return b, dict(o, lost=True, lost_why=lost_why[0]), img
        img, o, b = img2, q, nb
        print(f'  1번 {b} 로 맞춤: 물체 중심 x={o["cx"]:.0f}')
    return b, o, img


def pick_target(shots, objects_at, rank=None, skipped_at=None):
    """둘러본 사진들 [(1번, 사진)]에서 고를 물체 → (1번, 물체, 사진) 또는 None.
    순서: rank(실패 기록 등) 작은 것 → 화면 좌우 끝에 안 걸친 것 → 가까운(화면 아래) 것.
    끝에 걸친 물체는 일부만 보여 위치가 틀리고 가운데로 돌리면 자주 놓침. 15도씩 돌리므로 옆 사진에 온전히 보이는
    경우가 많음 (12/12: 끝에 걸친 요구르트병을 10라운드 쫓음)."""
    def key(o, b):
        return (rank(o, b) if rank else 0, at_edge(o), round(est_r(o), 1), -o['area'])   # 두 줄 사진끼리도 비교되게 거리로
    best = None
    for shot in shots:
        b, img = shot[0], shot[1]
        fwd = shot[2] if len(shot) > 2 else False
        objs = objects_at(img, b, fwd=fwd)
        o = min(objs, key=lambda q: key(q, b)) if objs else None
        tags = []
        if o is not None and at_edge(o):
            tags.append('화면 끝에 걸침')
        if o is not None and rank and rank(o, b) > 0:
            tags.append('실패했던 물체')
        if o is None and skipped_at is not None:     # 뺀 물체만 보이면 그 물체와 이유를 보여 줌
            sk = skipped_at(img, b, fwd)
            if sk:
                so, reason = max(sk, key=lambda t: t[0]['bottom'])
                print(f'  {view_name(b, fwd)}: {describe(so)} → 고르지 않음: {reason}')
                continue
        print(f'  {view_name(b, fwd)}: ' + ('물체 없음' if o is None else describe(o) + (f" ({', '.join(tags)})" if tags else '')))
        if o is not None and (best is None or key(o, b) < key(best[1], best[0])):
            best = (b, o, img, fwd)
    return best


class Episode:
    def __init__(self):
        self.dir = os.path.join(OUT_DIR, datetime.now().strftime('ep_%Y%m%d_%H%M%S'))
        os.makedirs(self.dir, exist_ok=True)
        self.data = {'start': time.time(), 'tries': []}

    def save(self, name, img):
        cv2.imwrite(os.path.join(self.dir, name), img)

    def finish(self, outcome):
        self.data['outcome'] = outcome
        self.data['end'] = time.time()
        with open(os.path.join(self.dir, 'result.json'), 'w') as f:
            json.dump(self.data, f, ensure_ascii=False, indent=1, default=str)
        with open(os.path.join(HERE, 'results', 'auto_grasp_log.jsonl'), 'a') as f:
            f.write(json.dumps({'ep': os.path.basename(self.dir), 'outcome': outcome,
                                'tries': self.data['tries']}, ensure_ascii=False, default=str) + '\n')


def stay_px(img_a, img_b):
    """팔을 돌리기 전후 사진에서 같은 자리에 남은 물체 상자: 네 변이 움직인 최대 px 의 최솟값 (없으면 None).
    그리퍼에 쥐인 물체는 카메라와 함께 움직여 제자리, 책상 위 물체는 돌린 만큼(120px 이상) 밀려남.
    윤곽이 아니라 상자로 봄 (쥔 비닐이 화면을 가득 채우면 윤곽이 깨져 나옴). 작은 상자와 화면 맨 아래 띠는 뺌
    (닫힌 그리퍼 끝이 물체로 검출됨. 12/12 확인 사진)."""
    def boxes(img):
        return [d[0] for d in DETECTOR(img, 0.25)
                if (d[0][2] - d[0][0]) * (d[0][3] - d[0][1]) >= 0.03 * FRAME_W * FRAME_H and d[0][1] <= 420]
    ba, bb = boxes(img_a), boxes(img_b)
    return min((max(abs(u - v) for u, v in zip(p, q)) for p in ba for q in bb), default=None)


def check_held(robot, res, ep, try_no):
    """들어올린 뒤 잡혔는지 판단.
    ① 들어올린 뒤에도 그리퍼가 닫기 명령보다 HELD_DEG 넘게 덜 닫혀 있으면 쥐고 있음 → 팔을 움직이지 않고 바로 판정
    ② 끝까지 닫혔으면 놓쳤거나 얇은 물체(비닐)를 쥔 것 → 팔을 10도 돌려 사진 두 장을 비교 (쥔 물체는 화면 제자리에 남음)
    (12/12 이전: 닫는 순간 덜 닫혔으면 무조건 '잡힘' → 들어올리다 빠져도 놓으러 감. 매번 팔을 돌렸지만 비교는 거의 0 이 나옴)"""
    close, grip, lift = res['close'], res['grip_real'], res.get('lift_real')
    stall = grip is not None and close - grip >= STALL_DEG
    chk = {'stall': stall, 'grip_real': grip, 'lift_real': lift}
    if lift is not None and close - lift >= HELD_DEG:
        return True, f'들어올린 뒤에도 그리퍼가 덜 닫혀 있음 (cmd {close}, 닫을 때 {grip}, 들어올린 뒤 {lift})', dict(chk, by='grip')
    if res.get('settle') and lift is not None:
        # 12/13 run_20261213_142329: 세운 야구르트 목을 쥐었는데(143) 명령이 148 이라 '끝까지 닫힘' → 사진 확인에서 병이 안 보여 '빈손'
        #   → 그리퍼를 놓아 병을 떨어뜨림 (사용자 "잡긴 했는데 왜 안 옮기고 놓은거지").
        #   단단한 물체는 그리퍼만 SQUEEZE_DEG 더 닫아 보고, 막혀서 못 닫히면 쥐고 있음. 끝까지 닫히면 빈손
        q = list(robot.cur)
        target = min(170, int(lift) + SQUEEZE_DEG)
        q[5] = target
        robot.arm.write6(q, 150)
        time.sleep(0.4)
        g = robot.arm.read_joint(6)
        blocked = g is not None and g <= target - 3
        q[5] = min(170, int(g if g is not None else lift) + 5) if blocked else target
        robot.cur = robot.arm.write6(q, 100)
        chk.update(squeeze_cmd=target, squeeze_real=g)
        if blocked:
            res['close'] = q[5]
            return True, f'더 닫아 봄: 명령 {target} 인데 {g} 에서 막힘 = 쥐고 있음 (cmd {close}, 닫을 때 {grip}, 들어올린 뒤 {lift})', dict(chk, by='squeeze')
        return False, f'더 닫아 봄: 명령 {target} 까지 닫힘 ({g}) = 빈손 (닫을 때 {grip}, 들어올린 뒤 {lift})', dict(chk, by='squeeze')
    q = list(robot.cur)
    a = robot.frame()
    q2 = list(q)
    q2[0] = q[0] + CHECK_ROT if q[0] + CHECK_ROT <= BASE_RANGE[1] else q[0] - CHECK_ROT
    robot.go(q2, 500)
    b = robot.frame()
    robot.go(q, 500)
    ep.save(f'try{try_no}_check_a.jpg', a)
    ep.save(f'try{try_no}_check_b.jpg', b)
    head = f'그리퍼가 끝까지 닫힘 (cmd {close}, 닫을 때 {grip}, 들어올린 뒤 {lift}) → 팔을 돌려 사진으로 확인: '
    if isinstance(DETECTOR, YoloDetector):
        d = stay_px(a, b)
        ok = d is not None and d <= STAY_PX
        # 12/13 142949 4라운드: 비닐을 쥐었는데(사용자 확인) 확인 사진 두 장에 아무것도 안 보여 '빈손' → 놓음.
        #   쥔 비닐은 카메라 아래로 늘어져 안 보일 수 있음. 놓쳤다면 판 위에 남아 보이고 돌린 만큼 움직임(d 큼).
        #   → 비닐·종이는 아무것도 안 보이면 쥔 것으로 봄 (틀려도 빈 그리퍼로 통까지 다녀오는 5초 손해)
        soft_none = d is None and res.get('cls') in ('vinyl', 'paper')
        ok = ok or soft_none
        why = head + ('제자리에 남은 물체 없음' if d is None else f'물체 상자가 {d}px 움직임') + \
            (' → 비닐·종이는 아무것도 안 보이면 쥔 것으로 봄' if soft_none else
             ' = 얇은 물체를 쥐고 있음' if ok else ' = 빈손')
        return ok, why, dict(chk, by='photo', stay_px=d)
    iou = hold_iou(a, b)
    ok = iou >= HOLD_IOU
    return ok, head + f'돌려도 제자리에 남은 물체 IoU {iou:.2f}', dict(chk, by='photo', iou=round(iou, 2))


def run(args):
    from grasp import grasp, release, Unreachable
    table = load_table()
    ep = Episode()
    robot = Robot()
    outcome, h_hint = 'not_found', 0.0
    bases = [clamp_base(args.base)] if args.base is not None else SCAN_BASES
    try:
        for t in range(1, MAX_ATTEMPTS + 1):
            print(f'[{t}/{MAX_ATTEMPTS}] 물체 찾기')
            found = find_and_center(robot, ep, bases, t)
            if found is None:
                print('잡을 물체를 찾지 못함')
                outcome = 'not_found'
                break
            base, obj, img = found
            obj, plan = choose_plan(find_objects(img), base, table, h_hint, args.force)
            ep.save(f'try{t}_target.jpg', draw_plan(img, obj, plan))
            print(f"  계획: {plan['cls'] or ''} 1번 {plan['base']}, 거리 {plan['r']}cm, 손목 {plan['wrist']}, "
                  f"벌림 {plan['open']}(약 {plan['gap_cm']}cm), 닫기 {plan['close']} "
                  f"(폭 약 {plan['width_cm']}cm, 옆 여유 {plan['clear_cm']}cm, 긴변 {plan['long_deg']}도)")
            for n in plan['notes']:
                print('  ' + n)
            rec = {'try': t, 'plan': {k: v for k, v in plan.items()}}
            ep.data['tries'].append(rec)
            if plan['skip']:
                print('  잡지 않음: ' + plan['skip'])
                outcome = 'skipped'
                break
            if args.plan_only:
                print('  --plan-only: 잡지 않고 끝냄')
                outcome = 'plan_only'
                break
            try:
                res = grasp(robot.arm, plan['base'], plan['r'], plan['wrist'], plan['close'], safe=True,
                            open_angle=plan['open'], gap_cm=plan['gap_cm'], log=lambda s: print('  ' + s))
            except Unreachable as e:
                print('  ' + str(e))
                outcome = 'unreachable'
                break
            robot.cur = res['lifted']
            ok, why, chk = check_held(robot, res, ep, t)
            rec.update({'grasp': res, 'check': chk, 'ok': ok})
            print(('  성공: ' if ok else '  실패: ') + why)
            if ok:
                outcome = 'success'
                if args.place_back:
                    release(robot.arm, res, log=lambda s: print('  ' + s))
                    robot.cur = None
                    robot.look(plan['base'], 1200)
                break
            outcome = 'failed'
            # 실패: 그리퍼 열고 관찰 자세로. 책상보다 2cm 이상 위에서 닿았으면 높은 물체 → 다음 거리 계산에 반영
            q = list(robot.cur)
            q[5] = plan['open']                     # 옆 물체를 건드리지 않게 잡을 때만큼만 벌림
            robot.go(q, 800)
            if res['contact_z'] is not None and res['contact_z'] - table_at(res['r']) >= 2.0:
                h_hint = res['contact_z'] - table_at(res['r'])
                print(f'  책상보다 {h_hint:.1f}cm 위에서 닿음 → 높은 물체로 보고 거리를 다시 계산')
            bases = [plan['base']]                  # 다시 찾을 때는 같은 방향부터
    finally:
        robot.close()
        ep.finish(outcome)
        print(f'결과: {outcome}  기록: {ep.dir}')


def run_image(args):
    """로봇 없이 사진 한 장으로 검출과 계획만 (관찰 자세에서 찍은 사진이어야 함)."""
    img = cv2.imdecode(np.fromfile(args.image, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise SystemExit(f'사진을 열 수 없음: {args.image}')
    objs = find_objects(img)
    base = args.base if args.base is not None else 90
    o, plan = choose_plan(objs, base, load_table(), 0.0, args.force)
    print(f'물체 {len(objs)}개' + ('' if o is None else f", 고른 물체 {describe(o)}"))
    if plan:
        print(json.dumps(plan, ensure_ascii=False))
    out = args.out or os.path.join(HERE, 'results', 'auto_plan.jpg')
    os.makedirs(os.path.dirname(out), exist_ok=True)
    ok, buf = cv2.imencode('.jpg', draw_plan(img, o, plan))
    buf.tofile(out)
    print('표시한 사진:', out)


def run_calib(args):
    """납작한 물체를 거리 R(cm)에 두고, 관찰 자세에서 보이는 y를 기준점으로 저장."""
    robot = Robot()
    try:
        base = clamp_base(args.base if args.base is not None else 90)
        img = robot.look(base, 1500)
        o = nearest(find_objects(img))
        if o is None:
            raise SystemExit('물체를 찾지 못함. 화면 가운데 아래쪽에 납작한 물체를 두고 다시 실행')
        y = BOTTOM_PICK_Y if o['touches_bottom'] else o['cy']
        pts = []
        if os.path.exists(CALIB_FILE):
            with open(CALIB_FILE) as f:
                pts = [tuple(p) for p in json.load(f)]
        pts = [p for p in pts if abs(p[0] - y) > 8] + [(round(y), args.r)]
        with open(CALIB_FILE, 'w') as f:
            json.dump(sorted(pts), f)
        cv2.imwrite(os.path.join(HERE, 'results', 'calib_last.jpg'), draw_plan(img, o, None))
        print(f'기준점 저장: 화면 y={y:.0f} → {args.r}cm  (전체 {len(pts)}개: {sorted(pts)})')
        if len(pts) < 2:
            print('기준점이 2개 이상이어야 사용됨. 다른 거리(예: 12, 14, 16cm)에서도 실행')
    finally:
        robot.close()


def main():
    ap = argparse.ArgumentParser(description='모델 없이 물체 찾아서 잡기')
    ap.add_argument('cmd', nargs='?', default='grasp', choices=['grasp', 'calib'])
    ap.add_argument('r', nargs='?', type=float, help='calib: 물체까지 실제 거리 (cm)')
    ap.add_argument('--base', type=int, help='둘러보지 않고 이 1번 각도만 봄')
    ap.add_argument('--plan-only', action='store_true', help='찾고 계산만 하고 잡지 않음')
    ap.add_argument('--place-back', action='store_true', help='잡은 뒤 그 자리에 내려놓기')
    ap.add_argument('--force', action='store_true', help='그리퍼보다 넓거나 옆 물체와 가까워도 시도')
    ap.add_argument('--close-px', type=int, help=f'윤곽 잇기 크기 (기본 {CLOSE_PX}). 물체가 하나뿐이고 흰 물체가 갈라지면 21')
    ap.add_argument('--image', help='로봇 없이 이 사진으로 계산만')
    ap.add_argument('--out', help='--image 결과 사진 경로')
    ap.add_argument('--model', help='YOLO 모델 (예: train/ncnn_wrist_v4/480x640_ncnn_model 또는 .pt). '
                                    '주면 물체 고르기는 YOLO, 각도·폭은 상자 안 윤곽. 안 주면 규칙 방식')
    ap.add_argument('--conf', type=float, default=YOLO_CONF, help=f'YOLO 확신 기준 (기본 {YOLO_CONF})')
    args = ap.parse_args()
    if args.close_px:
        globals()['CLOSE_PX'] = args.close_px   # detect_objects가 읽는 모듈 값 교체
    if args.model:
        globals()['DETECTOR'] = YoloDetector(args.model, args.conf)
    if args.image:
        run_image(args)
    elif args.cmd == 'calib':
        if args.r is None:
            raise SystemExit('예: python3 auto_grasp.py calib 13.0')
        run_calib(args)
    else:
        run(args)


if __name__ == '__main__':
    main()
