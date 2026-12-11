#!/usr/bin/env python3
"""Grounding DINO로 손목 카메라 사진의 물체 박스 찾기 (DGX).

  python detect.py --csv src/session_20261207_152839/labels_clean.csv --out det/s1207.json [--ids 1,2,3] [--limit N]
클래스는 CSV의 class 를 그대로 쓰고(세션 안 물체는 모두 같은 종류), 박스만 모델로 찾는다.
"""
import argparse, csv, json, os
import torch
from PIL import Image
from transformers import AutoProcessor, AutoModelForZeroShotObjectDetection

PROMPTS = {
    'paper':   'crumpled paper ball. juice carton box.',
    'plastic': 'plastic bottle. plastic cup.',
    'vinyl':   'snack wrapper bag. transparent plastic bag.',
    'mixed':   'crumpled paper ball. juice carton box. plastic bottle. plastic cup. snack wrapper bag. transparent plastic bag.',
    'background': 'crumpled paper ball. juice carton box. plastic bottle. snack wrapper bag.',
}

ap = argparse.ArgumentParser()
ap.add_argument('--csv', required=True)
ap.add_argument('--out', required=True)
ap.add_argument('--model', default='IDEA-Research/grounding-dino-base')
ap.add_argument('--ids', default='')
ap.add_argument('--limit', type=int, default=0)
ap.add_argument('--cls', default='', help='이 클래스 사진만')
ap.add_argument('--box-th', type=float, default=0.25)
ap.add_argument('--text-th', type=float, default=0.2)
a = ap.parse_args()

root = os.path.dirname(a.csv)
rows = list(csv.DictReader(open(a.csv)))
if a.ids:
    want = set(a.ids.split(','))
    rows = [r for r in rows if r['frame_id'] in want]
if a.cls:
    rows = [r for r in rows if r['class'] == a.cls]
if a.limit:
    rows = rows[:a.limit]

dev = 'cuda'
proc = AutoProcessor.from_pretrained(a.model)
model = AutoModelForZeroShotObjectDetection.from_pretrained(a.model).to(dev).eval()

out = {}
for i, r in enumerate(rows):
    im = Image.open(os.path.join(root, r['file'])).convert('RGB')
    text = PROMPTS[r['class']]
    inp = proc(images=im, text=text, return_tensors='pt').to(dev)
    with torch.no_grad():
        o = model(**inp)
    res = proc.post_process_grounded_object_detection(
        o, inp.input_ids, threshold=a.box_th, text_threshold=a.text_th,
        target_sizes=[im.size[::-1]])[0]
    dets = [{'box': [round(float(v), 1) for v in b], 'score': round(float(s), 3), 'phrase': p}
            for b, s, p in zip(res['boxes'], res['scores'], res['text_labels'] if 'text_labels' in res else res['labels'])]
    out[r['frame_id']] = {'file': r['file'], 'class': r['class'], 'w': im.size[0], 'h': im.size[1], 'dets': dets}
    if i % 50 == 0:
        print(i, len(rows), r['frame_id'], len(dets), flush=True)

os.makedirs(os.path.dirname(a.out) or '.', exist_ok=True)
json.dump(out, open(a.out, 'w'), ensure_ascii=False, indent=1)
print('saved', a.out, len(out))
