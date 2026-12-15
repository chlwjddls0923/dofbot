#!/usr/bin/env python3
"""
MuJoCo 로 DofBot 모델(URDF)과 우리 계산(arm_ik.py)을 맞춰 보고, 코드가 보내는 자세들이 책상·자기 몸과 부딪히는지 확인

  python sim/check_mujoco.py --model sim/model            # 모델: EliteGuzhva/dofbot description (URDF + STL)
  python sim/check_mujoco.py --model sim/model --plot out # 자세 그림 저장

모델 받기 (DGX 에서 한 번):  python sim/fetch_model.py sim/model

하는 일
  1) 서보 각도 → URDF 관절 라디안 대응(부호) 찾기: 여러 자세에서 우리 fk 와 MuJoCo joint5 위치가 가장 잘 맞는 부호
  2) 맞춘 뒤 오차 (cm): 링크 길이·각도 규칙이 모델과 같은지
  3) 바닥판(base_link) 메시의 가장 낮은 점 = 모델 z 0 아래로 몇 cm 인지 (모델에서 책상이 -4cm 로 나오는 이유 확인)
  4) 자세 목록(접은 자세, 관찰 자세, 7~24cm 잡기 경로, 수거 위치 놓기)마다
       - 책상과 충돌: 링크 메시·그리퍼 상자의 가장 낮은 점이 책상(TABLE_Z)보다 아래인지
       - 자기 충돌: MuJoCo 접촉 (붙어 있는 링크끼리는 제외)
     그리퍼는 URDF 에 없어서 joint5 에서 손목축 방향 9.99cm 상자(폭 6cm, 두께 2cm)로 넣음
"""
import argparse
import itertools
import math
import os
import re
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'robot'))

import types                                            # noqa: E402  (capture_sweep 는 cv2 가 필요해서 LIMITS 만 흉내)
if 'capture_sweep' not in sys.modules:
    m = types.ModuleType('capture_sweep')
    m.LIMITS = {1: (30, 150), 2: (40, 150), 3: (0, 120), 4: (0, 120), 5: (0, 180), 6: (10, 170)}
    sys.modules['capture_sweep'] = m
from arm_ik import L2, L3, L4, H0, descent_plan, fk, ik, ik_fixed  # noqa: E402

import mujoco                                           # noqa: E402

WRIST_TO_J5 = 7.385          # URDF: joint4 → joint5 (cm)
TIP = L4 - WRIST_TO_J5       # joint5 → 그리퍼 끝 (우리 L4 에서 역산)
TABLE_Z = -4.0
DESCEND_TOPS, MIN_Z, HOVER = (2.0, 1.0, 0.0, -1.0), -5.0, 8.0


def load(model_dir):
    src = open(os.path.join(model_dir, 'dofbot_orig.urdf')).read()
    src = re.sub(r'package://[^"]*/meshes/', '', src)
    src = src.replace('<robot name="dofbot">', '<robot name="dofbot"><mujoco><compiler meshdir="meshes" '
                      'balanceinertia="true" discardvisual="true" fusestatic="false"/></mujoco>', 1)
    if '<mujoco>' not in src:
        src = re.sub(r'(<robot[^>]*>)', r'\1<mujoco><compiler meshdir="meshes" balanceinertia="true" '
                     r'discardvisual="true" fusestatic="false"/></mujoco>', src, count=1)
    path = os.path.join(model_dir, 'dofbot_mj.urdf')
    open(path, 'w').write(src)
    spec = mujoco.MjSpec.from_file(path)
    return spec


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
    """우리 평면 fk → 3D (base 방향 90 = +Y 로 둠, 나중에 회전 맞춤). cm."""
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


def lowest_z(model, data, body_names):
    """바디들의 메시 꼭짓점 중 가장 낮은 z (cm) 와 그 바디."""
    low = (1e9, None)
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
            elif model.geom_type[gi] == mujoco.mjtGeom.mjGEOM_BOX:
                v = np.array(list(itertools.product(*[(-x, x) for x in model.geom_size[gi]])))
            else:
                continue
            z = float(np.min((v @ R.T + p)[:, 2])) * 100
            if z < low[0]:
                low = (z, name)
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


def poses():
    """코드가 실제로 보내는 자세들 (이름, [1~5번 서보])."""
    out = [('PARK 접은 자세', [90, 150, 120, 100, 90]), ('관찰 자세 1번 90', [90, 120, 0, 1, 90]),
           ('관찰 자세 1번 45', [45, 120, 0, 1, 90]), ('관찰 자세 1번 135', [135, 120, 0, 1, 90]),
           ('똑바로 위', [90, 90, 90, 90, 90])]
    for r in (7, 8, 10, 12, 14, 16, 18, 20, 22, 23, 24):
        dp = descent_plan(r, DESCEND_TOPS, MIN_Z, 90, 6.0)
        if dp['mode'] is None:
            out.append((f'잡기 r={r} 불가', None))
            continue
        z_hover = next((z for z in np.arange(HOVER, MIN_Z, -0.5) if ik(r, z)), None)
        js = ik(r, z_hover)[0]
        out.append((f'잡기 r={r} 시작 높이 {z_hover} ({dp["mode"]})', [90, *js, 90]))
        zb = dp['floor']
        js = ik_fixed(r, zb, dp['a4']) if dp['a4'] is not None else ik(r, zb)[0]
        out.append((f'잡기 r={r} 최저 {zb} ({dp["mode"]})', [90, *js, 90]))
    for name, b, r in (('paper', 150, 25), ('vinyl', 30, 25), ('plastic', 90, 27)):
        for z in (-1.0, 4.0):
            res = ik(r, z)
            if res:
                out.append((f'놓기 {name} r={r} z={z}', [b, *res[0], 90]))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--model', default=os.path.join(HERE, 'model'))
    ap.add_argument('--plot', help='자세 그림 저장 폴더')
    a = ap.parse_args()
    rng = np.random.default_rng(0)

    spec = load(a.model)
    model = spec.compile()
    data = mujoco.MjData(model)
    print(f'바디: {[model.body(i).name for i in range(model.nbody)]}, 관절 {model.njnt}개')

    e, signs, offs, emax = fit_mapping(model, data, rng)
    print(f'\n[1] 서보 → URDF 관절: 부호 {signs[:4]}, 1번 오프셋 {offs[0]}도 (q = 부호 × (서보 − 오프셋))')
    print(f'[2] 우리 fk 와 MuJoCo joint5 위치 차이: 평균 {e:.2f}cm, 최대 {emax:.2f}cm')

    # 그리퍼 끝 방향 부호: 우리 fk 끝과 맞는 쪽
    best = None
    for sg in (1, -1):
        sp = load(a.model)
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
    low_base, _ = lowest_z(model, data, ['base_link'])
    print(f'\n[3] 바닥판 메시 가장 낮은 점: z = {low_base:.1f}cm (모델 z 0 = base_link 원점)')
    print(f'    → 실제 책상이 이 높이면, 우리 모델의 책상 약 {TABLE_Z}cm 와 {abs(low_base - TABLE_Z):.1f}cm 차이')

    print(f'\n[4] 자세별 충돌 (책상 = 모델 z {TABLE_Z}cm, 그리퍼 상자 포함)')
    arm_bodies = ['link2', 'link3', 'link4', 'link5']
    shots = []
    for name, sv in poses():
        if sv is None:
            print(f'  - {name}')
            continue
        data.qpos[:5] = servo_to_q(sv, signs, offs)
        mujoco.mj_forward(model, data)
        lz, lb = lowest_z(model, data, arm_bodies)
        tip = data.site('tip').xpos * 100
        sc = self_contacts(model, data)
        flag = []
        if lz < TABLE_Z - 0.3:
            flag.append(f'책상 아래 {TABLE_Z - lz:.1f}cm ({lb})')
        if sc:
            flag.append('자기 충돌 ' + ', '.join(sc))
        print(f'  {"⚠️" if flag else "OK"} {name}: 서보 {[round(v) for v in sv]}, 끝 z {tip[2]:.1f}, '
              f'가장 낮은 곳 {lz:.1f}cm ({lb})' + ('  ← ' + '; '.join(flag) if flag else ''))
        shots.append((name, sv))

    if a.plot:
        plot(model, data, shots, signs, offs, a.plot)


def plot(model, data, shots, signs, offs, out):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    os.makedirs(out, exist_ok=True)
    pick = [s for s in shots if s[0].startswith(('PARK', '관찰 자세 1번 90', '잡기 r=10 최저', '잡기 r=16 최저',
                                                  '잡기 r=20 최저', '잡기 r=23 최저', '놓기 plastic r=27 z=4'))]
    fig, axes = plt.subplots(1, len(pick), figsize=(3.2 * len(pick), 4))
    for ax, (name, sv) in zip(np.atleast_1d(axes), pick):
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
        ax.axhline(TABLE_Z, color='brown')
        tip = data.site('tip').xpos * 100
        ax.plot(tip[0] * math.cos(t) + tip[1] * math.sin(t), tip[2], 'r*', ms=10)
        ax.set_xlim(-12, 30)
        ax.set_ylim(-8, 48)
        ax.set_aspect('equal')
        ax.set_title(re.sub(r'[^ -]+', ' ', name).strip() + f'
{[round(v) for v in sv]}', fontsize=8)   # 서버에 한글 글꼴 없음
    fig.tight_layout()
    path = os.path.join(out, 'poses_side.png')
    fig.savefig(path, dpi=110)
    print('그림:', path)


if __name__ == '__main__':
    main()
