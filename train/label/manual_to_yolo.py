#!/usr/bin/env python3
"""
X-AnyLabeling 수작업 다각형 라벨(json) → YOLO seg 데이터셋 (기존 split 유지)

  python manual_to_yolo.py --manual manual_1211 --raw raw_v4 --split split_v1.json \
      --val-groups run_20261211_125122,run_20261211_134828 --out /data/dofbot/repo/train/dataset_seg_m200

split 정하는 법 (test 장면 사진이 학습에 들어가지 않게):
  dataset__session_<날짜>_<시각>__<번호>   → raw_v4 에서 같은 프레임의 장면 → split_v1.json 의 train/val/test
  dataset__..._removed__<번호>            → 예전 정리에서 빠진 사진. 번호가 가장 가까운 프레임의 장면을 따름
  results__wrist_task__run_X__... 등       → 실행(run) 단위로 묶어서, --val-groups 에 있으면 val, 아니면 train
  s1211b__<번호>                           → 12/11 사진 세션. 14장이 한 바퀴 → 바퀴 묶음 s1211b_rNN
  v1211__<영상>_f<프레임>                   → 12/11 녹화 영상. 영상 묶음 v1211_vNNN
  --test-groups 에 있는 묶음은 test
  _old_*, checked 가 true 가 아닌 파일      → 뺌
사각형(rectangle)은 4점 다각형으로 바꿈.
"""
import argparse
import glob
import json
import os
import re
import shutil
from collections import Counter

NAMES = ['paper', 'vinyl', 'plastic']


def scene_index(raw):
    idx = {}
    for p in glob.glob(os.path.join(raw, 'scene_*', 'wrist_f*.jpg')):
        sc = p.split(os.sep)[-2]
        idx[(sc.split('_')[1], int(os.path.basename(p)[7:11]))] = sc
    return idx


def group_of(name):
    """results / scans 사진의 묶음 이름 (같은 실행에서 나온 사진은 같은 묶음)."""
    m = re.match(r's1211b__0*(\d+)$', name)
    if m:
        return f's1211b_r{(int(m.group(1)) - 1) // 14 + 1:02d}'
    m = re.match(r'v1211__(\d{3})_f\d+$', name)
    if m:
        return f'v1211_v{m.group(1)}'
    m = re.search(r'(run_\d{8}_\d{6}|ep_\d{8}_\d{6}|scan_\d{8}_\d{6})', name)
    return m.group(1) if m else name.split('__')[0] + '_misc'


def split_of(name, idx, where, val_groups, test_groups=()):
    """→ (split, 근거)"""
    m = re.match(r'dataset__session_(\d{8})_\d+__(_removed__)?0*(\d+)$', name)
    if m:
        tag, fid = 'd' + m.group(1)[4:8], int(m.group(3))
        sc = idx.get((tag, fid))
        if sc is None:                                       # 빠졌던 사진: 가장 가까운 프레임의 장면
            near = min((k for k in idx if k[0] == tag), key=lambda k: abs(k[1] - fid))
            sc = idx[near]
        return where.get(sc, 'train'), sc
    g = group_of(name)
    return ('test' if g in test_groups else 'val' if g in val_groups else 'train'), g


def polygon(shape):
    pts = shape['points']
    if shape['shape_type'] == 'rectangle':
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        pts = [[min(xs), min(ys)], [max(xs), min(ys)], [max(xs), max(ys)], [min(xs), max(ys)]]
    return pts


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--manual', required=True, help='json + jpg 폴더')
    ap.add_argument('--raw', required=True)
    ap.add_argument('--split', required=True)
    ap.add_argument('--val-groups', default='', help='val 로 보낼 실행 묶음 (쉼표)')
    ap.add_argument('--test-groups', default='', help='test 로 보낼 묶음 (쉼표)')
    ap.add_argument('--out', required=True)
    a = ap.parse_args()
    sp = json.load(open(a.split))
    where = {s: k for k in ('val', 'test') for s in sp[k]}
    idx = scene_index(a.raw)
    val_groups = set(filter(None, a.val_groups.split(',')))
    test_groups = set(filter(None, a.test_groups.split(',')))
    if os.path.exists(a.out):
        raise SystemExit(f'이미 있음: {a.out} (다른 이름으로)')
    for s in ('train', 'val', 'test'):
        os.makedirs(os.path.join(a.out, s, 'images'))
        os.makedirs(os.path.join(a.out, s, 'labels'))
    inv, cnt, skipped = [], Counter(), []
    for jf in sorted(glob.glob(os.path.join(a.manual, '*.json'))):
        name = os.path.basename(jf)[:-5]
        d = json.load(open(jf))
        if name.startswith('_old_') or d.get('checked') is not True:
            skipped.append(name)
            continue
        s, why = split_of(name, idx, where, val_groups, test_groups)
        W, H = d['imageWidth'], d['imageHeight']
        lines = []
        for sh in d['shapes']:
            pts = polygon(sh)
            xy = ' '.join(f'{min(max(x / W, 0), 1):.6f} {min(max(y / H, 0), 1):.6f}' for x, y in pts)
            lines.append(f"{NAMES.index(sh['label'])} {xy}")
            cnt[(s, sh['label'])] += 1
        shutil.copyfile(os.path.join(a.manual, d['imagePath']), os.path.join(a.out, s, 'images', name + '.jpg'))
        with open(os.path.join(a.out, s, 'labels', name + '.txt'), 'w') as f:
            f.write('\n'.join(lines) + '\n')
        inv.append({'name': name, 'split': s, 'from': why, 'n': len(lines)})
        cnt[(s, 'img')] += 1
    with open(os.path.join(a.out, 'data.yaml'), 'w') as f:
        f.write(f"path: {os.path.abspath(a.out)}\ntrain: train/images\nval: val/images\ntest: test/images\n"
                f"names:\n" + ''.join(f'  {i}: {n}\n' for i, n in enumerate(NAMES)))
    json.dump({'items': inv, 'skipped': skipped, 'val_groups': sorted(val_groups), 'test_groups': sorted(test_groups)},
              open(os.path.join(a.out, 'split.json'), 'w'), ensure_ascii=False, indent=1)
    for s in ('train', 'val', 'test'):
        print(f"{s}: 사진 {cnt[(s, 'img')]}, " + ', '.join(f'{n} {cnt[(s, n)]}' for n in NAMES))
    print('뺀 파일:', skipped)


if __name__ == '__main__':
    main()
