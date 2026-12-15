#!/usr/bin/env python3
"""
검수한 X-AnyLabeling json(prelabel_fix.py 출력)을 YOLO 분할 데이터셋 모양으로 바꾼다. 영상 단위로 train/val/test 를 나눔.
objlabel.py(물건 이름 붙이기)와 merge_yolo.py(기존 데이터셋에 합치기)의 입력이 된다.

  python json_to_yolo.py --src video_1212/fixed --val-videos 004,015 --test-videos 007,016 --out video_1212/yolo

- 파일 이름 <접두어>__<영상>_f<프레임>.json 에서 영상 번호를 읽음 (예: v1212__004_f0030 → 004)
- 사진은 하드링크 (Ultralytics 가 심볼릭 링크를 따라가 엉뚱한 labels 를 읽는 문제를 피함)
- 종류 번호: paper 0, vinyl 1, plastic 2 (3종 데이터셋과 같음)
- checked 표시는 보지 않고 모든 json 을 넣는다 (manual_to_yolo.py 는 checked=False 를 뺌). prelabel_fix 의 보류(pending)
  사진은 checked=False 라서, 있으면 경고만 낸다. 지금까지 쓴 fix json 은 pending 이 0개라 결과는 같음
"""
import argparse, glob, json, os, shutil
from collections import Counter

CLS = {'paper': 0, 'vinyl': 1, 'plastic': 2}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--src', required=True); ap.add_argument('--out', required=True)
    ap.add_argument('--val-videos', default=''); ap.add_argument('--test-videos', default='')
    ap.add_argument('--w', type=int, default=640); ap.add_argument('--h', type=int, default=480)
    a = ap.parse_args()
    vv, tv = set(filter(None, a.val_videos.split(','))), set(filter(None, a.test_videos.split(',')))
    for sp in ('train', 'val', 'test'):
        for d in ('images', 'labels'): os.makedirs(f'{a.out}/{sp}/{d}', exist_ok=True)
    cnt = Counter()
    unchecked = []
    for j in sorted(glob.glob(f'{a.src}/*.json')):
        n = os.path.basename(j)[:-5]; vid = n.split('__')[1].split('_')[0]
        sp = 'val' if vid in vv else 'test' if vid in tv else 'train'
        J = json.load(open(j)); W, H = J.get('imageWidth', a.w), J.get('imageHeight', a.h)
        if J.get('checked') is False:
            unchecked.append(n)
        L = []
        for s in J['shapes']:
            p = s['points']
            if len(p) < 3: continue
            L.append(f"{CLS[s['label']]} " + ' '.join(f'{min(max(x / W, 0), 1):.5f} {min(max(y / H, 0), 1):.5f}' for x, y in p))
            cnt[(sp, s['label'])] += 1
        dst = f'{a.out}/{sp}/images/{n}.jpg'
        if not os.path.exists(dst):
            src = os.path.realpath(j[:-5] + '.jpg')
            try: os.link(src, dst)
            except OSError: shutil.copy2(src, dst)
        open(f'{a.out}/{sp}/labels/{n}.txt', 'w').write(''.join(l + '\n' for l in L))
        cnt[sp] += 1
    print({k: v for k, v in sorted(cnt.items(), key=str)})
    if unchecked:
        print(f'⚠️  검수 안 된(checked=False) json {len(unchecked)}개도 넣었음: {unchecked[:5]}')


if __name__ == '__main__':
    main()
