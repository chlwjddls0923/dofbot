#!/usr/bin/env python3
"""
실시간(움직이며) 검출 흉내: 손목 카메라 영상의 모든 프레임(30fps)에 모델을 돌려
  ① 움직이는 중(move) / 멈춘 뒤(settle) 프레임의 검출 수·신뢰도 비교 (흔들림 영향)
  ② 라벨 있는 프레임의 물체마다: 사진 한 장 판정 vs 앞뒤 ±k 프레임을 따라가며 투표한 판정
  ③ 화면 끝에 걸친 물체만 따로

  python label/video_rt_eval.py --objects label/objects_v5d.csv --ds dataset_seg_v5d --split val \
      --model v5d_c4:cls4:runs/v5d_c4/weights/best.pt --out <폴더> [--k 3 8 15]

영상: 사진 이름 <접두어>__<영상>_f<프레임> → 아래 SESS 의 세션 폴더 videos/<영상>_*.mp4 (프레임별 phase 는 같은 이름 .csv)
판정 (act_eval.py 와 같은 행동 표, 로봇 기준 conf 0.4):
  single  : 그 프레임에서 정답 마스크와 IoU>=0.5 인 예측 중 신뢰도 최고 → ok / wrong:<행동> / miss (초코파이는 skip·miss 가 ok)
  따라가기: 정답 상자에서 시작해 앞뒤 프레임마다 상자 IoU>=0.3 인 예측을 이어 붙임 (못 찾으면 그 프레임은 비움, 상자 유지)
  any     : 창(2k+1 프레임) 안에서 conf>=0.4 로 한 번이라도 잡히면 찾음, 행동 = conf 합이 가장 큰 행동 (낙관적 상한)
  major   : 창 안 프레임의 절반 이상에서 conf>=0.4 로 잡혀야 찾음, 행동 = conf 합 최대
  헛것    : 그 프레임에서 정답과 안 겹치는 예측(conf>=0.05)도 같은 방식으로 따라가 판정 → 잡으러 가면(skip 아님) 헛것
"""
import argparse, collections, csv, glob, os
import cv2, numpy as np

ACT = dict(PA='paper', JC='paper', TV='vinyl', OR='vinyl', YB='plastic', CU='plastic', CP='skip')
SCH = {'cls3': ['paper', 'vinyl', 'plastic'], 'cls4': ['paper', 'vinyl', 'plastic', 'skip'],
       'obj7': [ACT[o] for o in ['PA', 'JC', 'TV', 'OR', 'CP', 'YB', 'CU']]}
LAB = '/data/dofbot/labeling'
SESS = {'v1211': f'{LAB}/video_1211/session_20261211_192519', 'v1212': f'{LAB}/video_1212/session_20261212_141455',
        'n1212': f'{LAB}/video_1212v/session_20261212_155747', 'm1212': f'{LAB}/video_1212m/session_20261212_161436'}
RC = 0.4


def box_iou(a, b):
    x1, y1 = max(a[0], b[0]), max(a[1], b[1]); x2, y2 = min(a[2], b[2]), min(a[3], b[3])
    i = max(0, x2 - x1) * max(0, y2 - y1)
    return i / max(1e-6, (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - i)


def follow(dets, t, box, k):
    """t 에서 box 로 시작해 앞뒤로 따라감 → [(frame, act, conf) or (frame, None, 0)]"""
    out = []
    for step in (1, -1):
        cur = box
        for f in range(t + step, t + step * (k + 1), step):
            if f < 0 or f >= len(dets): break
            best, bi = 0.3, None
            for j, (b, act, cf) in enumerate(dets[f]):
                iou = box_iou(cur, b)
                if iou >= best: best, bi = iou, j
            if bi is None: out.append((f, None, 0.0))
            else:
                b, act, cf = dets[f][bi]
                out.append((f, act, cf)); cur = b
    return out


def vote(seq, k, rule):
    """seq: 창 안의 (act, conf) (t 포함). → 행동 or None(못 찾음)"""
    hits = [(a, c) for a, c in seq if a is not None and c >= RC]
    need = 1 if rule == 'any' else (2 * k + 1) / 2
    if len(hits) < need: return None
    s = collections.Counter()
    for a, c in hits: s[a] += c
    return s.most_common(1)[0][0]


def judge(act, o):
    want = ACT[o]
    if act is None: return 'ok' if o == 'CP' else 'miss'
    return 'ok' if act == want else f'wrong:{act}'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--objects', required=True); ap.add_argument('--ds', required=True)
    ap.add_argument('--split', default='val'); ap.add_argument('--model', required=True)
    ap.add_argument('--k', type=int, nargs='*', default=[3, 8, 15]); ap.add_argument('--out', required=True)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    tag, sch, path = a.model.split(':', 2); acts = SCH[sch]
    objs = collections.defaultdict(list)
    for r in csv.DictReader(open(a.objects)):
        if r['split'] == a.split: objs[r['name']].append((int(r['idx']), r['obj']))
    names = sorted(f[:-4] for f in os.listdir(f'{a.ds}/{a.split}/images'))
    vids = collections.defaultdict(list)   # (접두어, 영상) -> [(frame, name)]
    for n in names:
        p = n.split('__')[0]
        if p in SESS and '_f' in n:
            v, f = n.split('__')[1].rsplit('_f', 1); vids[(p, v)].append((int(f), n))
    from ultralytics import YOLO
    M = YOLO(path)
    rows, motion = [], []
    for (p, v), lab in sorted(vids.items()):
        mp4 = glob.glob(f'{SESS[p]}/videos/{v}_*.mp4')[0]
        phase = {int(r['frame']): r['phase'] for r in csv.DictReader(open(mp4[:-4] + '.csv'))}
        cap = cv2.VideoCapture(mp4); frames = []
        while True:
            ok, im = cap.read()
            if not ok: break
            frames.append(im)
        labf = {f: n for f, n in lab}
        dets, masks = [], {}
        for i in range(0, len(frames), 32):
            R = M.predict(frames[i:i + 32], imgsz=640, conf=0.05, retina_masks=True, verbose=False)
            for j, r in enumerate(R):
                f = i + j
                d = [(tuple(b), acts[c], cf) for b, c, cf in zip(r.boxes.xyxy.cpu().numpy().tolist(),
                                                                   r.boxes.cls.int().tolist(), r.boxes.conf.tolist())]
                dets.append(d)
                if f in labf: masks[f] = (r.masks.data.cpu().numpy() > .5) if r.masks is not None else np.zeros((0, 480, 640), bool)
                g = cv2.cvtColor(frames[f], cv2.COLOR_BGR2GRAY)
                motion.append(dict(video=f'{p}__{v}', frame=f, phase=phase.get(f, ''),
                                   sharp=round(float(cv2.Laplacian(g, cv2.CV_64F).var()), 1),
                                   n_det=sum(cf >= RC for _, _, cf in d),
                                   max_conf=round(max([cf for _, _, cf in d] or [0]), 3)))
        H, W = frames[0].shape[:2]
        for f, n in sorted(labf.items()):
            if f >= len(dets): continue
            L = [l.split() for l in open(f'{a.ds}/{a.split}/labels/{n}.txt').read().split('\n') if l.strip()]
            used = set()
            for idx, o in sorted(objs.get(n, [])):
                pts = (np.array(L[idx][1:], float).reshape(-1, 2) * [W, H]).astype(np.int32)
                gm = np.zeros((H, W), np.uint8); cv2.fillPoly(gm, [pts], 1); gm = gm.astype(bool)
                x, y, bw, bh = cv2.boundingRect(pts); gbox = (x, y, x + bw, y + bh)
                edge = x <= 3 or y <= 3 or x + bw >= W - 3 or y + bh >= H - 3
                best, bj = None, None
                for j, (b, act, cf) in enumerate(dets[f]):
                    pm = masks[f][j]
                    iou = (pm & gm).sum() / max(1, (pm | gm).sum())
                    if iou >= 0.5:
                        used.add(j)
                        if best is None or cf > best[1]: best, bj = (act, cf), j
                single = judge(best[0] if best and best[1] >= RC else None, o)
                r = dict(video=f'{p}__{v}', frame=f, name=n, idx=idx, obj=o, edge=int(edge), phase=phase.get(f, ''), single=single)
                start = dets[f][bj][0] if bj is not None else gbox
                for k in a.k:
                    seq = [(best[0], best[1]) if best else (None, 0)] + [(act, cf) for _, act, cf in follow(dets, f, start, k)]
                    for rule in ('any', 'major'):
                        r[f'{rule}{k}'] = judge(vote(seq, k, rule), o)
                rows.append(r)
            for j, (b, act, cf) in enumerate(dets[f]):   # 헛것
                if j in used: continue
                r = dict(video=f'{p}__{v}', frame=f, name=n, idx=-1, obj='extra', edge=0, phase=phase.get(f, ''),
                         single='extra' if (cf >= RC and act != 'skip') else '-')
                for k in a.k:
                    seq = [(act, cf)] + [(x, c) for _, x, c in follow(dets, f, b, k)]
                    for rule in ('any', 'major'):
                        v_ = vote(seq, k, rule); r[f'{rule}{k}'] = 'extra' if (v_ is not None and v_ != 'skip') else '-'
                rows.append(r)
        print(f'{p}__{v}: 프레임 {len(frames)}, 라벨 프레임 {len(labf)}', flush=True)
    keys = list(dict.fromkeys(k for r in rows for k in r))
    with open(f'{a.out}/objects.csv', 'w', newline='') as fo:
        w = csv.DictWriter(fo, fieldnames=keys); w.writeheader(); w.writerows(rows)
    with open(f'{a.out}/frames.csv', 'w', newline='') as fo:
        w = csv.DictWriter(fo, fieldnames=list(motion[0])); w.writeheader(); w.writerows(motion)
    # 요약
    cols = ['single'] + [f'{r}{k}' for k in a.k for r in ('any', 'major')]
    out = [f'# 실시간 검출 흉내 ({tag}, {a.split} 영상 {len(vids)}개, conf {RC})', '',
           '## 물체 판정 (라벨 프레임)', '| 묶음 | 물체 수 | ' + ' | '.join(cols) + ' |', '|---|---:|' + '---:|' * len(cols)]
    def line(label, R, okkey='ok'):
        return f'| {label} | {len(R)} | ' + ' | '.join(str(sum(r[c] == okkey for r in R)) for c in cols) + ' |'
    O = [r for r in rows if r['obj'] != 'extra']
    out.append(line('전체 ok', O))
    out.append(line('잡을 물건 ok', [r for r in O if r['obj'] != 'CP']))
    out.append(line('초코파이 안 잡음', [r for r in O if r['obj'] == 'CP']))
    out.append(line('화면 끝에 걸친 물체 ok', [r for r in O if r['edge'] == 1]))
    out.append(line('화면 안 물체 ok', [r for r in O if r['edge'] == 0]))
    out.append(line('이동 중 프레임 물체 ok', [r for r in O if r['phase'] == 'move']))
    out.append(line('멈춘 프레임 물체 ok', [r for r in O if r['phase'] != 'move']))
    for o in ['PA', 'JC', 'TV', 'OR', 'YB', 'CU']:
        out.append(line(f'  {o}', [r for r in O if r['obj'] == o]))
    out.append(line('헛것 (적을수록 좋음)', [r for r in rows if r['obj'] == 'extra'], 'extra'))
    out += ['', '## 프레임 상태별 (모든 프레임)', '| phase | 프레임 | 선명도 중앙값 | conf>=0.4 검출 수 평균 | 최고 conf 평균 |', '|---|---:|---:|---:|---:|']
    for ph in sorted({m['phase'] for m in motion}):
        Mm = [m for m in motion if m['phase'] == ph]
        out.append(f"| {ph} | {len(Mm)} | {np.median([m['sharp'] for m in Mm]):.0f} | {np.mean([m['n_det'] for m in Mm]):.2f} | {np.mean([m['max_conf'] for m in Mm]):.3f} |")
    sh = np.array([m['sharp'] for m in motion]); qs = np.quantile(sh, [0.25, 0.5, 0.75])
    out += ['', '| 선명도 구간 | 프레임 | conf>=0.4 검출 수 평균 |', '|---|---:|---:|']
    for lo, hi, lab in [(0, qs[0], '하위 25% (흐림)'), (qs[0], qs[1], '25~50%'), (qs[1], qs[2], '50~75%'), (qs[2], 1e9, '상위 25% (선명)')]:
        Mm = [m for m in motion if lo <= m['sharp'] < hi]
        out.append(f"| {lab} ({lo:.0f}~{min(hi, 9999):.0f}) | {len(Mm)} | {np.mean([m['n_det'] for m in Mm]):.2f} |")
    open(f'{a.out}/summary.md', 'w').write('\n'.join(out) + '\n'); print('\n'.join(out))


if __name__ == '__main__':
    main()
