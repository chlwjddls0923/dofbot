#!/usr/bin/env python3
"""검출 결과(json)를 사진에 그려 여러 장씩 묶은 확인용 이미지 만들기.

  python viz.py det.json src/session_x out_prefix [--ids 1,2] [--per 21] [--cols 7]
"""
import argparse, json, os
import cv2, numpy as np

COL = {'paper': (255, 200, 0), 'vinyl': (0, 0, 255), 'plastic': (0, 255, 0)}
ap = argparse.ArgumentParser()
ap.add_argument('det'); ap.add_argument('root'); ap.add_argument('prefix')
ap.add_argument('--ids', default='')
ap.add_argument('--per', type=int, default=21)
ap.add_argument('--cols', type=int, default=7)
ap.add_argument('--w', type=int, default=320)
ap.add_argument('--key', default='dets')
a = ap.parse_args()

d = json.load(open(a.det))
ids = a.ids.split(',') if a.ids else sorted(d, key=int)
ids = [i for i in ids if i in d]
tiles = []
for fid in ids:
    e = d[fid]
    im = cv2.imread(os.path.join(a.root, e['file']))
    for j, k in enumerate(e.get(a.key, [])):
        x1, y1, x2, y2 = map(int, k['box'])
        c = COL.get(k.get('cls', e['class']), (255, 0, 255))
        cv2.rectangle(im, (x1, y1), (x2, y2), c, 3)
        cv2.putText(im, '#%d %.2f' % (j, k.get('score', 1)), (x1 + 3, max(y1 + 22, 22)), 0, 1.0, c, 3)
    im = cv2.resize(im, (a.w, int(a.w * 0.75)))
    bar = np.zeros((22, a.w, 3), np.uint8)
    cv2.putText(bar, '%s %s' % (fid, e['class']), (4, 16), 0, 0.55, (0, 255, 255), 2)
    im = np.vstack([bar, im])
    tiles.append(im)
n = 0
for s in range(0, len(tiles), a.per):
    t = tiles[s:s + a.per]
    while len(t) % a.cols: t.append(np.zeros_like(t[0]))
    rows = [np.hstack(t[i:i + a.cols]) for i in range(0, len(t), a.cols)]
    cv2.imwrite('%s_%03d.jpg' % (a.prefix, n), np.vstack(rows), [cv2.IMWRITE_JPEG_QUALITY, 80])
    n += 1
print('sheets', n)
