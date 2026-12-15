#!/usr/bin/env python3
"""
물건 하나짜리 세션(single_prelabel.py 결과 + 검수 목록)을 기존 데이터셋에 장면 단위로 합친다.

  python merge_single.py --base dataset_seg_v5b --base-objects objects_v5b.csv \
      --pre <single_prelabel 출력> --images <사진 폴더> --fixes records/fix_vinyl_1212.json --obj TV \
      --val-scenes 5,12 --test-scenes 9,14 --out dataset_seg_v5bv --objects-out objects_v5bv.csv

- 기존 사진·라벨·나눔은 그대로 (하드링크). 새 사진은 장면(scene) 단위로 train/val/test 에 넣음
- 검수 목록: clear(물체 없음), keepbig(가장 큰 다각형만), exclude(사진째 뺌)
- objects 표에 새 물체 줄을 덧붙임 (id 는 이어서). 라벨은 3종(paper/vinyl/plastic) 그대로, 물건 이름은 objects 표에
"""
import argparse, csv, json, os, shutil


def link(src, dst):
    if os.path.exists(dst): return
    src = os.path.realpath(src)
    try: os.link(src, dst)
    except OSError: shutil.copy2(src, dst)


def area(p):
    x, y = p[0::2], p[1::2]
    return abs(sum(x[i] * y[i - 1] - x[i - 1] * y[i] for i in range(len(x)))) / 2


def main():
    ap = argparse.ArgumentParser()
    for k in ('base', 'base-objects', 'pre', 'images', 'fixes', 'obj', 'out', 'objects-out'):
        ap.add_argument('--' + k, required=True)
    ap.add_argument('--val-scenes', default=''); ap.add_argument('--test-scenes', default='')
    a = ap.parse_args()
    fx = json.load(open(a.fixes)); vs = {int(s) for s in a.val_scenes.split(',') if s}; ts = {int(s) for s in a.test_scenes.split(',') if s}
    for sp in ('train', 'val', 'test'):
        for d in ('images', 'labels'): os.makedirs(f'{a.out}/{sp}/{d}', exist_ok=True)
        for fn in os.listdir(f'{a.base}/{sp}/images'): link(f'{a.base}/{sp}/images/{fn}', f'{a.out}/{sp}/images/{fn}')
        for fn in os.listdir(f'{a.base}/{sp}/labels'): link(f'{a.base}/{sp}/labels/{fn}', f'{a.out}/{sp}/labels/{fn}')
    shutil.copy(f'{a.base}/data.yaml', f'{a.out}/data.yaml')
    s = open(f'{a.out}/data.yaml').read().split('\n'); s[0] = f'path: {os.path.abspath(a.out)}'
    open(f'{a.out}/data.yaml', 'w').write('\n'.join(s))
    O = list(csv.DictReader(open(a.base_objects))); nid = max(int(r['id']) for r in O) + 1
    cnt = {}
    for r in csv.DictReader(open(f'{a.pre}/pred.csv')):
        fid = int(r['frame_id']); sc = int(r['scene'])
        if fid in fx.get('exclude', []): cnt['exclude'] = cnt.get('exclude', 0) + 1; continue
        sp = 'val' if sc in vs else 'test' if sc in ts else 'train'
        L = [l.split() for l in open(f"{a.pre}/labels/{r['name']}.txt") if l.strip()]
        if fid in fx.get('clear', []): L = []
        if fid in fx.get('keepbig', []) and L: L = [max(L, key=lambda l: area([float(v) for v in l[1:]]))]
        link(os.path.join(a.images, f'{fid:06d}.jpg'), f"{a.out}/{sp}/images/{r['name']}.jpg")
        open(f"{a.out}/{sp}/labels/{r['name']}.txt", 'w').write(''.join(' '.join(l) + '\n' for l in L))
        for k in range(len(L)):
            # cls 열은 'vinyl' 고정 (기록된 세 번 TV·OR·TV 는 모두 비닐). 데이터셋 라벨은 obj 열로 다시 정하므로
            # (build_obj_dataset.py) 영향은 objsheet_all.py 표시뿐. 비닐이 아닌 --obj 를 쓰면 이 열이 틀림
            O.append(dict(id=nid, split=sp, name=r['name'], idx=k, cls='vinyl', auto=a.obj, review=1, fixed=0, obj=a.obj)); nid += 1
        cnt[sp] = cnt.get(sp, 0) + 1; cnt[sp + '_obj'] = cnt.get(sp + '_obj', 0) + len(L)
    with open(a.objects_out, 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(O[0]), extrasaction='ignore'); w.writeheader(); w.writerows(O)
    print('새 사진', cnt)


if __name__ == '__main__':
    main()
