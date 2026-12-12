#!/usr/bin/env python3
"""
비닐(주황 봉지·접은 비닐)이 있는 train 사진을 90° 돌려 train에 더하는 데이터셋 (12/12 로봇 시험: 세로 방향 비닐을 잘 못 잡음)

  python label/make_rot90.py --ds dataset_seg_v5d_cls4 --cls 1 --out variants_v5d_cls4/rot90

- --cls 번호(cls4의 vinyl=1)가 있는 train 사진만 고름 → 사진 전체를 90° 돌림 (사진마다 시계/반시계 번갈아)
  640x480 → 480x640 세로 사진이 됨. 학습할 때 letterbox 로 640에 맞추므로 그대로 씀
- 마스크 좌표(정규화)도 같이 돌림: 시계 (x,y)→(1-y, x), 반시계 (x,y)→(y, 1-x). 모서리 빈 곳 없음
- 결과: <out>/add/images, <out>/add/labels (돌린 사진), <out>/rot90.yaml (train = 원래 train + 돌린 사진, val 그대로)
- 비교용 over2(같은 사진을 돌리지 않고 한 번 더)와 사진 수가 같음 → 방향 효과만 가를 수 있음
"""
import argparse, os
import cv2, yaml


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--ds', required=True); ap.add_argument('--cls', type=int, default=1)
    ap.add_argument('--out', required=True)
    a = ap.parse_args()
    ds = os.path.abspath(a.ds); out = os.path.abspath(a.out)
    os.makedirs(f'{out}/add/images', exist_ok=True); os.makedirs(f'{out}/add/labels', exist_ok=True)
    names = sorted(f[:-4] for f in os.listdir(f'{ds}/train/labels') if f.endswith('.txt'))
    k = 0
    for n in names:
        L = [l.split() for l in open(f'{ds}/train/labels/{n}.txt').read().split('\n') if l.strip()]
        if not any(int(l[0]) == a.cls for l in L): continue
        cw = k % 2 == 0; k += 1
        im = cv2.imread(f'{ds}/train/images/{n}.jpg')
        im = cv2.rotate(im, cv2.ROTATE_90_CLOCKWISE if cw else cv2.ROTATE_90_COUNTERCLOCKWISE)
        tag = 'r90cw' if cw else 'r90ccw'
        cv2.imwrite(f'{out}/add/images/{n}_{tag}.jpg', im, [cv2.IMWRITE_JPEG_QUALITY, 95])
        with open(f'{out}/add/labels/{n}_{tag}.txt', 'w') as f:
            for l in L:
                v = list(map(float, l[1:])); xy = []
                for x, y in zip(v[0::2], v[1::2]):
                    xy += [1 - y, x] if cw else [y, 1 - x]
                f.write(l[0] + ' ' + ' '.join(f'{t:.6f}' for t in xy) + '\n')
    src = yaml.safe_load(open(f'{ds}/data.yaml'))
    y = dict(path='', train=[f'{ds}/train/images', f'{out}/add/images'], val=f'{ds}/val/images',
             test=f'{ds}/test/images', names=src['names'])
    yaml.safe_dump(y, open(f'{out}/rot90.yaml', 'w'), allow_unicode=True, sort_keys=False)
    print({'train_images': len(names), 'rotated_added': k, 'total': len(names) + k, 'yaml': f'{out}/rot90.yaml'})


if __name__ == '__main__':
    main()
