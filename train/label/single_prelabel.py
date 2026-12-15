#!/usr/bin/env python3
"""
물건이 하나뿐인 세션(예: 12/12 접은 비닐 사진)에 예비 라벨 붙이기.
모델 예측 마스크를 종류와 상관없이 모두 합쳐 그 물건 하나로 본다 (세션에 그 물건밖에 없으므로).

  python single_prelabel.py --model runs/v5b_base/weights/best.pt --images <사진 폴더> --labels-csv <labels.csv> \
      --obj TV --prefix v1212b --out <출력>

출력 out/
  labels/<prefix>__<번호>.txt   YOLO seg (종류 번호는 3종 기준: paper 0 / vinyl 1 / plastic 2)
  pred.csv                       사진마다 예측 수, 최고 신뢰도, 예측 종류, 마스크 넓이
  sheet_NN.jpg                   검수 시트 (초록 = 예비 마스크, 번호 = frame_id)
"""
import argparse, csv, os
import cv2, numpy as np

CLS3 = dict(PA=0, JC=0, TV=1, OR=1, CP=1, YB=2, CU=2)
NAMES = ['paper', 'vinyl', 'plastic']


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--model', required=True); ap.add_argument('--images', required=True)
    ap.add_argument('--labels-csv', required=True); ap.add_argument('--obj', required=True, choices=CLS3)
    ap.add_argument('--prefix', required=True); ap.add_argument('--out', required=True)
    ap.add_argument('--conf', type=float, default=0.15); ap.add_argument('--min-area', type=int, default=400)
    ap.add_argument('--scene-gap', type=float, help='scene_id 가 하나뿐일 때: 사진 사이 시간이 이 초보다 길면 새 장면으로 (물건을 옮긴 때)')
    a = ap.parse_args()
    os.makedirs(f'{a.out}/labels', exist_ok=True)
    R = list(csv.DictReader(open(a.labels_csv)))
    if a.scene_gap:
        sc, prev = 1, None
        for r in R:
            t = float(r['timestamp'])
            if prev is not None and t - prev > a.scene_gap: sc += 1
            r['scene_id'] = str(sc); prev = t
    from ultralytics import YOLO
    M = YOLO(a.model); rows = []; tiles = []
    for r in R:
        p = os.path.join(a.images, os.path.basename(r['file'])); fid = int(r['frame_id'])
        im = cv2.imread(p); h, w = im.shape[:2]
        res = M.predict(p, imgsz=640, conf=a.conf, retina_masks=True, verbose=False)[0]
        U = np.zeros((h, w), np.uint8); cls, confs = [], []
        if res.masks is not None:
            for c, cf, m in zip(res.boxes.cls.int().tolist(), res.boxes.conf.tolist(), res.masks.data.cpu().numpy()):
                U |= (m > .5).astype(np.uint8); cls.append(NAMES[c]); confs.append(cf)
        cs, _ = cv2.findContours(U, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        polys = [cv2.approxPolyDP(c, 1.5, True).reshape(-1, 2) for c in cs if cv2.contourArea(c) >= a.min_area]
        polys = [q for q in polys if len(q) >= 3]
        name = f'{a.prefix}__{fid:03d}'
        with open(f'{a.out}/labels/{name}.txt', 'w') as f:
            for q in polys:
                f.write(f'{CLS3[a.obj]} ' + ' '.join(f'{x / w:.5f} {y / h:.5f}' for x, y in q) + '\n')
        rows.append(dict(name=name, frame_id=fid, scene=r['scene_id'], pose=r['pose_idx'], m1=r['cmd_m1'], m2=r['cmd_m2'],
                         n_pred=len(cls), n_poly=len(polys), max_conf=round(max(confs), 3) if confs else '',
                         pred_cls='/'.join(cls), area=int(sum(cv2.contourArea(q.reshape(-1, 1, 2)) for q in polys))))
        t = im.copy(); ov = t.copy()
        for q in polys: cv2.fillPoly(ov, [q.reshape(-1, 1, 2)], (0, 255, 0))
        t = cv2.addWeighted(ov, .35, t, .65, 0)
        for q in polys: cv2.polylines(t, [q.reshape(-1, 1, 2)], True, (0, 255, 0), 2)
        t = cv2.resize(t, (320, 240)); cv2.rectangle(t, (0, 0), (320, 20), (0, 0, 0), -1)
        cv2.putText(t, f"#{fid} s{r['scene_id']} {'/'.join(c[:2] for c in cls)} {max(confs) if confs else 0:.2f}", (3, 15), 0, .5, (0, 255, 255), 1)
        tiles.append(t)
    with open(f'{a.out}/pred.csv', 'w', newline='') as f:
        wr = csv.DictWriter(f, fieldnames=list(rows[0])); wr.writeheader(); wr.writerows(rows)
    for s in range(0, len(tiles), 28):
        T = tiles[s:s + 28]; T += [np.zeros_like(T[0])] * (28 - len(T))
        cv2.imwrite(f'{a.out}/sheet_{s // 28 + 1:02d}.jpg', np.vstack([np.hstack(T[k:k + 7]) for k in range(0, 28, 7)]), [cv2.IMWRITE_JPEG_QUALITY, 75])
    print('사진', len(rows), '마스크 있음', sum(1 for r in rows if r['n_poly']), '예측 종류', collections_count(rows))


def collections_count(rows):
    import collections
    return collections.Counter(c for r in rows for c in r['pred_cls'].split('/') if c)


if __name__ == '__main__':
    main()
