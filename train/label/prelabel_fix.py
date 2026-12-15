"""Apply the 2026-12-11 hand review (records/prelabel_m200ft_check.md) to pre-labels.
Non-destructive: reads --src, writes a new --out folder.

  exclude : image not copied
  clear   : shapes = []  (background-only image)
  delete  : drop shape indices (1-based, as in the review sheets)
  merge   : union of shape masks -> one polygon with the given label
  despike : remove thin protrusions (open -> largest blob -> restore near-body pixels)
  relabel : change the class of shape indices ({no: {idx: label}})
  pending : copied, but marked for manual fix (description + todo.csv); manual_to_yolo skips them
All other images: checked=True so manual_to_yolo.py picks them up.
Shape indices always refer to the original pre-label (relabel -> merge/delete -> despike).

usage: python prelabel_fix.py --src prelabel_m200ft --index index.csv --out prelabel_m200ft_fixed
       python prelabel_fix.py --src v5b_new_pre --index v5b_new_sheets/index.csv --out v5b_new_fixed \
           --fixes records/fix_v5b_new.json      (lists from a json instead of the ones below)
주의: --fixes 를 빼면 아래 12/11 m200ft 목록(번호)이 그대로 적용된다. m200ft 가 아닌 세션에는 꼭 --fixes 를 준다.
  index.csv(번호 → 사진 파일)를 만드는 스크립트는 저장소에 없다 (train/README.md '저장소에 없는 것').
"""
import argparse, csv, json, os, shutil
import numpy as np, cv2

# 12/11 prelabel_m200ft 검수 결과 (records/prelabel_m200ft_check.md, 사진별 결과는 prelabel_m200ft_fix_log.csv).
# 번호는 그때 index.csv 의 no. v5a 데이터를 같게 다시 만들려고 남겨 둠 — 다른 세션은 --fixes json 을 쓴다
EXCLUDE = [1, 2, 3, 4, 9, 10, 11, 12, 27, 37, 45, 93, 95, 119, 137, 153, 215, 258, 356, 450, 676]
CLEAR = [5, 6, 71]
DELETE = {8: [2, 3, 4], 13: [2, 3, 4], 14: [2, 3], 16: [2, 3], 24: [2], 25: [1, 2], 57: [2],
          58: [2], 59: [2], 68: [2], 74: [2], 76: [2], 80: [2], 83: [2], 88: [2], 103: [2],
          104: [3], 113: [2], 114: [2], 127: [2], 129: [2, 3], 134: [2],
          248: [1]}
MERGE = {7: ([1, 2, 3], 'paper'), 17: ([2, 3], 'vinyl'), 29: ([1, 2], 'paper'),
         30: ([2, 3], 'vinyl'), 64: ([1, 2], 'paper'), 115: ([1, 2], 'vinyl')}
RELABEL = {}
DESPIKE = [154, 206, 212, 218, 268, 289, 294, 347, 350, 383, 442, 514]
PENDING = {23: '비닐 3~4개 합치기 + 아래 직선', 41: '비닐 위쪽 상자 모양 직선',
           125: '종이에 빨간 색지와 선 포함', 212: '빨간 색지 모서리까지 번짐',
           218: '2번 종이 위쪽 상자 모양', 229: '오른쪽 아래 상자 모양 번짐',
           248: '2번 비닐 위쪽 상자 모양', 276: '초록 색지 쪽 삼각형 번짐',
           384: '빨간 색지 쪽 상자 모양', 648: '빨간 색지 조각 붙음',
           697: '빨간 색지 쪽 상자 모양', 26: '종류: 금색 과자봉지 비닐 맞는지',
           61: '1,2 비닐 합치기 + 오른쪽 투명 비닐 빠졌는지', 69: '종류: 종이 vs 투명 비닐',
           77: '왼쪽 초록 띠 2,3 (초록 색지?)', 90: '종류: 왼쪽 2번 pl?', 91: '종류: 오른쪽 위 2번 pl?',
           92: '종류: 왼쪽 아래 2번 pa?', 131: '1번 종이 물체 있는지'}


def mask_of(pts, H, W):
    m = np.zeros((H, W), np.uint8)
    cv2.fillPoly(m, [np.round(np.array(pts)).astype(np.int32)], 1)
    return m


def poly_of(m, eps=1.5):
    cs, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    c = max(cs, key=cv2.contourArea)
    c = cv2.approxPolyDP(c, eps, True)
    return [[float(x), float(y)] for x, y in c[:, 0]]


def despike(m, k=11):
    K = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k))
    o = cv2.morphologyEx(m, cv2.MORPH_OPEN, K)
    n, lab, st, _ = cv2.connectedComponentsWithStats(o)
    if n <= 1:
        return m
    big = (lab == 1 + np.argmax(st[1:, cv2.CC_STAT_AREA])).astype(np.uint8)
    return m & cv2.dilate(big, K)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--src', required=True)
    ap.add_argument('--index', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--fixes', help='json: exclude, clear, delete, merge, relabel, despike, pending')
    a = ap.parse_args()
    global EXCLUDE, CLEAR, DELETE, MERGE, RELABEL, DESPIKE, PENDING
    if a.fixes:
        F = json.load(open(a.fixes, encoding='utf-8'))
        EXCLUDE, CLEAR, DESPIKE = F['exclude'], F['clear'], F['despike']
        DELETE = {int(k): v for k, v in F['delete'].items()}
        MERGE = {int(k): tuple(v) for k, v in F['merge'].items()}
        RELABEL = {int(k): {int(i): l for i, l in v.items()} for k, v in F['relabel'].items()}
        PENDING = {int(k): v for k, v in F['pending'].items()}
    idx = {int(r['no']): r['file'] for r in csv.DictReader(open(a.index, encoding='utf-8-sig'))}
    os.makedirs(a.out, exist_ok=True)
    log, todo = [], []
    for no, f in sorted(idx.items()):
        if no in EXCLUDE:
            log.append((no, f, 'exclude', ''))
            continue
        J = json.load(open(os.path.join(a.src, f[:-4] + '.json')))
        H, W = J['imageHeight'], J['imageWidth']
        S = J['shapes']
        did = []
        if no in CLEAR:
            did.append(f'clear {len(S)}')
            S = []
        if no in RELABEL:
            for k, lab in RELABEL[no].items():
                did.append(f"relabel {k}:{S[k - 1]['label']}->{lab}")
                S[k - 1] = dict(S[k - 1], label=lab)
        drop, add = set(DELETE.get(no, [])), []
        if no in MERGE:
            ks, lab = MERGE[no]
            m = np.zeros((H, W), np.uint8)
            for k in ks:
                m |= mask_of(S[k - 1]['points'], H, W)
            new = dict(S[ks[0] - 1], label=lab, points=poly_of(m), shape_type='polygon')
            new['score'] = max(S[k - 1].get('score') or 0 for k in ks)
            drop |= set(ks)
            add.append(new)
            did.append(f'merge {ks}->{lab}')
        if no in DELETE:
            gone = [(k, S[k - 1]['label'], round(S[k - 1].get('score') or 0, 2)) for k in DELETE[no]]
            did.append(f'delete {gone}')
        if drop:
            S = [s for i, s in enumerate(S, 1) if i not in drop] + add
        if no in DESPIKE:
            for s in S:
                m = mask_of(s['points'], H, W)
                d = despike(m)
                if m.sum() - d.sum() > 0:
                    s['points'] = poly_of(d)
                    did.append(f"despike {s['label']} -{int(m.sum() - d.sum())}px")
        J['shapes'] = S
        if no in PENDING:
            J['checked'] = False
            J['description'] = '검수 필요: ' + PENDING[no]
            todo.append((no, f, PENDING[no]))
        else:
            J['checked'] = True
            J['description'] = ('자동 수정: ' + '; '.join(did)) if did else ''
        json.dump(J, open(os.path.join(a.out, f[:-4] + '.json'), 'w'), ensure_ascii=False, indent=1)
        shutil.copy2(os.path.join(a.src, f), os.path.join(a.out, f))
        log.append((no, f, 'pending' if no in PENDING else ('fixed' if did else 'ok'), '; '.join(did)))
    with open(os.path.join(a.out, 'fix_log.csv'), 'w', newline='', encoding='utf-8-sig') as fh:
        csv.writer(fh).writerows([('no', 'file', 'status', 'what')] + log)
    with open(os.path.join(a.out, 'todo.csv'), 'w', newline='', encoding='utf-8-sig') as fh:
        csv.writer(fh).writerows([('no', 'file', 'todo')] + todo)
    from collections import Counter
    print(Counter(x[2] for x in log))
    for x in log:
        if x[2] == 'fixed':
            print(x[0], x[3])


if __name__ == '__main__':
    main()
