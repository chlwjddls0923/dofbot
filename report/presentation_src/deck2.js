// 피지컬 AI Final 발표 자료 v2 (프롬프트 B 규격). 20쪽, 16:9, 맑은 고딕.
//   npm install pptxgenjs 뒤 NODE_PATH=<그 node_modules> node deck2.js  → final_presentation_v2.raw.pptx (후처리: post2.py)
//   (12/15 pptxgenjs 4.0.1 로 다시 만들어 봄). 데이터: ../evidence/ 의 결과 표·실패 요약, 그림: img/
//   테마 색 넣기(apply_theme.js)는 Claude pptx 스킬의 스크립트라 저장소 밖에 있음. 다른 곳에 있으면 APPLY_THEME=경로, 없으면 테마 색 없이 만들고 알림.
const fs = require('fs');
const path = require('path');
const pptxgen = require('pptxgenjs');
const SKILL = path.resolve(process.env.APPLY_THEME || '/Users/choejeong-in/.claude/skills/synced/48884e38-fa78-4181-8080-92619a9aa0e0_0bea688c-1ab9-470c-a760-036d2957002d/pptx/scripts/apply_theme.js');  // 상대경로는 지금 폴더(cwd) 기준으로 바꿈 (require 는 이 파일 폴더 기준이라)
const applyTheme = fs.existsSync(SKILL) ? require(SKILL).applyTheme
  : async () => console.warn('apply_theme.js 없음 → 테마 색을 넣지 않음 (APPLY_THEME 로 경로 지정):', SKILL);
const IMG = (f) => path.join(__dirname, 'img', f);
const OUT = path.join(__dirname, 'final_presentation_v2.raw.pptx');
const RES = path.join(__dirname, '..', 'evidence', 'raw', 'v5d_c4_rb_results.csv');

const F = '맑은 고딕';
const K = { ink: '1D2329', sub: '4A5560', mute: '6B7A86', line: 'C9D2D8', tint: 'EEF2F4', white: 'FFFFFF', dark: '26343C', light: 'B9C4CC', paper: '2F6DB5', vinyl: '2E9E5B', plastic: 'D9483B', amber: 'D48A00' };
const THEME = { name: 'DOFBOT Sorting', headFontFace: F, bodyFontFace: F,
  colors: { dk1: K.ink, lt1: K.white, dk2: K.dark, lt2: K.tint, accent1: K.paper, accent2: K.vinyl, accent3: K.plastic, accent4: K.amber, accent5: K.mute, accent6: K.light, hlink: K.paper, folHlink: K.mute } };

const pres = new pptxgen();
pres.layout = 'LAYOUT_WIDE';
pres.theme = { headFontFace: F, bodyFontFace: F };
pres.title = '손목 카메라 1대로 찾고, 분류하고, 옮기는 분리수거 로봇';
pres.author = '피지컬 AI 조';

// ───────── 레이아웃(자리표시자) ─────────
const chips = (x, y, s, g) => [K.paper, K.vinyl, K.plastic].map((c, i) => ({ rect: { x: x + i * (s + g), y, w: s, h: s, fill: { color: c } } }));
const TITLE_PH = { name: 'title', type: 'title', x: 1.15, y: 0.32, w: 11.6, h: 0.86, fontFace: F, fontSize: 25, bold: true, color: K.ink, valign: 'middle', align: 'left', margin: 0 };
const CAP_PH = { name: 'caption', type: 'body', x: 0.6, y: 6.62, w: 12.1, h: 0.34, fontFace: F, fontSize: 10.5, color: K.sub, valign: 'top', align: 'left', margin: 0 };
const common = [
  ...chips(0.6, 0.68, 0.12, 0.05),
  { text: { text: '피지컬 AI Final · DOFBOT 분리수거 로봇', options: { x: 0.6, y: 7.06, w: 6, h: 0.28, fontFace: F, fontSize: 10, color: K.mute, margin: 0 } } },
];
const SN = { x: 12.15, y: 7.06, w: 0.6, h: 0.28, fontFace: F, fontSize: 10, color: K.mute, align: 'right' };
const body = (name, x, w, h = 5.15) => ({ placeholder: { options: { name, type: 'body', x, y: 1.38, w, h, fontFace: F, fontSize: 16, color: K.ink, valign: 'top', align: 'left', margin: 0, paraSpaceAfter: 6 }, text: '' } });
pres.defineSlideMaster({ title: 'FULL', background: { color: K.white }, objects: [...common, { placeholder: { options: TITLE_PH, text: '' } }, body('body', 0.6, 12.1), { placeholder: { options: CAP_PH, text: '' } }], slideNumber: SN });
pres.defineSlideMaster({ title: 'LEFT', background: { color: K.white }, objects: [...common, { placeholder: { options: TITLE_PH, text: '' } }, body('body', 0.6, 5.9), { placeholder: { options: CAP_PH, text: '' } }], slideNumber: SN });
pres.defineSlideMaster({ title: 'RIGHT', background: { color: K.white }, objects: [...common, { placeholder: { options: TITLE_PH, text: '' } }, body('body', 7.05, 5.65), { placeholder: { options: CAP_PH, text: '' } }], slideNumber: SN });
pres.defineSlideMaster({ title: 'COVER', background: { color: K.dark }, objects: [
  ...chips(0.8, 0.95, 0.3, 0.1),
  { placeholder: { options: { name: 'title', type: 'title', x: 0.8, y: 1.6, w: 7.3, h: 2.0, fontFace: F, fontSize: 32, bold: true, color: K.white, valign: 'top', align: 'left', margin: 0 }, text: '' } },
  { placeholder: { options: { name: 'subtitle', type: 'body', x: 0.8, y: 3.75, w: 7.3, h: 0.9, fontFace: F, fontSize: 16, color: 'D5DDE2', valign: 'top', align: 'left', margin: 0 }, text: '' } },
  { placeholder: { options: { name: 'team', type: 'body', x: 0.8, y: 5.3, w: 7.3, h: 0.9, fontFace: F, fontSize: 16, color: K.white, valign: 'top', align: 'left', margin: 0 }, text: '' } },
  { placeholder: { options: { name: 'caption', type: 'body', x: 8.55, y: 4.25, w: 4.2, h: 0.7, fontFace: F, fontSize: 10.5, color: K.light, valign: 'top', align: 'left', margin: 0 }, text: '' } },
] });

// ───────── 도우미 ─────────
const sub = (text, o = {}) => {                     // "~x~" 아래 첨자
  const out = [];
  String(text).split(/(~[^~]+~)/).forEach((t) => { if (!t) return; out.push(t[0] === '~' ? { text: t.slice(1, -1), options: { ...o, subscript: true } } : { text: t, options: { ...o } }); });
  return out;
};
const bl = (items, o = {}) => items.map((t, i) => (typeof t === 'string'
  ? { text: t, options: { bullet: { indent: 16 }, breakLine: i < items.length - 1, ...o } }
  : { text: t.t, options: { bullet: t.b === false ? false : { indent: 16 }, breakLine: i < items.length - 1, bold: !!t.bold, color: t.color, fontSize: t.size, ...o } }));
let G = 0;                                          // 그룹 번호(후처리에서 묶음)
const grp = () => `G${++G}`;
function txt(s, text, o) {
  s.addText(typeof text === 'string' ? sub(text) : text, { fontFace: F, fontSize: 14, color: K.ink, margin: 0, valign: 'top', isTextBox: true, ...o });
}
function box(s, g, x, y, w, h, fill, text, o = {}) {
  s.addShape(o.shape || pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, fill: { color: fill }, line: o.line ? { color: o.line, width: 1, dashType: o.dash || 'solid' } : { type: 'none' }, rectRadius: 0.07, objectName: `${g}:box` });
  if (text) s.addText(typeof text === 'string' ? sub(text) : text, { x, y, w, h, fontFace: F, fontSize: o.size || 14, bold: o.bold !== false, color: o.color || K.ink, align: o.align || 'center', valign: 'middle', margin: 3, isTextBox: true, objectName: `${g}:txt` });
}
function line(s, g, x1, y1, x2, y2, o = {}) {
  s.addShape(pres.shapes.LINE, { x: Math.min(x1, x2), y: Math.min(y1, y2), w: Math.max(Math.abs(x2 - x1), 0.001), h: Math.max(Math.abs(y2 - y1), 0.001),
    flipH: x2 < x1, flipV: y2 < y1, line: { color: o.color || K.mute, width: o.width || 1.5, dashType: o.dash || 'solid', endArrowType: o.arrow === false ? undefined : 'triangle' }, objectName: `${g}:line` });
}
function table(s, rows, o) {
  const head = rows[0].map((t) => ({ text: t, options: { bold: true, fill: { color: K.dark }, color: K.white, align: 'center' } }));
  const bodyRows = rows.slice(1).map((r) => r.map((c) => (typeof c === 'object' ? c : { text: String(c) })));
  s.addTable([head, ...bodyRows], { fontFace: F, fontSize: 12, color: K.ink, valign: 'middle', border: { type: 'solid', pt: 0.75, color: K.line }, margin: [3, 6, 3, 6], ...o });
}
const B = (t) => ({ text: t, options: { bold: true } });
const C = (t) => ({ text: t, options: { align: 'center' } });
function chartOpt(extra) {
  return {
    catAxisLabelColor: K.sub, valAxisLabelColor: K.sub, catAxisLabelFontSize: 12, valAxisLabelFontSize: 11,
    catAxisLabelFontFace: F, valAxisLabelFontFace: F, dataLabelFontFace: F, legendFontFace: F, titleFontFace: F,
    dataLabelFontSize: 11, dataLabelColor: K.ink, legendFontSize: 12, legendColor: K.sub, titleFontSize: 12, titleColor: K.ink,
    valGridLine: { color: 'E3E7EA', size: 0.75 }, catGridLine: { style: 'none' }, catAxisLineColor: K.line, valAxisLineShow: false, ...extra,
  };
}
function cap(s, text) { s.addText(text, { placeholder: 'caption' }); }
function capAt(s, text, x, y, w) { txt(s, text, { x, y, w, h: 0.32, fontSize: 10.5, color: K.sub }); }
let n = 0;
function slide(layout, title, notes, section) {
  const s = pres.addSlide({ masterName: layout, sectionTitle: section });
  n += 1;
  s.addText(title, { placeholder: 'title' });
  s.addNotes(notes);
  return s;
}

// ═══ 1. 표지 ═══
pres.addSection({ title: '도입' });
{
  const s = slide('COVER', '손목 카메라 1대로 찾고, 분류하고, 옮기는 분리수거 로봇',
    '손목 카메라 하나와 Raspberry Pi 5만으로 작업판 위 쓰레기를 찾아 종이·비닐·플라스틱 색종이로 옮기는 DOFBOT 시스템입니다. 검출은 미세조정한 YOLO11n-seg, 처음 보는 물건의 재질은 Claude가 판단합니다. [근거: config.md]', '도입');
  s.addText('DOFBOT 6축 팔 · Raspberry Pi 5 · YOLO11n-seg 미세조정 · Claude 재질 판단', { placeholder: 'subtitle' });
  s.addText([{ text: '(조 번호) 조원 이름', options: { bold: true, breakLine: true } }, { text: '피지컬 AI Final Project · 2026. 12. 14.', options: { color: K.light } }], { placeholder: 'team' });
  s.addImage({ path: IMG('f3_a.jpg'), x: 8.55, y: 1.6, w: 3.2, h: 2.4 });
  s.addText('그림 1. 손목 카메라 화면 위의 잡기 계획(초록: 윤곽, 빨강: 잡는 점, 파랑: 두 손가락)', { placeholder: 'caption' });
}

// ═══ 2. 문제와 제약 ═══
{
  const s = slide('RIGHT', '과제: 23 cm 호 안의 쓰레기를 찾아 세 색종이로 분리',
    '공지의 실험장과 Test 구성입니다. 정확도는 k/N이고, 줍고 맞는 색종이로 옮겨 그리퍼를 놓아야 성공입니다. 팀 내부의 Task 1-1, 1-2, 2는 각각 Test1 [1], Test1 [2], Test2에 해당합니다. [근거: N1, N2, N3, 공지 PDF]', '도입');
  const g = grp(); const cx = 3.45, cy = 5.05, R = 2.15;
  s.addShape(pres.shapes.PIE, { x: cx - R, y: cy - R, w: 2 * R, h: 2 * R, angleRange: [180, 360], fill: { color: K.tint }, line: { color: K.mute, width: 1, dashType: 'dash' }, objectName: `${g}:area` });
  s.addShape(pres.shapes.OVAL, { x: cx - 0.33, y: cy - 0.33, w: 0.66, h: 0.66, fill: { color: K.dark }, line: { type: 'none' }, objectName: `${g}:robot` });
  txt(s, 'DOFBOT', { x: cx - 0.6, y: cy + 0.38, w: 1.2, h: 0.3, fontSize: 12, bold: true, align: 'center', objectName: `${g}:rl` });
  [[137, K.paper, '종이'], [88, K.plastic, '플라스틱'], [43, K.vinyl, '비닐']].forEach(([deg, c, lab]) => {
    const a = deg * Math.PI / 180, x = cx + (R + 0.35) * Math.cos(a), y = cy - (R + 0.35) * Math.sin(a);
    s.addShape(pres.shapes.RECTANGLE, { x: x - 0.22, y: y - 0.22, w: 0.44, h: 0.44, fill: { color: c }, line: { type: 'none' }, objectName: `${g}:sq` });
    txt(s, lab, { x: x - 0.75, y: y - 0.62, w: 1.5, h: 0.32, fontSize: 13, bold: true, align: 'center', objectName: `${g}:sl` });
  });
  line(s, g, cx, cy, cx + R * 0.94, cy - R * 0.34, { arrow: true, color: K.sub, width: 1.25 });
  txt(s, '반지름 23 cm', { x: cx + 0.6, y: cy - 0.18, w: 1.6, h: 0.3, fontSize: 12, color: K.sub, objectName: `${g}:rad` });
  capAt(s, '그림 2. 실험장: 반지름 23 cm 호 안 무작위 배치, 색종이 3장[3]', 0.6, 5.85, 6.2);
  table(s, [['공지 Test', '물체 set', '점수', '팀 내부 이름'],
    [B('Test1 [1]'), '우리 조 small set(종류별 1개)', C('기본'), 'Task 1-1'],
    [B('Test1 [2]'), '우리 조 set(종류별 2개)', C('가산점'), 'Task 1-2'],
    [B('Test2 [1]'), '다른 조 small set(당일 무작위)', C('기본'), 'Task 2'],
    [B('Test2 [2]'), '다른 조 set(종류별 2개)', C('가산점'), 'Task 2']],
    { x: 7.05, y: 1.38, w: 5.65, colW: [1.25, 2.55, 0.85, 1.0], fontSize: 12, rowH: 0.42 });
  txt(s, '표 1. 공지의 Test 구성과 팀 내부 이름 대응', { x: 7.05, y: 3.6, w: 5.65, h: 0.3, fontSize: 10.5, color: K.sub });
  s.addText(bl(['정확도 k/N: 줍고, 맞는 색종이로 옮겨, 그리퍼를 놓아야 성공', '완료 시간: 시작부터 모두 옮길 때까지, Timeout 약 6분(공지)', '제약: 손목 카메라 1대(640×480), 힘·전류 센서 없음, Raspberry Pi 5 CPU[1][2]']),
    { x: 7.05, y: 4.05, w: 5.65, h: 2.4, fontFace: F, fontSize: 15, color: K.ink, valign: 'top', margin: 0, paraSpaceAfter: 6, isTextBox: true });
  cap(s, '공지: DofBot_분리수거_Task.pdf 및 변경 공지. 공지에 없는 시간 조건은 쓰지 않음');
}

// ═══ 3. 기여와 핵심 수치 ═══
{
  const s = slide('LEFT', '기여: 윤곽 잡기 계획·강건한 인식·센서 없는 판단·LLM 분담',
    '기여는 네 가지입니다. 상자 대신 윤곽으로 라벨링해 잡을 자리와 방향을 계산했고, 사진 변형 증강으로 처음 보는 조명에서도 인식을 유지했고, 관절각과 그리퍼 각도만으로 닿음과 쥠을 판단했고, YOLO가 확신하지 못한 물체만 Claude에 물었습니다. 오른쪽 수치는 모두 연습 실행이나 오프라인 측정입니다. [근거: N23, N25, runs.csv 19:40·20:46, N67, N31]', '도입');
  s.addText(bl([
    { t: '1. 윤곽 라벨 → 잡기 계획', bold: true, b: false }, { t: '상자 대신 SAM 2.1 윤곽 라벨, 윤곽에서 긴 변·폭·잡을 자리 계산', b: false, color: K.sub, size: 15 },
    { t: '2. 조명 변화에 강한 인식', bold: true, b: false }, { t: '사진 변형 증강을 같은 test에서 비교 검증(학습에 없던 변화 포함)', b: false, color: K.sub, size: 15 },
    { t: '3. 힘 센서 없는 접촉 판단', bold: true, b: false }, { t: '관절각으로 계산한 높이 차와 그리퍼 각도 변화로 닿음·쥠 판단', b: false, color: K.sub, size: 15 },
    { t: '4. 확신도 기반 LLM 분담', bold: true, b: false }, { t: 'YOLO 확신도 0.93 미만만 Claude에 재질 질문, 답은 학습 데이터로 축적', b: false, color: K.sub, size: 15 },
  ]), { placeholder: 'body' });
  table(s, [['수치', '의미(조건, n)'],
    [{ text: '3/3', options: { fontSize: 24, bold: true, color: K.dark, align: 'center' } }, '처음 보는 종이팩 첫 시도 성공(윤곽 기반 계획, n=1 실행)'],
    [{ text: '77→96%', options: { fontSize: 24, bold: true, color: K.dark, align: 'center' } }, '학습에 없던 변화 21조건 정답률, 증강 없음 → 증강(test 235장)'],
    [{ text: '72→84', options: { fontSize: 24, bold: true, color: K.vinyl, align: 'center' } }, '처음 보는 물건 포함 86장 정답, YOLO만 → 0.93 미만만 Claude(호출 44번)'],
    [{ text: '6/6 · 116 s', options: { fontSize: 22, bold: true, color: K.dark, align: 'center' } }, 'Test1 [2] 연습 최고 기록(n=1 실행, 12/13 17:39)']],
    { x: 6.9, y: 1.38, w: 5.8, colW: [2.3, 3.5], fontSize: 13, rowH: 1.05 });
  cap(s, '표 2. 핵심 수치. 모두 연습 실행·오프라인 측정이며 공식 시험(12/14) 전의 값');
}

// ═══ 4. 시스템 구성 ═══
pres.addSection({ title: '방법' });
{
  const s = slide('FULL', '검출은 미세조정 모델, 재질 판단은 LLM, 잡기는 실측 기반 규칙이 담당',
    '처리 단계와 모듈별 AI 유형입니다. 모든 계산은 Raspberry Pi CPU에서 하고, Test2에서 YOLO가 확신하지 못한 물체의 사진만 외부 API로 보냅니다. 공지 기준으로는 fine-tuning과 LLM을 섞은 [4] 혼합입니다. 코드는 파이썬 16개 파일 약 5,650줄입니다. [근거: config.md, N54, N80]', '방법');
  const g = grp();
  const X = [0.6, 2.25, 3.9, 5.55], Y1 = 1.85, Y2 = 3.6, BW = 1.45, BH = 1.0;
  const st1 = ['1 둘러보기\nㄹ 모양 14칸', '2 가운데 맞추기\n1번 관절', '3 분류\nYOLO 종류', '4 잡기 계획\n윤곽 → 판 위'];
  const st2 = ['5 잡기\n닿음·걸림 감지', '6 확인\n각도·사진', '7 놓기\n색종이'];
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 0.45, y: 1.45, w: 6.7, h: 3.45, fill: { color: 'F6F8F9' }, line: { color: K.line, width: 1 }, rectRadius: 0.06, objectName: `${g}:bg` });
  txt(s, 'Raspberry Pi 5 CPU', { x: 0.6, y: 1.5, w: 3, h: 0.3, fontSize: 11, bold: true, color: K.sub, objectName: `${g}:bgl` });
  st1.forEach((t, i) => box(s, g, X[i], Y1, BW, BH, K.white, t, { line: K.mute, size: 12 }));
  for (let i = 0; i < 3; i++) line(s, g, X[i] + BW, Y1 + BH / 2, X[i + 1], Y1 + BH / 2);
  [3, 2, 1].forEach((xi, j) => box(s, g, X[xi], Y2, BW, BH, K.white, st2[j], { line: K.mute, size: 12 }));
  line(s, g, X[3] + BW / 2, Y1 + BH, X[3] + BW / 2, Y2);
  line(s, g, X[3], Y2 + BH / 2, X[2] + BW, Y2 + BH / 2); line(s, g, X[2], Y2 + BH / 2, X[1] + BW, Y2 + BH / 2);
  line(s, g, X[1], Y2 + BH / 2, X[0] + BW / 2, Y2 + BH / 2, { arrow: false }); line(s, g, X[0] + BW / 2, Y2 + BH / 2, X[0] + BW / 2, Y1 + BH);
  box(s, g, X[2] - 0.05, 5.15, BW + 0.1, 0.75, K.white, 'Claude API\n(Test2, 0.93 미만)', { line: K.dark, dash: 'dash', size: 12 });
  line(s, g, X[2] + 0.45, Y1 + BH, X[2] + 0.45, 5.15, { dash: 'dash', color: K.dark });
  line(s, g, X[2] + 1.0, 5.15, X[2] + 1.0, Y1 + BH, { dash: 'dash', color: K.dark });
  capAt(s, '그림 3. 처리 단계와 실행 위치(점선: Test2의 외부 API 호출)', 0.6, 6.05, 6.5);
  table(s, [['모듈', '방법', '공지 유형', '쪽'],
    ['물체 검출·윤곽', 'YOLO11n-seg 미세조정', C('[2]'), C('6–8')],
    ['재질 판단(Test2)', 'Claude Opus 5.5', C('[3]'), C('12–13')],
    ['거리·자세', '실측 카메라 모델', C('규칙'), C('9')],
    ['잡기 계획', '윤곽 기하', C('규칙'), C('10')],
    ['접근·닿음·쥠', '역기구학 + 관절각', C('규칙'), C('9, 11')]],
    { x: 7.5, y: 1.45, w: 5.2, colW: [1.7, 1.95, 0.85, 0.7], fontSize: 12, rowH: 0.5 });
  txt(s, '표 3. 모듈별 방법과 공지 case 대응(전체는 [4] 혼합)', { x: 7.5, y: 4.55, w: 5.2, h: 0.3, fontSize: 10.5, color: K.sub });
  cap(s, '코드: 파이썬 16개 파일 약 5,650줄[4]. 외부로 나가는 데이터는 Test2의 물체 사진 1장뿐');
}

// ═══ 5. 설계 결정 ═══
{
  const s = slide('FULL', '설계 결정: 고정 상단 카메라 없이 손목 카메라 1대만 사용',
    '다른 조 대부분은 상단 고정 카메라와 손목 카메라 두 대를 썼고 카메라 추가는 허용되었습니다. 우리 조는 12월 7일 손목 카메라 하나로 정했습니다. 표의 비교 수치는 결정 뒤 측정으로 정리한 것입니다. 대가는 둘러보기 시간, 몸통 앞 사각지대, 높이를 모르는 문제였고 19쪽에서 다룹니다. [근거: N40, N41, N42, N4, N32, N75, 사용자 12-07 23:56]', '방법');
  table(s, [['항목', '손목 카메라 1대(채택)', '상단 고정 + 손목 2대(대안)'],
    [B('물체 해상도'), '41–51 px/cm(물체 거리 15–28 cm)', '상단 1280×960: 약 23 px/cm'],
    [B('좌표 보정'), '손목 기준 카메라 모델 1개, 거리 표와 차이 0.02 cm 이하', '사진마다 색종이로 다시 맞춤(12/06 시도) + 두 카메라 사이 변환'],
    [B('학습 데이터'), '한 시점, 라벨한 3,791장 모두 실제 모델에 사용', '시점 2개로 라벨 작업 분산'],
    [B('연산(Pi CPU)'), '모델 1개, 검출 1장 0.14 s', '모델·영상 2개'],
    [{ text: '대가', options: { bold: true, color: K.plastic } }, '둘러보기 14칸 약 9 s, 몸통 앞 약 15 cm 사각지대, 사진 1장으로 높이 모름', '상단에서 전체 배치를 한 번에 봄']],
    { x: 0.6, y: 1.45, w: 12.1, colW: [1.9, 5.3, 4.9], fontSize: 14, rowH: 0.72 });
  txt(s, sub('결정: 12/07 조 결정. 다른 조 대부분은 2대 사용, 카메라 추가는 허용. 사각지대·높이 문제의 대응은 19쪽'), { x: 0.6, y: 6.05, w: 12.1, h: 0.4, fontSize: 14, color: K.sub });
  cap(s, '표 4. 카메라 구성 대안 비교(상단 카메라 값은 12/05~06 시도 기록, 손목 카메라 값은 코드의 카메라 모델로 계산)');
}

// ═══ 6. 데이터 ═══
pres.addSection({ title: '인식' });
{
  const s = slide('LEFT', '평가와 같은 판에서 직접 촬영해 사진 3,791장·윤곽 6,000개 확보',
    '학습 데이터는 평가와 같은 우드락 판에서 로봇 손목 카메라로 직접 찍었습니다. 시뮬레이션이나 원격 조종 데이터는 쓰지 않았습니다. labelImg의 축 정렬 상자로는 방향을 담을 수 없어 X-AnyLabeling의 SAM 2.1로 윤곽을 땄습니다. [근거: N4~N8, config.md 데이터]', '인식');
  s.addText(bl([
    '획득: 관찰 자세 자동 순회 촬영 + 영상 프레임 추출(시뮬레이션·원격 조종 없음)',
    '라벨링: labelImg[5] 축 정렬 상자는 방향을 못 담음 → X-AnyLabeling[6]의 SAM 2.1 (Base)[7]로 윤곽',
    '손 다각형 200장으로 첫 모델 → 모델 예비 라벨 + 사람 검수',
    'format: 640×480 JPG + YOLO segmentation txt(줄마다 종류 번호와 0–1 정규화 다각형 좌표)',
    '물건 7종: 종이 2·비닐 2·플라스틱 2 + 초코파이 포장(other, 실행 때 비닐로 처리)',
  ], { fontSize: 15 }), { placeholder: 'body' });
  table(s, [['split', '사진', 'paper', 'vinyl', 'plastic', 'other', '물체 합'],
    [B('train'), C('2,919'), C('1,346'), C('1,403'), C('1,048'), C('842'), C('4,639')],
    [B('val'), C('499'), C('216'), C('214'), C('226'), C('108'), C('764')],
    [B('test'), C('373'), C('166'), C('190'), C('137'), C('104'), C('597')],
    [B('합'), B('3,791'), B('1,728'), B('1,807'), B('1,411'), B('1,054'), B('6,000')]],
    { x: 6.9, y: 1.38, w: 5.8, colW: [0.8, 0.85, 0.83, 0.83, 0.83, 0.83, 0.83], fontSize: 12, rowH: 0.4 });
  txt(s, '표 5. split별·종류별 사진 수와 물체 수(v5d)', { x: 6.9, y: 3.48, w: 5.8, h: 0.3, fontSize: 10.5, color: K.sub });
  s.addImage({ path: IMG('label_strip.jpg'), x: 6.9, y: 3.95, w: 5.8, h: 1.27 });
  txt(s, '그림 4. 라벨 예시(초록: 윤곽 다각형, 노랑: 축 정렬 상자, 파랑: 회전 사각형)', { x: 6.9, y: 5.3, w: 5.8, h: 0.55, fontSize: 10.5, color: K.sub });
  cap(s, '데이터 획득·라벨링·format·양: 공지 [1][2] 항목');
}

// ═══ 7. 모델과 fine-tuning ═══
{
  const s = slide('FULL', 'COCO 사전학습 YOLO11n-seg 전체를 네 단계로 미세조정',
    '사전학습 모델은 COCO로 학습된 YOLO11n-seg입니다. 층을 고정하지 않고 전체를 학습했고 분류 헤드를 4종류로 바꿨습니다. 각 단계는 앞 단계의 최고 가중치에서 시작했습니다. optimizer는 auto 설정이 AdamW, 학습률 0.00125를 골랐습니다. [근거: N9~N19, raw/v5d_c4_rb_args_excerpt.txt]', '인식');
  const g = grp();
  const st = [['1단계', 'SAM 자동 윤곽'], ['2단계', '손 다각형 200장\nval mask mAP 0.972'], ['3단계', '수작업 199 + 예비 839장'], ['4단계(최종)', '3,791장 + 사진 변형 증강']];
  st.forEach((t, i) => {
    const x = 0.6 + i * 3.08;
    box(s, g, x, 1.4, 2.8, 0.95, i === 3 ? K.dark : K.tint, [{ text: t[0] + '\n', options: { fontSize: 11, color: i === 3 ? K.light : K.mute } }, { text: t[1], options: { fontSize: 13, color: i === 3 ? K.white : K.ink } }], { size: 13 });
    if (i < 3) line(s, g, x + 2.82, 1.875, x + 3.06, 1.875);
  });
  table(s, [['항목', '최종 단계 설정'],
    [B('사전학습 모델'), 'YOLO11n-seg(COCO[9])[8], 상자 + 윤곽'],
    [B('학습 범위'), '전체 가중치(freeze 없음), 분류 헤드 4종류'],
    [B('입력 / batch'), '640 / 16'],
    [B('epoch'), '150(patience 50), 149에서 종료, 99 epoch 선택'],
    [B('optimizer'), 'AdamW, lr 0.00125, momentum 0.9, wd 0.0005'],
    [B('학습률 일정'), '워밍업 3 epoch 뒤 선형 감소(최종 1%)'],
    [B('증강'), '기본(HSV·회전·크기·mosaic) + 사진 변형[10]'],
    [B('장치 / 시간'), 'DGX GPU 1개 / 77.5분']],
    { x: 0.6, y: 2.55, w: 6.5, colW: [1.7, 4.8], fontSize: 12, rowH: 0.37, margin: [2, 6, 2, 6] });
  txt(s, '표 6. 최종 단계 hyper-parameter(args.yaml, 학습 기록)', { x: 0.6, y: 6.2, w: 6.5, h: 0.3, fontSize: 10.5, color: K.sub });
  const rows = fs.readFileSync(RES, 'utf8').trim().split('\n'); const hd = rows[0].split(',').map((x) => x.trim());
  const ib = hd.indexOf('metrics/mAP50-95(B)'), im = hd.indexOf('metrics/mAP50-95(M)'), ie = hd.indexOf('epoch');
  const lab = [], vb = [], vm = [];
  rows.slice(1).forEach((r) => { const c = r.split(','); lab.push(String(parseInt(c[ie], 10))); vb.push(+(+c[ib]).toFixed(4)); vm.push(+(+c[im]).toFixed(4)); });
  s.addChart(pres.charts.LINE, [{ name: '상자(box)', labels: lab, values: vb }, { name: '윤곽(mask)', labels: lab, values: vm }], chartOpt({
    x: 7.35, y: 2.6, w: 5.4, h: 3.55, chartColors: [K.dark, K.amber], lineSize: 1.5, lineDataSymbol: 'none', valAxisMinVal: 0.82, valAxisMaxVal: 0.96, valAxisMajorUnit: 0.02,
    valAxisLabelFormatCode: '0.00', catAxisLabelFrequency: 25, showLegend: true, legendPos: 't', showTitle: false, catAxisTitle: 'epoch', showCatAxisTitle: true, catAxisTitleFontSize: 11, catAxisTitleColor: K.sub, catAxisTitleFontFace: F,
  }));
  txt(s, '그림 5. 검증 499장 mAP50-95 변화(99 epoch: 0.943 / 0.944)', { x: 7.35, y: 6.2, w: 5.4, h: 0.3, fontSize: 10.5, color: K.sub });
  cap(s, '파이 배포: NCNN[11] 480×640, 모델 11.5 MB, 추론 0.11 s(PyTorch 0.8 s), 학습 서버와 상자 58개 일치');
}

// ═══ 8. 인식 성능 ═══
{
  const s = slide('FULL', '사진 변형 증강으로 처음 보는 조명 변화에서도 정답률 96% 유지',
    '증강 없이 학습한 모델과 비교한 결과입니다. test 세트의 평가 환경 사진 235장에 33가지 조건을 주었고, 21가지는 학습 증강에 없던 변화입니다. 모델을 고른 뒤 한 번만 평가했습니다. 원본 사진에서는 두 모델이 같습니다. [근거: N20~N27]', '인식');
  const L = ['원본', '같은 종류 12조건', '처음 보는 변화 21조건', '가장 어려운 조건'];
  s.addChart(pres.charts.BAR, [{ name: '증강 없음', labels: L, values: [98.0, 90.6, 77.1, 28.7] }, { name: '증강(최종)', labels: L, values: [98.0, 97.4, 96.2, 87.3] }], chartOpt({
    x: 0.5, y: 1.4, w: 7.2, h: 4.75, barDir: 'col', barGrouping: 'clustered', chartColors: [K.light, K.dark], showValue: true, dataLabelPosition: 'outEnd', dataLabelFormatCode: '0.0',
    valAxisMinVal: 0, valAxisMaxVal: 100, valAxisMajorUnit: 20, showLegend: true, legendPos: 't', barGapWidthPct: 60, valAxisTitle: '물체 단위 정답률(%)', showValAxisTitle: true, valAxisTitleFontSize: 11, valAxisTitleColor: K.sub, valAxisTitleFontFace: F,
  }));
  txt(s, '그림 6. 조건별 정답률(test 평가 환경 235장, 물체 307개, 조건마다 n=307)', { x: 0.6, y: 6.2, w: 7.1, h: 0.3, fontSize: 10.5, color: K.sub });
  table(s, [['지표', '값'],
    ['val 499장 mAP50-95(box / mask)', C('0.943 / 0.944')],
    ['test 373장 mAP50-95', C('0.929 / 0.930')],
    ['test 물체 단위 정답', C('474 / 493(96.1%)')],
    ['33조건 합계: 증강 없음 → 증강', C('82.0% → 96.6%')],
    [{ text: '가장 낮은 물건: 흰 컵', options: { color: K.plastic } }, { text: '45 / 52(86.5%)', options: { align: 'center', color: K.plastic } }]],
    { x: 8.0, y: 1.45, w: 4.7, colW: [2.9, 1.8], fontSize: 12, rowH: 0.52 });
  txt(s, '표 7. 인식 지표(mAP: 평균 정밀도 평균, IoU 0.5~0.95)', { x: 8.0, y: 4.65, w: 4.7, h: 0.3, fontSize: 10.5, color: K.sub });
  cap(s, '같은 종류: 학습 증강과 같은 종류의 변화(원본 포함). 처음 보는 변화: 학습 범위 밖 조명색, 감마, 채도, 빛 얼룩, 절반 해상도, 겹친 변화');
}

// ═══ 9. 카메라 모델·거리·IK ═══
pres.addSection({ title: '잡기' });
{
  const s = slide('RIGHT', '거리는 판에 닿은 가장자리로, 관절은 평면 역기구학으로 계산',
    '관찰 자세 카메라는 판 위 26.5 cm에서 41도 기울어 봅니다. 손끝을 내린 일곱 자리의 표시로 카메라 모델을 맞췄습니다. 높이 h인 점은 D·h/(H−h)만큼 멀리 계산되므로 거리 기준은 판에 닿은 가장자리입니다. 역기구학의 기준값은 11월 27~30일 Claude Code로 관절을 조금씩 움직이며 실측한 잡기 기록에서 나왔습니다. [근거: N36~N47, timeline.md 11-27~30]', '잡기');
  const g = grp();
  const bx = 0.75, by = 4.65, camX = 1.05, camY = 1.65, objX = 3.6, objW = 0.75, objH = 1.0, far = 6.2;
  line(s, g, bx, by, 6.5, by, { arrow: false, color: K.ink, width: 2 });
  s.addShape(pres.shapes.OVAL, { x: camX - 0.1, y: camY - 0.1, w: 0.2, h: 0.2, fill: { color: K.ink }, line: { type: 'none' }, objectName: `${g}:cam` });
  txt(s, '카메라', { x: camX + 0.15, y: camY - 0.35, w: 1.2, h: 0.3, fontSize: 12, bold: true, objectName: `${g}:caml` });
  line(s, g, camX, camY, camX, by, { arrow: false, dash: 'dash', color: K.mute, width: 1 });
  txt(s, sub('H'), { x: camX - 0.4, y: (camY + by) / 2 - 0.15, w: 0.3, h: 0.3, fontSize: 13, objectName: `${g}:H` });
  s.addShape(pres.shapes.RECTANGLE, { x: objX, y: by - objH, w: objW, h: objH, fill: { color: 'D9D9D9' }, line: { color: K.ink, width: 1 }, objectName: `${g}:obj` });
  txt(s, '물체', { x: objX, y: by - objH / 2 - 0.15, w: objW, h: 0.3, fontSize: 12, align: 'center', objectName: `${g}:objl` });
  line(s, g, camX, camY, far, by, { arrow: false, color: K.ink, width: 1.5 });
  line(s, g, camX, camY, objX, by, { arrow: false, dash: 'dash', color: K.ink, width: 1.25 });
  txt(s, 'h', { x: objX + objW + 0.06, y: by - objH / 2 - 0.15, w: 0.3, h: 0.3, fontSize: 13, objectName: `${g}:h` });
  line(s, g, camX, by + 0.32, objX + objW, by + 0.32, { arrow: false, color: K.sub, width: 1 });
  txt(s, 'D', { x: (camX + objX) / 2, y: by + 0.36, w: 0.4, h: 0.3, fontSize: 13, objectName: `${g}:D` });
  line(s, g, objX + objW, by + 0.32, far, by + 0.32, { arrow: false, color: K.plastic, width: 1.5 });
  txt(s, 'Δ', { x: (objX + objW + far) / 2 - 0.1, y: by + 0.36, w: 0.4, h: 0.3, fontSize: 13, color: K.plastic, bold: true, objectName: `${g}:dl` });
  txt(s, '판에 닿은 점(정확)', { x: objX - 1.6, y: by + 0.75, w: 1.9, h: 0.3, fontSize: 11, color: K.sub, objectName: `${g}:t1` });
  txt(s, '계산되는 위치', { x: far - 1.0, y: by + 0.75, w: 1.6, h: 0.3, fontSize: 11, color: K.plastic, objectName: `${g}:t2` });
  capAt(s, '그림 7. 높이에 의한 거리 오차: Δ = D·h / (H − h), 예: D 20, h 5.3, H 26.5 cm → 5.0 cm', 0.6, 5.85, 6.2);
  s.addText(bl([
    '관찰 자세: 판 위 26.5 cm, 수직에서 41°, 보이는 거리 15.3–28.7 cm, 초점 1,604 px',
    '보정: 손끝을 내린 7곳(15–27 cm) 표시를 화면에서 읽어 맞춤, 차이 0.02 cm 이하',
    '역기구학: 평면 3링크(H₀ 10.75, L₂ = L₃ 8.285, L₄ 17.375 cm), 그리퍼 방향 φ 90–230°를 훑어 관절 범위 안의 해 선택',
    '기준값: 11/27–30 Claude Code로 관절을 조금씩 움직이며 실측(USB 12.5 cm·상자 15.0 cm 성공, 1° ≈ 17 px) → 12/05 코드화 → 12/13 자로 재보정',
  ], { fontSize: 14 }), { placeholder: 'body' });
  cap(s, '손목 위치 (r_w, z_w) = (r − L₄ sin φ, z − L₄ cos φ − H₀), 팔꿈치 cos q = (r_w² + z_w² − L₂² − L₃²) / (2 L₂ L₃)');
}

// ═══ 10. 잡기 계획 ═══
{
  const s = slide('RIGHT', '짧은 쪽을 가로질러 닫고 긴 쪽 가운데를 잡아 종이팩 3/3 첫 시도 성공',
    '긴 변 방향을 윤곽의 변에서 찾고 그 직각으로 손목을 돌립니다. 처음 보는 종이팩 세 개를 가로, 세로, 45도로 놓은 실행에서 모두 첫 시도에 잡았습니다. 세운 컵은 높이 때문에 먼 쪽을 잡았고, 로봇 쪽 가장자리 기준으로 고친 뒤 세운 요구르트병을 첫 시도에 옮겼습니다. 세운 컵 자체는 아직 로봇으로 시험하지 않았습니다. [근거: runs.csv 19:40, N76, N77, N51]', '잡기');
  const W = 3.0, H = 2.25;
  [['f3_a.jpg', 0.6, 1.38], ['f3_b.jpg', 3.75, 1.38], ['f3_c.jpg', 0.6, 3.85], ['f3_d.jpg', 3.75, 3.85]].forEach(([f, x, y]) => s.addImage({ path: IMG(f), x, y, w: W, h: H }));
  txt(s, '(a) 비스듬한 종이팩  (b) 가로 종이팩', { x: 0.6, y: 3.65, w: 6.2, h: 0.22, fontSize: 10.5, color: K.sub });
  txt(s, '(c) 세운 컵: 고치기 전  (d) 고친 계획', { x: 0.6, y: 6.12, w: 6.2, h: 0.22, fontSize: 10.5, color: K.sub });
  s.addText(bl([
    '긴 변: 윤곽 변을 판 위 방향으로 바꿔 길이 가중 최빈 방향, 화면 테두리 변 제외',
    '손목 = (90 + θ) mod 180, 짧은 쪽은 로봇 쪽 가장자리 + 반폭',
    '구긴 종이·비닐: 윤곽 가운데를 좌우로 닫음 / 세운 병(바닥 폭 ≤ 5.2 cm): 옆에서 목',
    { t: '종이팩 3/3 첫 시도(n=1 실행, 96 s)', bold: true },
    { t: '세운 컵: 저장 사진 37장 재계산, 놓친 8장 0.7–3.4 cm 가까워짐 / 세운 요구르트병 첫 시도 16.2 s(n=1)', bold: true },
  ], { fontSize: 14 }), { placeholder: 'body' });
  cap(s, '그림 8. 손목 카메라 화면 위의 잡기 계획(초록: 윤곽, 빨강: 잡는 점, 파랑: 두 손가락). 윤곽 처리는 OpenCV[12]');
}

// ═══ 11. 닿음·쥠 감지 ═══
{
  const s = slide('FULL', '힘 센서 없이 관절각 차이와 그리퍼 각도 변화로 닿음·쥠 판단',
    '서보는 각도만 읽힙니다. 닿음은 명령한 높이와 실제 관절각으로 계산한 높이의 차로, 쥠은 닫는 동안 그리퍼 각도가 멈추는 것으로 판단합니다. 이 그리퍼는 닫히며 손끝이 최대 3.6 cm 내려와서, 판까지 내려간 뒤 닫는 동안 팔을 그만큼 올립니다. 12/14 실행에서 확인 사진이 판 밖을 봐서 빈손을 잡음으로 판정한 오판이 1건 있었습니다. [근거: N48~N53, failures.csv]', '잡기');
  table(s, [['판정', '사용하는 신호', '임계값', '결과(근거)'],
    [B('닿음'), '명령 높이 vs 실제 관절각으로 계산한 높이', '차 0.5 cm, 2번 연속', '판 높이 7곳 실측, 판 − 0.5 cm 아래 명령 금지'],
    [B('손끝 높이 보정'), '그리퍼 각도별 손끝 내려옴(실측 표)', '최대 3.6 cm(6.0→5.5 cm 구간 2.3 cm)', '가짜 팔 시험: 손끝 −0.06 ~ +0.4 cm 유지'],
    [B('걸림(쥠)'), '0.04 s마다 그리퍼 각도', '0.12 s 동안 6° 미만', '명령을 걸린 각도 + 5–6°로 낮춤(소리·부하 감소)'],
    [B('잡힘 확인'), '들어올린 뒤 각도, 1번 10° 회전 사진', '덜 닫힘 = 잡음', { text: '12/14 오판 1건: 확인 사진이 판 밖', options: { color: K.plastic } }],
    [B('놓기(비닐)'), '-', '손목 ±25° 2번', '그리퍼에 낀 비닐을 떼어 냄']],
    { x: 0.6, y: 1.45, w: 12.1, colW: [1.75, 3.6, 3.05, 3.7], fontSize: 13, rowH: 0.72 });
  txt(s, sub('손끝 높이 유지: z(g) = z~0~ + d(g) − d(g~0~)   (d: 그리퍼 각도 g에서 손끝이 내려온 양, g~0~: 벌린 각도)'), { x: 0.6, y: 5.95, w: 12.1, h: 0.4, fontSize: 15, color: K.ink });
  cap(s, '표 8. 접촉·쥠 판정 규칙과 임계값(코드: grasp.py, auto_grasp.py, place.py)');
}

// ═══ 12. LLM 사용 방식 ═══
pres.addSection({ title: 'LLM' });
{
  const s = slide('RIGHT', 'Test2용 LLM: YOLO 확신도 0.93 미만일 때만 Claude에 재질을 묻는다',
    'YOLO가 물체를 찾고, 확신도가 0.93 미만이면 목표 물체에 초록 상자를 그린 사진을 Claude Opus 5.5에 보내 재질 한 단어를 받습니다. 프롬프트 원문은 오른쪽과 같습니다. 12/13 20:46 연습에서 13번 물었고 모두 맞았습니다. [근거: N54~N59, N71, config.md LLM]', 'LLM');
  const g = grp();
  box(s, g, 0.6, 1.45, 5.9, 0.7, K.tint, 'YOLO 검출(확신도 0.25 이상, 종류 무관 NMS)', { size: 14 });
  line(s, g, 3.55, 2.15, 3.55, 2.5);
  box(s, g, 1.4, 2.5, 4.3, 0.7, 'F7E6C4', 'YOLO 종류 확신도 ≥ 0.93 ?', { size: 14 });
  line(s, g, 2.0, 3.2, 2.0, 3.65); line(s, g, 5.1, 3.2, 5.1, 3.65);
  txt(s, '예', { x: 2.1, y: 3.27, w: 0.6, h: 0.3, fontSize: 13, bold: true, color: K.sub, objectName: `${g}:y` });
  txt(s, '아니오', { x: 5.2, y: 3.27, w: 1.0, h: 0.3, fontSize: 13, bold: true, color: K.sub, objectName: `${g}:n` });
  box(s, g, 0.6, 3.65, 2.7, 1.0, K.tint, 'YOLO 종류 사용\n(호출 없음)', { size: 14 });
  box(s, g, 3.6, 3.65, 2.9, 1.0, K.dark, '초록 상자를 그린 사진\n→ Claude Opus 5.5[13]', { size: 14, color: K.white });
  line(s, g, 5.05, 4.65, 5.05, 5.0);
  box(s, g, 3.6, 5.0, 2.9, 0.6, K.tint, 'paper / vinyl / plastic', { size: 14 });
  capAt(s, '그림 9. Test2 재질 판단 흐름(6 s 안에 답이 없으면 1번 재시도, 실패하면 YOLO 종류)', 0.6, 5.8, 6.0);
  s.addText([
    { text: '시스템 프롬프트(원문)', options: { bold: true, color: K.dark, breakLine: true } },
    { text: "'로봇 분리수거용 분류기. 사진의 초록 상자 안 물체 하나를 재질로 분류한다. 답은 paper, vinyl, plastic 중 한 단어만 쓴다. paper: 종이, 구긴 종이, 종이팩(우유·주스팩), 종이컵, 종이상자. vinyl: 비닐봉지, 투명 비닐, 과자·라면 봉지, 필름 포장지. plastic: 페트병, 요구르트병, 플라스틱 컵·용기·뚜껑.'", options: { fontSize: 14, breakLine: true } },
    { text: "질문: '초록 상자 안 물체의 재질은?'", options: { fontSize: 14, bold: true, breakLine: true } },
    { text: '모델 claude-opus-5-5, 입력 약 630 토큰, effort low', options: { fontSize: 14, color: K.sub, breakLine: true } },
    { text: '응답 0.82–2.27 s(평균 1.5 s, 13회), 첫 호출 3.6 s → 시작 때 미리 호출', options: { fontSize: 14, color: K.sub, breakLine: true } },
    { text: '예: 초코우유팩 YOLO vinyl 0.52 → paper, 투명 케이스 YOLO paper 0.72 → plastic', options: { fontSize: 14, color: K.sub } },
  ], { placeholder: 'body' });
  cap(s, 'LLM: 공지 [3] 사용 LLM·사용 방법. API 키는 저장소 밖 파일(권한 600)에서 읽음');
}

// ═══ 13. 분류기 비교와 임계값 ═══
{
  const s = slide('FULL', '같은 86장 비교: Claude 83장, YOLO 72장, 로컬 VLM은 YOLO 수준',
    '로봇 실행 중 저장한 사진 86장(처음 보는 물건 57장)에 같은 초록 상자와 같은 질문을 썼습니다. 오른쪽은 YOLO 확신도 기준별로 YOLO가 맡는 비율과 그중 정답률입니다. 기준을 같은 86장에서 고르므로 낙관적이며, 별도 실행에서 0.95로 확신한 오답이 1건 있었습니다. Claude 답 372장은 로컬 모델 미세조정용으로 모아 두었고, 토스의 SNAP처럼 작은 모델이 확신하는 것부터 맡기는 방향입니다. [근거: N62~N70, N73, N79]', 'LLM');
  const lab = ['YOLO만', 'Haiku 5.5', 'Sonnet 5.5', 'Opus 5.5', 'YOLO 0.93↑+Opus', 'Qwen3-VL-4B', 'Qwen3-VL-4B 4비트', 'Qwen3-VL-8B 4비트', 'YOLO 0.93↑+Qwen'];
  s.addChart(pres.charts.BAR, [{ name: '정답(86장 중)', labels: lab, values: [72, 77, 83, 83, 84, 72, 69, 63, 76] }], chartOpt({
    x: 0.5, y: 1.4, w: 6.2, h: 4.75, barDir: 'bar', chartColors: [K.light, K.dark, K.dark, K.dark, K.amber, K.mute, K.mute, K.mute, K.mute], catAxisOrientation: 'maxMin',
    showValue: true, dataLabelPosition: 'outEnd', valAxisMinVal: 0, valAxisMaxVal: 90, valAxisMajorUnit: 30, showLegend: false, barGapWidthPct: 40, catAxisLabelFontSize: 12,
  }));
  txt(s, '그림 10. 분류기별 정답 수(같은 86장, Qwen3-VL[14]은 GPU 4.4–9.0 GB 필요)', { x: 0.6, y: 6.2, w: 6.1, h: 0.3, fontSize: 10.5, color: K.sub });
  const th = ['0.50', '0.60', '0.70', '0.80', '0.85', '0.90', '0.93', '0.95', '0.97'];
  s.addChart(pres.charts.LINE, [{ name: 'YOLO가 맡는 비율(%)', labels: th, values: [98, 94, 87, 77, 66, 60, 49, 34, 8] }, { name: '그중 YOLO 정답률(%)', labels: th, values: [83.3, 85.2, 86.7, 90.9, 96.5, 98.1, 97.6, 96.6, 100] }], chartOpt({
    x: 6.95, y: 1.4, w: 5.8, h: 3.75, chartColors: [K.dark, K.amber], lineSize: 2.25, lineDataSymbol: 'circle', lineDataSymbolSize: 6, valAxisMinVal: 0, valAxisMaxVal: 100, valAxisMajorUnit: 20,
    showLegend: true, legendPos: 't', catAxisTitle: 'YOLO 확신도 기준', showCatAxisTitle: true, catAxisTitleFontSize: 11, catAxisTitleColor: K.sub, catAxisTitleFontFace: F,
  }));
  txt(s, '그림 11. 확신도 기준별 분담(86장). 0.90: 호출 34번에 합계 84장, 0.93(현재): 44번에 84장', { x: 6.95, y: 5.2, w: 5.8, h: 0.55, fontSize: 10.5, color: K.sub });
  txt(s, '주의: 기준을 같은 86장에서 골라 낙관적. 축적한 Claude 답 372장으로 작은 모델 미세조정 → 호출 감소(계획, 참고 SNAP[15])', { x: 6.95, y: 5.78, w: 5.8, h: 0.7, fontSize: 14, color: K.plastic });
  cap(s, '종류 판단 세트: 로봇 실행 중 저장한 사진 86장(처음 보는 물건 57장, 학습한 물건 29장), 정답은 팀이 실제 재질로 정함');
}

// ═══ 14. 실험 설정 ═══
pres.addSection({ title: '실험' });
{
  const s = slide('FULL', '실험 설정: 모든 결과는 12/13~14 연습 실행이며 공식 시험 전',
    '공지 Test와 우리 실행의 대응입니다. Test1 [1] 단독 실행은 없습니다. Test2는 다른 조의 물체가 아니라 우리가 준비한 학습 안 한 물건으로 연습했습니다. 배치는 실행마다 사람이 바꿨으므로 같은 조건의 반복 측정이 아닙니다. [근거: runs.csv, N3]', '실험');
  table(s, [['공지 Test', '우리 실행', '물체', '실행 수', '측정'],
    [B('Test1 [1]'), '-', '우리 조 small set(3개)', C('0'), '단독 실행 없음'],
    [B('Test1 [2]'), 'run_wrist_task.py', '학습한 물건 6개(종이 뭉치·사과 종이팩 / 과자 봉지·투명 비닐 / 흰 컵·요구르트병)', C('10'), '시간, k/N'],
    [B('Test2 대비'), 'run_wrist_task.py --task2', '우리가 준비한 학습 안 한 물건(다른 조 set 아님)', C('6'), '시간, k/N, Claude 정답'],
    [B('Test2 [1][2]'), '-', '다른 조 set(당일 무작위)', C('0'), '공식 시험 전']],
    { x: 0.6, y: 1.45, w: 12.1, colW: [1.6, 2.6, 5.0, 1.0, 1.9], fontSize: 13, rowH: 0.62 });
  s.addText(bl(['배치: 사람이 23 cm 호 안에 겹치지 않게 무작위 배치(실행마다 다름)', '시간: 프로그램 시작부터 스스로 종료할 때까지(기록 파일 result.json)',
    '성공(k): 맞는 색종이에 놓고 그리퍼를 놓은 물체. 프로그램 기록 + 사람 확인', '공식/연습: 모든 수치는 연습. 같은 조건의 반복 측정이 아님'], { fontSize: 15 }),
    { x: 0.6, y: 4.75, w: 12.1, h: 1.75, fontFace: F, color: K.ink, valign: 'top', margin: 0, paraSpaceAfter: 4, isTextBox: true });
  cap(s, '표 9. 공지 Test와 연습 실행의 대응(파이 시계는 KST보다 1시간 늦어 기록 이름과 시각이 다름)');
}

// ═══ 15. 주요 결과 ═══
{
  const s = slide('FULL', '연습 결과: Test1 [2] 최고 6/6·116 s, Claude 분류 7/7 맞는 칸',
    '최근 실행부터 적었습니다. Test1 [2] 연습 10회 가운데 6개를 모두 옮긴 실행은 116초와 357초이고, 12/14 00:29 실행은 요구르트병 위치를 확인 중입니다. 처음 보는 물건은 Claude를 쓴 최근 두 실행에서 놓은 16개가 모두 맞는 칸이었고, YOLO만 쓴 실행은 10개 중 7개였습니다. 19:02 실행의 틀린 칸은 Claude 답 재사용 버그 때문이었습니다. [근거: runs.csv]', '실험');
  table(s, [['KST', 'k / N', '시간', '시도', '비고'],
    ['12/14 00:29', C('6/6*'), C('293 s'), C('16'), '*요구르트병 위치 확인 필요'],
    ['12/13 20:34', C('5/6'), C('276 s'), C('12'), '세운 컵 남음'],
    ['20:04', C('12/12'), C('410 s'), C('21'), '실행 중 물체 추가'],
    [B('17:39'), { text: '6/6', options: { bold: true, align: 'center' } }, { text: '116 s', options: { bold: true, align: 'center' } }, C('6'), '구성: 종이 2·비닐 3·컵 1'],
    ['16:54', C('3/6'), C('187 s'), C('12'), '3개 남음'],
    ['16:20', C('5/6'), C('197 s'), C('13'), '투명 봉지 남음'],
    ['16:13', C('3/6'), C('약 180 s'), C('10'), '사람이 멈춤'],
    ['15:36', C('6/6'), C('357 s'), C('19'), ''],
    ['15:29', C('2/6'), C('131 s'), C('6'), ''],
    ['14:28', C('4/6'), C('-'), C('10'), '사람이 멈춤']],
    { x: 0.6, y: 1.42, w: 6.6, colW: [1.25, 0.85, 1.0, 0.7, 2.8], fontSize: 12, rowH: 0.42 });
  txt(s, '표 10. Test1 [2] 연습(학습한 물건 6개, 최근 순)', { x: 0.6, y: 6.12, w: 6.6, h: 0.3, fontSize: 10.5, color: K.sub });
  table(s, [['KST', '맞는 칸 / 놓음', '시간', '분류'],
    [B('12/13 20:46'), { text: '7 / 7(N=8)', options: { bold: true, align: 'center' } }, C('264 s'), 'Claude'],
    ['19:44', C('9 / 9'), C('328 s'), 'Claude'],
    ['19:02', { text: '5 이하 / 7', options: { align: 'center', color: K.plastic } }, C('407 s'), 'Claude(답 재사용 버그)'],
    ['18:45', C('9 / 9(기록상)'), C('372 s'), 'Claude'],
    ['18:26', C('6 / 6(기록상)'), C('269 s'), 'Claude'],
    ['18:02', { text: '7 / 10', options: { align: 'center', color: K.plastic } }, C('395 s'), 'YOLO만']],
    { x: 7.45, y: 1.42, w: 5.3, colW: [1.25, 1.6, 0.85, 1.6], fontSize: 12, rowH: 0.48 });
  txt(s, '표 11. Test2 대비 연습(우리가 준비한 학습 안 한 물건, 최근 순)', { x: 7.45, y: 4.85, w: 5.3, h: 0.3, fontSize: 10.5, color: K.sub });
  cap(s, 'k: 맞는 색종이에 놓고 그리퍼를 놓은 물체 수. 모두 n=1 실행씩, 배치는 실행마다 다름');
}

// ═══ 16. 시간 분석 ═══
{
  const s = slide('FULL', '물체 1개 15–20 s 중 계산은 1 s 미만, 병목은 팔 이동과 빈손 재시도',
    '물체 하나를 옮기는 시간의 구성입니다. 계산은 Test1에서 1초 미만이고 나머지는 팔 이동입니다. Test2에는 Claude 대기 평균 1.5초가 더해집니다. 한 번 빈손이면 15초 이상을 잃어, 전체 시간은 첫 시도 성공률이 좌우합니다. [근거: N74, N28~N34, N31]', '실험');
  const cat = ['찾기', '분류·계획', '잡기', '확인', '놓기'];
  s.addChart(pres.charts.BAR, [{ name: 'Test1 [2](12/13 17:39, 평균 15.2 s)', labels: cat, values: [3.6, 0.0, 5.5, 1.1, 5.0] }, { name: 'Test2 대비(12/13 20:46, 평균 20.5 s)', labels: cat, values: [3.6, 2.0, 8.0, 1.0, 5.8] }], chartOpt({
    x: 0.5, y: 1.4, w: 7.2, h: 4.75, barDir: 'col', barGrouping: 'clustered', chartColors: [K.dark, K.amber], showValue: true, dataLabelPosition: 'outEnd', dataLabelFormatCode: '0.0',
    valAxisMinVal: 0, valAxisMaxVal: 10, valAxisMajorUnit: 2, showLegend: true, legendPos: 't', barGapWidthPct: 55, valAxisTitle: '초', showValAxisTitle: true, valAxisTitleFontSize: 11, valAxisTitleColor: K.sub, valAxisTitleFontFace: F,
  }));
  txt(s, '그림 12. 물체 1개당 구간별 시간(각 실행에서 옮긴 물체의 평균, n=6, n=7)', { x: 0.6, y: 6.2, w: 7.1, h: 0.3, fontSize: 10.5, color: K.sub });
  table(s, [['항목', '값'],
    ['검출 1장(추론 + 윤곽)', C('중앙 0.138 s')],
    ['모델 추론: PyTorch → NCNN', C('0.8 → 0.11 s')],
    ['잡기 계획 1회', C('중앙 0.014 s')],
    ['Claude 응답(13회)', C('평균 1.5 s')],
    ['모델 적재 + 첫 추론', C('2.7 s')],
    ['최대 상주 메모리', C('419 MB(4 GB의 10%)')]],
    { x: 8.0, y: 1.45, w: 4.7, colW: [2.75, 1.95], fontSize: 12, rowH: 0.5 });
  txt(s, '표 12. 계산 시간과 메모리(Pi 5, 저장 사진 40장, 카메라·서보 제외)', { x: 8.0, y: 5.05, w: 4.7, h: 0.55, fontSize: 10.5, color: K.sub });
  cap(s, '둘러보기 한 바퀴(14칸)는 이동 단축과 검출 결과 재사용으로 13 s → 9 s');
}

// ═══ 17. 실패 분석 I ═══
pres.addSection({ title: '분석' });
const FS = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'evidence', 'failures_summary.json'), 'utf8'));
{
  const tot = FS.total, nonllm = FS.by_stage.filter((r) => r[0] !== 'LLM 분류').reduce((a, r) => a + r[1], 0);
  const s = slide('FULL', `실패 분석 I: 인식·잡기·제어 ${nonllm}건, 대부분 거리·높이 계산`,
    `개발 중 기록한 실패는 ${tot}건입니다. 왼쪽은 단계별 건수와 상태, 오른쪽은 결과에 영향이 컸던 다섯 건입니다. 모든 실패의 현상·원인·해결은 근거 대장 failures.csv에 있습니다. [근거: failures.csv]`, '분석');
  const rows = [['단계', '건수', '해결', '부분', '미해결']].concat(FS.by_stage.filter((r) => r[0] !== 'LLM 분류').map((r) => [B(r[0]), C(String(r[1])), C(String(r[2])), C(String(r[3])), { text: String(r[4]), options: { align: 'center', color: r[4] ? K.plastic : K.ink } }]));
  rows.push([B('LLM 분류(18쪽)'), C(String(FS.by_stage.find((r) => r[0] === 'LLM 분류')[1])), C(''), C(''), C('')]);
  table(s, rows, { x: 0.6, y: 1.42, w: 4.4, colW: [1.6, 0.7, 0.7, 0.7, 0.7], fontSize: 12, rowH: 0.43 });
  txt(s, `표 13. 단계별 실패 수(전체 ${tot}건)`, { x: 0.6, y: 5.85, w: 4.4, h: 0.3, fontSize: 10.5, color: K.sub });
  table(s, [['현상', '원인(근거)', '해결 → 결과'],
    [B('노란 조명 정답률 60%'), '학습 사진의 조명이 한 가지', '사진 변형 증강 → 96.9%'],
    [B('종이팩 끝을 잡음'), '잘린 윤곽 끝 짐작, 거리 표 오차 최대 3.3 cm', '카메라 모델 + 긴 변 기준 → 3/3 첫 시도'],
    [B('납작한 물체 위에서 닫힘'), '손끝 내려옴 3.6 cm만큼 위에서 멈춤', '판까지 내려간 뒤 올리며 닫기'],
    [B('끝없이 둘러봄'), '색종이 가장자리 물체 판정이 각도마다 바뀜', '판정 영역 통일, 4번 실패 시 건너뜀 → 116 s'],
    [B('세운 컵 5번 빈손'), '윗부분이 4–6 cm 멀리 계산되어 긴 물체로 봄', '가장자리 기준 → 세운 요구르트병 첫 시도(n=1)']],
    { x: 5.25, y: 1.42, w: 7.5, colW: [2.0, 2.9, 2.6], fontSize: 12, rowH: 0.66 });
  txt(s, '표 14. 결과에 영향이 컸던 실패(인식·잡기·제어)', { x: 5.25, y: 5.85, w: 7.5, h: 0.3, fontSize: 10.5, color: K.sub });
  cap(s, '상태: 해결(해결 후 수치 있음), 부분(일부 조건만 확인), 미해결');
}

// ═══ 18. 실패 분석 II: LLM ═══
{
  const s = slide('FULL', `실패 분석 II: LLM 관련 실패 ${FS.by_stage.find((r) => r[0] === 'LLM 분류')[1]}건 전부`,
    'LLM과 분류에 관련된 실패를 모두 적었습니다. 두 건은 제가(Claude Code) 만든 버그와 보고 오류였고 바로잡았습니다. 미해결은 컵홀더 오답과 0.93 기준의 반례입니다. [근거: failures.csv 단계 LLM 분류]', '분석');
  table(s, [['현상', '원인', '해결 방안', '해결 후 결과 / 상태'],
    ['Claude가 위치까지 찾는 방식이 한 줄 실행에 부적합', '대화창 구조, 사람이 지켜야 함', 'YOLO 검출 + Claude 재질만', 'Claude 13/13 / 해결'],
    ['Claude Code CLI 호출 3.63–5.52 s', 'CLI 시작·세션 준비', 'Messages API 직접 호출', '0.69–1.10 s / 해결'],
    ['첫 호출 3.6 s', '첫 연결 수립', '시작 때 미리 1번 호출', '실행 중 0.82–2.27 s / 해결'],
    ['YOLO만이면 놓은 10개 중 3개 틀린 칸', '학습 안 한 물건(페트병 등)', '불확실하면 Claude에 질문', '86장: 72 → 84 / 해결'],
    ['YOLO 고확신 오답(vinyl 0.96, 0.87)', '광택·색이 비닐과 비슷', '0.93 미만은 매번 질문', '86장: 72 → 84 / 부분'],
    ['비닐·컵을 종이 칸에(19:02)', 'Claude 답 재사용(Claude Code 버그)', '재사용 삭제, 0.93 기준', '다음 시험 9/9 / 해결'],
    ['컵홀더(종이)를 vinyl로 답함', '보이는 모습에 따라 답이 다름', '없음', { text: '86장 중 오답 3장 / 미해결', options: { color: K.plastic } }],
    ['주황 라벨 병 paper 0.95로 묻지 않음', '0.93 기준의 반례', 'Test2는 항상 질문(제안)', { text: '미해결', options: { color: K.plastic } }],
    ['로컬 VLM(Qwen) 정답이 낮음', 'GPU 10 GB에 맞는 작은 모델만', '비교만, 실행에 미사용', 'Claude 83 vs Qwen 72 / 해결'],
    ['DGX에서 PyTorch cuDNN 오류', '드라이버 535와 cu124 빌드 불일치', 'cu121 빌드 사용', '86장 비교 실행 / 해결'],
    ['Claude 정답을 24/24로 잘못 보고', '정답 기준 미확인(Claude Code 보고 오류)', '사용자 확인 뒤 23/24로 정정', '정답은 사람 확인 기준 / 해결']],
    { x: 0.6, y: 1.38, w: 12.1, colW: [3.75, 3.2, 2.65, 2.5], fontSize: 12, rowH: 0.4, margin: [2, 6, 2, 6] });
  cap(s, '표 15. LLM·분류 관련 실패 전체(현상·원인·해결 방안·해결 후 결과). 공지 [3]의 모든 실패 현상');
}

// ═══ 19. 한계와 다음 단계 ═══
{
  const unres = FS.by_stage.reduce((a, r) => a + r[4], 0);
  const s = slide('FULL', `한계: 미해결 ${unres}건은 높이·먼 비닐·붙은 물체·확인 사진`,
    `미해결 ${unres}건을 원인별로 묶었습니다. 가장 큰 한계는 사진 한 장으로 높이를 모르는 것입니다. 카메라 추가가 허용되므로 두 번째 카메라나 두 번째 사진으로 높이를 재는 것이 다음 단계입니다. Test1 [1]과 공식 시험 결과는 아직 없습니다. [근거: failures.csv 미해결, gaps.md]`, '분석');
  table(s, [['한계', '원인', '다음 단계'],
    [B('키 큰 물체의 높이(세운 종이컵 등)'), '사진 1장으로 높이와 앞뒤 길이를 구별 못 함', '두 번째 사진(시차) 또는 두 번째 카메라로 높이 측정'],
    [B('먼 곳(22 cm 넘음) 비닐 빈손'), '그리퍼를 30° 넘게 기울여 접근', '가까이 끌어와 다시 잡기, 접근 경로 변경'],
    [B('붙은 물체의 합쳐진 윤곽'), '분할 결과가 하나로 합쳐짐(paper 0.85 오판)', '붙은 배치 사진 추가 학습'],
    [B('잡힘 오판(빈손을 놓음으로 기록)'), '회전 확인 사진이 판 밖을 봄', '관찰 자세로 돌아가 다시 보기'],
    [B('몸통 앞 약 15 cm 사각지대'), '관찰 자세의 시야(세로 17°)', '가까운 관찰 자세 추가'],
    [B('LLM 오답·0.93 반례'), 'YOLO 고확신 오답, 컵홀더 같은 애매한 물체', 'Test2는 항상 질문 → 모은 답으로 작은 모델 미세조정'],
    [B('측정 범위'), 'Test1 [1]·공식 시험 미측정, 반복 측정 아님', '12/14 시험에서 Test별 기록']],
    { x: 0.6, y: 1.42, w: 12.1, colW: [3.4, 4.2, 4.5], fontSize: 13, rowH: 0.64 });
  cap(s, `표 16. 미해결 실패(${unres}건)와 다음 단계`);
}

// ═══ 20. 결론과 참고문헌 ═══
{
  const s = slide('FULL', '결론: 손목 카메라 1대와 Pi CPU로 분리수거, 다음 과제는 높이 추정',
    '결론은 세 줄입니다. 윤곽을 판 위 좌표로 바꿔야 잡는 방향과 자리가 계산되었고, 처음 보는 물건은 검출과 재질 판단을 나눠 Claude가 86장 중 83장을 맞혔고, 시간과 성공을 좌우한 것은 인식보다 거리·높이 계산이었습니다. 참고문헌은 본문에 인용한 것만 적었습니다. [근거: N62, N63, failures.csv]', '분석');
  s.addText(bl([
    { t: '윤곽을 실측 카메라 모델로 판 위 좌표로 바꿔 잡는 자리·방향을 계산(종이팩 3/3 첫 시도)', bold: true },
    { t: '처음 보는 물건은 검출(YOLO)과 재질 판단(Claude)을 나눔: 86장 중 YOLO 72 → Claude 83', bold: true },
    { t: '성공과 시간을 좌우한 것은 인식보다 거리·높이 계산: 다음 과제는 높이 추정과 Test별 공식 측정', bold: true },
  ], { fontSize: 16 }), { x: 0.6, y: 1.4, w: 12.1, h: 1.7, fontFace: F, color: K.ink, valign: 'top', margin: 0, paraSpaceAfter: 6, isTextBox: true });
  const R1 = ['[1] Yahboom, "DOFBOT AI Vision Robotic Arm," yahboom.net/study/Dofbot-Pi', '[2] Raspberry Pi Ltd., "Raspberry Pi 5," raspberrypi.com', '[3] 피지컬 AI 수업, "DofBot 분리수거 Task" 공지, 2026.',
    '[4] 본 조 저장소(비공개), github.com/chlwjddls0923/dofbot', '[5] Tzutalin, "LabelImg," github.com/HumanSignal/labelImg', '[6] CVHub, "X-AnyLabeling," github.com/CVHub520/X-AnyLabeling',
    '[7] N. Ravi et al., "SAM 2: Segment Anything in Images and Videos," arXiv:2408.00714, 2024.', '[8] G. Jocher, J. Qiu, "Ultralytics YOLO11," github.com/ultralytics/ultralytics, 2024.'];
  const R2 = ['[9] T.-Y. Lin et al., "Microsoft COCO: Common Objects in Context," ECCV, 2014.', '[10] A. Buslaev et al., "Albumentations," Information, vol. 11, no. 2, 2020.',
    '[11] Tencent, "ncnn," github.com/Tencent/ncnn', '[12] G. Bradski, "The OpenCV Library," Dr. Dobb\'s Journal, 2000.', '[13] Anthropic, "Claude API: Messages, Vision," docs.anthropic.com',
    '[14] Qwen Team, "Qwen3-VL," huggingface.co/Qwen', '[15] 김형찬, 박민우, 임민섭, "손가락 튕기기로 LLM 비용 줄이기," 토스테크, 2026. 10. 27.'];
  const mk = (a) => a.map((t, i) => ({ text: t, options: { breakLine: i < a.length - 1 } }));
  s.addText(mk(R1), { x: 0.6, y: 3.35, w: 6.0, h: 3.2, fontFace: F, fontSize: 10.5, color: K.ink, valign: 'top', margin: 0, paraSpaceAfter: 4, isTextBox: true });
  s.addText(mk(R2), { x: 6.85, y: 3.35, w: 5.9, h: 3.2, fontFace: F, fontSize: 10.5, color: K.ink, valign: 'top', margin: 0, paraSpaceAfter: 4, isTextBox: true });
  cap(s, '참고문헌(본문에 [n]으로 인용한 것만)');
}

(async () => {
  await pres.writeFile({ fileName: OUT });
  await applyTheme(OUT, THEME);
  console.log('written', OUT, 'slides', n, 'groups', G);
})();
