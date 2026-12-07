#!/usr/bin/env python3
"""걸러낸 박스(json) → train/build_dataset.py 입력 형식 raw/<장면>/wrist_*.jpg + .txt + scene.json

장면 나누기: 한 번 훑기(14자세, p0 b30 에서 시작) = 1묶음. 이어진 묶음끼리 같은 자세 사진이 거의 같으면
(물체를 안 옮긴 것) 한 장면으로 합침 → 같은 배치가 train/val 양쪽에 들어가지 않게.

  python export.py det/s1207_f.json src/session_20261207_152839 raw_wrist --tag d1207 [--fix fixes.json]
"""
import argparse, csv, json, os, shutil
import cv2, numpy as np

NAMES = ['paper', 'vinyl', 'plastic']
ap = argparse.ArgumentParser()
ap.add_argument('det'); ap.add_argument('root'); ap.add_argument('out')
ap.add_argument('--tag', required=True)
ap.add_argument('--csv', default='labels.csv', help='원본 순서(빠진 사진 포함)를 알기 위한 csv')
ap.add_argument('--fix', default='', help='사람 검수 수정: {frame_id: {"drop":[i..], "relabel":{"i":cls}, "add":[[cls,x1,y1,x2,y2]..], "skip":true}}')
ap.add_argument('--same', type=float, default=12.0, help='묶음 사이 평균 밝기 차이가 이보다 작으면 같은 장면')
a = ap.parse_args()

d = json.load(open(a.det))
fix = json.load(open(a.fix)) if a.fix else {}
rows = list(csv.DictReader(open(os.path.join(a.root, a.csv))))

# 1) 원본 순서로 훑기 묶음 나누기
sweeps, cur = [], []
for r in rows:
    if r['pose_idx'] == '0' and r['cmd_m1'] == '30' and cur:
        sweeps.append(cur); cur = []
    cur.append(r)
if cur: sweeps.append(cur)


def thumbs(sw):
    t = {}
    for r in sw:
        p = os.path.join(a.root, r['file'])
        if os.path.exists(p):
            im = cv2.imread(p, cv2.IMREAD_GRAYSCALE)
            t[(r['pose_idx'], r['cmd_m1'])] = cv2.resize(im, (80, 60)).astype(np.float32)
    return t


# 2) 이어진 묶음이 같은 배치면 합치기
groups, prev_t, prev_cls = [], None, None
for sw in sweeps:
    t = thumbs(sw)
    cls = {r['class'] for r in sw}
    same = False
    if prev_t is not None and cls == prev_cls:
        common = [k for k in t if k in prev_t]
        if common:
            diff = np.mean([np.abs(t[k] - prev_t[k]).mean() for k in common])
            same = diff < a.same
    if same: groups[-1].extend(sw)
    else: groups.append(list(sw))
    prev_t, prev_cls = t, cls
print('sweeps', len(sweeps), 'scenes', len(groups))

# 3) 쓰기
os.makedirs(a.out, exist_ok=True)
nimg = nbox = nskip = 0
for gi, g in enumerate(groups, 1):
    sd = os.path.join(a.out, 'scene_%s_%03d' % (a.tag, gi))
    os.makedirs(sd, exist_ok=True)
    objs, n0 = set(), nimg
    for r in g:
        fid = r['frame_id']
        if fid not in d: continue                  # labels_clean 에서 빠진 사진
        e, fx = d[fid], fix.get(fid, {})
        if fx.get('skip'): nskip += 1; continue
        W, H = e['w'], e['h']
        rel = fx.get('relabel', {})
        boxes = [(rel.get(str(i), k['cls']), k['box']) for i, k in enumerate(e['kept']) if i not in fx.get('drop', [])]
        boxes += [(b[0], b[1:]) for b in fx.get('add', [])]
        if 'cls' in fx: boxes = [(fx['cls'], b) for _, b in boxes]
        stem = 'wrist_f%04d_p%s_b%03d' % (int(fid), r['pose_idx'], int(r['cmd_m1']))
        shutil.copy2(os.path.join(a.root, e['file']), os.path.join(sd, stem + '.jpg'))
        with open(os.path.join(sd, stem + '.txt'), 'w') as f:
            for c, (x1, y1, x2, y2) in boxes:
                f.write('%d %.6f %.6f %.6f %.6f\n' % (NAMES.index(c), (x1 + x2) / 2 / W, (y1 + y2) / 2 / H, (x2 - x1) / W, (y2 - y1) / H))
                objs.add(c); nbox += 1
        nimg += 1
    if nimg == n0:            # 정리 때 사진이 모두 빠진 묶음 → 장면 만들지 않음
        os.rmdir(sd); continue
    json.dump({'objects': sorted(objs), 'source': a.tag, 'frames': [r['frame_id'] for r in g]},
              open(os.path.join(sd, 'scene.json'), 'w'), ensure_ascii=False)
print('images', nimg, 'boxes', nbox, 'skipped', nskip)
