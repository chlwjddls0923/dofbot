#!/usr/bin/env python3
"""검수 결과를 라벨(txt)에 반영. 원본 raw 는 그대로 두고 새 폴더에 복사본을 만든 뒤 고침.

  python apply.py --raw raw_v1b --out raw_v2 --cands mine_v1/cands.json --accept 3,5,9 [--relabel 12:paper]
accept 한 후보만 반영:  miss → 박스 추가 / doubt → 그 라벨 삭제 / cls → 클래스 변경
--relabel id:클래스  : miss 후보를 다른 클래스로 추가하거나 cls 후보를 지정 클래스로
"""
import argparse, json, os, shutil
import cv2

NAMES = ['paper', 'vinyl', 'plastic']
ap = argparse.ArgumentParser()
ap.add_argument('--raw', required=True); ap.add_argument('--out', required=True)
ap.add_argument('--cands', required=True); ap.add_argument('--accept', default='')
ap.add_argument('--relabel', default='')
a = ap.parse_args()

shutil.copytree(a.raw, a.out, symlinks=False)
cands = {c['id']: c for c in json.load(open(a.cands))}
acc = [int(x) for x in a.accept.split(',') if x.strip()]
rel = {int(k): NAMES.index(v) for k, v in (x.split(':') for x in a.relabel.split(',') if x.strip())}

by_file = {}
for i in acc:
    c = cands[i]; by_file.setdefault((c['scene'], c['file']), []).append(c)
n = {'miss': 0, 'doubt': 0, 'cls': 0}
for (s, f), cs in by_file.items():
    p = os.path.join(a.out, s, f[:-4] + '.txt')
    H, W = cv2.imread(os.path.join(a.out, s, f)).shape[:2]
    lines = [l for l in open(p).read().split('\n') if l.strip()]
    drop = set()
    for c in cs:
        x1, y1, x2, y2 = c['box']; cls = rel.get(c['id'], c['cls'])
        if c['type'] == 'miss':
            lines.append('%d %.6f %.6f %.6f %.6f' % (cls, (x1 + x2) / 2 / W, (y1 + y2) / 2 / H, (x2 - x1) / W, (y2 - y1) / H))
        elif c['type'] == 'doubt':
            drop.add(c['idx'])
        elif c['type'] == 'cls':
            # 후보 박스와 가장 많이 겹치는 라벨의 클래스를 바꿈
            best, bi = 0, None
            for i, l in enumerate(lines):
                _, cx, cy, w, h = map(float, l.split())
                lb = [(cx - w / 2) * W, (cy - h / 2) * H, (cx + w / 2) * W, (cy + h / 2) * H]
                ix = max(0, min(lb[2], x2) - max(lb[0], x1)) * max(0, min(lb[3], y2) - max(lb[1], y1))
                if ix > best: best, bi = ix, i
            parts = lines[bi].split(); parts[0] = str(cls); lines[bi] = ' '.join(parts)
        n[c['type']] += 1
    lines = [l for i, l in enumerate(lines) if i not in drop]
    open(p, 'w').write('\n'.join(lines) + ('\n' if lines else ''))
# scene.json objects 갱신
for s in os.listdir(a.out):
    sj = os.path.join(a.out, s, 'scene.json')
    if not os.path.exists(sj): continue
    objs = set()
    for f in os.listdir(os.path.join(a.out, s)):
        if f.endswith('.txt'):
            objs |= {NAMES[int(l.split()[0])] for l in open(os.path.join(a.out, s, f)) if l.strip()}
    j = json.load(open(sj)); j['objects'] = sorted(objs); json.dump(j, open(sj, 'w'), ensure_ascii=False)
print('applied', n)
