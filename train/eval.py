#!/usr/bin/env python3
"""
학습한 모델 평가: 전체 val + 카메라별(상단 / 손목) val, 클래스별 점수
※ 12/06 상단 카메라 계획 때 것 (train.sh 짝, 상자 점수만 봄). 최종 seg 모델 평가는 label/act_eval.py 와 yolo segment val

  python eval.py --model runs/dofbot3/weights/best.pt
  python eval.py --model runs/dofbot3/weights/best.pt --compare runs/y26/weights/best.pt
  python eval.py --model runs/dofbot3/weights/best.pt --final    # test 평가 (마지막에 딱 한 번)

볼 값:
  mAP50-95  박스 위치까지 엄격하게 본 점수. 모델끼리 비교는 이것으로
  P / R     검출한 것 중 맞은 비율 / 실제 물체 중 찾은 비율
  클래스별 R 이 낮은 물체 = 사진을 더 찍어야 할 물체
  혼동 행렬(confusion_matrix.png)에서 종이↔비닐처럼 서로 헷갈리는 짝 확인
test 는 한 번 보고 설정을 고치면 test 역할을 못 하므로, --final 은 잠금 파일을 남겨 다시 못 돌리게 함.
"""
import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def run(model_path, data, split, name, imgsz, device):
    from ultralytics import YOLO
    m = YOLO(model_path)
    r = m.val(data=str(data), split=split, imgsz=imgsz, device=device, plots=True, verbose=False,
              project=str(HERE / 'runs' / 'eval'), name=name, exist_ok=True)
    names = m.names
    rows = [('전체', r.box.mp, r.box.mr, r.box.map50, r.box.map)]
    for i, c in enumerate(r.box.ap_class_index):
        p, rc, ap50, ap = r.box.class_result(i)
        rows.append((names[int(c)], p, rc, ap50, ap))
    return rows, r.save_dir


def show(title, rows):
    print(f'\n[{title}]')
    print(f'  {"":10} {"P":>6} {"R":>6} {"mAP50":>7} {"mAP50-95":>9}')
    for n, p, r, a50, a in rows:
        print(f'  {n:10} {p:6.3f} {r:6.3f} {a50:7.3f} {a:9.3f}')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--model', required=True)
    ap.add_argument('--compare', nargs='*', default=[], help='같이 비교할 다른 모델 .pt')
    ap.add_argument('--data', default=str(HERE / 'dataset'))
    ap.add_argument('--imgsz', type=int, default=960)
    ap.add_argument('--device', default='0', help="GPU 0, 없으면 cpu")
    ap.add_argument('--final', action='store_true', help='test 평가 (한 번만)')
    a = ap.parse_args()
    ds = Path(a.data)

    for mp in [a.model, *a.compare]:
        tag = Path(mp).parent.parent.name or Path(mp).stem
        print(f'\n===== {mp}')
        if a.final:
            lock = ds / f'.test_done_{tag}'
            if lock.exists():
                sys.exit(f'{tag} 는 이미 test 평가를 했음 ({lock}). test 는 한 번만')
            rows, d = run(mp, ds / 'data.yaml', 'test', f'{tag}_test', a.imgsz, a.device)
            show('test', rows)
            lock.write_text('done\n')
            continue
        rows, d = run(mp, ds / 'data.yaml', 'val', f'{tag}_val', a.imgsz, a.device)
        show('val 전체', rows)
        for cam in ('top', 'wrist'):
            y = ds / f'data_val_{cam}.yaml'
            if y.exists():
                show(f'val {cam} 카메라', run(mp, y, 'val', f'{tag}_val_{cam}', a.imgsz, a.device)[0])
        print(f'  그림(혼동 행렬, PR 곡선): {d}')


if __name__ == '__main__':
    main()
