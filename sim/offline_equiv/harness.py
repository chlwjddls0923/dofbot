"""정리 전후 동작 비교용 시험 장치 (로봇 없이).

  python harness.py ROBOT_DIR SCENARIO OUT.json

run_wrist_task.run() 을 그대로 돌리되 바깥 입출력만 가짜로 바꿈:
  - 서보 보드(Arm_Lib.Arm_Device): 명령을 기록하고, 읽기는 아래 '물리' 규칙으로 돌려줌
  - 카메라(wrist_cam.open_camera, 정리 전은 detect_yolo): 저장된 12/11 손목 사진을 이어 붙인 '가상 판'에서 1번 각도만큼 옮겨 자른 화면
  - 시간(time.time/sleep): 가상 시계 (sleep 은 기록하고 바로 돌아옴)
  - Claude(claude_cls.ClaudeClassifier): 상자 좌표로 정해지는 가짜 답
  - 놓기(place.place): 원래 함수를 그대로 부른 뒤 가상 판을 다음 장면으로 바꿈 (놓은 물체가 사라진 것처럼)
기록(trace): 서보 명령·읽기, sleep, 카메라 화면, Claude 질문, 놓기, 결과.
로봇 코드 자체는 건드리지 않음.
"""
import builtins
import hashlib
import importlib
import importlib.util
import json
import math
import os
import sys
import time as _time
import types

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
IMG_DIR = os.environ.get('DOFBOT_IMG_DIR', '')   # dofbot_relabel_20261211.zip 의 auto/ 를 푼 폴더 (README.md)
ROBOT_DIR, SCEN, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
SC = json.load(open(os.path.join(HERE, 'scenarios.json')))[SCEN]

TRACE = []
_real_print = builtins.print
LOG = []


def ev(*a):
    TRACE.append(list(a))


# ---------- 가상 시계 ----------
CLOCK = [1_000_000.0]


def v_time():
    CLOCK[0] += 0.001                  # 시간을 재며 도는 반복문이 끝나도록 부를 때마다 조금씩
    return CLOCK[0]


def v_sleep(s):
    ev('sleep', round(float(s), 4))
    CLOCK[0] += float(s)


_time.time = v_time
_time.sleep = v_sleep
_time.perf_counter = v_time
_time.monotonic = v_time

# ---------- 물리 (읽기 값) : 정리와 무관하게 legacy 의 arm_ik 로 계산 ----------
_spec = importlib.util.spec_from_file_location('phys_ik', os.path.join(HERE, 'phys_ik.py'))
PIK = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(PIK)

STATE = {'cmd': [90, 90, 90, 90, 90, 10], 'moves': 0, 'scene': 0}


def real_joints():
    c = list(STATE['cmd'])
    blk = SC.get('block_h')            # 판 위 이 높이(cm)보다 아래로 명령하면 그 높이에서 막힘
    if blk is not None:
        r, z, a = PIK.fk(c[1], c[2], c[3])
        zb = PIK.table_floor(r) + blk
        if z < zb - 1e-6 and 7.0 <= r <= 31.0:
            js = PIK.ik_fixed(r, zb, round(a))
            if js is None:
                alt = PIK.ik(r, zb, round(a))
                js = alt[0] if alt else None
            if js is not None:
                c[1:4] = [int(round(v)) for v in js]
    stall = SC.get('stall')            # 그리퍼가 이 각도에서 물체에 막힘 (None = 빈손, 끝까지 닫힘)
    if stall is not None and c[5] > stall:
        c[5] = stall
    return c


class FakeDevice:
    def __init__(self, *a, **k):
        ev('dev_init')

    def Arm_serial_set_torque(self, on):
        ev('torque', on)

    def Arm_serial_servo_write6(self, *a):
        *ang, ms = a
        STATE['cmd'] = [int(x) for x in ang]
        STATE['moves'] += 1
        ev('w6', list(ang), ms)

    def Arm_serial_servo_read(self, j):
        v = real_joints()[j - 1]
        ev('r', j, v)
        return v


sys.modules['Arm_Lib'] = types.SimpleNamespace(Arm_Device=FakeDevice)
sys.modules['smbus'] = types.SimpleNamespace(SMBus=lambda *a, **k: None)

# ---------- 가상 판 (카메라) ----------
import cv2  # noqa: E402

PX_PER_DEG = 17.0
import glob  # noqa: E402
IMGS = ([os.path.join(IMG_DIR, n) for n in SC['img_list']] if SC.get('img_list')
        else sorted(glob.glob(os.path.join(IMG_DIR, SC['img_glob'])))[SC['img_off']:SC['img_off'] + SC['img_n']])
if not IMGS:
    raise SystemExit(f'사진이 없음: DOFBOT_IMG_DIR={IMG_DIR!r} (README.md)')
PANO_W = 640 * 5


def pano(row, scene):
    """장면 번호·줄마다 사진 5장을 가로로 이어 붙인 판 (1번 150 이 왼쪽 끝)."""
    key = (row, scene)
    if key not in PANO:
        n = len(IMGS)
        base_i = (scene * 10 + (0 if row == 'near' else 5)) % n
        if scene >= SC['scenes']:
            PANO[key] = np.full((480, PANO_W, 3), (70, 80, 90), np.uint8)   # 빈 판
        else:
            ims = [cv2.imread(IMGS[(base_i + k) % n]) for k in range(5)]
            PANO[key] = np.concatenate(ims, axis=1)
    return PANO[key]


PANO = {}


class FakeCap:
    def read(self):
        c = STATE['cmd']
        row = 'far' if abs(c[1] - 95) <= 4 and abs(c[2] - 17) <= 4 else 'near'
        x = int(round((150 - c[0]) * PX_PER_DEG))
        x = max(0, min(PANO_W - 640, x))
        img = pano(row, STATE['scene'])[:, x:x + 640].copy()
        if not (c[1] == 120 or row == 'far'):          # 관찰 자세가 아니면 (잡은 뒤 확인 사진 등) 조금 어둡게
            img = (img * 0.8).astype(np.uint8)
        ev('cam', row, x, STATE['scene'])
        return True, img

    def release(self):
        ev('cam_release')

    def set(self, *a):
        return True

    def isOpened(self):
        return True


cv2.imwrite = lambda *a, **k: True

sys.path.insert(0, ROBOT_DIR)
os.chdir(ROBOT_DIR)
import importlib  # noqa: E402

# 카메라 함수 모듈: 정리 전 detect_yolo.py, 정리 후 wrist_cam.py
_cam = importlib.import_module('wrist_cam' if os.path.exists(os.path.join(ROBOT_DIR, 'wrist_cam.py')) else 'detect_yolo')
_cam.open_camera = lambda *a, **k: FakeCap()
_cam.apply_camera_controls = lambda *a, **k: None


# ---------- 가짜 Claude ----------
class FakeClaude:
    model = 'fake-claude'

    def __init__(self, *a, **k):
        ev('claude_init')

    def warmup(self):
        return 'fake ok'

    def __call__(self, img, box):
        b = [int(v) for v in box]
        h = int(hashlib.md5(str(b).encode()).hexdigest(), 16)
        lab = SC['claude_label'] if 'claude_label' in SC else ['paper', 'vinyl', 'plastic', None][h % 4]
        ev('claude', b, lab)
        if lab is None:
            return None, {'err': 'fake fail'}, img
        return lab, {'sec': 1.0}, img


cc = types.ModuleType('claude_cls')
cc.ClaudeClassifier = FakeClaude
sys.modules['claude_cls'] = cc

# ---------- 놓기: 원래 함수 그대로 + 다음 장면 ----------
import place as _place  # noqa: E402

_orig_place = _place.place


def place_wrap(arm, res, cls, bins, *a, **k):
    ev('place', cls)
    out = _orig_place(arm, res, cls, bins, *a, **k)
    STATE['scene'] += 1
    return out


_place.place = place_wrap

# ---------- 실행 ----------
import run_wrist_task as rwt  # noqa: E402
import auto_grasp as _ag  # noqa: E402
DETN = {'n': 0}                                         # YOLO 를 실제로 돌린 횟수 (캐시 효과 확인용)
_det_call = _ag.YoloDetector.__call__


def _counted(self, img, conf=None):
    DETN['n'] += 1
    return _det_call(self, img, conf)


_ag.YoloDetector.__call__ = _counted
if 'sure_conf' in SC:
    rwt.TASK2_SURE_CONF = SC['sure_conf']                # 시험용: 확신도와 관계없이 Claude 에 묻게

builtins.print = lambda *a, **k: LOG.append(' '.join(str(x) for x in a))
COV = set()
if os.environ.get('COV'):
    _rd = os.path.realpath(ROBOT_DIR)
    _mon = sys.monitoring
    _mon.use_tool_id(3, 'cov')

    def _line(code, line):
        f = code.co_filename
        if f.startswith(_rd):
            COV.add((os.path.relpath(f, _rd), line))
        return _mon.DISABLE
    _mon.register_callback(3, _mon.events.LINE, _line)
    _mon.set_events(3, _mon.events.LINE)
args = types.SimpleNamespace(claude=False, model=None, conf=None, task2=SC.get('task2', False), once=False,
                             plan_only=False, force_cls=None, max_rounds=SC.get('max_rounds', 30))
err = None
try:
    rwt.run(args)
except SystemExit as e:
    err = f'SystemExit {e}'
except Exception as e:                      # noqa: BLE001
    import traceback
    err = f'{type(e).__name__}: {e}\n' + traceback.format_exc()
builtins.print = _real_print

# 결과 파일
res_dir = os.path.join(ROBOT_DIR, 'results', 'wrist_task')
runs = sorted(os.listdir(res_dir)) if os.path.isdir(res_dir) else []
result = json.load(open(os.path.join(res_dir, runs[-1], 'result.json'))) if runs else None
json.dump({'trace': TRACE, 'err': err, 'result': result, 'log': LOG, 'cov': sorted(COV), 'det_calls': DETN['n']}, open(OUT, 'w'), ensure_ascii=False, default=str)
n_w = sum(1 for t in TRACE if t[0] == 'w6')
print(f'{SCEN}: trace {len(TRACE)}, w6 {n_w}, place {sum(1 for t in TRACE if t[0] == "place")}, '
      f'outcome {result and result.get("outcome")}, err {err and err.splitlines()[0]}')
