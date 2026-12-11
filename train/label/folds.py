#!/usr/bin/env python3
"""교차 검출용 2-fold 데이터셋: train+val 장면을 반으로 나눠 fold0/fold1 (test 장면은 절대 안 넣음).

  python folds.py --raw raw_v1b --split split_v1.json --out folds_v1
  → folds_v1/fold{0,1}/{train,val}/{images,labels}, fold{k}.yaml, folds.json(각 fold 의 hold-out 장면)
사진은 심볼릭 링크, 라벨은 복사 (raw 의 라벨을 고치면 다시 만들 것).
"""
import argparse, json, os, random, shutil

ap = argparse.ArgumentParser()
ap.add_argument('--raw', required=True)
ap.add_argument('--split', required=True)
ap.add_argument('--out', required=True)
ap.add_argument('--seed', type=int, default=0)
a = ap.parse_args()

sp = json.load(open(a.split))
pool = sorted(sp['train'] + sp['val'])
test = set(sp['test'])
assert not test & set(pool)
random.Random(a.seed).shuffle(pool)
halves = [sorted(pool[0::2]), sorted(pool[1::2])]


def put(scenes, dst):
    os.makedirs(dst + '/images', exist_ok=True); os.makedirs(dst + '/labels', exist_ok=True)
    n = 0
    for s in scenes:
        sd = os.path.join(a.raw, s)
        for f in sorted(os.listdir(sd)):
            if not f.endswith('.jpg'): continue
            stem = f[:-4]
            os.symlink(os.path.abspath(os.path.join(sd, f)), '%s/images/%s__%s.jpg' % (dst, s, stem))
            shutil.copy(os.path.join(sd, stem + '.txt'), '%s/labels/%s__%s.txt' % (dst, s, stem))
            n += 1
    return n


os.makedirs(a.out)
for k in (0, 1):
    fd = os.path.abspath('%s/fold%d' % (a.out, k))
    nt = put(halves[1 - k], fd + '/train')
    nv = put(halves[k], fd + '/val')       # 이 fold 모델이 못 본 장면
    with open('%s/fold%d.yaml' % (a.out, k), 'w') as f:
        f.write('path: %s\ntrain: train/images\nval: val/images\nnames:\n' % fd)
        for i, n in enumerate(sp['names']): f.write('  %d: %s\n' % (i, n))
    print('fold%d train %d val %d' % (k, nt, nv))
json.dump({'heldout': halves, 'test': sorted(test)}, open(a.out + '/folds.json', 'w'), indent=1)
