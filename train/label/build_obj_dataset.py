#!/usr/bin/env python3
"""
물건 단위 이름(objlabel.py 결과 + 사람이 고친 목록)으로 데이터셋을 다시 만든다. 사진과 나눔(train/val/test)은 원본 그대로.

  python build_obj_dataset.py --src dataset_seg_v5b --auto objlabel/auto.csv --fix records/objlabel_fix_v5b.json \
      --scheme cls4 --out dataset_seg_v5b_c4 --objects-out records/objects_v5b.csv

--scheme
  obj7 : 물건 7종 그대로 (crumpled_paper, juice_carton, folded_vinyl, orange_snack, chocopie, yogurt_bottle, white_cup)
  cls4 : paper / vinyl(접은 비닐·주황 봉지) / plastic / other(초코파이 = 잡지 않음)
  cls3 : 원래와 같은 paper / vinyl / plastic (초코파이도 vinyl)
"""
import argparse, csv, json, os, collections, shutil

OBJ = ['PA', 'JC', 'TV', 'OR', 'CP', 'YB', 'CU']
OBJ_NAME = dict(PA='crumpled_paper', JC='juice_carton', TV='folded_vinyl', OR='orange_snack',
                CP='chocopie', YB='yogurt_bottle', CU='white_cup')
SCHEME = {
    'obj7': ([OBJ_NAME[o] for o in OBJ], {o: i for i, o in enumerate(OBJ)}),
    'cls4': (['paper', 'vinyl', 'plastic', 'other'], dict(PA=0, JC=0, TV=1, OR=1, YB=2, CU=2, CP=3)),
    'cls3': (['paper', 'vinyl', 'plastic'], dict(PA=0, JC=0, TV=1, OR=1, CP=1, YB=2, CU=2)),
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--src', required=True); ap.add_argument('--auto')
    ap.add_argument('--fix'); ap.add_argument('--objects', help='물건 이름이 이미 정해진 표 (obj 열). --auto/--fix 대신'); ap.add_argument('--scheme', choices=SCHEME, required=True)
    ap.add_argument('--out', required=True); ap.add_argument('--objects-out')
    a = ap.parse_args()
    if a.objects:
        rows = list(csv.DictReader(open(a.objects)))
    else:
        fix = {i: o for o, ids in json.load(open(a.fix)).items() if not o.startswith('_') for i in ids}
        rows = list(csv.DictReader(open(a.auto)))
        for r in rows:
            r['obj'] = fix.get(int(r['id']), r['auto']); r['fixed'] = int(int(r['id']) in fix)
    obj = {(r['split'], r['name'], int(r['idx'])): r['obj'] for r in rows}
    if a.objects_out:
        with open(a.objects_out, 'w', newline='') as f:
            keep = ['id', 'split', 'name', 'idx', 'cls', 'auto', 'review', 'fixed', 'obj']
            w = csv.DictWriter(f, fieldnames=keep, extrasaction='ignore'); w.writeheader(); w.writerows(rows)
    names, cmap = SCHEME[a.scheme]
    cnt = collections.Counter()
    for sp in ('train', 'val', 'test'):
        os.makedirs(f'{a.out}/{sp}/labels', exist_ok=True); os.makedirs(f'{a.out}/{sp}/images', exist_ok=True)
        # 사진은 하드링크(실제 파일)로 둔다. 폴더 심볼릭 링크로 두면 ultralytics 가 링크를 따라가
        # 원본 폴더 옆의 labels(옛 3종 라벨)를 읽는다 (12/12 v5b_c4 첫 학습이 이것 때문에 무효)
        for fn in os.listdir(f'{a.src}/{sp}/images'):
            dst = f'{a.out}/{sp}/images/{fn}'
            if not os.path.exists(dst):
                srcf = os.path.realpath(f'{a.src}/{sp}/images/{fn}')
                try: os.link(srcf, dst)
                except OSError: shutil.copy2(srcf, dst)
        for fn in sorted(os.listdir(f'{a.src}/{sp}/labels')):
            n = fn[:-4]; out = []
            for k, l in enumerate(open(f'{a.src}/{sp}/labels/{fn}').read().split('\n')):
                l = l.split()
                if not l: continue
                o = obj[(sp, n, k)]; c = cmap[o]
                out.append(' '.join([str(c)] + l[1:])); cnt[(sp, names[c])] += 1
            open(f'{a.out}/{sp}/labels/{fn}', 'w').write('\n'.join(out) + ('\n' if out else ''))
    with open(f'{a.out}/data.yaml', 'w') as f:
        f.write(f'path: {os.path.abspath(a.out)}\ntrain: train/images\nval: val/images\ntest: test/images\nnames:\n')
        f.writelines(f'  {i}: {n}\n' for i, n in enumerate(names))
    if os.path.exists(f'{a.src}/split.json'):
        os.system(f'cp {a.src}/split.json {a.out}/')
    print(a.scheme, {sp: {n: cnt[(sp, n)] for n in names} for sp in ('train', 'val', 'test')})
    print('물건별', collections.Counter(r['obj'] for r in rows), '고친 것', sum(int(r['fixed']) for r in rows))


if __name__ == '__main__':
    main()
