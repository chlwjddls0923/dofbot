#!/usr/bin/env python3
"""
MuJoCo 로 DofBot 모델(URDF)과 우리 계산(arm_ik.py)을 맞춰 보고, 최종 코드가 보내는 자세들이
책상·자기 몸과 부딪히는지, 관절 범위 안인지 확인

  python sim/check_mujoco.py --model sim/model            # 모델: EliteGuzhva/dofbot description (URDF + STL)
  python sim/check_mujoco.py --model sim/model --plot out # 자세 그림 저장

모델 받기 (한 번):  python sim/fetch_model.py sim/model
필요: mujoco, numpy, (그림) matplotlib. 로봇은 없어도 됨 (Arm_Lib 는 불러오지 않음)

팔 기구학만 보는 시뮬레이션. 카메라·물체·잡기 물리(닫힐 때 손끝이 내려오는 것, 미끄러짐)·서보 처짐·관절 유격은 없음.
로봇을 반납한 뒤 할 수 있는 유일한 시뮬레이션이라, 여기서 OK 여도 실제로 잡히는지는 모름.

자세와 상수는 복사하지 않고 지금 robot/ 코드에서 그대로 읽음 (robot/ 을 고치면 결과도 따라 바뀜)
  관절 범위 arm_ik.LIMITS, 책상 높이 table_floor.json(grasp.table_floor), 내려가기 grasp.plan_descent·hover_z·joints5,
  관찰 자세 auto_grasp.OBS·FWD·scan_path (auto_grasp 는 cv2 필요. 없으면 관찰 자세만 건너뜀), 수거 위치 bins.json(place.load_bins)

하는 일
  1) 서보 각도 → URDF 관절 라디안 대응(부호) 찾기: 여러 자세에서 우리 fk 와 MuJoCo joint5 위치가 가장 잘 맞는 부호
  2) 맞춘 뒤 오차 (cm): 링크 길이·각도 규칙이 모델과 같은지
  3) 바닥판(base_link) 메시의 가장 낮은 점(모델 z 0 근처)과 실측 책상 높이(table_floor.json) 비교
  4) 자세마다
       - 책상과 충돌: 링크 메시(link2~5)의 가장 낮은 꼭짓점과 그리퍼 끝이 그 거리의 책상(table_floor)보다 0.3cm 넘게 아래인지
         (table_floor 는 그 거리에서 손끝이 판에 닿는 명령 높이를 잰 값이라 그리퍼는 상자 모서리가 아니라 끝 높이로 비교)
       - 자기 충돌: MuJoCo 접촉 (붙어 있는 링크끼리는 제외. 메시는 볼록 껍질로 계산되어 실제보다 크게 잡힘)
       - 관절 범위: 보내는 서보 각도가 arm_ik.LIMITS 안인지 (밖이면 Arm.write6 가 잘라서 보냄),
                    관절 라디안이 URDF 범위 안인지
     자세 목록 (run_wrist_task → auto_grasp → grasp → place)
       - 관찰 자세: auto_grasp.scan_path() 순서 (먼 줄 FWD·가까운 줄 OBS, 1번 45~135). 끝나면 돌아가는 기본자세도 관찰 자세 1번 90
       - 잡기 경로: 7~31cm 마다 grasp.grasp 처럼 물체 위(hover_z) → PROBE_START_Z → 0.5cm씩 → 바닥 한계
         (책상 + GRIP_CLEAR = 가장 낮게 닫는 경우. 실제로는 닫힐 때 손끝이 내려오는 양만큼 더 높음), 손목 90, 1번 30·90·150
       - 놓기: bins.json 종류마다 place.place 의 나르는 자세(CARRY_R) → 수거 위치 위 → 놓는 높이 (비닐은 손목 흔들기 포함)
     그리퍼는 URDF 에 없어서 joint5 에서 손목축 방향 9.99cm 상자(폭 6cm, 두께 2cm)로 넣음 (서보 5번 90 이면 폭이 좌우)
  넣지 않은 것: 세운 병 옆 잡기(grasp.grasp_side), 들어올리기, Task 2 상자(box_plan)
"""
import argparse
import itertools
import json
import math
import os
import re
import sys
import types

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROBOT = os.path.join(os.path.dirname(HERE), 'robot')
sys.path.insert(0, ROBOT)

try:
    import capture_sweep  # noqa: E402,F401  (cv2 필요)
except ImportError:
    # cv2 가 없는 PC: grasp 가 불러오는 capture_sweep.Arm 자리만 채움 (관절 범위 LIMITS 는 arm_ik 에 있음)
    _m = types.ModuleType('capture_sweep')
    _m.Arm = None
    sys.modules['capture_sweep'] = _m
from arm_ik import H0, L2, L3, L4, LIMITS  # noqa: E402
import grasp  # noqa: E402
import place  # noqa: E402
try:
    import auto_grasp as ag  # noqa: E402  (cv2 필요)
    AG_ERR = None
except ImportError as e:
    ag, AG_ERR = None, e

import mujoco  # noqa: E402

WRIST_TO_J5 = 7.385          # URDF: joint4 → joint5 (cm)
TIP = L4 - WRIST_TO_J5       # joint5 → 그리퍼 끝 (우리 L4 에서 역산)
TABLE_TOL = 0.3              # 책상보다 이만큼 넘게 아래면 충돌로 봄 (cm)
GRASP_RS = range(7, 32)      # 잡기 거리 7~31cm (31 = auto_grasp.R_KEEP_MAX, 이보다 먼 물체는 판 밖으로 봄)
GRASP_BASES = (LIMITS[1][0], 90, LIMITS[1][1])   # 책상 높이는 방향과 상관없지만 바닥판과의 자기 충돌은 방향마다 다를 수 있음
WRIST = 90                   # 손목: 손가락이 좌우로 닫힘 (기울여 잡을 때 코드가 고르는 방향)
ARM_BODIES = ['link2', 'link3', 'link4', 'link5']


def to_mujoco_urdf(model_dir):
    """받은 URDF(dofbot_orig.urdf)를 MuJoCo 가 읽게 고쳐 dofbot_mj.urdf 로 한 번 씀 (메시 경로, compiler 옵션)."""
    src_path = os.path.join(model_dir, 'dofbot_orig.urdf')
    if not os.path.exists(src_path):
        sys.exit(f'모델 없음: {src_path}\n먼저: python sim/fetch_model.py {model_dir}')
    with open(src_path) as f:
        src = f.read()
    src = re.sub(r'package://[^"]*/meshes/', '', src)
    src = src.replace('<robot name="dofbot">', '<robot name="dofbot"><mujoco><compiler meshdir="meshes" '
                      'balanceinertia="true" discardvisual="true" fusestatic="false"/></mujoco>', 1)
    if '<mujoco>' not in src:
        src = re.sub(r'(<robot[^>]*>)', r'\1<mujoco><compiler meshdir="meshes" balanceinertia="true" '
                     r'discardvisual="true" fusestatic="false"/></mujoco>', src, count=1)
    path = os.path.join(model_dir, 'dofbot_mj.urdf')
    with open(path, 'w') as f:
        f.write(src)
    return path


def load(path):
    """meshdir 가 상대 경로라 문자열이 아니라 파일에서 읽음 (from_string 은 메시를 못 찾을 수 있음)."""
    return mujoco.MjSpec.from_file(path)


def add_gripper(spec, sign):
    """joint5 프레임(link5)에 손목축 방향 그리퍼 상자."""
    b = spec.body('link5')
    g = b.add_geom()
    g.name = 'gripper'
    g.type = mujoco.mjtGeom.mjGEOM_BOX
    g.size = [0.03, 0.01, TIP / 200]                  # 반폭 3cm, 반두께 1cm, 반길이
    g.pos = [0, 0, sign * TIP / 200]
    s = b.add_site()
    s.name = 'tip'
    s.pos = [0, 0, sign * TIP / 100]
    return spec


def servo_to_q(sv, signs, offs):
    return [signs[i] * math.radians(sv[i] - offs[i]) for i in range(5)]


def ours_xyz(sv, upto='j5'):
    """우리 평면 fk → 3D (base 방향 90 = +Y 로 둠, 나중에 회전 맞춤). cm.
    arm_ik.fk 는 L4(그리퍼 끝)까지만 계산해서 joint5 위치(upto='j5')를 내려고 따로 둠."""
    j1, j2, j3, j4 = sv[:4]
    a2 = math.radians(90 - j2)
    a3 = a2 + math.radians(90 - j3)
    a4 = a3 + math.radians(90 - j4)
    l4 = WRIST_TO_J5 if upto == 'j5' else L4
    r = L2 * math.sin(a2) + L3 * math.sin(a3) + l4 * math.sin(a4)
    z = H0 + L2 * math.cos(a2) + L3 * math.cos(a3) + l4 * math.cos(a4)
    t = math.radians(j1)
    return np.array([r * math.cos(t), r * math.sin(t), z])


def fit_mapping(model, data, rng):
    """부호(±1)와 1번 회전 오프셋을 찾아 우리 fk 와 MuJoCo joint5 위치를 맞춤."""
    bid = model.body('link5').id
    samples = [[rng.uniform(40, 140), rng.uniform(50, 140), rng.uniform(20, 120), rng.uniform(20, 120), 90]
               for _ in range(40)]
    best = None
    for s in itertools.product((1, -1), repeat=4):
        for off1 in (0, 90, 180, 270):
            signs = [s[0], s[1], s[2], s[3], 1]
            offs = [off1, 90, 90, 90, 90]
            err = []
            for sv in samples:
                data.qpos[:5] = servo_to_q(sv, signs, offs)
                mujoco.mj_kinematics(model, data)
                p = data.xpos[bid] * 100
                err.append(np.linalg.norm(p - ours_xyz(sv)))
            e = float(np.mean(err))
            if best is None or e < best[0]:
                best = (e, signs, offs, float(np.max(err)))
    return best


def lowest_z(model, data, body_names, boxes=True):
    """바디들의 메시 꼭짓점(boxes 면 상자 꼭짓점도) 중 가장 낮은 z (cm), 그 바디, 그 점의 로봇 축에서 수평 거리 (cm)."""
    low = (1e9, None, 0.0)
    for name in body_names:
        b = model.body(name).id
        for gi in range(model.ngeom):
            if model.geom_bodyid[gi] != b:
                continue
            R = data.geom_xmat[gi].reshape(3, 3)
            p = data.geom_xpos[gi]
            if model.geom_type[gi] == mujoco.mjtGeom.mjGEOM_MESH:
                mid = model.geom_dataid[gi]
                v = model.mesh_vert[model.mesh_vertadr[mid]:model.mesh_vertadr[mid] + model.mesh_vertnum[mid]]
            elif boxes and model.geom_type[gi] == mujoco.mjtGeom.mjGEOM_BOX:
                v = np.array(list(itertools.product(*[(-x, x) for x in model.geom_size[gi]])))
            else:
                continue
            w = v @ R.T + p
            i = int(np.argmin(w[:, 2]))
            if w[i, 2] * 100 < low[0]:
                low = (float(w[i, 2]) * 100, name, float(np.hypot(w[i, 0], w[i, 1])) * 100)
    return low


def self_contacts(model, data):
    out = []
    for i in range(data.ncon):
        c = data.contact[i]
        b1, b2 = model.geom_bodyid[c.geom1], model.geom_bodyid[c.geom2]
        if b1 == b2 or model.body_parentid[b1] == b2 or model.body_parentid[b2] == b1:
            continue
        if c.dist < -0.002:                               # 2mm 이상 파고든 것만
            out.append(f'{model.body(b1).name}-{model.body(b2).name} {c.dist * 100:.1f}cm')
    return out


def clip_servo(sv):
    """Arm.write6 처럼 LIMITS(arm_ik) 로 자른 각도와, 잘린 관절 설명."""
    out, notes = [], []
    for i, v in enumerate(sv):
        lo, hi = LIMITS[i + 1]
        c = min(max(v, lo), hi)
        if abs(c - v) > 1e-6:
            notes.append(f'{i + 1}번 명령 {v:.1f} → {c} (LIMITS {lo}~{hi})')
        out.append(c)
    return out, notes


def check_pose(model, data, sv, signs, offs):
    """한 자세(1~5번 서보 명령)를 모델에 넣고 결과: 끝·가장 낮은 곳·책상 여유·자기 충돌·관절 범위."""
    sent, limit = clip_servo(sv)
    q = servo_to_q(sent, signs, offs)
    for j in range(5):
        lo, hi = model.jnt_range[j]
        if model.jnt_limited[j] and not lo - 1e-6 <= q[j] <= hi + 1e-6:
            limit.append(f'joint{j + 1} {q[j]:.2f}rad (URDF {lo:.2f}~{hi:.2f})')
    data.qpos[:5] = q
    mujoco.mj_forward(model, data)
    tip = data.site('tip').xpos * 100
    tip_r = float(np.hypot(tip[0], tip[1]))
    lz, lb, lr = lowest_z(model, data, ARM_BODIES, boxes=False)     # 링크 메시
    if tip[2] < lz:
        lz, lb, lr = float(tip[2]), 'tip', tip_r
    table = grasp.table_floor(lr)
    bz, _, br = lowest_z(model, data, ['link5'])                     # 참고: 그리퍼 상자 모서리까지 본 가장 낮은 곳
    flag = []
    if lz < table - TABLE_TOL:
        flag.append(f'책상 아래 {table - lz:.1f}cm ({lb})')
    sc = self_contacts(model, data)
    if sc:
        flag.append('자기 충돌 ' + ', '.join(sc))
    if limit:
        flag.append('관절 범위 ' + ', '.join(limit))
    return {'sent': sent, 'tip_z': float(tip[2]), 'tip_r': tip_r, 'low': lz, 'low_body': lb, 'table': table,
            'margin': lz - table, 'box_margin': bz - grasp.table_floor(br), 'flag': flag}


def print_pose(name, sv, res):
    print(f'  {"⚠️" if res["flag"] else "OK"} {name}: 서보 {[round(v, 1) for v in sv]}, 끝 r {res["tip_r"]:.1f} z {res["tip_z"]:.1f}, '
          f'가장 낮은 곳 {res["low"]:.1f}cm ({res["low_body"]}, 책상 {res["table"]:.2f} 위 {res["margin"]:+.1f})'
          + ('  ← ' + '; '.join(res['flag']) if res['flag'] else ''))


def obs_poses():
    """관찰 자세 (auto_grasp.scan_path 순서: 먼 줄 FWD 1번 135→45, 가까운 줄 OBS 45→135). (이름, 서보 1~5번, 그림 이름)"""
    out = []
    for b, fwd in ag.scan_path():
        tag = f'{"FWD" if fwd else "OBS"} b{b}' if b == 90 else None
        out.append((f'관찰 {"먼 줄 FWD" if fwd else "가까운 줄 OBS"} 1번 {b}', [b, *(ag.FWD if fwd else ag.OBS), ag.OBS_WRIST], tag))
    return out


def descent_path(r, base, wrist=WRIST):
    """grasp.grasp 가 물체에 닿지 않고 바닥 한계까지 내려갈 때 보내는 자세.
    돌려줌: (plan_descent 결과, 바닥 한계, [(높이, 서보 1~5번 또는 None=닿을 수 없음)]). 못 잡는 거리면 바닥·경로 None."""
    p = grasp.plan_descent(r, wrist)
    if p['mode'] is None:
        return p, None, None
    a4, top = p['a4'], p['top']
    floor = max(p['floor'], round(grasp.table_floor(r) + grasp.GRIP_CLEAR, 2))   # 닫힐 때 손끝 내려오는 양은 0 (가장 낮은 경우)

    def joints(z, fixed):
        try:
            return grasp.joints5(base, r, z, wrist, a4 if fixed else None)
        except grasp.Unreachable:
            return None
    z = grasp.hover_z(r)
    path = [(z, joints(z, False))]
    fixed = False
    z0 = max(floor, min(z, round(grasp.PROBE_START_Z * 2) / 2))         # 높이를 모르는 물체: 여기까지 한 번에
    if z0 < z:
        fixed = a4 is not None and z0 <= top
        z = z0
        path.append((z, joints(z, fixed)))
    while z > floor + 1e-6:
        z = round(max(z - grasp.STEP_Z, floor), 2)
        if not fixed and a4 is not None and z <= top:
            fixed = True                                               # 여기서부터 그리퍼 방향 고정
        path.append((z, joints(z, fixed)))
    return p, floor, path


def place_poses(wrist=WRIST):
    """bins.json 종류마다 place.place 가 보내는 자세. (이름, 서보 1~5번 또는 None, 그림 이름)"""
    out = []
    zt = place.carry_z(place.CARRY_R)
    for cls, b in place.load_bins().items():
        try:
            p = place.plan_place({'base': 90, 'r': 15, 'grip_z': grasp.table_floor(15) + grasp.GRIP_CLEAR}, b)
        except grasp.Unreachable as e:
            out.append((f'놓기 {cls}: {e}', None, None))
            continue
        steps = [(f'놓기 {cls} 나르기 1번 {b["base"]} r={place.CARRY_R} z={zt}', place.CARRY_R, zt, wrist, None),
                 (f'놓기 {cls} 수거 위치 위 r={p["r"]} z={p["carry_z"]}', p['r'], p['carry_z'], wrist, None),
                 (f'놓기 {cls} 놓는 높이 r={p["r"]} z={p["drop_z"]}', p['r'], p['drop_z'], wrist, f'place {cls}')]
        if cls == 'vinyl':
            for dw in (place.SHAKE_DEG, -place.SHAKE_DEG):
                w = max(0, min(180, wrist + dw))
                steps.append((f'놓기 vinyl 손목 흔들기 {w}', p['r'], p['drop_z'], w, None))
        for name, r, z, w, tag in steps:
            try:
                out.append((name, grasp.joints5(b['base'], r, z, w), tag))
            except grasp.Unreachable as e:
                out.append((f'{name}: {e}', None, None))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--model', default=os.path.join(HERE, 'model'))
    ap.add_argument('--plot', help='자세 그림 저장 폴더')
    a = ap.parse_args()
    rng = np.random.default_rng(0)
    if grasp.table_floor(15) is None:
        sys.exit(f'책상 높이 표 없음: {grasp.TABLE_FLOOR_FILE}')

    urdf = to_mujoco_urdf(a.model)
    model = load(urdf).compile()
    data = mujoco.MjData(model)
    print(f'바디: {[model.body(i).name for i in range(model.nbody)]}, 관절 {model.njnt}개')

    e, signs, offs, emax = fit_mapping(model, data, rng)
    print(f'\n[1] 서보 → URDF 관절: 부호 {signs[:4]}, 1번 오프셋 {offs[0]}도 (q = 부호 × (서보 − 오프셋))')
    print(f'[2] 우리 fk 와 MuJoCo joint5 위치 차이: 평균 {e:.2f}cm, 최대 {emax:.2f}cm')

    # 그리퍼 끝 방향 부호: 우리 fk 끝과 맞는 쪽
    best = None
    for sg in (1, -1):
        sp = load(urdf)
        add_gripper(sp, sg)
        m2 = sp.compile()
        d2 = mujoco.MjData(m2)
        errs = []
        for _ in range(20):
            sv = [rng.uniform(40, 140), rng.uniform(50, 140), rng.uniform(20, 120), rng.uniform(20, 120), 90]
            d2.qpos[:5] = servo_to_q(sv, signs, offs)
            mujoco.mj_kinematics(m2, d2)
            errs.append(np.linalg.norm(d2.site('tip').xpos * 100 - ours_xyz(sv, 'tip')))
        if best is None or np.mean(errs) < best[0]:
            best = (float(np.mean(errs)), sg, m2, d2)
    print(f'    그리퍼 끝(joint5 + {TIP:.2f}cm)까지: 평균 차이 {best[0]:.2f}cm')
    model, data = best[2], best[3]

    data.qpos[:] = 0
    mujoco.mj_forward(model, data)
    low_base = lowest_z(model, data, ['base_link'])[0]
    with open(grasp.TABLE_FLOOR_FILE) as f:
        tz = json.load(f)['z']
    print(f'\n[3] 바닥판 메시 가장 낮은 점: z = {low_base:.1f}cm (모델 z 0 = base_link 원점)')
    print(f'    실측 책상(table_floor.json, 손끝이 판에 닿는 명령 높이) {min(tz):.2f} ~ {max(tz):.2f}cm '
          f'→ 바닥판 밑면보다 {low_base - max(tz):.1f} ~ {low_base - min(tz):.1f}cm 아래 (모델·서보 각도 오차가 섞인 값)')

    cnt = dict.fromkeys(('책상 아래', '자기 충돌', '관절 범위', '닿을 수 없음'), 0)   # 문제가 있는 줄 수 (종류별)

    def tally(flags):
        for k in cnt:
            cnt[k] += any(k in f for f in flags)

    shots = []
    print(f'\n[4] 관찰 자세 (auto_grasp.OBS {list(ag.OBS) if ag else "?"}, FWD {list(ag.FWD) if ag else "?"})')
    if ag is None:
        print(f'  - 건너뜀: auto_grasp 를 불러오지 못함 ({AG_ERR})')
    for name, sv, tag in (obs_poses() if ag else []):
        res = check_pose(model, data, sv, signs, offs)
        print_pose(name, sv, res)
        tally(res['flag'])
        if tag:
            shots.append((tag, res['sent']))

    print(f'\n[5] 잡기 경로 (grasp.grasp: 물체 위 → {grasp.PROBE_START_Z} → {grasp.STEP_Z}cm씩 → '
          f'책상 + GRIP_CLEAR {grasp.GRIP_CLEAR}), 손목 {WRIST}, 1번 {"/".join(map(str, GRASP_BASES))}')
    for r in GRASP_RS:
        p, floor, path = descent_path(r, 90)
        if path is None:
            print(f'  - r={r:2d} 못 잡음: {p["why"]} (auto_grasp.plan_grasp 는 로봇 쪽으로 최대 '
                  f'{ag.PULL_MAX_CM if ag else "?"}cm 당겨 잡음)')
            continue
        worst, box, found, n = None, None, {}, 0                     # found: 문제 → 그 문제가 난 높이들
        for base in GRASP_BASES:
            for z, sv in descent_path(r, base)[2]:
                if sv is None:
                    found.setdefault(f'1번 {base}: 닿을 수 없음', []).append(z)
                    continue
                res = check_pose(model, data, sv, signs, offs)
                n += 1
                if worst is None or res['margin'] < worst['margin']:
                    worst = res
                box = res['box_margin'] if box is None else min(box, res['box_margin'])
                for fl in res['flag']:
                    found.setdefault(f'1번 {base}: {fl}', []).append(z)
        flags = [f'{k} (z {zs[0]}~{zs[-1]}, {len(zs)}단계)' for k, zs in found.items()]
        tally(flags)
        mode = p['mode'] + (f' a4 {p["a4"]} (z {p["top"]} 부터 고정)' if p['a4'] is not None else '')
        print(f'  {"⚠️" if flags else "OK"} r={r:2d} {mode}: 자세 {n}개, 물체 위 {path[0][0]} → 바닥 한계 {floor} '
              f'(책상 {grasp.table_floor(r):.2f}), 책상과 가장 가까운 곳 {worst["margin"]:+.1f}cm ({worst["low_body"]}, '
              f'z {worst["low"]:.1f}), 그리퍼 상자 모서리 {box:+.1f}cm' + ('  ← ' + '; '.join(flags) if flags else ''))
        if r in (10, 16, 20, 24, 27):
            shots.append((f'r={r} z={floor}', check_pose(model, data, path[-1][1], signs, offs)['sent']))

    print(f'\n[6] 놓기 (bins.json, place.plan_place: 나르는 거리 CARRY_R {place.CARRY_R}cm)')
    for name, sv, tag in place_poses():
        if sv is None:
            print(f'  ⚠️ {name}')
            cnt['닿을 수 없음'] += 1
            continue
        res = check_pose(model, data, sv, signs, offs)
        print_pose(name, sv, res)
        tally(res['flag'])
        if tag:
            shots.append((tag, res['sent']))

    print('\n요약 (⚠️ 줄 수): ' + ', '.join(f'{k} {v}' for k, v in cnt.items()))
    if a.plot:
        plot(model, data, shots, signs, offs, a.plot)


def plot(model, data, shots, signs, offs, out):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    os.makedirs(out, exist_ok=True)
    rs = np.linspace(-12, 34, 93)
    fig, axes = plt.subplots(1, len(shots), figsize=(3.2 * len(shots), 4))
    for ax, (tag, sv) in zip(np.atleast_1d(axes), shots):
        data.qpos[:5] = servo_to_q(sv, signs, offs)
        mujoco.mj_forward(model, data)
        t = math.radians(sv[0])
        for gi in range(model.ngeom):
            R = data.geom_xmat[gi].reshape(3, 3)
            p = data.geom_xpos[gi]
            if model.geom_type[gi] == mujoco.mjtGeom.mjGEOM_MESH:
                mid = model.geom_dataid[gi]
                v = model.mesh_vert[model.mesh_vertadr[mid]:model.mesh_vertadr[mid] + model.mesh_vertnum[mid]][::25]
            elif model.geom_type[gi] == mujoco.mjtGeom.mjGEOM_BOX:
                v = np.array(list(itertools.product(*[np.linspace(-x, x, 6) for x in model.geom_size[gi]])))
            else:
                continue
            w = (v @ R.T + p) * 100
            rr = w[:, 0] * math.cos(t) + w[:, 1] * math.sin(t)          # 팔이 뻗은 방향 거리
            ax.scatter(rr, w[:, 2], s=0.3, c='orange' if model.geom_type[gi] == mujoco.mjtGeom.mjGEOM_BOX else 'k')
        ax.plot(rs, [grasp.table_floor(abs(r)) for r in rs], color='brown')   # 실측 책상 (거리마다 다름)
        tip = data.site('tip').xpos * 100
        ax.plot(tip[0] * math.cos(t) + tip[1] * math.sin(t), tip[2], 'r*', ms=10)
        ax.set_xlim(-12, 34)
        ax.set_ylim(-8, 48)
        ax.set_aspect('equal')
        ax.set_title(f'{tag}\n{[round(v) for v in sv]}', fontsize=8)   # 서버에 한글 글꼴이 없을 수 있어 그림 이름은 영문
    fig.tight_layout()
    path = os.path.join(out, 'poses_side.png')
    fig.savefig(path, dpi=110)
    print('그림:', path)


if __name__ == '__main__':
    main()
