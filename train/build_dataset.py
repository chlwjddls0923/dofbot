#!/usr/bin/env python3
"""
촬영한 장면 폴더들 → YOLO 학습 데이터셋 (장면 단위로 train / val / test 나누기)

  python build_dataset.py --raw raw --out dataset --dry-run   # 나누는 결과와 장수만 확인
  python build_dataset.py --raw raw --out dataset             # 만들기
  python build_dataset.py --raw raw --out dataset --copy      # 링크 대신 복사 (다른 PC로 옮길 때)

입력 (장면마다 폴더 하나, 상단·손목 카메라를 같은 장면에서 찍은 것):
  raw/scene_0012/
    top.jpg         top.txt            ← 상단 카메라 (1280x960)
    wrist_b045.jpg  wrist_b045.txt     ← 손목 카메라 (640x480), 이름이 wrist 로 시작
    scene.json      {"objects": ["paper", "vinyl"], ...}   (없어도 됨)
  라벨 txt 는 YOLO 형식: 한 줄에 "클래스번호 cx cy w h" (0~1 비율)
  - txt 가 비어 있으면 물체 없는 사진(네거티브)
  - txt 가 없는 사진은 건너뜀. 단 scene.json 의 objects 가 [] (빈 보드)면 네거티브로 넣음

출력:
  dataset/{train,val,test}/{images,labels}/scene_0012__top.jpg ...
  dataset/data.yaml                      ← 학습에 넣는 파일
  dataset/val_top.txt, val_wrist.txt     ← 카메라별 검증 (eval.py)
  dataset/data_val_top.yaml, data_val_wrist.yaml
  dataset/inventory.csv                  ← 사진마다 split, 장면, 카메라, 박스 수

같은 장면의 사진은 거의 같은 내용이라, 사진 단위로 나누면 검증 점수가 부풀려진다.
그래서 장면 단위로 나눈다 (한 장면의 상단·손목 사진은 모두 같은 split).
"""
import argparse
import csv
import json
import os
import random
import shutil
import sys
from collections import Counter, defaultdict
from pathlib import Path

# 클래스 3개. 번호 순서가 라벨 txt 의 클래스 번호. 물체를 정하면 이름만 바꾸면 됨 (--names 로도 가능)
NAMES = ['paper', 'vinyl', 'plastic']
IMG_EXT = ('.jpg', '.jpeg', '.png')


def camera_of(stem):
    s = stem.lower()
    return 'top' if s.startswith('top') else 'wrist' if s.startswith('wrist') else 'other'


def read_label(path, n_cls):
    """YOLO 라벨 읽기 → [(cls, cx, cy, w, h)], 형식이 틀리면 ValueError."""
    boxes = []
    for i, line in enumerate(path.read_text(encoding='utf-8').splitlines(), 1):
        if not line.strip():
            continue
        p = line.split()
        if len(p) != 5:
            raise ValueError(f'{i}번째 줄: 값이 5개가 아님')
        c, *xywh = p
        if not c.isdigit() or int(c) >= n_cls:
            raise ValueError(f'{i}번째 줄: 클래스 번호 {c} (0~{n_cls - 1}만 가능)')
        v = [float(x) for x in xywh]
        if not all(0 <= x <= 1 for x in v) or v[2] <= 0 or v[3] <= 0:
            raise ValueError(f'{i}번째 줄: 좌표가 0~1 밖이거나 크기 0')
        boxes.append((int(c), *v))
    return boxes


def scan(raw, names):
    """장면 폴더들을 읽어 {장면: [사진 정보]}와 문제 목록을 돌려줌."""
    scenes, problems = {}, []
    for d in sorted(p for p in raw.iterdir() if p.is_dir()):
        meta = {}
        if (d / 'scene.json').exists():
            meta = json.loads((d / 'scene.json').read_text(encoding='utf-8'))
        empty_board = meta.get('objects') == []
        items = []
        for img in sorted(p for p in d.iterdir() if p.suffix.lower() in IMG_EXT):
            lbl = img.with_suffix('.txt')
            if lbl.exists():
                try:
                    boxes = read_label(lbl, len(names))
                except ValueError as e:
                    problems.append(f'{img}: {e}')
                    continue
            elif empty_board:
                boxes = []
            else:
                problems.append(f'{img}: 라벨 없음 (건너뜀)')
                continue
            if meta.get('objects'):
                want = {o for o in meta['objects'] if o in names}
                got = {names[b[0]] for b in boxes}
                if got - want:
                    problems.append(f'{img}: scene.json 에 없는 클래스 {sorted(got - want)} 가 라벨에 있음 (확인 필요)')
            items.append({'img': img, 'boxes': boxes, 'camera': camera_of(img.stem)})
        if items:
            scenes[d.name] = items
    return scenes, problems


def classes_in(scenes, keys):
    return {b[0] for k in keys for it in scenes[k] for b in it['boxes']}


def split_scenes(scenes, val, test, seed, n_cls):
    """장면을 섞어 나눔. val·test 에 3클래스가 모두 들어가는 섞기를 찾을 때까지 seed 를 바꿔 시도."""
    keys = sorted(scenes)
    n_val, n_test = max(1, round(len(keys) * val)), max(1, round(len(keys) * test)) if test > 0 else 0
    if n_val + n_test >= len(keys):
        sys.exit(f'장면이 {len(keys)}개뿐이라 나눌 수 없음 (val {n_val} + test {n_test})')
    best = None
    for s in range(seed, seed + 200):
        k = keys[:]
        random.Random(s).shuffle(k)
        sp = {'val': k[:n_val], 'test': k[n_val:n_val + n_test], 'train': k[n_val + n_test:]}
        score = sum(len(classes_in(scenes, sp[x])) for x in ('val', 'test') if sp[x])
        if best is None or score > best[0]:
            best = (score, s, sp)
        if all(len(classes_in(scenes, sp[x])) == n_cls for x in ('val', 'test') if sp[x]):
            break
    return best[1], best[2]


def place(src, dst, copy):
    if dst.exists() or dst.is_symlink():
        dst.unlink()
    if not copy:
        try:
            os.symlink(src.resolve(), dst)
            return
        except OSError:
            pass                                    # 링크가 안 되는 환경이면 복사
    shutil.copy2(src, dst)


def write_yaml(path, root, train, val, test, names):
    lines = [f'path: {root}', f'train: {train}', f'val: {val}']
    if test:
        lines.append(f'test: {test}')
    lines.append('names:')
    lines += [f'  {i}: {n}' for i, n in enumerate(names)]
    path.write_text('\n'.join(lines) + '\n', encoding='utf-8')


def main():
    ap = argparse.ArgumentParser(description='장면 폴더 → YOLO 데이터셋 (장면 단위 split)')
    ap.add_argument('--raw', required=True, help='장면 폴더들이 있는 폴더')
    ap.add_argument('--out', default='dataset')
    ap.add_argument('--names', nargs='+', default=NAMES, help=f'클래스 이름 (기본 {NAMES})')
    ap.add_argument('--val', type=float, default=0.15, help='val 장면 비율')
    ap.add_argument('--test', type=float, default=0.10, help='test 장면 비율 (0이면 test 없음)')
    ap.add_argument('--seed', type=int, default=0)
    ap.add_argument('--copy', action='store_true', help='이미지를 링크 대신 복사')
    ap.add_argument('--dry-run', action='store_true')
    a = ap.parse_args()

    raw, out, names = Path(a.raw), Path(a.out), a.names
    scenes, problems = scan(raw, names)
    for p in problems:
        print('⚠️ ', p)
    if not scenes:
        sys.exit(f'{raw} 에 라벨 있는 장면이 없음')
    seed, sp = split_scenes(scenes, a.val, a.test, a.seed, len(names))

    # 요약표: split × 카메라 사진 수, split × 클래스 박스 수
    print(f'\n장면 {len(scenes)}개, seed {seed}')
    print(f'{"":6} {"장면":>5} {"사진":>5} {"top":>5} {"wrist":>6} {"빈사진":>6}  ' + '  '.join(f'{n:>8}' for n in names))
    for s in ('train', 'val', 'test'):
        its = [it for k in sp[s] for it in scenes[k]]
        cams = Counter(it['camera'] for it in its)
        boxes = Counter(b[0] for it in its for b in it['boxes'])
        neg = sum(1 for it in its if not it['boxes'])
        print(f'{s:6} {len(sp[s]):5} {len(its):5} {cams["top"]:5} {cams["wrist"]:6} {neg:6}  '
              + '  '.join(f'{boxes[i]:8}' for i in range(len(names))))
    for s in ('val', 'test'):
        miss = set(range(len(names))) - classes_in(scenes, sp[s])
        if sp[s] and miss:
            print(f'⚠️  {s} 에 없는 클래스: {[names[i] for i in miss]} (장면을 더 찍거나 --seed 바꾸기)')
    if a.dry_run:
        print('\n--dry-run: 파일은 만들지 않음')
        return

    rows, cam_lists = [], defaultdict(list)
    for s in ('train', 'val', 'test'):
        if not sp[s]:
            continue
        (out / s / 'images').mkdir(parents=True, exist_ok=True)
        (out / s / 'labels').mkdir(parents=True, exist_ok=True)
        for k in sp[s]:
            for it in scenes[k]:
                name = f'{k}__{it["img"].stem}'
                dst = out / s / 'images' / (name + it['img'].suffix.lower())
                place(it['img'], dst, a.copy)
                (out / s / 'labels' / (name + '.txt')).write_text(
                    ''.join(f'{c} {x:.6f} {y:.6f} {w:.6f} {h:.6f}\n' for c, x, y, w, h in it['boxes']),
                    encoding='utf-8')
                if s == 'val':
                    cam_lists[it['camera']].append(f'./val/images/{dst.name}')
                rows.append([s, k, it['camera'], dst.name, len(it['boxes']),
                             ' '.join(names[b[0]] for b in it['boxes'])])

    root = out.resolve()
    write_yaml(out / 'data.yaml', root, 'train/images', 'val/images', 'test/images' if sp['test'] else None, names)
    for cam, lst in cam_lists.items():
        (out / f'val_{cam}.txt').write_text('\n'.join(lst) + '\n', encoding='utf-8')
        write_yaml(out / f'data_val_{cam}.yaml', root, 'train/images', f'val_{cam}.txt', None, names)
    with open(out / 'inventory.csv', 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['split', 'scene', 'camera', 'image', 'n_boxes', 'classes'])
        w.writerows(rows)
    (out / 'split.json').write_text(json.dumps({'seed': seed, 'names': names, **sp}, ensure_ascii=False, indent=1),
                                    encoding='utf-8')
    print(f'\n✅ {out}/data.yaml  (카메라별 검증: {", ".join(f"data_val_{c}.yaml" for c in cam_lists)})')


if __name__ == '__main__':
    main()
