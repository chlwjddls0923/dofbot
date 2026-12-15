#!/usr/bin/env python3
"""val/test 장면 라벨 박스마다 '물건' 이름 붙이기 (물건별 검증용). 색으로 먼저 추정 → 물건별 모음 그림으로 사람이 확인.

  python tag.py guess --raw raw_v2 --split split_v1.json --out tags_v2.json      # 추정 + tags_v2_<물건>_N.jpg
  python tag.py fix --tags tags_v2.json --set 12:snack,40:bag                     # 사람이 고친 것 반영
물건: paper → ball / carton,  vinyl → chocopie / snack / bag,  plastic → bottle
12/07 v4 상자(detect) 모델의 물건별 평가(obj_eval.py)용. 최종 seg 모델의 물건 이름은 objlabel.py
"""
import argparse, json, os
import cv2, numpy as np

OBJS = ['ball', 'carton', 'chocopie', 'snack', 'bag', 'bottle']
OBJ_CLS = {'ball': 0, 'carton': 0, 'chocopie': 1, 'snack': 1, 'bag': 1, 'bottle': 2}


def guess(crop, cls):
    hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
    h, s, _ = [x.astype(np.float32) for x in cv2.split(hsv)]
    sat = s > 90
    if cls == 2: return 'bottle'
    if cls == 0:
        return 'carton' if sat.mean() > 0.12 else 'ball'
    if sat.mean() < 0.08: return 'bag'
    red = sat & ((h < 7) | (h > 170)); orange = sat & (h >= 7) & (h < 25)
    return 'snack' if orange.sum() > 0.6 * red.sum() else 'chocopie'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('mode', choices=['guess', 'fix'])
    ap.add_argument('--raw'); ap.add_argument('--split'); ap.add_argument('--out'); ap.add_argument('--tags'); ap.add_argument('--set', default='')
    a = ap.parse_args()
    if a.mode == 'fix':
        t = json.load(open(a.tags))
        for kv in a.set.split(','):
            if not kv.strip(): continue
            i, o = kv.split(':'); assert o in OBJS
            assert OBJ_CLS[o] == t[int(i)]['cls'], (i, o)
            t[int(i)]['obj'] = o
        json.dump(t, open(a.tags, 'w'), indent=1)
        from collections import Counter
        print(Counter((x['split'], x['obj']) for x in t)); return
    sp = json.load(open(a.split))
    tags = []
    for split in ('val', 'test'):
        for s in sorted(sp[split]):
            sd = os.path.join(a.raw, s)
            for f in sorted(x for x in os.listdir(sd) if x.endswith('.jpg')):
                img = cv2.imread(os.path.join(sd, f)); H, W = img.shape[:2]
                for j, ln in enumerate(l for l in open(os.path.join(sd, f[:-4] + '.txt')).read().split('\n') if l.strip()):
                    c, cx, cy, w, h = ln.split(); c = int(c); cx, cy, w, h = map(float, (cx, cy, w, h))
                    b = [int((cx - w / 2) * W), int((cy - h / 2) * H), int((cx + w / 2) * W), int((cy + h / 2) * H)]
                    crop = img[max(0, b[1]):b[3], max(0, b[0]):b[2]]
                    tags.append({'id': len(tags), 'split': split, 'scene': s, 'file': f, 'j': j, 'cls': c, 'box': b, 'obj': guess(crop, c)})
    json.dump(tags, open(a.out, 'w'), indent=1)
    base = a.out[:-5]
    for o in OBJS:
        tiles = []
        for t in tags:
            if t['obj'] != o: continue
            img = cv2.imread(os.path.join(a.raw, t['scene'], t['file'])); x1, y1, x2, y2 = t['box']
            c = cv2.resize(img[max(0, y1):y2, max(0, x1):x2], (150, 112))
            cv2.rectangle(c, (0, 0), (60, 14), (0, 0, 0), -1); cv2.putText(c, str(t['id']), (2, 11), 0, 0.42, (0, 255, 255), 1)
            tiles.append(c)
        for n, s0 in enumerate(range(0, len(tiles), 80)):
            tt = tiles[s0:s0 + 80]
            while len(tt) % 10: tt.append(np.zeros_like(tt[0]))
            cv2.imwrite('%s_%s_%d.jpg' % (base, o, n), np.vstack([np.hstack(tt[i:i + 10]) for i in range(0, len(tt), 10)]))
        print(o, len(tiles))


if __name__ == '__main__':
    main()
