"""보고서 Fig. 3 용: 글자 없는 계획 화면 4장 (로봇 없음). 세운 컵은 고치기 전(새 규칙 끔) / 고친 뒤."""
import json, cv2
import run_wrist_task as R, auto_grasp as ag, box_plan as bp
ag.DETECTOR = R.YoloDetector(R.default_model(), 0.25); ag.NAME_MAP.update(R.TASK1_NAME_MAP)
table = ag.load_table()
ROOT = "/home/pi/choi/dofbot_task2/results/wrist_task/"
_put = cv2.putText
def plan_img(run, k, cls, new_rule, out):
    D = ROOT + run + "/"
    r = [a for a in json.load(open(D + "result.json"))["objects"] if a["round"] == k][0]
    p0 = r["plan"]; img = cv2.imread(D + "try%d_raw.jpg" % k)
    objs = ag.find_objects(img, 0); pt = p0["point"]
    o = min(objs, key=lambda o: (not (o["bbox"][0] <= pt[0] <= o["bbox"][0] + o["bbox"][2] and o["bbox"][1] <= pt[1] <= o["bbox"][1] + o["bbox"][3]), abs(o.get("conf", 0) - r["conf"])))
    o = dict(o, name=cls)
    best = None
    bp.RADIAL_AXIS = 2.0
    for dr in (0.0, ag.FWD_DR):
        ag.VIEW_DR, ag.AVOID_WRIST = dr, None
        tbl = [(y, rr + dr) for y, rr in table] if dr else table
        base = p0["base"] + (pt[0] - 320) / ag.PX_PER_DEG
        p1 = ag.plan_grasp(dict(o), base, tbl, 0.0, True, [])
        if best is None or abs(p1["r"] - p0["r"]) < abs(best[0]["r"] - p0["r"]):
            best = (p1, dr, tbl, base)
    p1, dr, tbl, base = best
    if new_rule:
        bp.RADIAL_AXIS = 0.7; ag.VIEW_DR = dr
        p1 = ag.plan_grasp(dict(o), base, tbl, 0.0, True, [])
    cv2.putText = lambda im, *a, **k: im
    try:
        im = ag.draw_plan(img, o, p1)
    finally:
        cv2.putText = _put
    cv2.imwrite(out, im, [cv2.IMWRITE_JPEG_QUALITY, 92])
    print(out, "r", p1["r"], "wrist", p1["wrist"], "(기록 r", p0["r"], "wrist", p0["wrist"], ")")
plan_img("run_20261213_184026", 1, "paper", False, "/tmp/rbtest/f3_a.jpg")
plan_img("run_20261213_184026", 3, "paper", False, "/tmp/rbtest/f3_b.jpg")
plan_img("run_20261213_193420", 6, "plastic", False, "/tmp/rbtest/f3_c.jpg")
plan_img("run_20261213_193420", 6, "plastic", True, "/tmp/rbtest/f3_d.jpg")
