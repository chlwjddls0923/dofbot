#!/usr/bin/env python3
"""
시험 과제 전체, 손목 카메라만 (상단 카메라 안 씀, 12/07 결정)
  둘러보기(YOLO) → 가장 가까운 물체 → 잡기 → 잡혔는지 확인 → 종류별 수거 위치(bins.json)에 놓기 → 반복

  PY=~/choi/.venv-yolo11/bin/python
  $PY run_wrist_task.py                     # 물체를 전부 치움 (모델: models/ncnn_wrist_seg_v5d_c4_rb, 아래 DEFAULT_MODEL)
  $PY run_wrist_task.py --plan-only         # 처음 시험: 찾고 계획만 출력, 팔은 둘러보기만
  $PY run_wrist_task.py --once              # 하나만 옮기고 끝
  $PY run_wrist_task.py --force-cls paper   # 구겨진 종이는 그리퍼보다 넓게 재져도 눌러 잡기 시도
  $PY run_wrist_task.py --model ~/choi/models/best.pt   # 다른 모델로 (예전 검출 모델)
  $PY run_wrist_task.py --task2             # Task 2 (학습 안 한 물체): YOLO 로 찾고 잡기, 종류는 Claude API 가 정함

Task 2 (--task2, 12/13): 물체 찾기·윤곽·잡기는 Task 1 과 같은 YOLO, 종류(paper/vinyl/plastic)만 Claude 에 물음 (claude_cls.py)
  - 낯선 물체도 찾도록 YOLO 확신도 기준을 0.25 로 낮춤 (12/13 학습 안 한 초록 상자 0.38)
  - 목표 물체를 고른 뒤 사진에 상자를 그려 Claude 에 보내고(1회 약 1.1초), 그 답으로 잡는 방법(닫는 힘 등)을 다시 계산하고 그 수거함에 놓음
  - API 가 실패하면(인터넷·키 문제) 경고를 내고 YOLO 종류로 대신함 (other 는 vinyl)

물체 하나마다 (auto_grasp.py 함수를 그대로 씀):
  1) 관찰 자세 [1번, 120, 0, 1]에서 1번 45~135도를 돌며 YOLO로 물체 찾기 (find_and_center)
     - 수거 위치 색종이 위(± BIN_MARGIN_CM)에 있는 물체 = 이미 놓은 물체 → 무시
     - 같은 자리에서 MAX_TRY 번 실패한 물체 → 뒤로 미룸. 다른 물체가 없으면 다시 시도 (옆 물체 기준은 무시)
       (12/12 사용자: "물체가 보이면 계속 시도")
     - 팔이 안 닿거나 두 손가락 높이 차가 허용치(grasp.TILT_DZ_MAX)를 넘는 물체 → 다시 시도하지 않음 (12/12 사용자 결정)
  2) 가장 가까운 물체를 화면 가운데로 → 잡기 계획 (YOLO 상자 안 윤곽으로 손목 각도·폭, choose_plan)
  3) grasp → check_held (들어올린 뒤에도 그리퍼가 덜 닫혀 있으면 잡힘. 끝까지 닫혔으면 팔을 돌려 사진으로 확인)
     - 전체가 보이는 긴 물체는 높이를 가정해 거리를 계산하고, 내려가다 닿은 높이가 더 높으면 그 높이로 다시 계산 (recheck)
  4) 잡혔으면 YOLO 종류의 수거 위치에 놓기 (place.py). 못 잡았으면 그리퍼 열고 다시 둘러보기
  두 번 연속 둘러봐도 물체가 하나도 없으면 끝 (안전장치: --max-rounds). 단계별 시간을 출력하고 물체 하나가 TIME_LIMIT 를 넘으면 경고.
결과: results/wrist_task/run_날짜시간/ (둘러본 사진, 목표 표시 사진, 확인 사진, result.json)
      results/wrist_task_log.jsonl (실행마다 한 줄)
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import math
import os
import time
from datetime import datetime

import auto_grasp as ag
from auto_grasp import (FRAME_W, ClaudeDetector, MAX_ATTEMPTS, PX_PER_DEG, SCAN_BASES, TABLE_Z, Episode, Robot, YoloDetector,
                        check_held, choose_plan, describe, draw_plan, find_and_center, find_objects, load_table,
                        merge_far_view, needs_far_view, plan_grasp, y_to_r)

HERE = os.path.dirname(os.path.abspath(__file__))
MAX_TRY = MAX_ATTEMPTS        # 같은 자리 물체를 이만큼 실패하면 포기
SAME_SPOT_CM = 3.0            # 손목 카메라 거리 추정 오차를 생각해 상단 카메라(2cm)보다 넉넉히
BIN_MARGIN_CM = 2.0           # 색종이 가장자리 밖으로 이만큼까지도 '이미 놓은 물체'
MAX_ROUNDS = 30               # 무한 반복 방지 (물체가 보이면 계속 시도하므로 못 잡는 물체가 남으면 여기서 멈춤)
TIME_LIMIT = 60.0
EDGE_KEEP_PX = 80             # 가운데에서 이만큼 안의 물체는 끝에 걸쳐도 유지 (가운데로 맞춘 큰 물체)
GIVE_UP_N = 4                 # 같은 자리(종류 무관)에서 실패가 이만큼 쌓이면 포기 (12/13 task12_i: 같은 물체를 9라운드 쫓음)
NEVER_RECHECK_ROUNDS = 5      # '못 잡는 자리·방향'으로 건너뛴 물체는 이만큼 라운드가 지나면 다시 계획해 봄 (그사이 밀리거나 돌아갔을 수 있음)
SHADOW_DEG = 25               # 화면 끝에 걸친 조각이, 잘린 쪽으로 이 각도 안에 있는 '못 잡는 물체'의 일부라고 봄
                              # (12/12: 건너뛴 병의 끝 조각이 옆 사진에 걸쳐 보여 5라운드를 쫓음)
RECHECK_DH, RECHECK_DR = 1.5, 1.0   # 닿은 높이가 계획 높이보다 이만큼(cm) 높고, 다시 계산한 거리가 이만큼(cm) 다르면 자리를 옮김
# 기본 모델: 12/13 최종 YOLO11n-seg v5d_c4_rb (paper/vinyl/plastic/other, 밝기·색 증강).
#   평가 환경 33가지 변형 합계 96.6% (c3 82.0%), 파이 NCNN 109ms (train/label/records/robust_v5d.md, pi_compat_v5d_c4_rb.md)
#   예전 기본: models/ncnn_wrist_seg_v5d_c3 (3종)
DEFAULT_MODEL = os.path.join(HERE, 'models', 'ncnn_wrist_seg_v5d_c4_rb')
# 잡지 않는 종류 (목표로 고르지 않고 옆 물체로도 따지지 않음). 12/13 오전에는 {'other'} 였음
SKIP_CLS = set()
# Task 1 에는 초코파이(other)가 없음 (사용자 12/13). 모델이 other 로 보는 것은 대부분 접은 비닐 → 비닐로 처리
#   (세로 비닐 13개 중 놓친 4개 중 2개가 other, train/label/records/pose_check_v5d.md; other 를 비닐로 치면 val 정답 309 → 311)
TASK1_NAME_MAP = {'other': 'vinyl'}
HOME_BASE = 90                # 끝나면 돌아가는 기본자세 = 관찰 자세 1번 90 (stop_robot.py HOME 과 같음)
SLIVER_PX = ag.SLIVER_PX      # 화면 아래 끝에 닿은 물체가 이만큼보다 낮게 보이면(대부분 화면 밖) 고르지 않음
                              # (12/13 151346: 로봇 바로 앞 요구르트병이 36px 띠만 보였는데 누운 컵으로 계산 → 그리퍼가 병에 들어감.
                              #  저장 사진 207개: 조각 34~52px, 제대로 보이는 물체 79px 이상)
RIGID_SETTLE_HOLD = 5   # 12/13 플라스틱(단단함)은 멈춘 각도 + 5 로만 쥠 (컵 소리)
TASK2_SURE_CONF = 0.93        # --task2: YOLO 확신도가 이 이상이면 YOLO 종류 그대로, 아래면 Claude 에 물음
TASK2_LATE_WAIT_S = 3.0       # 놓기 직전에 Claude 답이 아직 없으면 이만큼만 더 기다리고 YOLO 종류로 놓음
TASK2_CONF = 0.25             # --task2: 학습 안 한 물체는 확신도가 낮게 나옴 (12/13 초록 상자 0.38, 페트병·빨간 봉지는 0.5 이상)


def default_model():
    """파이에 ncnn 이 깔려 있으면 빠른 NCNN 폴더, 없으면 best.pt (pip install ncnn 하면 자동으로 NCNN)."""
    try:
        import ncnn  # noqa: F401
        return os.path.join(DEFAULT_MODEL, '480x640_ncnn_model')
    except ImportError:
        return os.path.join(DEFAULT_MODEL, 'best.pt')


class TaskLog(Episode):
    def __init__(self):
        self.dir = os.path.join(HERE, 'results', 'wrist_task', datetime.now().strftime('run_%Y%m%d_%H%M%S'))
        os.makedirs(self.dir, exist_ok=True)
        self.data = {'start': time.time(), 'objects': []}

    def finish(self, outcome):
        self.data['outcome'] = outcome
        self.data['end'] = time.time()
        with open(os.path.join(self.dir, 'result.json'), 'w', encoding='utf-8') as f:
            json.dump(self.data, f, ensure_ascii=False, indent=1, default=str)
        with open(os.path.join(HERE, 'results', 'wrist_task_log.jsonl'), 'a', encoding='utf-8') as f:
            f.write(json.dumps({'run': os.path.basename(self.dir), 'outcome': outcome,
                                'objects': self.data['objects']}, ensure_ascii=False, default=str) + '\n')


def obj_xy(o, base, table):
    """손목 사진 속 물체 → 로봇 좌표 XY (cm, 납작한 물체 기준 대략값). 1번 90 = 정면 = +y."""
    b = base - (o['cx'] - FRAME_W / 2) / PX_PER_DEG
    r = y_to_r(o['bottom'], table) + o.get('dr', 0.0)   # dr: 앞 보기 자세(ㄹ 먼 줄) 사진이면 카메라가 앞으로 간 만큼. 판에 닿는 아래 끝 (중심 cy는 키 큰 물체가 멀리 보여, 12/11 18cm 종이를 26.5cm=빨강 칸으로 봄)
    return r * math.cos(math.radians(b)), r * math.sin(math.radians(b))


SOFT_RELAX = 6               # 종이·비닐: 쥐고 멈춘 뒤 명령을 (멈춘 각도 + 이만큼) 으로 낮춤 (예전 +15 를 들어올릴 때까지 유지 → 소리)
LEVEL_CLOSE = True           # 종이·비닐: 벌린 손끝을 판 바로 위까지 내리고, 닫는 동안 팔을 올려 손끝 높이를 유지 (12/13 사용자 제안)
BOX_CLEAR_CM = -0.2          # 방향을 돌려 가운데를 잡는 각진 종이 물체: 닿는 순간 손끝이 판을 0.2cm 누르는 높이 (기본 +0.3 보다 0.5cm 낮음)
CONTACT_MARGIN_CM = 0.5      # 잰 폭보다 이만큼 좁은 곳에서 닿는다고 봄 (마스크·원근으로 폭이 조금 크게 재짐)


def contact_close(plan, cls):
    """물체 폭에 닿을 것으로 보는 그리퍼 각도 (grasp 의 멈추는 높이 계산용). 비닐은 끝까지 닫혀야 잡혀서 None (지금 기준 유지),
    누운 컵(grip_up)은 따로 맞춘 규칙이라 None."""
    if cls == 'vinyl' or plan.get('grip_up') or not plan.get('width_cm'):
        return None
    gap_open = ag.grip_gap(plan['open'])
    if plan.get('width_true_cm'):                 # 닫는 방향의 폭을 실측 카메라 환산으로 잰 값이 있으면 그대로 (여유 없이)
        return ag.grip_angle(max(0.5, min(plan['width_true_cm'], gap_open - 0.5)))
    gap = max(0.5, min(plan['width_cm'] - CONTACT_MARGIN_CM, gap_open - 0.5))
    return ag.grip_angle(gap)


def in_bin(xy, bins):
    """색종이 가운데(r) 둘레 또는 놓는 곳(drop_r) 둘레 (반변 + BIN_MARGIN_CM) 안이면 그 종류 = 이미 놓은 물체.
    12/13 task12_i: 빨강 가운데를 32.8 로 옮기자 색종이 범위가 28.3cm 부터가 됨. 앞서 놓아 색종이 앞 가장자리에
    걸쳐 누운 요구르트병(앞 끝 26.7~29.0cm)이 화면 끝에서는 밖, 가운데 쪽에서는 안으로 계산돼
    '가운데로 맞추다가 놓침'을 4~12라운드 반복 → 놓는 곳 둘레도 색종이 위로 봄."""
    for name, p in bins.items():
        t = -math.radians(p.get('rot', 0))
        half = p['side'] / 2 + BIN_MARGIN_CM
        for r0 in {p['r'], p.get('drop_r', p['r'])}:
            cx, cy = r0 * math.cos(math.radians(p['base'])), r0 * math.sin(math.radians(p['base']))
            dx, dy = xy[0] - cx, xy[1] - cy
            u, v = dx * math.cos(t) - dy * math.sin(t), dx * math.sin(t) + dy * math.cos(t)
            if abs(u) <= half and abs(v) <= half:
                return name
    return None


class Spots:
    """자리별 실패 기록: 같은 종류가 SAME_SPOT_CM 안에 있으면 같은 물체로 봄."""
    def __init__(self):
        self.items = []                       # {'cls', 'xy', 'n', 'h_hint'}

    def find(self, cls, xy):
        near = [s for s in self.items if s['cls'] == cls and math.dist(s['xy'], xy) < SAME_SPOT_CM]
        return min(near, key=lambda s: math.dist(s['xy'], xy)) if near else None

    def clear(self, cls, xy):
        """옮긴 물체의 기록을 지움 (같은 자리에 다른 물체가 오면 잰 높이·실패 횟수가 잘못 이어짐.
        12/12: 3번에서 잰 팩 높이 4cm 가 17·18번 종이 뭉치에 쓰임)."""
        s = self.find(cls, xy)
        if s is not None:
            self.items.remove(s)

    def fail(self, cls, xy, n=1, h_hint=None):
        s = self.find(cls, xy)
        if s is None:
            s = {'cls': cls, 'xy': xy, 'n': 0, 'h_hint': 0.0}
            self.items.append(s)
        s['n'] += n
        s['xy'] = xy
        if h_hint is not None:
            s['h_hint'] = h_hint
        return s


def run(args):
    from grasp import Unreachable, grasp
    from place import load_bins, place
    if not args.claude and not args.model:
        args.model = default_model()
    if not args.claude:
        if not os.path.exists(args.model):
            raise SystemExit(f'모델이 없음: {args.model}')
        print(f'모델: {os.path.relpath(args.model, HERE)}')
    if args.task2 and args.conf is None:
        args.conf = TASK2_CONF
    if args.conf is None:
        args.conf = ag.YOLO_CONF
    ag.DETECTOR = ClaudeDetector() if args.claude else YoloDetector(args.model, args.conf)
    if not args.claude:
        ag.NAME_MAP.update(TASK1_NAME_MAP)     # Task 2 에서도 YOLO 의 other 는 일단 vinyl (Claude 가 실패했을 때 쓰는 종류)
    cls_api = None
    if args.task2:
        from claude_cls import ClaudeClassifier
        cls_api = ClaudeClassifier()           # 키가 없으면 여기서 멈춤 (~/choi/.anthropic.env)
        print(f'Task 2: YOLO 확신도 {args.conf} 이상을 물체로 봄. 종류는 확신도 {TASK2_SURE_CONF} 이상이면 YOLO 그대로, '
              f'아래면 Claude ({cls_api.model}) — ' + cls_api.warmup())
    bins = load_bins()
    table = load_table()
    force_cls = set(args.force_cls or [])
    missing = [n for n in ag.DETECTOR.names.values() if ag.NAME_MAP.get(n, n) not in bins and n not in SKIP_CLS]
    if missing:
        raise SystemExit(f'bins.json 에 수거 위치가 없는 종류: {missing}')
    spots = Spots()
    pool = ThreadPoolExecutor(max_workers=2) if cls_api is not None else None
    known = []                                # Task 2: [(자리 xy, Claude 가 답한 종류)] — 같은 물체를 다시 시도할 때 다시 묻지 않음

    def late_result(fut, wait):
        """잡는 동안 물어 둔 Claude 답 → (종류 또는 None, 정보, 보낸 사진). wait 초 안에 안 오면 None."""
        try:
            return fut.result(timeout=wait)
        except Exception as e:
            return None, {'err': f'답이 늦거나 실패 ({type(e).__name__})'}, None
    log = TaskLog()
    log.data['model'] = 'claude' if args.claude else args.model
    robot = Robot()
    moved, outcome, t_all, empty = 0, 'running', time.time(), 0

    now = {'k': 0}

    def near_spot(xy, pred):
        """종류와 상관없이 SAME_SPOT_CM 안의 기록 중 pred 를 만족하는 것이 있나 (화면 끝에서는 종류가 자주 바뀜:
        12/13 task12_i 같은 요구르트병이 plastic·paper·vinyl 로 나옴)."""
        return any(pred(s) and math.dist(s['xy'], xy) < SAME_SPOT_CM for s in spots.items)

    def why_not(o, base):
        """이 물체를 고르지 않는 이유 (고를 수 있으면 None): 색종이 위 물체(이미 놓은 것), 못 잡는 자세로 놓인 물체."""
        if o.get('name') in SKIP_CLS:
            return f"잡지 않는 종류 ({o.get('name')})"
        xy = obj_xy(o, base, table)
        if in_bin(xy, bins):
            return '색종이 위 (이미 놓은 물체)'
        if near_spot(xy, lambda s: s.get('bin')):
            return '색종이 위 (가운데로 맞춰 보니 색종이 위로 계산된 물체)'
        if near_spot(xy, lambda s: s['n'] >= GIVE_UP_N):
            return f'같은 자리에서 {GIVE_UP_N}번 실패해서 포기'
        never = [s for s in spots.items if s.get('never') and now['k'] - s['never'] < NEVER_RECHECK_ROUNDS]
        s0 = spots.find(o.get('name'), xy)
        if s0 in never:
            return f"못 잡는 자리·방향이라 건너뜀 ({s0.get('why', '')})"
        # 화면 좌우 끝에 걸친 조각: 일부만 보여 위치가 다르게 계산됨 → 잘린 쪽으로 가까운 방향에 '못 잡는 물체'가 있으면 그 물체의 일부
        x1, _, bw, _ = o['bbox']
        left, right = x1 <= ag.EDGE_PX, x1 + bw >= FRAME_W - ag.EDGE_PX
        if never and left != right:
            b = base - (o['cx'] - FRAME_W / 2) / PX_PER_DEG
            lo, hi = (b - 3, b + SHADOW_DEG) if left else (b - SHADOW_DEG, b + 3)
            if any(lo <= math.degrees(math.atan2(s['xy'][1], s['xy'][0])) <= hi for s in never):
                return '건너뛴 물체의 일부 (화면 끝에 걸침)'
        return None

    def keep(o, base):
        return why_not(o, base) is None

    def rank(o, base):
        """고르는 순서: 처음 보는 물체(0) → 포기했던 물체는 실패가 적은 것부터 (실패 횟수). 실패한 물체도 빼지는 않음."""
        s = spots.find(o.get('name'), obj_xy(o, base, table))
        n = s['n'] if s is not None and s['n'] >= MAX_TRY else 0
        if o.get('touches_bottom') and o['bbox'][3] < SLIVER_PX:   # 로봇 바로 앞 조각은 다른 물체를 다 잡은 뒤에 (12/13 사용자 "모두 잡아야 돼")
            n = max(n, MAX_TRY)
        return n

    scan_view = None                                      # 12/13 사용자: ㄹ 모양으로 왼쪽 위(먼 줄 1번 135)부터. 다음 라운드는 찾은 칸부터
    try:
        for k in range(1, args.max_rounds + 1):
            now['k'] = k
            t0 = time.time()
            print(f'[{k}] 둘러보기 (옮긴 물체 {moved}개)')
            ag.VIEW_DR = 0.0
            views = ag.scan_cycle(scan_view) if ag.SCAN_ROWS else ag.scan_order(scan_view[0] if scan_view else 90)
            found = find_and_center(robot, log, views, k, keep, rank, why_not, early=True)
            if found is None:
                empty += 1
                if ag.SCAN_ROWS and scan_view is not None:
                    # 12/13 사용자: "물체가 없다고 판단하면 왼쪽 위부터 차례로 ㄹ 모양으로 하고 기본자세로 돌아와"
                    print('  찾은 칸부터 돈 한 바퀴에 없음 → 왼쪽 위(먼 줄 1번 135)부터 ㄹ 모양으로 한 번 더 확인')
                    scan_view = None
                    continue
                # ㄹ 둘러보기는 한 바퀴가 두 줄(14칸)이고 판 대부분을 두 번씩 봄 → 한 바퀴에 없으면 끝
                # (12/13 사용자: "다 옮겼는데 왜 계속 움직이지" — 예전엔 한 줄을 두 번 돌고 끝냄)
                never_left = [s for s in spots.items if s.get('never') and s['n'] < GIVE_UP_N]   # 포기한 물체는 다시 안 봄
                if never_left and empty <= 3:
                    # 12/13 사용자: "아직 3개나 남았는데?" → 건너뛴 물체가 남아 있으면 끝내지 않고 바로 다시 시도
                    for s in never_left:
                        s.pop('never', None)
                    print(f'  건너뛴 물체 {len(never_left)}개가 남아 있음 → 끝내지 않고 다시 시도')
                    scan_view = None
                    continue
                if empty >= (1 if ag.SCAN_ROWS else 2):
                    outcome = 'done'
                    print(('ㄹ 한 바퀴(두 줄)' if ag.SCAN_ROWS else '두 번') + ' 둘러봐도 잡을 수 있는 물체 없음 → 끝')
                    break
                continue
            empty = 0
            base, obj, img = found
            fwd = bool(obj.get('dr'))
            scan_view = (base, fwd)                       # 다음 라운드는 이 칸부터 봄 (물체가 모여 있는 쪽)
            # 앞 보기 자세(먼 줄)에서 찾은 물체: 같은 화면 줄이 FWD_DR 만큼 멂 → 계획은 옮긴 표로, 카메라 위치도 그만큼 앞
            ag.VIEW_DR = obj.get('dr', 0.0)
            tbl = [(y, r + ag.VIEW_DR) for y, r in table] if fwd else table
            if fwd and obj.get('touches_bottom') and not obj.get('lost'):
                # 먼 줄 사진에서 화면 아래로 잘린 물체 → 같은 1번 각도의 가까운 줄(관찰 자세)에서 다시 봄 (앞쪽이 FWD_DR 만큼 더 보임)
                # (12/13 150632: 먼 줄에서 앞이 잘린 컵은 옆으로 누웠는지 앞뒤로 누웠는지 모양이 같아 손목 0 → 손가락이 입구에 걸림)
                img_o = robot.look(base, fwd=False)
                log.save(f'try{k}_near.jpg', img_o)
                cand = [o for o in find_objects(img_o, ag.NEAR_Y_CENTER) if keep(o, base)]
                q = min(cand, key=lambda o: abs(o['cx'] - obj['cx'])) if cand else None
                if q is not None and abs(q['cx'] - obj['cx']) <= ag.MATCH_PX:
                    print(f"  먼 줄에서 화면 아래로 잘림 → 가까운 줄에서 다시 봄: {describe(q)}")
                    img, obj, fwd = img_o, q, False
                    scan_view = (base, False)
                    ag.VIEW_DR, tbl = 0.0, table
                else:
                    print('  먼 줄에서 화면 아래로 잘렸는데 가까운 줄에서 같은 물체를 못 찾음 → 먼 줄 사진으로 계획')
            if fwd:
                print(f'  먼 줄(앞 보기 자세, 카메라 {ag.FWD_DR:.1f}cm 앞)에서 찾음 → 거리에 {ag.FWD_DR:.1f}cm 더해 계산')
            if obj.get('lost') and '색종이 위' in (obj.get('lost_why') or ''):
                # 가운데로 돌려 보니 같은 물체가 색종이 위로 계산됨 = 이미 놓은 물체 (화면 끝에서는 위치가 덜 정확)
                s = spots.fail(obj.get('name'), obj_xy(obj, base, table), 0)
                s['bin'] = True
                print(f"  가운데로 돌려 보니 {obj['lost_why']} → 이미 놓은 물체로 보고 다음부터 고르지 않음")
                continue
            if obj.get('lost'):                           # 가운데로 맞추다 놓침 → 이 물체는 한 번 실패로 적고 다음 물체로
                n = spots.fail(obj.get('name'), obj_xy(obj, base, table), 1)['n']
                print(f'  이 물체 실패 {n}번 → 다른 물체부터')
                continue
            objs = [o for o in find_objects(img, ag.NEAR_Y_CENTER, obj.get('dr', 0.0)) if keep(o, base)]   # 가운데 맞출 때와 같은 범위
            # 화면 좌우 끝에 걸친 물체는 일부만 보여 폭·각도가 틀림 → 가운데로 맞춘 물체가 아니면 후보에서 뺌
            # (12/11: 병을 가운데로 맞췄는데 왼쪽 끝에 걸친 주스팩 조각(폭 1.1cm)을 '가장 가까운 물체'로 고름)
            objs = [o for o in objs if abs(o['cx'] - FRAME_W / 2) < EDGE_KEEP_PX or not ag.at_edge(o)]
            t_scan = time.time()
            target = obj
            xy0 = obj_xy(obj, base, table)
            s = spots.find(obj['name'], xy0)
            h_hint = s['h_hint'] if s else 0.0
            ag.AVOID_WRIST = s.get('wrist_fail') if s else None   # Task 2: 이 자리에서 실패한 손목 각도는 피함
            rot = bool(s and s.get('rot'))                # 지난번에 물체 위에서 닿고 빈손으로 닫힘 → 손목을 90도 돌려 봄 (컵)
            obj, plan = choose_plan(objs, base, tbl, h_hint, first=target, rot=rot)
            if obj is None:
                # 실패로 적어야 같은 물체를 끝없이 다시 쫓지 않음 (12/12: 적지 않아서 99→113→95 를 5라운드 똑같이 반복)
                n = spots.fail(target.get('name'), xy0, 1)['n']
                print(f'  가운데로 맞춘 뒤 물체를 다시 못 찾음 → 이 물체 실패 {n}번')
                continue
            # 긴 물체의 먼 끝이 화면 위로 잘렸으면 카메라를 앞으로 내밀어 한 장 더 찍고 윤곽을 합침 → 진짜 중간을 앎
            # (12/11 사용자: "중간을 잡으라니까 또 끝을 잡음" — 먼 끝을 몰라 보이는 끝에서 5cm 로 짐작했었음)
            obj0 = obj                                    # 합치기 전 물체 (옆 물체 목록에서 자기 자신 빼기용)
            if needs_far_view(obj):
                robot.go([base, *ag.FWD, ag.OBS_WRIST, ag.OBS_GRIP])
                img_f = robot.frame()
                log.save(f'try{k}_fwd.jpg', img_f)
                merged, why = merge_far_view(obj, img, img_f)
                print(f'  앞 보기 ({ag.FWD_DR:.0f}cm 앞으로): {why}')
                if merged is not None:
                    others = [q for q in objs if q is not obj0]
                    obj = merged
                    plan = plan_grasp(obj, base, tbl, h_hint, False, others, rot=rot)
            cls = obj['name']
            xy = obj_xy(obj, base, table)
            s = spots.find(cls, xy)
            retry = s is not None and s['n'] >= MAX_TRY          # 포기했던 물체를 다시 시도하는 중
            if retry:
                print(f"  포기했던 물체 다시 시도 (실패 {s['n']}번)")
            forced = False
            if plan['skip'] and plan['mode'] is not None:   # 옆 물체 때문에 건너뛴 경우: 12/13 사용자 "모두 잡아야 돼" → 항상 시도
                others = [q for q in objs if q is not obj0]
                forced = True
                plan = plan_grasp(obj, base, tbl, h_hint, True, others, rot=rot)
                plan['notes'].append(('--force-cls ' + cls if cls in force_cls else '다시 시도') + ': 옆 물체와 가까워도 시도')
            yolo_cls, api, fut = cls, None, None
            y_conf = float(obj0.get('conf') or obj.get('conf') or 0)
            if cls_api is not None:
                # 12/13 사진 86장 (처음 보는 물건 57 + 학습한 물건 29): YOLO 72, Claude 83 정답.
                #   답이 다를 때 확신도 0.93 미만은 12번 모두 Claude 가 맞고, 0.93 이상(42장)은 YOLO 41·Claude 40 → 0.93 이상은 YOLO 그대로 (84/86)
                #   자리별로 받은 답을 다시 쓰던 것은 뺌 (180230: 우유팩의 답 paper 가 같은 자리에 온 비닐봉지에 붙어 종이 칸으로 감)
                if y_conf >= TASK2_SURE_CONF:
                    print(f'  YOLO {yolo_cls} {y_conf:.2f} (확신도 {TASK2_SURE_CONF} 이상) → YOLO 종류 그대로 (Claude 에 묻지 않음)')
                    api = {'label': None, 'yolo': yolo_cls, 'yolo_conf': y_conf, 'skipped': True}
                else:
                    box = obj0.get('box') or obj['box']    # 앞 보기로 합친 물체는 다른 사진 좌표라 원래 상자
                    label, info, shot = cls_api(img, box)
                    log.save(f'try{k}_claude.jpg', shot)
                    api = {'label': label, 'yolo': yolo_cls, 'yolo_conf': y_conf} | info
                    if label is None:
                        print(f"  Claude 분류 실패 ({info.get('err') or info.get('stop') or info.get('text')}) → YOLO 종류 {cls} 로 대신함")
                    else:
                        print(f"  YOLO {yolo_cls} {y_conf:.2f} → Claude: {label} ({info['sec']}s)")
                        if label != cls:                   # 종류에 따라 잡는 방법이 다름 (비닐: 보이는 가운데·끝까지 닫기 등)
                            obj = dict(obj, name=label)
                            cls = label
                            others = [q for q in objs if q is not obj0]
                            plan = plan_grasp(obj, base, tbl, h_hint, forced, others, rot=rot)
            log.save(f'try{k}_target.jpg', draw_plan(img, obj, plan))
            log.save(f'try{k}_raw.jpg', img)                              # 표시 없는 원본: 계산 바꾼 뒤 다시 돌려볼 때
            print(f"  {describe(obj)}")
            print(f"  계획: {cls} 1번 {plan['base']}, 거리 {plan['r']}cm, 손목 {plan['wrist']}, {plan['mode']}, "
                  f"벌림 {plan['open']}(약 {plan['gap_cm']}cm), 닫기 {plan['close']} (폭 약 {plan['width_cm']}cm)")
            for n in plan['notes']:
                print('  ' + n)
            rec = {'round': k, 'cls': cls, 'conf': obj['conf'], 'xy': [round(v, 1) for v in xy], 'plan': plan}
            if api is not None:
                rec['claude'] = api
            log.data['objects'].append(rec)
            if args.plan_only:
                outcome = 'plan_only'
                print('  --plan-only: 잡지 않고 끝냄')
                break
            if plan['skip']:
                print('  잡지 않음: ' + plan['skip'])
                s = spots.fail(yolo_cls, xy, MAX_TRY)
                if plan['mode'] is None:                      # 팔이 안 닿거나 손가락 높이 차 초과 → 당분간 다시 시도 안 함
                    s['never'] = k
                    s['why'] = f"거리 {plan['r']}cm, 손목 {plan['wrist']}"
                    print(f'  → 이 자리·방향에서는 못 잡음: {NEVER_RECHECK_ROUNDS}라운드 동안 건너뜀')
                rec['result'] = 'skipped'
                continue
            t_plan = time.time()
            replan = []

            def recheck(contact_z, plan=plan, obj=obj, obj0=obj0, forced=forced):
                """내려가다 닿은 높이가 계획에 쓴 높이보다 뚜렷이 높으면 (물체가 더 높음 = 잡을 점이 실제로는 더 가까움) 다시 계획.
                낮게 닿은 경우는 다시 계획하지 않음 (손가락이 물체 양옆으로 내려가면 물체보다 1.5~2cm 낮게 닿음)."""
                hc = contact_z - ag.table_at(plan['r'])
                if not plan['mid'] or hc - plan['h_used'] < RECHECK_DH:
                    return None
                p2 = plan_grasp(obj, base, tbl, hc, forced, [q for q in objs if q is not obj0], rot=rot)
                if p2['skip'] or abs(p2['r'] - plan['r']) < RECHECK_DR:
                    return None
                replan.append(p2)
                return p2
            try:
                if plan.get('stand'):
                    from grasp import grasp_side
                    res = grasp_side(robot.arm, plan['base'], plan['stand']['r_axis'], plan['stand']['neck_h'],
                                     log=lambda s: print('  ' + s), settle_hold=RIGID_SETTLE_HOLD)
                else:
                  res = grasp(robot.arm, plan['base'], plan['r'], plan['wrist'], plan['close'], safe=True,
                            open_angle=plan['open'], gap_cm=plan['gap_cm'], log=lambda s: print('  ' + s), recheck=recheck,
                            dz_max=plan.get('dz_max'), grip_up=plan.get('grip_up', 0.0),
                            settle_hold=RIGID_SETTLE_HOLD if cls == 'plastic' else None, contact_close=contact_close(plan, cls),
                            clear=BOX_CLEAR_CM if plan.get('box_dir') and cls == 'paper' else None,
                            level=LEVEL_CLOSE and cls in ('paper', 'vinyl') and not plan.get('grip_up'),
                            relax=SOFT_RELAX if cls in ('paper', 'vinyl') else None)
            except Unreachable as e:
                print('  ' + str(e) + f' → {NEVER_RECHECK_ROUNDS}라운드 동안 건너뜀')
                s = spots.fail(yolo_cls, xy, MAX_TRY)
                s['never'], s['why'] = k, '팔이 닿지 않음'
                rec['result'] = 'unreachable'
                robot.cur = None
                continue
            if replan:                                    # 닿은 높이로 자리를 옮겨 잡음 → 이후 기록·열기는 새 계획 기준
                plan = replan[0]
                rec['plan2'] = plan
            robot.cur = res['lifted']
            res['cls'] = cls                              # check_held: 비닐·종이는 확인 사진에 안 보이면 쥔 것으로
            t_grasp = time.time()
            ok, why, chk = check_held(robot, res, log, k)
            t_check = time.time()
            rec.update({'grasp': res, 'check': chk})
            print(('  잡힘: ' if ok else '  못 잡음: ') + why)
            if not ok:
                if fut is not None and fut.done():    # 못 잡았어도 온 답은 적어 둠 (다시 시도할 때 씀)
                    lab = late_result(fut, 0)[0]
                    if lab:
                        known.append((xy, lab))
                q = list(robot.cur)
                q[5] = plan['open']                       # 옆 물체를 건드리지 않게 잡을 때만큼만 벌림
                robot.go(q, 500)
                hh = None
                if res['contact_z'] is not None and res['contact_z'] - ag.table_at(res['r']) >= 2.0:
                    hh = res['contact_z'] - ag.table_at(res['r'])
                    print(f'  책상보다 {hh:.1f}cm 위에서 닿음 → 다음엔 높은 물체로 보고 거리 계산')
                elif plan.get('h_assumed'):
                    hh = 0.5                              # 높이를 가정하고 갔는데 책상 높이에서 닿음 → 납작한 물체일 수 있음
                    print(f"  높이 {plan['h_used']}cm 를 가정했는데 책상 높이에서 닿음 → 다음엔 납작한 물체로 보고 거리 계산")
                s = spots.fail(yolo_cls, xy, 1, hh)
                s['wrist_fail'] = plan['wrist']
                n = s['n']
                if (cls == 'plastic' and not plan['mid'] and res['contact_z'] is not None and res['contact_z'] - ag.table_at(res['r']) >= 2.0
                        and res['grip_real'] is not None and res['close'] - res['grip_real'] < ag.STALL_DEG):
                    # 물체 위에서 닿았는데 닫을 때 아무것도 안 걸림 = 손가락이 물체의 긴 방향으로 닫힘 → 다음엔 손목을 90도 돌림
                    s['rot'] = not s.get('rot', False)
                    print('  물체 위에서 닿았는데 빈손으로 닫힘 → 다음엔 손목을 90도 돌려서 잡아 봄')
                rec['result'] = 'missed'
                print(f'  이 자리 실패 {n}번' + (' → 뒤로 미룸 (다른 물체가 없으면 다시 시도)' if n >= MAX_TRY else ''))
                continue
            if fut is not None:                           # 확신도가 높아 기다리지 않고 잡은 물체: 그 사이 온 Claude 답으로 칸을 정함
                label, info, shot = late_result(fut, TASK2_LATE_WAIT_S)
                if shot is not None:
                    log.save(f'try{k}_claude.jpg', shot)
                rec['claude'] = {'label': label, 'yolo': yolo_cls, 'yolo_conf': y_conf, 'late': True} | info
                if label is None:
                    print(f"  Claude 답 없음 ({info.get('err') or info.get('stop') or info.get('text')}) → YOLO 종류 {cls} ({y_conf:.2f}) 로 놓음")
                else:
                    print(f"  Claude: {label} ({info['sec']}s, 잡는 동안 받음)" + (f' — YOLO 는 {yolo_cls} 였음 → {label} 칸으로' if label != cls else ''))
                    cls = label
            robot.cur = place(robot.arm, res, cls, bins, log=lambda s: print('  ' + s))
            t_place = time.time()
            moved += 1
            spots.clear(yolo_cls, xy)                     # 옮긴 물체의 기록(잰 높이, 실패 횟수)은 지움
            known[:] = [(q, lab) for q, lab in known if math.dist(q, xy) >= SAME_SPOT_CM]
            sec = {'scan': round(t_scan - t0, 1), 'plan': round(t_plan - t_scan, 1), 'grasp': round(t_grasp - t_plan, 1),
                   'check': round(t_check - t_grasp, 1), 'place': round(t_place - t_check, 1), 'total': round(t_place - t0, 1)}
            rec.update({'result': 'placed', 'sec': sec})
            print(f"  {cls} 놓음. 시간: 찾기 {sec['scan']}s, 계획 {sec['plan']}s, 잡기 {sec['grasp']}s, "
                  f"확인 {sec['check']}s, 놓기 {sec['place']}s = {sec['total']}s"
                  + ('  ⚠️ 1분 넘음' if sec['total'] > TIME_LIMIT else ''))
            if args.once:
                outcome = 'once'
                break
        else:
            outcome = 'max_rounds'
            print(f'{args.max_rounds}번 반복해서 멈춤')
        if outcome in ('done', 'max_rounds'):
            robot.go([HOME_BASE, *ag.OBS, ag.OBS_WRIST, ag.OBS_GRIP], 1200)   # 12/13 사용자: 끝나면 기본자세로
            print(f'기본자세(관찰 자세, 1번 {HOME_BASE})로 돌아감')
    finally:
        try:                                              # 그리퍼가 닫힌 채 끝나면 (Ctrl+C 등) 서보가 계속 밀고 있음 → 풀어 둠
            from grasp import REST_GRIP
            q = robot.arm.read6()
            if None not in q and q[5] > REST_GRIP + 15:
                q[5] = REST_GRIP
                robot.arm.write6(q, 500)
                print(f'  그리퍼를 {REST_GRIP} 로 풀어 둠')
        except Exception as e:
            print(f'  (그리퍼 풀기 실패: {e})')
        robot.close()
        log.finish(outcome)
        for s in spots.items:
            if s.get('bin'):
                print(f"  가운데로 맞춰 보니 색종이 위였던 물체: {s['cls']} 대략 ({s['xy'][0]:.0f}, {s['xy'][1]:.0f})cm")
            elif s['n'] >= GIVE_UP_N:
                print(f"  {GIVE_UP_N}번 넘게 실패해서 포기한 물체: {s['cls']} 대략 ({s['xy'][0]:.0f}, {s['xy'][1]:.0f})cm, 실패 {s['n']}번")
            elif s.get('never'):
                print(f"  못 잡는 자리·방향이라 건너뛴 물체: {s['cls']} 대략 ({s['xy'][0]:.0f}, {s['xy'][1]:.0f})cm, {s.get('why', '')}")
            elif s['n'] >= MAX_TRY:
                print(f"  여러 번 실패한 물체: {s['cls']} 대략 ({s['xy'][0]:.0f}, {s['xy'][1]:.0f})cm, 실패 {s['n']}번")
        print(f'결과: {outcome}, 옮긴 물체 {moved}개, 전체 {time.time() - t_all:.0f}s  기록: {log.dir}')


def main():
    ap = argparse.ArgumentParser(description='손목 카메라만으로 찾기 → 잡기 → 종류별로 놓기 반복')
    ap.add_argument('--claude', action='store_true', help='YOLO 대신 Claude 가 사진을 보고 인식·분류 (results/claude_req)')
    ap.add_argument('--model', help='YOLO 모델 (.pt 또는 NCNN 폴더). 안 주면 models/ncnn_wrist_seg_v5d_c4_rb')
    ap.add_argument('--conf', type=float, default=None, help=f'YOLO 확신도 기준 (기본 {ag.YOLO_CONF}, --task2 는 {TASK2_CONF})')
    ap.add_argument('--task2', action='store_true', help='Task 2: 학습 안 한 물체. 종류는 Claude API 가 정함 (키: ~/choi/.anthropic.env)')
    ap.add_argument('--once', action='store_true', help='하나만 옮기고 끝')
    ap.add_argument('--plan-only', action='store_true', help='둘러보고 계획만 출력 (잡지 않음)')
    ap.add_argument('--force-cls', nargs='*', help='이 종류는 옆 물체와 가까워도 처음부터 잡기 시도 (예: paper)')
    ap.add_argument('--max-rounds', type=int, default=MAX_ROUNDS, help=f'최대 라운드 (기본 {MAX_ROUNDS}, 못 잡는 물체가 남으면 여기서 멈춤)')
    run(ap.parse_args())


if __name__ == '__main__':
    main()
