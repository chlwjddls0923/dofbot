#!/usr/bin/env python3
"""
예비 라벨(prelabel_seg.py 결과)에 규칙 수정을 적용할 fix json 을 만든다 (prelabel_fix.py --fixes 형식).

  python prelabel_autofix.py --src <pre_dir> --index <rev_sheets/index.csv> --out fix.json \
      [--only vinyl] [--exclude 196,197,...] [--note "..."]

규칙 (번호 = index.csv 의 no, 조각 번호 = 원래 예비 라벨 순서, 1부터)
- despike: 모든 사진 (가는 선·돌기 정리. prelabel_fix 가 조각마다 가장 큰 덩어리만 남김)
- 중복: 두 조각이 겹친 넓이 / 작은 조각 넓이 >= --dup (기본 0.6) 이면 점수 낮은 쪽을 delete
- 엉킴: 겹침 비율이 --tangle (기본 0.1) 이상 --dup 미만인 쌍이 있으면 그 사진은 exclude
- --only vinyl: 한 종류만 있는 세션. 다른 종류로 잡은 조각은 relabel (중복으로 지워진 조각은 제외)
- --exclude: 사람이 시트에서 고른 뺄 사진
"""
import argparse, csv, json, os
import cv2, numpy as np


def mask(pts, H, W):
    m = np.zeros((H, W), np.uint8)
    cv2.fillPoly(m, [np.array(pts, np.int32)], 1)
    return m


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--src', required=True)
    ap.add_argument('--index', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--only')
    ap.add_argument('--exclude', default='')
    ap.add_argument('--dup', type=float, default=0.6)
    ap.add_argument('--tangle', type=float, default=0.1)
    ap.add_argument('--note', default='')
    a = ap.parse_args()
    man = {int(x) for x in a.exclude.split(',') if x.strip()}
    ex, dl, rl, de = set(man), {}, {}, []
    st = {'사진': 0, '조각': 0, '중복 지움': 0, '엉킴으로 뺌': 0, '종류 바꿈': 0}
    for r in csv.DictReader(open(a.index, encoding='utf-8-sig')):   # BOM 있는 번호표도 (prelabel_fix.py 와 같게)
        no = int(r['no']); f = r['file']; st['사진'] += 1
        J = json.load(open(os.path.join(a.src, f[:-4] + '.json')))
        S = J['shapes']; H, W = J['imageHeight'], J['imageWidth']; st['조각'] += len(S)
        de.append(no)
        if no in man:
            continue
        M = [mask(s['points'], H, W) for s in S]
        A = [int(m.sum()) for m in M]
        drop, tangled = set(), False
        for i in range(len(S)):
            for j in range(i + 1, len(S)):
                if i in drop or j in drop or not A[i] or not A[j]:
                    continue
                o = int((M[i] & M[j]).sum()) / min(A[i], A[j])
                if o >= a.dup:
                    lo = i if (S[i].get('score') or 0) < (S[j].get('score') or 0) else j
                    drop.add(lo)
                elif o >= a.tangle:
                    tangled = True
        if tangled:
            ex.add(no); st['엉킴으로 뺌'] += 1
            continue
        if drop:
            dl[str(no)] = sorted(k + 1 for k in drop); st['중복 지움'] += len(drop)
        if a.only:
            ch = {str(k + 1): a.only for k, s in enumerate(S) if k not in drop and s['label'] != a.only}
            if ch:
                rl[str(no)] = ch; st['종류 바꿈'] += len(ch)
    F = {'note': a.note, 'rules': f'prelabel_autofix.py dup={a.dup} tangle={a.tangle} only={a.only}',
         'manual_exclude': sorted(man), 'exclude': sorted(ex), 'clear': [], 'delete': dl, 'merge': {},
         'relabel': rl, 'despike': de, 'pending': {}}
    json.dump(F, open(a.out, 'w'), ensure_ascii=False, indent=1)
    st['사람이 뺌'] = len(man); st['뺀 사진 합계'] = len(ex)
    print(st)


if __name__ == '__main__':
    main()
