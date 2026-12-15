#!/usr/bin/env python3
"""
물체가 여럿인 YOLO 데이터셋(json_to_yolo.py 출력)을 물건 이름과 함께 기존 데이터셋에 합친다.

  python merge_yolo.py --base dataset_seg_v5bvkt --base-objects label/objects_v5bvkt.csv \
      --add video_1212/yolo --add-auto video_1212/obj/auto.csv --add-fix records/objlabel_fix_video_1212.json \
      --out dataset_seg_v5c --objects-out label/objects_v5c.csv

- 기존 사진·라벨·나눔은 그대로 (하드링크). 더하는 사진은 --add 의 train/val/test 를 그대로 따름 (영상 단위로 나눠 둔 것)
- 물건 이름 = auto.csv 의 auto(색 규칙), 수정 목록(json: 물건 → id 목록)이 있으면 그것으로 바꿈
- 종류 번호는 물건 이름에서 다시 정함 (PA·JC → paper, TV·OR·CP → vinyl, YB·CU → plastic).
  vinyl 로 잡혔지만 요구르트병인 것처럼 종류가 틀린 것도 이름만 고치면 라벨이 같이 고쳐짐
- 수정 목록의 _exclude_ids: 그 물체가 있는 사진째 뺌
- 수정 목록의 _auto_map: 목록에 없는 물체의 자동 이름을 일괄로 바꿈 (예: {"CP": "OR"} — 초코파이가 없는 세션)
"""
import argparse, csv, json, os, shutil
from collections import Counter, defaultdict

TO_CLS = {'PA': 0, 'JC': 0, 'TV': 1, 'OR': 1, 'CP': 1, 'YB': 2, 'CU': 2}
CLS_NAME = {0: 'paper', 1: 'vinyl', 2: 'plastic'}


def link(src, dst):
    if os.path.exists(dst): return
    src = os.path.realpath(src)
    try: os.link(src, dst)
    except OSError: shutil.copy2(src, dst)


def main():
    ap = argparse.ArgumentParser()
    for k in ('base', 'base-objects', 'add', 'add-auto', 'out', 'objects-out'): ap.add_argument('--' + k, required=True)
    ap.add_argument('--add-fix')
    a = ap.parse_args()
    fix = json.load(open(a.add_fix)) if a.add_fix else {}
    rename = {i: o for o, ids in fix.items() if not o.startswith('_') for i in ids}
    ex_ids = set(fix.get('_exclude_ids', []))
    amap = fix.get('_auto_map', {})
    for sp in ('train', 'val', 'test'):
        for d in ('images', 'labels'):
            os.makedirs(f'{a.out}/{sp}/{d}', exist_ok=True)
            for fn in os.listdir(f'{a.base}/{sp}/{d}'): link(f'{a.base}/{sp}/{d}/{fn}', f'{a.out}/{sp}/{d}/{fn}')
    s = open(f'{a.base}/data.yaml').read().split('\n'); s[0] = f'path: {os.path.abspath(a.out)}'
    open(f'{a.out}/data.yaml', 'w').write('\n'.join(s))
    O = list(csv.DictReader(open(a.base_objects))); nid = max(int(r['id']) for r in O) + 1
    A = list(csv.DictReader(open(a.add_auto)))
    by_img = defaultdict(list)
    for r in A: by_img[(r['split'], r['name'])].append(r)
    cnt = Counter()
    for (sp, n), rs in sorted(by_img.items()):
        if any(int(r['id']) in ex_ids for r in rs): cnt['exclude'] += 1; continue
        L = open(f'{a.add}/{sp}/labels/{n}.txt').read().split('\n')
        out = []
        for r in sorted(rs, key=lambda r: int(r['idx'])):
            obj = rename.get(int(r['id']), amap.get(r['auto'], r['auto'])); p = L[int(r['idx'])].split()
            c = TO_CLS[obj]; out.append(' '.join([str(c)] + p[1:]))
            if CLS_NAME[c] != r['cls']: cnt['cls_changed'] += 1
            O.append(dict(id=nid, split=sp, name=n, idx=len(out) - 1, cls=CLS_NAME[c], auto=r['auto'], review=r['review'],
                          fixed=int(int(r['id']) in rename or r['auto'] in amap), obj=obj)); nid += 1
            cnt[(sp, obj)] += 1
        link(f'{a.add}/{sp}/images/{n}.jpg', f'{a.out}/{sp}/images/{n}.jpg')
        open(f'{a.out}/{sp}/labels/{n}.txt', 'w').write(''.join(l + '\n' for l in out))
        cnt[sp] += 1
    # 물체 없는 사진 (auto.csv 에 줄이 없음)도 배경 사진으로 넣음
    for sp in ('train', 'val', 'test'):
        for fn in os.listdir(f'{a.add}/{sp}/labels'):
            n = fn[:-4]
            if (sp, n) in by_img: continue
            link(f'{a.add}/{sp}/images/{n}.jpg', f'{a.out}/{sp}/images/{n}.jpg')
            open(f'{a.out}/{sp}/labels/{fn}', 'w').write(''); cnt[sp + '_empty'] += 1
    with open(a.objects_out, 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(O[0]), extrasaction='ignore'); w.writeheader(); w.writerows(O)
    print({k: v for k, v in sorted(cnt.items(), key=str)})


if __name__ == '__main__':
    main()
