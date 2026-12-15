#!/usr/bin/env python3
"""검출 박스 걸러내기: 색종이 / 화면 전체 박스 / 겹친 박스 제거 → 'kept' 에 저장.

  python filter.py det/s1207.json src/session_20261207_152839 det/s1207_f.json
"""
import json, os, sys
import cv2, numpy as np

# mixed 세션에서 박스 종류를 문구로 정하는 표. 알려진 한계: 'plastic cup' 처럼 표에 없는 문구는 기본값 paper 가 됨
# (detect.py mixed 프롬프트에 'plastic cup.' 이 있음). v4 라벨(raw_v1b)을 그대로 다시 만들려고 고치지 않음.
# 실제 v4 val/test(tags_v4.json)에는 한 사진에 여러 종류가 섞인 경우가 없었음 (12/15 점검)
PHRASE_CLS = [('paper', 'paper'), ('carton', 'paper'), ('bottle', 'plastic'), ('wrapper', 'vinyl'), ('bag', 'vinyl')]
MIN_SCORE = 0.25
FULL_AREA, FULL_SCORE = 0.8, 0.5      # 화면 80% 이상 덮는데 점수 0.5 미만 → 빈 사진 오검출
SHEET_FRAC = 0.4                      # 박스 안 색종이 픽셀 비율
CONTAIN = 0.75                        # 더 높은 점수 박스 안에 75% 이상 들어가면 제거


def sheet_mask(img):
    """색종이: 채도 높고 무늬 없는 빨강/초록/파랑 넓은 면."""
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    h, s, v = cv2.split(hsv)
    hue = ((h < 8) | (h > 170) | ((h > 40) & (h < 90)) | ((h > 95) & (h < 135)))
    col = hue & (s > 110) & (v > 40)
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).astype(np.float32)
    mu = cv2.blur(g, (15, 15)); sd = np.sqrt(np.maximum(cv2.blur(g * g, (15, 15)) - mu * mu, 0))
    m = (col & (sd < 9)).astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((7, 7), np.uint8))
    # 무늬 있는 물체 픽셀: 색종이(경계 포함) 밖에서 밝기 변화가 큰 곳
    near = cv2.dilate(m, np.ones((15, 15), np.uint8))
    obj = ((sd > 12) & (near == 0)).astype(np.uint8)
    return m, obj


def phrase_cls(p, default):
    for k, c in PHRASE_CLS:
        if k in p:
            return c
    return default


def area(b):
    return max(0, b[2] - b[0]) * max(0, b[3] - b[1])


def inter(a, b):
    return area([max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])])


def main(det, root, out):
    d = json.load(open(det))
    stat = {}
    for fid, e in d.items():
        W, H = e['w'], e['h']
        img = cv2.imread(os.path.join(root, e['file']))
        sm, om = sheet_mask(img)
        cand = []
        for k in sorted(e['dets'], key=lambda k: -k['score']):
            b = [max(0, k['box'][0]), max(0, k['box'][1]), min(W, k['box'][2]), min(H, k['box'][3])]
            why = None
            if k['score'] < MIN_SCORE: why = 'low'
            elif b[2] - b[0] < 12 or b[3] - b[1] < 12 or area(b) < 1000: why = 'tiny'
            elif area(b) >= FULL_AREA * W * H and k['score'] < FULL_SCORE: why = 'full'
            else:
                x1, y1, x2, y2 = map(int, b)
                sf, of = sm[y1:y2, x1:x2].mean(), om[y1:y2, x1:x2].mean()
                k['sf'], k['of'] = round(float(sf), 2), round(float(of), 2)
                small = area(b) < 0.03 * W * H
                if sf > SHEET_FRAC or (sf > 0.15 and of < 0.08) or (sf > 0.2 and small) or (sf > 0.3 and k['score'] < 0.4): why = 'sheet'
                elif k['score'] < 0.4 and of < 0.05: why = 'flat'   # 무늬 없는 빈 바닥
            if why is None:
                for kb in cand:
                    i = inter(b, kb['box'])
                    if i > CONTAIN * area(b): why = 'contained'; break
                    if i / (area(b) + area(kb['box']) - i) > 0.5: why = 'dup'; break
            stat[why] = stat.get(why, 0) + 1
            k2 = dict(k, box=[round(v, 1) for v in b])
            if why is None:
                cls = e['class']
                if cls in ('mixed', 'background'):
                    cls = phrase_cls(k['phrase'], 'paper')
                k2['cls'] = cls
                cand.append(k2)
            else:
                k2['drop'] = why
                e.setdefault('dropped', []).append(k2)
        if e['class'] == 'background':
            for k in cand: k['drop'] = 'bgframe'
            e.setdefault('dropped', []).extend(cand); cand = []
        e['kept'] = cand
    json.dump(d, open(out, 'w'), ensure_ascii=False, indent=1)
    n = sum(len(e['kept']) for e in d.values())
    empty = sum(1 for e in d.values() if not e['kept'])
    print('frames', len(d), 'boxes', n, 'empty', empty, 'drops', stat)


if __name__ == '__main__':
    main(*sys.argv[1:4])
