#!/usr/bin/env python3
"""
후속 실험용 train 목록 / 데이터셋 만들기 (val·test 는 원본 그대로).

  python make_variants.py --ds dataset_seg_v5bv_cls4 --objects label/objects_v5bv.csv \
      --split-json dataset_seg_v5b/split.json --single-pred <vinyl_1212/pre/pred.csv> --out variants_cls4

만드는 것 (out/ 아래, 각각 data.yaml 하나씩)
  sub25 / sub50 / sub75 : train 을 장면(그룹) 단위로 무작위로 골라 사진 수가 25·50·75% 가 되게 (seed 0).
                          같은 장면의 프레임이 일부만 남아 결과가 부풀려지지 않게 그룹째 고름
  over2 / over3         : 주황 봉지(OR)·접은 비닐(TV)이 하나라도 있는 train 사진을 목록에 2번·3번 넣음
  color                 : train 사진의 절반(무작위, seed 0)에 색온도 변화(R·B 채널 0.75~1.25배, 서로 반대 방향)를 준 새 데이터셋.
                          사진 수는 그대로 (늘리지 않고 바꿈). 라벨은 그대로
그룹: split.json 의 items[].from (v5b), 12/12 접은 비닐 사진은 v1212b_s<장면>
"""
import argparse, csv, json, os, random, collections
import cv2, numpy as np


def write_yaml(path, train, ds):
    names = open(f'{ds}/data.yaml').read().split('names:')[1]
    with open(path, 'w') as f:
        f.write(f'path: {os.path.abspath(ds)}\ntrain: {train}\nval: val/images\ntest: test/images\nnames:{names}')


def main():
    ap = argparse.ArgumentParser()
    for k in ('ds', 'objects', 'split-json', 'out'): ap.add_argument('--' + k, required=True)
    ap.add_argument('--single-pred', action='append', required=True, help='물건 하나짜리 세션 pred.csv (여러 번 가능)')
    a = ap.parse_args(); os.makedirs(a.out, exist_ok=True)
    ds = os.path.abspath(a.ds); timg = f'{ds}/train/images'
    names = sorted(f[:-4] for f in os.listdir(timg))
    grp = {it['name']: it['from'] for it in json.load(open(a.split_json))['items']}
    for sp in a.single_pred:   # 그룹 = 세션 접두어 + 장면 (예: v1212b_s5, s1212k_s3)
        for r in csv.DictReader(open(sp)): grp[r['name']] = f"{r['name'].split('__')[0]}_s{r['scene']}"
    for n in names:   # 영상 프레임(<접두어>__<영상>_f<프레임>)은 영상 하나를 한 그룹으로
        if n not in grp and '__' in n and '_f' in n: grp[n] = n.rsplit('_f', 1)[0]
    G = collections.defaultdict(list)
    for n in names: G[grp.get(n, n)].append(n)
    info = {'train_images': len(names), 'groups': len(G)}
    # 서브샘플링
    keys = sorted(G); random.Random(0).shuffle(keys)
    for p in (25, 50, 75):
        pick, tot = [], 0
        for k in keys:
            if tot >= len(names) * p / 100: break
            pick += G[k]; tot += len(G[k])
        lst = f'{os.path.abspath(a.out)}/sub{p}.txt'
        open(lst, 'w').write(''.join(f'{timg}/{n}.jpg\n' for n in sorted(pick)))
        write_yaml(f'{a.out}/sub{p}.yaml', lst, ds); info[f'sub{p}'] = len(pick)
    # 적은 물건 반복
    has = {r['name'] for r in csv.DictReader(open(a.objects)) if r['split'] == 'train' and r['obj'] in ('OR', 'TV')}
    for k in (2, 3):
        lst = f'{os.path.abspath(a.out)}/over{k}.txt'
        open(lst, 'w').write(''.join(f'{timg}/{n}.jpg\n' * (k if n in has else 1) for n in names))
        write_yaml(f'{a.out}/over{k}.yaml', lst, ds); info[f'over{k}'] = len(names) + (k - 1) * len(has & set(names))
    info['OR_TV_images'] = len(has & set(names))
    # 색온도 변화 (새 데이터셋: train 만 새로, val/test 는 원본 링크)
    cd = os.path.abspath(f'{a.out}/color_ds'); rng = random.Random(0)
    for sp in ('train', 'val', 'test'):
        for d in ('images', 'labels'): os.makedirs(f'{cd}/{sp}/{d}', exist_ok=True)
    n_shift = 0
    for sp in ('train', 'val', 'test'):
        for fn in os.listdir(f'{ds}/{sp}/images'):
            n = fn[:-4]; dst = f'{cd}/{sp}/images/{fn}'
            lab = f'{ds}/{sp}/labels/{n}.txt'
            if os.path.exists(lab) and not os.path.exists(f'{cd}/{sp}/labels/{n}.txt'):
                os.link(os.path.realpath(lab), f'{cd}/{sp}/labels/{n}.txt')
            if os.path.exists(dst): continue
            if sp == 'train' and rng.random() < 0.5:
                t = rng.uniform(-1, 1); g = 1 + 0.25 * t            # t>0 따뜻하게(R↑ B↓), t<0 차갑게
                im = cv2.imread(f'{ds}/{sp}/images/{fn}').astype(np.float32)
                im *= np.array([2 - g, 1 + rng.uniform(-.05, .05), g], np.float32)
                cv2.imwrite(dst, np.clip(im, 0, 255).astype(np.uint8), [cv2.IMWRITE_JPEG_QUALITY, 95]); n_shift += 1
            else:
                os.link(os.path.realpath(f'{ds}/{sp}/images/{fn}'), dst)
    names_y = open(f'{ds}/data.yaml').read().split('names:')[1]
    open(f'{cd}/data.yaml', 'w').write(f'path: {cd}\ntrain: train/images\nval: val/images\ntest: test/images\nnames:{names_y}')
    info['color_shifted'] = n_shift
    json.dump(info, open(f'{a.out}/info.json', 'w'), indent=1); print(info)


if __name__ == '__main__':
    main()
