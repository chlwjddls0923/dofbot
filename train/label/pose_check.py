#!/usr/bin/env python3
"""
자세별 진단: 특정 자세(누운 요구르트병, 세로로 놓인 비닐 등)의 물체를 모델이 잡는지, 사진을 90° 돌리면 달라지는지

  python label/pose_check.py --objects label/objects_v5d.csv --ds dataset_seg_v5d --split val \
      --model v5d_c4:cls4:runs/v5d_c4/weights/best.pt [--model ...] --out pose/  [--pick pick.csv]

물체 고르기 (마스크 최소 외접 사각형, 화면 끝에 닿은 조각은 뺌 — 잘려서 길어 보이는 것 방지):
  YB_lying   요구르트병, 가로세로비 >= 2.0 (누움)       YB_stand  요구르트병, 가로세로비 < 1.4 (세움, 비교용)
  TV_vert    접은 비닐, 비 >= 1.8, 긴 축이 세로(±30°)   TV_horiz  접은 비닐, 비 >= 1.8, 긴 축이 가로(±30°)
  *_edge     위와 같은데 화면 끝에 닿은 것 (YB_lying_edge, TV_vert_edge)
  CU_all     흰 컵 전부 (뒤집힌 컵은 모양으로 못 고르므로 시트를 보고 사람이 고름 → --pick 으로 CU_flip 그룹 지정)
물체마다 모델 결과 (conf 0.05로 예측, 정답 마스크와 IoU >= 0.5 인 예측 중 신뢰도 가장 높은 것):
  ok (맞는 행동, conf >= 0.4) / low (맞는 행동인데 conf < 0.4 → 로봇은 못 봄) / wrong:<행동> / miss
  rot=0 원본, rot=90 사진과 정답을 시계 방향 90° 돌린 것
출력: pose/pose_check.csv, pose/summary.md, pose/sheet_<그룹>_NN.jpg (조각 + 결과)
"""
import argparse, csv, collections, os
import cv2, numpy as np

ACT = dict(PA='paper', JC='paper', TV='vinyl', OR='vinyl', YB='plastic', CU='plastic', CP='skip')
SCH = {'cls3': ['paper', 'vinyl', 'plastic'], 'cls4': ['paper', 'vinyl', 'plastic', 'skip'],
       'obj7': [ACT[o] for o in ['PA', 'JC', 'TV', 'OR', 'CP', 'YB', 'CU']]}
ROBOT_CONF = 0.4


def geom(p, w, h):
    (cx, cy), (a, b), ang = cv2.minAreaRect(p.astype(np.float32))
    if a < b: a, b = b, a; ang += 90
    x, y, bw, bh = cv2.boundingRect(p.astype(np.int32))
    edge = x <= 3 or y <= 3 or x + bw >= w - 3 or y + bh >= h - 3
    return a / max(b, 1), ang % 180, edge


def groups_of(o, asp, ang, edge):
    g = []
    if o == 'CU': g.append('CU_all')
    vert = abs(ang - 90) < 30; hori = ang < 30 or ang > 150
    if edge:   # 화면 끝에 닿은 것은 따로 (잘려서 길어 보일 수 있음)
        if o == 'YB' and asp >= 2.0: g.append('YB_lying_edge')
        if o == 'TV' and asp >= 1.8 and vert: g.append('TV_vert_edge')
        return g
    if o == 'YB' and asp >= 2.0: g.append('YB_lying')
    if o == 'YB' and asp < 1.4: g.append('YB_stand')
    if o == 'TV' and asp >= 1.8 and vert: g.append('TV_vert')
    if o == 'TV' and asp >= 1.8 and hori: g.append('TV_horiz')
    return g


def judge(pred, gm, want):
    best = None; maxiou = 0
    for cf, act, pm in pred:
        iou = (pm & gm).sum() / max(1, (pm | gm).sum()); maxiou = max(maxiou, iou)
        if iou >= 0.5 and (best is None or cf > best[0]): best = (cf, act, iou)
    if best is None: return 'miss', '', '', round(float(maxiou), 2)
    cf, act, iou = best
    res = ('ok' if cf >= ROBOT_CONF else 'low') if act == want else f'wrong:{act}'
    return res, act, round(cf, 3), round(float(iou), 2)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--objects', required=True); ap.add_argument('--ds', required=True)
    ap.add_argument('--split', default='val'); ap.add_argument('--model', action='append', required=True)
    ap.add_argument('--pick', help='name,idx,group csv: 사람이 고른 물체 (예: 뒤집힌 컵 CU_flip)')
    ap.add_argument('--out', required=True)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    rows = [r for r in csv.DictReader(open(a.objects)) if r['split'] == a.split]
    pick = collections.defaultdict(list)
    if a.pick:
        for r in csv.DictReader(open(a.pick)): pick[(r['name'], int(r['idx']))].append(r['group'])
    sel = collections.defaultdict(list)   # name -> [(idx, obj, groups, poly)]
    for r in rows:
        n, k, o = r['name'], int(r['idx']), r['obj']
        img = f"{a.ds}/{a.split}/images/{n}.jpg"
        L = open(f"{a.ds}/{a.split}/labels/{n}.txt").read().split('\n')
        v = np.array(L[k].split()[1:], float).reshape(-1, 2)
        p = v * [640, 480]
        asp, ang, edge = geom(p, 640, 480)
        g = groups_of(o, asp, ang, edge) + pick.get((n, k), [])
        if g: sel[n].append((k, o, g, v, round(asp, 2), round(ang)))
    from ultralytics import YOLO
    out = []
    for spec in a.model:
        tag, sch, path = spec.split(':', 2)
        M = YOLO(path); acts = SCH[sch]
        for n, objs in sorted(sel.items()):
            im = cv2.imread(f"{a.ds}/{a.split}/images/{n}.jpg"); h, w = im.shape[:2]
            for rot in (0, 90):
                x = im if rot == 0 else cv2.rotate(im, cv2.ROTATE_90_CLOCKWISE)
                r = M.predict(x, imgsz=640, conf=0.05, retina_masks=True, verbose=False)[0]
                pred = []
                if r.masks is not None:
                    for c, cf, m in zip(r.boxes.cls.int().tolist(), r.boxes.conf.tolist(), r.masks.data.cpu().numpy()):
                        pred.append((cf, acts[c], m > .5))
                for k, o, g, v, asp, ang in objs:
                    gm = np.zeros((h, w), np.uint8); cv2.fillPoly(gm, [(v * [w, h]).astype(np.int32)], 1)
                    if rot: gm = cv2.rotate(gm, cv2.ROTATE_90_CLOCKWISE)
                    res, act, cf, iou = judge(pred, gm.astype(bool), ACT[o])
                    for gg in g:
                        out.append(dict(model=tag, rot=rot, group=gg, name=n, idx=k, obj=o, aspect=asp, angle=ang,
                                        result=res, got=act, conf=cf, iou=iou))
    with open(f'{a.out}/pose_check.csv', 'w', newline='') as f:
        wr = csv.DictWriter(f, fieldnames=list(out[0])); wr.writeheader(); wr.writerows(out)
    # 요약
    S = collections.defaultdict(collections.Counter)
    for r in out: S[(r['group'], r['model'], r['rot'])][r['result'].split(':')[0]] += 1
    lines = ['| 그룹 | 모델 | 회전 | 개수 | ok | low (conf<0.4) | wrong | miss |', '|---|---|---:|---:|---:|---:|---:|---:|']
    for (g, m, rot), c in sorted(S.items()):
        lines.append(f"| {g} | {m} | {rot} | {sum(c.values())} | {c['ok']} | {c['low']} | {c['wrong']} | {c['miss']} |")
    open(f'{a.out}/summary.md', 'w').write('\n'.join(lines) + '\n'); print('\n'.join(lines))
    # 조각 시트 (첫 모델, 원본 기준)
    first = a.model[0].split(':')[0]
    R = {(r['name'], r['idx'], r['group']): r for r in out if r['model'] == first and r['rot'] == 0}
    R90 = {(r['name'], r['idx'], r['group']): r for r in out if r['model'] == first and r['rot'] == 90}
    by = collections.defaultdict(list)
    for (n, k, g), r in sorted(R.items()): by[g].append((n, k, r, R90[(n, k, g)]))
    for g, items in by.items():
        for s in range(0, len(items), 48):
            tiles = []
            for j, (n, k, r, r9) in enumerate(items[s:s + 48]):
                im = cv2.imread(f"{a.ds}/{a.split}/images/{n}.jpg")
                L = open(f"{a.ds}/{a.split}/labels/{n}.txt").read().split('\n')
                p = (np.array(L[k].split()[1:], float).reshape(-1, 2) * [640, 480]).astype(np.int32)
                x, y, bw, bh = cv2.boundingRect(p); pad = 30
                x0, y0, x1, y1 = max(0, x - pad), max(0, y - pad), min(640, x + bw + pad), min(480, y + bh + pad)
                cv2.polylines(im, [p], True, (0, 255, 255), 2)
                t = cv2.resize(im[y0:y1, x0:x1], (200, 160))
                col = (0, 180, 0) if r['result'] == 'ok' else (0, 0, 255)
                cv2.rectangle(t, (0, 0), (199, 34), (255, 255, 255), -1)
                cv2.putText(t, f"#{s + j} {r['result'][:9]} {r['conf']}", (3, 14), cv2.FONT_HERSHEY_SIMPLEX, 0.42, col, 1)
                cv2.putText(t, f"r90 {r9['result'][:9]} {r9['conf']}", (3, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (90, 90, 90), 1)
                tiles.append(t)
            while len(tiles) % 8: tiles.append(np.zeros((160, 200, 3), np.uint8))
            sheet = np.vstack([np.hstack(tiles[i:i + 8]) for i in range(0, len(tiles), 8)])
            cv2.imwrite(f'{a.out}/sheet_{g}_{s // 48:02d}.jpg', sheet)
    with open(f'{a.out}/index_{first}.csv', 'w', newline='') as f:   # 시트 번호 → 물체
        wr = csv.writer(f); wr.writerow(['group', 'no', 'name', 'idx'])
        for g, items in by.items():
            for j, (n, k, r, r9) in enumerate(items): wr.writerow([g, j, n, k])


if __name__ == '__main__':
    main()
