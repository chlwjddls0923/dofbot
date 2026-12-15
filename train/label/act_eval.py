#!/usr/bin/env python3
"""
행동 단위 평가: 로봇이 물건마다 '어느 시트에 놓으러 가는지'가 맞았는지 센다. 라벨 체계가 다른 모델끼리 비교하려고 만듦.

  python act_eval.py --objects objects_v5b.csv --ds dataset_seg_v5b --split val --conf 0.4 \
      --model 이름:체계:best.pt [--model ...] --out act.csv

정답 행동 (objects_v5b.csv 의 물건 이름):
  구긴 종이·주스팩 → paper, 접은 비닐·주황 봉지 → vinyl, 요구르트병·흰 컵 → plastic, 초코파이 → skip(잡지 않음)
예측 행동 (체계별):
  cls3: paper/vinyl/plastic (skip 없음)  cls4: other → skip  obj7: 물건 → 위와 같은 표
맞추기: 정답 마스크와 예측 마스크의 IoU >= 0.5, 신뢰도 높은 예측부터 하나씩 짝지음
물건마다 결과: ok(맞는 시트) / wrong:<행동>(다른 시트로, 초코파이는 잡으러 감) / miss(못 찾음)
  초코파이는 skip 이나 miss 가 맞은 것(잡으러 가지 않음)으로 셈
짝 없는 예측 중 skip 이 아닌 것 = 헛것을 잡으러 감 (extra)
맨 아래 두 표: 테스크 1 기준(잡을 6종만, other → vinyl), 보이는 크기로 나눠서(화면의 2% 이상 / 미만 조각)
출력 csv: edge = 마스크가 화면 끝에 닿음, area = 보이는 넓이(화면의 %)
"""
import argparse, csv, collections, os
import cv2, numpy as np

ACT = dict(PA='paper', JC='paper', TV='vinyl', OR='vinyl', YB='plastic', CU='plastic', CP='skip')
SCH = {
    'cls3': ['paper', 'vinyl', 'plastic'],
    'cls4': ['paper', 'vinyl', 'plastic', 'skip'],
    'obj7': [ACT[o] for o in ['PA', 'JC', 'TV', 'OR', 'CP', 'YB', 'CU']],
}
OBJ_KO = dict(PA='구긴 종이', JC='주스팩', TV='접은 비닐', OR='주황 봉지', CP='초코파이', YB='요구르트병', CU='흰 컵')


def gt_masks(ds, split, name, objs, h, w):
    out = []
    lp = f'{ds}/{split}/labels/{name}.txt'
    for k, l in enumerate(open(lp).read().split('\n') if os.path.exists(lp) else []):
        l = l.split()
        if not l: continue
        p = (np.array(l[1:], float).reshape(-1, 2) * [w, h]).astype(np.int32)
        m = np.zeros((h, w), np.uint8); cv2.fillPoly(m, [p], 1)
        out.append((objs[(split, name, k)], m.astype(bool)))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--objects', required=True); ap.add_argument('--ds', required=True)
    ap.add_argument('--split', default='val'); ap.add_argument('--conf', type=float, default=0.4)
    ap.add_argument('--iou', type=float, default=0.5)
    ap.add_argument('--small', type=float, default=2.0, help='보이는 넓이가 화면의 이 %% 미만이면 작은 조각으로 따로 셈')
    ap.add_argument('--model', action='append', required=True); ap.add_argument('--out')
    ap.add_argument('--perturb', help='stress_eval.py 의 변형 이름 (1차: dark, warm, blur ... / 2차: warm2, glare, lowlight ...). 쉼표로 여러 개면 변형마다 따로 평가')
    ap.add_argument('--prefix', help='이 이름으로 시작하는 사진만, 쉼표로 여러 개 (예: v1212b = 평가 환경 접은 비닐, s1212k = 평가 환경 새우깡)')
    a = ap.parse_args()
    objs = {(r['split'], r['name'], int(r['idx'])): r['obj'] for r in csv.DictReader(open(a.objects))}
    names = sorted(f[:-4] for f in os.listdir(f'{a.ds}/{a.split}/images'))   # 물체 없는 사진도 넣음 (헛것 세기)
    if a.prefix: names = [n for n in names if n.startswith(tuple(a.prefix.split(',')))]
    from ultralytics import YOLO
    PERT = None
    if a.perturb:
        import sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from stress_eval import ALL as PERT   # 1차 12종 + 2차(학습 증강에 없는 종류)
    rows = []; summary = {}; extra_skip = {}
    specs = [(s, p) for s in a.model for p in (a.perturb.split(',') if a.perturb else [None])]
    for spec, pt in specs:
        tag, sch, path = spec.split(':', 2)
        if pt: tag = f'{tag}@{pt}'
        M = YOLO(path); acts = SCH[sch]
        res = collections.Counter(); extra = collections.Counter()
        for i in range(0, len(names), 16):
            B = names[i:i + 16]
            srcs = [f'{a.ds}/{a.split}/images/{n}.jpg' for n in B]
            if pt:   # stress_eval.py 와 같은 변형, 사진마다 seed 고정 (이름 순서 번호)
                srcs = [PERT[pt](cv2.imread(f), np.random.default_rng(names.index(n))) for f, n in zip(srcs, B)]
            P = M.predict(srcs, imgsz=640, conf=a.conf,
                          retina_masks=True, verbose=False)
            for n, r in zip(B, P):
                h, w = r.orig_shape
                G = gt_masks(a.ds, a.split, n, objs, h, w)
                # 화면 끝에 걸린 물건 표시 (마스크가 테두리 2px 안에 닿음): 잘린 조각은 따로 세려고
                E = [int(gm[:2].any() or gm[-2:].any() or gm[:, :2].any() or gm[:, -2:].any()) for _, gm in G]
                AR = [round(100 * gm.sum() / gm.size, 2) for _, gm in G]   # 보이는 넓이 (화면의 %)
                pred = []
                if r.masks is not None:
                    for c, cf, m in zip(r.boxes.cls.int().tolist(), r.boxes.conf.tolist(), r.masks.data.cpu().numpy()):
                        pred.append((cf, acts[c], m > .5))
                pred.sort(key=lambda t: -t[0]); used = set()
                for cf, act, pm in pred:
                    best, bj = 0, -1
                    for j, (o, gm) in enumerate(G):
                        if j in used: continue
                        iou = (pm & gm).sum() / max(1, (pm | gm).sum())
                        if iou > best: best, bj = iou, j
                    if best >= a.iou:
                        used.add(bj); o = G[bj][0]; want = ACT[o]
                        if act == want: out = 'ok'
                        else: out = f'wrong:{act}'
                        res[(o, out)] += 1
                        rows.append(dict(model=tag, name=n, obj=o, want=want, got=act, result=out, conf=round(cf, 3), iou=round(float(best), 3), edge=E[bj], area=AR[bj]))
                    elif act == 'skip':
                        extra_skip[tag] = extra_skip.get(tag, 0) + 1
                    else:
                        extra[act] += 1
                        rows.append(dict(model=tag, name=n, obj='', want='', got=act, result='extra', conf=round(cf, 3), iou=round(float(best), 3), edge='', area=''))
                for j, (o, gm) in enumerate(G):
                    if j not in used:
                        out = 'ok' if o == 'CP' else 'miss'
                        res[(o, out)] += 1
                        rows.append(dict(model=tag, name=n, obj=o, want=ACT[o], got='', result='miss' if o != 'CP' else 'ok(miss)', conf='', iou='', edge=E[j], area=AR[j]))
        summary[tag] = (res, extra)
    print(f'\n## 행동 단위 평가: {a.split} {len(names)}장, conf {a.conf}, IoU {a.iou}')
    print('| 물건 | 개수 | ' + ' | '.join(summary) + ' |'); print('|---|---:|' + '---|' * len(summary))
    for o in ['PA', 'JC', 'TV', 'OR', 'CP', 'YB', 'CU']:
        cells = []
        for tag, (res, _) in summary.items():
            tot = sum(v for (oo, _), v in res.items() if oo == o)
            ok = res[(o, 'ok')]
            bad = ', '.join(f'{k.split(":")[1] if ":" in k else k} {v}' for (oo, k), v in sorted(res.items()) if oo == o and k != 'ok')
            cells.append(f'{ok}/{tot} ({100 * ok / max(1, tot):.0f}%)' + (f' — {bad}' if bad else ''))
        n_o = sum(v for (oo, _), v in list(summary.values())[0][0].items() if oo == o)
        print(f'| {OBJ_KO[o]} | {n_o} | ' + ' | '.join(cells) + ' |')
    print('| 헛것 잡으러 감 (extra) | | ' + ' | '.join(', '.join(f'{k} {v}' for k, v in sorted(e.items())) or '0' for _, e in summary.values()) + ' |')
    for tag, (res, extra) in summary.items():
        tot = sum(res.values()); ok = sum(v for (o, k), v in res.items() if k == 'ok')
        tg = [o for o in ('TV', 'OR')]
        t_ok = sum(res[(o, 'ok')] for o in tg); t_tot = sum(v for (o, _), v in res.items() if o in tg)
        print(f'{tag}: 전체 {ok}/{tot} ({100 * ok / tot:.1f}%), 평가 대상 비닐(접은 비닐+주황 봉지) {t_ok}/{t_tot}, '
              f'초코파이 안 잡음 {res[("CP", "ok")]}/{sum(v for (o, _), v in res.items() if o == "CP")}, 헛것 {sum(extra.values())}')
    # 테스크 1 기준: 잡을 물건 6종만, 초코파이가 없으니 skip(other) → vinyl 로 처리
    print('\n테스크 1 기준 (잡을 6종만, other → vinyl): 모델 | 정답 | 찾기만(종류 무시) | 헛것(skip 포함)')
    for tag, (res, extra) in summary.items():
        R = [r for r in rows if r['model'] == tag and r['obj'] and r['obj'] != 'CP']
        ok = sum(r['result'] == 'ok' or (r['got'] == 'skip' and r['want'] == 'vinyl') for r in R)
        det = sum(r['result'] not in ('miss',) for r in R)
        print(f'{tag} | {ok}/{len(R)} ({100 * ok / max(1, len(R)):.1f}%) | {det}/{len(R)} | {sum(extra.values()) + extra_skip.get(tag, 0)}')
    # 보이는 크기로 나눠서: 화면 끝에 걸려 조금만 보이는 조각은 로봇이 바로 잡지 않고 가운데로 옮겨 다시 본다
    print(f'\n보이는 크기로 나눠서 (테스크 1 기준과 같은 셈): 모델 | 화면의 {a.small:g}% 이상 보이는 물건 정답 | {a.small:g}% 미만 조각 정답')
    t1ok = lambda Q: sum(r['result'] == 'ok' or (r['got'] == 'skip' and r['want'] == 'vinyl') for r in Q)
    for tag in summary:
        R = [r for r in rows if r['model'] == tag and r['obj'] and r['obj'] != 'CP']
        Rb, Rs = [r for r in R if r['area'] >= a.small], [r for r in R if r['area'] < a.small]
        print(f'{tag} | {t1ok(Rb)}/{len(Rb)} ({100 * t1ok(Rb) / max(1, len(Rb)):.1f}%) | {t1ok(Rs)}/{len(Rs)} ({100 * t1ok(Rs) / max(1, len(Rs)):.1f}%)')
    if a.out:
        with open(a.out, 'w', newline='') as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)


if __name__ == '__main__':
    main()
