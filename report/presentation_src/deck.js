// 피지컬 AI Final 발표 자료 (20장, 16:9). 글꼴은 PowerPoint 기본 글꼴 '맑은 고딕' 하나만 씀.
//   v1 생성기(보관): 카메라 1대·IK·비용 절감 강조판. 지금 판은 deck2.js + post2.py (v2). 이 파일은 v1 을 다시 만들 때만 씀.
//   npm install pptxgenjs 뒤 NODE_PATH=<그 node_modules> node deck.js  → 이 폴더의 final_presentation.pptx (저장소에 올린 판: report/final_presentation.pptx)
//   테마 색 넣기(apply_theme.js)는 Claude pptx 스킬의 스크립트라 저장소 밖에 있음. 다른 곳에 있으면 APPLY_THEME=경로, 없으면 테마 색 없이 만들고 알림.
const fs = require('fs');
const path = require('path');
const pptxgen = require('pptxgenjs');
const SKILL = path.resolve(process.env.APPLY_THEME || '/Users/choejeong-in/.claude/skills/synced/48884e38-fa78-4181-8080-92619a9aa0e0_0bea688c-1ab9-470c-a760-036d2957002d/pptx/scripts/apply_theme.js');  // 상대경로는 지금 폴더(cwd) 기준으로 바꿈 (require 는 이 파일 폴더 기준이라)
const applyTheme = fs.existsSync(SKILL) ? require(SKILL).applyTheme
  : async () => console.warn('apply_theme.js 없음 → 테마 색을 넣지 않음 (APPLY_THEME 로 경로 지정):', SKILL);
const IMG = (f) => path.join(__dirname, 'img', f);
const OUT = path.join(__dirname, 'final_presentation.pptx');

const FONT = '맑은 고딕';
const K = {                      // 색 (모두 6자리 hex)
  ink: '1D2329', sub: '4A5560', mute: '6B7A86', line: 'D5DDE2', tint: 'EEF2F4', white: 'FFFFFF',
  dark: '26343C', dark2: '33444E', light: 'B9C4CC',
  paper: '2F6DB5', vinyl: '2E9E5B', plastic: 'D9483B', amber: 'E0A21B',
};
const THEME = {
  name: 'DOFBOT Sorting', headFontFace: FONT, bodyFontFace: FONT,
  colors: { dk1: K.ink, lt1: K.white, dk2: K.dark, lt2: K.tint, accent1: K.paper, accent2: K.vinyl, accent3: K.plastic, accent4: K.amber, accent5: K.mute, accent6: K.light, hlink: K.paper, folHlink: K.mute },
};

const pres = new pptxgen();
pres.layout = 'LAYOUT_WIDE';            // 13.333 x 7.5 in
pres.theme = { headFontFace: FONT, bodyFontFace: FONT };
pres.title = '손목 카메라 하나로 찾고, 분류하고, 옮기는 분리수거 로봇';
pres.subject = '피지컬 AI Final Project';
pres.author = 'TEAM';

// ───────── 레이아웃 ─────────
const chips = (x, y, s, g) => [K.paper, K.vinyl, K.plastic].map((c, i) => ({ rect: { x: x + i * (s + g), y, w: s, h: s, fill: { color: c } } }));
pres.defineSlideMaster({
  title: 'CONTENT',
  background: { color: K.white },
  objects: [
    ...chips(0.5, 0.66, 0.13, 0.05),
    { text: { text: '피지컬 AI Final · DOFBOT 분리수거 로봇', options: { x: 0.5, y: 7.02, w: 6, h: 0.3, fontSize: 10, color: K.mute, margin: 0, fontFace: FONT } } },
    { placeholder: { options: { name: 'title', type: 'title', x: 1.12, y: 0.36, w: 11.7, h: 0.74, fontSize: 25, bold: true, color: K.ink, valign: 'middle', align: 'left', margin: 0, fontFace: FONT }, text: '' } },
  ],
  slideNumber: { x: 12.25, y: 7.02, w: 0.6, h: 0.3, fontSize: 10, color: K.mute, align: 'right', fontFace: FONT },
});
pres.defineSlideMaster({
  title: 'DARK',
  background: { color: K.dark },
  objects: [
    ...chips(0.5, 0.66, 0.13, 0.05),
    { text: { text: '피지컬 AI Final · DOFBOT 분리수거 로봇', options: { x: 0.5, y: 7.02, w: 6, h: 0.3, fontSize: 10, color: K.light, margin: 0, fontFace: FONT } } },
    { placeholder: { options: { name: 'title', type: 'title', x: 1.12, y: 0.36, w: 11.7, h: 0.74, fontSize: 25, bold: true, color: K.white, valign: 'middle', align: 'left', margin: 0, fontFace: FONT }, text: '' } },
  ],
  slideNumber: { x: 12.25, y: 7.02, w: 0.6, h: 0.3, fontSize: 10, color: K.light, align: 'right', fontFace: FONT },
});
pres.defineSlideMaster({
  title: 'TITLE',
  background: { color: K.dark },
  objects: [
    ...chips(0.8, 0.9, 0.32, 0.1),
    { placeholder: { options: { name: 'title', type: 'title', x: 0.8, y: 1.75, w: 7.0, h: 2.1, fontSize: 34, bold: true, color: K.white, valign: 'top', align: 'left', margin: 0, fontFace: FONT }, text: '' } },
  ],
});

// ───────── 도우미 ─────────
// "~x~" 아래 첨자
function runs(text, o = {}) {
  const out = [];
  String(text).split(/(~[^~]+~)/).forEach((t) => {
    if (!t) return;
    if (t[0] === '~') out.push({ text: t.slice(1, -1), options: { ...o, subscript: true } });
    else out.push({ text: t, options: { ...o } });
  });
  return out;
}
function T(s, text, o) {                   // 글 상자
  const base = { fontFace: FONT, fontSize: 14, color: K.ink, margin: 0, valign: 'top', isTextBox: true, paraSpaceAfter: 2 };
  s.addText(typeof text === 'string' ? runs(text, { bold: o.bold }) : text, { ...base, ...o });
}
function card(s, x, y, w, h, fill = K.tint, line) {
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, fill: { color: fill }, line: line ? { color: line, width: 1 } : { type: 'none' }, rectRadius: 0.08 });
}
function num(s, x, y, n, color = K.dark, d = 0.42) {
  s.addShape(pres.shapes.OVAL, { x, y, w: d, h: d, fill: { color }, line: { type: 'none' } });
  s.addText(String(n), { x, y, w: d, h: d, fontFace: FONT, fontSize: 14, bold: true, color: K.white, align: 'center', valign: 'middle', margin: 0, isTextBox: true });
}
function bullets(s, items, o) {           // items: 문자열 배열
  const arr = items.map((t, i) => ({ text: t, options: { bullet: { indent: 14 }, breakLine: i < items.length - 1 } }));
  s.addText(arr, { fontFace: FONT, fontSize: 14, color: K.ink, margin: 0, valign: 'top', isTextBox: true, paraSpaceAfter: 6, ...o });
}
function arrow(s, x, y, w, h, o = {}) {
  s.addShape(pres.shapes.LINE, { x, y, w, h, line: { color: o.color || K.mute, width: o.width || 1.5, endArrowType: 'triangle', dashType: o.dash || 'solid' }, flipH: !!o.flipH, flipV: !!o.flipV });
}
function chartBase(extra) {
  return {
    catAxisLabelColor: K.sub, valAxisLabelColor: K.sub, catAxisLabelFontSize: 11, valAxisLabelFontSize: 10,
    catAxisLabelFontFace: '+mn-lt', valAxisLabelFontFace: '+mn-lt', dataLabelFontFace: '+mn-lt', legendFontFace: '+mn-lt',
    dataLabelFontSize: 10, dataLabelColor: K.ink, legendFontSize: 11, legendColor: K.sub,
    valGridLine: { color: 'E3E7EA', size: 0.75 }, catGridLine: { style: 'none' },
    catAxisLineColor: K.line, valAxisLineShow: false, titleFontFace: '+mn-lt', titleFontSize: 12, titleColor: K.ink,
    ...extra,
  };
}
function table(s, rows, o) {               // rows[0] = 머리줄
  const head = rows[0].map((t) => ({ text: t, options: { bold: true, fill: { color: K.dark }, color: K.white, align: 'center' } }));
  const body = rows.slice(1).map((r) => r.map((c) => (typeof c === 'object' ? c : { text: String(c) })));
  s.addTable([head, ...body], { fontFace: FONT, fontSize: 12, color: K.ink, valign: 'middle', border: { type: 'solid', pt: 0.75, color: K.line }, margin: [3, 5, 3, 5], ...o });
}
let slideNo = 0;
function slide(layout, title, section, notes) {
  const s = pres.addSlide({ masterName: layout, sectionTitle: section });
  slideNo += 1;
  if (title) s.addText(title, { placeholder: 'title' });
  if (notes) s.addNotes(notes);
  return s;
}

// ═════════════════════ 1. 표지 ═════════════════════
pres.addSection({ title: '개요' });
{
  const s = slide('TITLE', '손목 카메라 하나로 찾고, 분류하고, 옮기는 분리수거 로봇', '개요',
    'DOFBOT 6축 팔이 손목 카메라 하나로 작업판 위의 쓰레기를 찾고, 종이·비닐·플라스틱으로 분류해 색종이 칸에 옮기는 프로젝트입니다. 학습한 물건은 미세 조정한 YOLO11n-seg가, 처음 보는 물건의 재질은 Claude가 판단합니다.');
  T(s, '피지컬 AI Final Project', { x: 0.8, y: 1.32, w: 6, h: 0.35, fontSize: 14, color: K.light });
  T(s, 'DOFBOT 6축 팔 · Raspberry Pi 5 · YOLO11n-seg 미세 조정 · Claude', { x: 0.8, y: 4.05, w: 7.2, h: 0.5, fontSize: 16, color: 'D5DDE2' });
  T(s, '(TEAM 번호) 최정인, 팀원 이름', { x: 0.8, y: 5.35, w: 6.5, h: 0.4, fontSize: 16, color: K.white, bold: true });
  T(s, '2026. 12. 14.', { x: 0.8, y: 5.8, w: 4, h: 0.35, fontSize: 13, color: K.light });
  s.addShape(pres.shapes.RECTANGLE, { x: 8.15, y: 1.3, w: 4.6, h: 3.45, fill: { color: K.white }, line: { type: 'none' } });
  s.addImage({ path: IMG('f3_a.jpg'), x: 8.2, y: 1.35, w: 4.5, h: 3.375 });
  T(s, '손목 카메라 화면과 잡기 계획. 초록: 윤곽, 빨강: 잡는 자리, 파랑: 두 손가락', { x: 8.15, y: 4.9, w: 4.6, h: 0.6, fontSize: 11, color: K.light });
}

// ═════════════════════ 2. 과제 ═════════════════════
{
  const s = slide('CONTENT', '작업판 위의 쓰레기를 스스로 찾아 종류별 칸으로 옮긴다', '개요',
    '로봇과 센서, 작업장 조건입니다. 힘 센서가 없고 카메라는 손목에 하나뿐입니다. 평가는 학습한 물건 3개와 6개, 그리고 다른 팀이 가져온 처음 보는 물건으로 진행됩니다.');
  table(s, [
    ['항목', '조건'],
    [{ text: '로봇', options: { bold: true } }, 'DOFBOT 6축(서보 6개, 6번이 그리퍼), Raspberry Pi 5'],
    [{ text: '센서', options: { bold: true } }, '손목 카메라 1대(640×480). 힘·전류 센서 없음, 서보 각도만 읽힘'],
    [{ text: '작업장', options: { bold: true } }, '우드락 판, 몸통에서 23 cm 호 위에 5 cm 색종이 3장'],
    [{ text: '물체', options: { bold: true } }, '종이·비닐·플라스틱, 겹치지 않게 무작위 위치와 방향'],
    [{ text: '실행', options: { bold: true } }, '명령 한 줄로 시작, 실행 중 사람이 개입하지 않음'],
  ], { x: 0.6, y: 1.45, w: 6.6, colW: [1.2, 5.4], fontSize: 13, rowH: 0.5 });
  const tasks = [['Task 1-1', '학습한 물건 3개', '3분 안에'], ['Task 1-2', '학습한 물건 6개', '6분 안에'], ['Task 2', '처음 보는 물건', '다른 팀의 물건']];
  tasks.forEach((t, i) => {
    const x = 0.6 + i * 2.25;
    card(s, x, 4.75, 2.05, 1.55);
    T(s, t[0], { x: x + 0.18, y: 4.92, w: 1.75, h: 0.4, fontSize: 16, bold: true, color: K.dark });
    T(s, t[1], { x: x + 0.18, y: 5.38, w: 1.75, h: 0.35, fontSize: 13 });
    T(s, t[2], { x: x + 0.18, y: 5.75, w: 1.75, h: 0.35, fontSize: 13, color: K.sub });
  });
  // 작업장 그림
  card(s, 7.6, 1.45, 5.25, 4.85, K.tint);
  const cx = 10.22, cy = 5.85, R = 2.3;
  for (let i = 0; i <= 30; i++) {
    const a = Math.PI * i / 30, d = 0.07;
    s.addShape(pres.shapes.OVAL, { x: cx + R * Math.cos(a) - d / 2, y: cy - R * Math.sin(a) - d / 2, w: d, h: d, fill: { color: K.mute }, line: { type: 'none' } });
  }
  s.addShape(pres.shapes.OVAL, { x: cx - 0.36, y: cy - 0.36, w: 0.72, h: 0.72, fill: { color: K.dark }, line: { type: 'none' } });
  T(s, '로봇', { x: cx - 0.5, y: cy - 0.13, w: 1.0, h: 0.28, fontSize: 11, color: K.white, align: 'center', bold: true });
  [[137, K.paper, '종이'], [88, K.plastic, '플라스틱'], [43, K.vinyl, '비닐']].forEach(([deg, c, lab]) => {
    const a = deg * Math.PI / 180, x = cx + R * Math.cos(a), y = cy - R * Math.sin(a);
    s.addShape(pres.shapes.RECTANGLE, { x: x - 0.22, y: y - 0.22, w: 0.44, h: 0.44, fill: { color: c }, line: { type: 'none' } });
    T(s, lab, { x: x - 0.7, y: y - 0.6, w: 1.4, h: 0.3, fontSize: 12, bold: true, align: 'center', color: K.ink });
  });
  T(s, '23 cm', { x: cx + 1.15, y: cy - 0.95, w: 0.9, h: 0.3, fontSize: 11, color: K.mute });
  T(s, '수거 칸 배치(1번 관절 각도 137°·88°·43°)', { x: 7.85, y: 1.6, w: 4.8, h: 0.3, fontSize: 12, color: K.sub });
}

// ═════════════════════ 3. 핵심 결과 ═════════════════════
{
  const s = slide('CONTENT', '핵심 결과: 학습한 물건 6개를 116초에, 처음 보는 물건도 맞는 칸에', '개요',
    '네 가지 숫자로 요약합니다. 조명이 바뀌어도 인식 정답률 96.6%, 학습한 물건 6개를 시도 6번 만에 116초, 처음 보는 물건은 Claude 분류로 놓은 7개가 모두 맞는 칸, Raspberry Pi에서 최대 419 MB입니다. 세운 컵과 몸통 앞 사각지대는 남은 문제입니다.');
  const stats = [
    ['96.6%', '조명·잡음 등 33가지 조건의 인식 정답률', 'test 사진 235장, 증강 없이 학습하면 82.0%'],
    ['116초', '학습한 물건 6개를 시도 6번에 모두 옮김', '12/13 17:39 실행, 제한 6분'],
    ['7 / 7', '처음 보는 물건, Claude 분류로 놓은 것 모두 맞는 칸', '12/13 20:46 실행, 8개 중 7개 옮김'],
    ['419 MB', 'Raspberry Pi 최대 메모리, 검출 0.14초/장', '메모리 4 GB의 약 10%'],
  ];
  stats.forEach((t, i) => {
    const x = 0.6 + i * 3.08;
    card(s, x, 1.5, 2.88, 3.2);
    T(s, t[0], { x: x + 0.22, y: 1.72, w: 2.5, h: 0.95, fontSize: 40, bold: true, color: i === 2 ? K.vinyl : K.dark });
    T(s, t[1], { x: x + 0.22, y: 2.8, w: 2.48, h: 1.0, fontSize: 14, bold: true });
    T(s, t[2], { x: x + 0.22, y: 3.85, w: 2.48, h: 0.7, fontSize: 12, color: K.sub });
  });
  card(s, 0.6, 5.0, 12.12, 1.55, K.white, K.line);
  T(s, '남은 문제', { x: 0.85, y: 5.17, w: 2, h: 0.35, fontSize: 14, bold: true, color: K.plastic });
  bullets(s, [
    '세운 컵: 사진 한 장으로는 높이를 몰라 2–4 cm 먼 곳을 잡음 → 로봇 쪽 가장자리 기준으로 고침(로봇 시험 전)',
    '몸통 앞 약 15 cm 안쪽은 손목 카메라에 보이지 않음 → 가까운 관찰 자세 추가 예정',
  ], { x: 0.85, y: 5.55, w: 11.6, h: 0.95, fontSize: 13 });
}

// ═════════════════════ 4. 전체 구조 ═════════════════════
pres.addSection({ title: '시스템' });
{
  const s = slide('CONTENT', '모든 계산은 Raspberry Pi에서, 외부 호출은 Task 2의 재질 판단뿐', '시스템',
    '팔이 작업판을 둘러보며 물체를 찾고, 가장 가까운 물체를 화면 가운데에 맞춘 뒤 분류, 잡기 계획, 잡기, 확인, 놓기를 반복합니다. 외부로 나가는 것은 Task 2에서 YOLO가 확신하지 못한 물체의 사진뿐입니다.');
  s.addImage({ path: IMG('fig1.png'), x: 0.6, y: 1.55, w: 8.3, h: 4.21 });
  const items = [['검출', 'YOLO11n-seg(NCNN), 사진 한 장 0.14초'], ['계획·제어', '카메라 모델, 역기구학, 닿음·걸림 감지'], ['재질 판단(Task 2)', 'Claude Opus 5.5, YOLO 확신도 0.93 미만일 때만']];
  items.forEach((t, i) => {
    const y = 1.55 + i * 1.42;
    card(s, 9.3, y, 3.45, 1.22);
    T(s, t[0], { x: 9.5, y: y + 0.15, w: 3.1, h: 0.35, fontSize: 15, bold: true, color: K.dark });
    T(s, t[1], { x: 9.5, y: y + 0.55, w: 3.1, h: 0.6, fontSize: 13, color: K.sub });
  });
  T(s, '코드: 파이썬 16개 파일 약 5,600줄(검출·잡기 계획 약 1,850줄)', { x: 0.6, y: 6.05, w: 8.3, h: 0.35, fontSize: 12, color: K.sub });
}

// ═════════════════════ 5. 카메라 하나 ═════════════════════
{
  const s = slide('CONTENT', '카메라를 하나만 쓴 이유: 잡기에 필요한 정보는 손목에서 가장 정확하다', '시스템',
    '다른 팀은 대부분 위 카메라와 손목 카메라 두 대를 썼고 카메라 추가도 허용되었습니다. 우리는 12월 7일에 손목 카메라 하나로 정했습니다. 잡는 순간에 필요한 것은 물체의 정확한 위치와 방향인데, 손목 카메라는 물체를 가까이서 팔과 같은 좌표로 봅니다. 대신 둘러보는 시간과 몸통 앞 사각지대, 높이를 모르는 문제를 안게 되었고 각각 대응했습니다.');
  T(s, '다른 팀 대부분은 위 카메라 + 손목 카메라 2대를 사용했고 카메라 추가는 허용되었다. 우리는 12/07에 손목 카메라 하나로 결정했다.', { x: 0.6, y: 1.3, w: 12.1, h: 0.4, fontSize: 13, color: K.sub });
  T(s, '선택한 이유', { x: 0.6, y: 1.9, w: 5.9, h: 0.4, fontSize: 17, bold: true, color: K.dark });
  const why = [
    ['해상도 약 2배', '물체까지 32–41 cm라 약 40–50 px/cm. 위 카메라(1280×960)는 약 23 px/cm'],
    ['좌표 맞춤 한 번', '카메라가 팔과 함께 움직여 손목 기준 카메라 모델 하나로 끝(오차 0.02 cm). 위 카메라는 사진마다 색종이로 다시 맞춰야 했고, 두 카메라 사이 변환 오차가 잡기 오차가 됨'],
    ['데이터·모델 하나', '시점이 하나라 라벨한 3,791장이 모두 실제로 쓰는 모델에 들어감'],
    ['연산 하나', 'Pi CPU에서 모델 하나, 사진 한 장 0.14초'],
  ];
  let y = 2.42;
  why.forEach((t, i) => {
    const h = [1.08, 1.3, 0.88, 0.88][i];
    num(s, 0.6, y + 0.02, i + 1, K.dark, 0.4);
    T(s, t[0], { x: 1.15, y, w: 5.3, h: 0.35, fontSize: 14, bold: true });
    T(s, t[1], { x: 1.15, y: y + 0.36, w: 5.3, h: h - 0.36, fontSize: 12.5, color: K.sub });
    y += h;
  });
  card(s, 6.95, 1.9, 5.8, 4.75);
  T(s, '치른 대가와 대응', { x: 7.2, y: 2.05, w: 5.3, h: 0.4, fontSize: 17, bold: true, color: K.plastic });
  const cost = [
    ['둘러보기 시간', '14칸 한 바퀴 약 9초(13초에서 단축), 물체당 찾기 3.6초'],
    ['몸통 앞 사각지대', '약 15 cm 안쪽은 보이지 않음 → 가까운 관찰 자세 추가 예정'],
    ['높이를 모름', '세운 컵을 2–4 cm 먼 곳에서 잡음 → 로봇 쪽 가장자리 기준 규칙'],
    ['다음 단계', '높이와 사각지대를 위한 두 번째 카메라는 허용 범위 안의 개선안'],
  ];
  cost.forEach((t, i) => {
    const yy = 2.6 + i * 1.0;
    T(s, t[0], { x: 7.2, y: yy, w: 5.3, h: 0.33, fontSize: 14, bold: true });
    T(s, t[1], { x: 7.2, y: yy + 0.34, w: 5.3, h: 0.6, fontSize: 12.5, color: K.sub });
  });
}

// ═════════════════════ 6. 데이터 ═════════════════════
pres.addSection({ title: '인식 모델' });
{
  const s = slide('CONTENT', '평가와 같은 판에서 직접 찍고, 상자 대신 윤곽으로 라벨링', '인식 모델',
    '학습 데이터는 평가와 같은 우드락 판에서 손목 카메라로 직접 찍었습니다. 처음에는 labelImg로 상자를 그렸지만 상자 방향을 돌릴 수 없어 비스듬한 물체의 모양을 담지 못했고, X-AnyLabeling의 Segment Anything 2.1로 윤곽을 땄습니다. 사진 3,791장에 물체 6,000개입니다.');
  const steps = [
    ['촬영', '관찰 자세를 도는 자동 촬영과 영상 프레임, 배치·방향을 바꿔 여러 차례'],
    ['labelImg의 한계', '축에 맞춘 상자만 그려지고 방향을 돌릴 수 없어 비스듬한 물체의 모양을 못 담음'],
    ['X-AnyLabeling + SAM 2.1 (Base)', '클릭으로 윤곽(다각형)을 땀. 손으로 다듬은 200장으로 첫 모델'],
    ['예비 라벨 + 검수', '모델 예측을 예비 라벨로 쓰고 사람이 검수·수정'],
  ];
  steps.forEach((t, i) => {
    const y = 1.45 + i * 0.78;
    num(s, 0.6, y + 0.02, i + 1, i === 1 ? K.mute : K.dark, 0.38);
    T(s, t[0], { x: 1.12, y, w: 6.2, h: 0.32, fontSize: 14, bold: true });
    T(s, t[1], { x: 1.12, y: y + 0.33, w: 6.2, h: 0.4, fontSize: 12.5, color: K.sub });
  });
  s.addChart(pres.charts.BAR, [{ name: '물체 수', labels: ['paper', 'vinyl', 'plastic', 'other'], values: [1728, 1807, 1411, 1054] }], chartBase({
    x: 0.55, y: 4.65, w: 6.9, h: 2.0, barDir: 'bar', chartColors: [K.paper, K.vinyl, K.plastic, K.light],
    showValue: true, dataLabelPosition: 'outEnd', dataLabelFormatCode: '#,##0', valAxisHidden: true, valGridLine: { style: 'none' }, showLegend: false,
    showTitle: true, title: '물체 6,000개 · 사진 3,791장(train 2,919 / val 499 / test 373)', catAxisOrientation: 'maxMin', barGapWidthPct: 45,
  }));
  s.addImage({ path: IMG('label_example.jpg'), x: 7.95, y: 1.4, w: 4.67, h: 5.25 });
  T(s, '라벨 예시. 초록: 윤곽(다각형), 노랑: 축 정렬 상자, 파랑: 회전 사각형', { x: 7.95, y: 6.67, w: 4.8, h: 0.3, fontSize: 10, color: K.sub });
}

// ═════════════════════ 7. 모델 ═════════════════════
{
  const s = slide('CONTENT', 'COCO 사전학습 YOLO11n-seg를 네 단계로 미세 조정', '인식 모델',
    '사전학습 모델은 COCO로 학습된 YOLO11n-seg이며 상자와 윤곽을 함께 냅니다. 층을 고정하지 않고 전체를 학습했고, 각 단계는 앞 단계의 최고 가중치에서 시작했습니다. 마지막 단계에서 색온도, 잡음 등 사진 변형 증강을 더했습니다.');
  const st = [['SAM 윤곽으로 학습', '자동 마스크'], ['손 다각형 200장', 'val mask mAP 0.972'], ['수작업 199 + 예비 839장', '검수한 예비 라벨'], ['3,791장 + 사진 변형 증강', '최종 모델']];
  st.forEach((t, i) => {
    const x = 0.6 + i * 3.1;
    card(s, x, 1.45, 2.75, 1.35, i === 3 ? K.dark : K.tint);
    T(s, `${i + 1}단계`, { x: x + 0.2, y: 1.58, w: 2.4, h: 0.3, fontSize: 12, bold: true, color: i === 3 ? K.light : K.mute });
    T(s, t[0], { x: x + 0.2, y: 1.9, w: 2.45, h: 0.45, fontSize: 14, bold: true, color: i === 3 ? K.white : K.ink });
    T(s, t[1], { x: x + 0.2, y: 2.35, w: 2.45, h: 0.35, fontSize: 12, color: i === 3 ? 'D5DDE2' : K.sub });
    if (i < 3) arrow(s, x + 2.78, 2.12, 0.29, 0, { color: K.mute });
  });
  table(s, [
    ['항목', '최종 단계 설정'],
    ['사전학습 모델', 'YOLO11n-seg(COCO), 전체 가중치 학습, 분류 헤드 4종류'],
    ['입력 / batch / epoch', '640 / 16 / 150(patience 50, 99 epoch 가중치 선택)'],
    ['optimizer', 'AdamW, 학습률 0.00125, weight decay 0.0005, 워밍업 3 epoch'],
    ['기본 증강', 'HSV(명도 0.6), 회전 10°, 크기 0.3, 좌우 뒤집기, mosaic'],
    ['추가 증강', '색온도 4500–15000 K, 밝기·대비, 감마, 잡음, 흐림, JPEG, 그림자'],
    ['학습 장치 / 시간', 'DGX 서버 GPU 1개 / 77분'],
  ], { x: 0.6, y: 3.15, w: 7.75, colW: [1.95, 5.8], fontSize: 12, rowH: 0.43 });
  card(s, 8.7, 3.15, 4.05, 3.0);
  T(s, 'Raspberry Pi 배포', { x: 8.92, y: 3.3, w: 3.6, h: 0.35, fontSize: 15, bold: true, color: K.dark });
  bullets(s, ['NCNN 변환(480×640 입력, 11.5 MB)', '추론 0.8초 → 0.11초(PyTorch → NCNN)', '학습 서버와 상자 58개 일치', '더 큰 YOLO11s는 2.2배 느려 제외'], { x: 8.92, y: 3.75, w: 3.65, h: 2.3, fontSize: 13 });
}

// ═════════════════════ 8. 정확도 ═════════════════════
{
  const s = slide('CONTENT', '조명이 바뀌어도 96.6%: 증강 효과는 학습하지 않은 변화에서도 유지', '인식 모델',
    'test 세트의 평가 환경 사진 235장에 33가지 조건을 주어 평가했습니다. 12가지는 학습 증강과 같은 종류이고 21가지는 학습 증강에 없던 변화입니다. 증강 없이 학습한 모델은 가장 어려운 조건에서 28.7%까지 떨어졌지만 최종 모델은 87.3%를 유지했습니다. test는 모델을 고른 뒤 한 번만 평가했습니다.');
  s.addChart(pres.charts.BAR, [
    { name: '증강 없음', labels: ['33가지 전체', '같은 종류 12가지', '처음 보는 변화 21가지', '가장 어려운 조건'], values: [82.0, 90.6, 77.1, 28.7] },
    { name: '증강(최종 모델)', labels: ['33가지 전체', '같은 종류 12가지', '처음 보는 변화 21가지', '가장 어려운 조건'], values: [96.6, 97.4, 96.2, 87.3] },
  ], chartBase({
    x: 0.5, y: 1.4, w: 7.4, h: 4.85, barDir: 'col', barGrouping: 'clustered', chartColors: [K.light, K.dark],
    showValue: true, dataLabelPosition: 'outEnd', dataLabelFormatCode: '0.0', valAxisMinVal: 0, valAxisMaxVal: 100, valAxisMajorUnit: 20,
    showLegend: true, legendPos: 't', showTitle: true, title: '물체 단위 정답률(%), test 평가 환경 사진 235장', barGapWidthPct: 60, catAxisLabelFontSize: 11,
  }));
  T(s, '같은 종류: 학습 증강과 같은 종류의 변화(원본 포함). 처음 보는 변화: 학습 범위 밖 조명색, 감마, 채도, 빛 얼룩, 절반 해상도, 겹친 변화', { x: 0.6, y: 6.3, w: 7.3, h: 0.5, fontSize: 10.5, color: K.sub });
  const st = [['0.943 / 0.944', 'val 499장 mAP50-95(상자 / 윤곽)'], ['0.929 / 0.930', 'test 373장 mAP50-95'], ['474 / 493', 'test 물체 단위 정답(96.1%)'], ['45 / 52', '가장 낮은 물건: 흰 컵(86.5%)']];
  st.forEach((t, i) => {
    const y = 1.45 + i * 0.68;
    T(s, t[0], { x: 8.25, y, w: 2.0, h: 0.5, fontSize: 18, bold: true, color: i === 3 ? K.plastic : K.dark, valign: 'middle' });
    T(s, t[1], { x: 10.3, y, w: 2.5, h: 0.5, fontSize: 12, color: K.sub, valign: 'middle' });
  });
  s.addImage({ path: IMG('fig5.png'), x: 8.2, y: 4.3, w: 4.6, h: 2.09 });
}

// ═════════════════════ 9. 카메라 모델 ═════════════════════
pres.addSection({ title: '잡기' });
{
  const s = slide('CONTENT', '판에 닿은 점만 정확하다: 높이 h인 점은 D·h/(H−h)만큼 멀리 보인다', '잡기',
    '관찰 자세에서 카메라는 판 위 27.7 cm에서 41도 기울어 내려다봅니다. 손끝을 내린 자리 7곳에 표시를 놓고 화면의 줄을 재어 카메라 모델을 맞췄고, 오차는 0.02 cm 이하입니다. 다만 이 계산은 판에 닿은 점에서만 정확하고, 높이가 있는 부분은 멀리 계산됩니다. 그래서 거리의 기준은 물체가 판에 닿은 로봇 쪽 가장자리입니다.');
  s.addImage({ path: IMG('fig2.png'), x: 0.6, y: 1.5, w: 7.0, h: 3.39 });
  card(s, 0.6, 5.15, 7.0, 1.45);
  T(s, [{ text: 'Δ = D·h / (H − h)', options: { fontSize: 24, bold: true, color: K.dark } }], { x: 0.85, y: 5.3, w: 4.0, h: 0.6 });
  T(s, 'D: 카메라 바로 아래에서의 수평 거리, H: 카메라 높이, h: 점의 높이. 예: D 20 cm, h 5.3 cm → 4.7 cm 멀리', { x: 0.85, y: 5.92, w: 6.5, h: 0.6, fontSize: 12, color: K.sub });
  T(s, '카메라 모델', { x: 8.05, y: 1.5, w: 4.7, h: 0.4, fontSize: 17, bold: true, color: K.dark });
  bullets(s, [
    '관찰 자세: 판 위 27.7 cm, 수직에서 41° 앞으로, 보이는 구간 15.3–28.2 cm',
    '거리 보정: 팔이 손끝을 내린 자리 7곳(15–27 cm)에 표시 → 화면의 줄을 잼. 자 없이 팔의 실제 거리와 대응',
    '손목 관절 기준 카메라 위치, 광축 기울기, 초점거리 1,604 px를 맞춤 → 오차 0.02 cm 이하',
    '결론: 거리의 기준은 판에 닿은 로봇 쪽 가장자리',
  ], { x: 8.05, y: 2.0, w: 4.7, h: 4.6, fontSize: 13.5, paraSpaceAfter: 10 });
}

// ═════════════════════ 10. IK ═════════════════════
{
  const s = slide('CONTENT', '역기구학은 실측이 먼저였다: Claude가 직접 잡아 본 기록을 코드로 옮김', '잡기',
    '처음부터 수식으로 짠 것이 아닙니다. 11월 27일부터 30일까지 Claude가 손목 사진을 보며 관절을 조금씩 움직여 직접 물체를 잡았고, 성공과 실패의 위치, 각도, 그리퍼 각도를 기록했습니다. 12월 5일 이 기록을 기준값으로 평면 FK/IK와 잡기 코드를 작성했고, 12월 6일 관절 규약을 MuJoCo로 확인했습니다. 12월 13일에는 판 높이, 손끝 내려옴, 거리를 자와 표시로 다시 재어 맞췄습니다.');
  const tl = [
    ['11/27–11/30', 'Claude가 직접 잡아 보기', ['손목 사진을 보며 관절을 조금씩 움직여 잡음', 'USB 12.5 cm·종이상자 15.0 cm 성공', '1번 1° ≈ 화면 17 px', '그리퍼 101° = 5.5 cm, 157° = 2.0 cm']],
    ['12/05', '기록을 규칙과 코드로', ['평면 FK/IK(arm_ik.py)', '닿을 때까지 내려가 잡기(grasp.py)', '찾기·계획(auto_grasp.py)', '거리표·그리퍼 표 = ①의 실측값']],
    ['12/06', '관절 규약 확인', ['2·3·4번 90° = 수직 위', '그리퍼 방향 180° = 아래', '실제 동작과 MuJoCo로 확인', '16 cm 밖은 기울여 잡기']],
    ['12/13', '실측으로 다시 맞춤', ['판 높이를 자로 7곳', '닫을 때 손끝 내려옴 표', '손끝 아래 표시 7곳으로 거리', '→ 카메라 모델']],
  ];
  tl.forEach((t, i) => {
    const x = 0.6 + i * 3.08;
    card(s, x, 1.45, 2.88, 2.95, i === 0 ? K.dark : K.tint);
    T(s, t[0], { x: x + 0.2, y: 1.6, w: 2.5, h: 0.32, fontSize: 13, bold: true, color: i === 0 ? K.amber : K.mute });
    T(s, t[1], { x: x + 0.2, y: 1.95, w: 2.55, h: 0.4, fontSize: 15, bold: true, color: i === 0 ? K.white : K.ink });
    bullets(s, t[2], { x: x + 0.2, y: 2.42, w: 2.55, h: 1.9, fontSize: 12, color: i === 0 ? 'E6EBEE' : K.sub, paraSpaceAfter: 4 });
    if (i < 3) arrow(s, x + 2.9, 2.9, 0.16, 0, { color: K.mute });
  });
  card(s, 0.6, 4.7, 7.3, 1.95, K.white, K.line);
  T(s, '평면 3링크 역기구학(H~0~ 10.75, L~2~ = L~3~ 8.285, L~4~ 17.375 cm)', { x: 0.82, y: 4.82, w: 6.9, h: 0.35, fontSize: 13, bold: true });
  T(s, '손목: (r~w~, z~w~) = (r − L~4~ sin φ,  z − L~4~ cos φ − H~0~)', { x: 0.82, y: 5.25, w: 6.9, h: 0.35, fontSize: 14 });
  T(s, '팔꿈치: cos q = (r~w~² + z~w~² − L~2~² − L~3~²) / (2 L~2~ L~3~)', { x: 0.82, y: 5.65, w: 6.9, h: 0.35, fontSize: 14 });
  T(s, '그리퍼 방향 φ를 90–230° 훑어, 관절 범위 안의 해 중 원하는 방향에 가장 가까운 것을 고름. 순기구학은 닿음 감지에 사용', { x: 0.82, y: 6.05, w: 6.9, h: 0.55, fontSize: 11.5, color: K.sub });
  card(s, 8.2, 4.7, 4.55, 1.95);
  T(s, '실측에서 나온 규칙', { x: 8.42, y: 4.82, w: 4.1, h: 0.35, fontSize: 14, bold: true, color: K.plastic });
  T(s, '11/27 USB 실패: 그리퍼를 기울인 채 손가락을 앞뒤로 닫아 한 손가락이 먼저 바닥에 닿음 → 기울여 잡을 때는 손가락을 좌우로 닫는다', { x: 8.42, y: 5.22, w: 4.15, h: 1.35, fontSize: 12.5, color: K.sub });
}

// ═════════════════════ 11. 잡기 계획 ═════════════════════
{
  const s = slide('CONTENT', '짧은 쪽을 가로질러 닫고, 긴 쪽의 가운데를 잡는다', '잡기',
    '잡기 계획의 원칙은 짧은 쪽을 가로질러 닫고 긴 쪽의 가운데를 잡는 것입니다. 윤곽의 변을 판 위 방향으로 바꿔 긴 변 방향을 찾고, 그 직각으로 손목을 돌립니다. 처음 보는 종이팩 3개를 가로, 세로, 45도로 놓았을 때 모두 첫 시도에 잡았습니다.');
  s.addImage({ path: IMG('f3_a.jpg'), x: 0.6, y: 1.45, w: 3.45, h: 2.59 });
  s.addImage({ path: IMG('f3_b.jpg'), x: 4.25, y: 1.45, w: 3.45, h: 2.59 });
  T(s, '(a) 비스듬히 놓인 종이팩, 손목 43°', { x: 0.6, y: 4.1, w: 3.45, h: 0.3, fontSize: 11, color: K.sub });
  T(s, '(b) 가로로 놓인 종이팩, 손목 16°', { x: 4.25, y: 4.1, w: 3.45, h: 0.3, fontSize: 11, color: K.sub });
  T(s, '초록: 윤곽, 빨강: 잡는 자리, 파랑: 두 손가락', { x: 0.6, y: 4.4, w: 7.1, h: 0.3, fontSize: 11, color: K.sub });
  card(s, 0.6, 4.9, 7.1, 1.7, K.dark);
  T(s, '3 / 3', { x: 0.85, y: 5.05, w: 2.0, h: 0.8, fontSize: 36, bold: true, color: K.white });
  T(s, '처음 보는 종이팩 3개(가로·세로·45°)를 모두 첫 시도에 잡음, 96초', { x: 2.75, y: 5.15, w: 4.75, h: 0.9, fontSize: 14, color: K.white, valign: 'middle' });
  T(s, '고치기 전: 같은 종이팩을 4번 연속 놓침(윤곽 폭 9–13 cm로 잘못 잼)', { x: 0.85, y: 6.0, w: 6.7, h: 0.4, fontSize: 12, color: K.light });
  const st = [
    ['긴 변 찾기', '윤곽 다각형의 변을 판 위 방향으로 바꾸고, 길이로 가중한 가장 많은 방향 = 긴 변. 화면 테두리에 걸린 변은 제외'],
    ['손목 각도', '닫는 방향 = 긴 변의 직각. wrist = (90 + θ) mod 180 (90: 좌우로, 0: 앞뒤로 닫음)'],
    ['잡는 자리', '긴 쪽은 보이는 부분의 가운데, 짧은 쪽은 로봇 쪽 가장자리 + 반폭'],
    ['예외', '구긴 종이·비닐: 윤곽 가운데를 좌우로 닫음(거리가 1–2 cm 틀려도 손가락 사이). 세운 병(바닥 폭 5.2 cm 이하): 옆에서 목'],
  ];
  let y = 1.45;
  st.forEach((t, i) => {
    num(s, 8.05, y + 0.02, i + 1, K.dark, 0.38);
    T(s, t[0], { x: 8.58, y, w: 4.2, h: 0.32, fontSize: 14, bold: true });
    const h = i === 1 ? 0.85 : 1.0;
    T(s, t[1], { x: 8.58, y: y + 0.34, w: 4.2, h, fontSize: 12.5, color: K.sub });
    y += h + 0.42;
  });
}

// ═════════════════════ 12. 그리퍼 ═════════════════════
{
  const s = slide('CONTENT', '힘 센서 없이 닿음과 쥠을 안다: 관절각의 차이와 그리퍼의 속도', '잡기',
    '서보는 각도만 읽힙니다. 닿음은 명령한 높이와 실제 관절각으로 계산한 높이의 차로 알고, 쥠은 닫는 동안 그리퍼 각도가 멈추는 것으로 압니다. 이 그리퍼는 닫히면서 손끝이 최대 3.6 cm 내려오므로, 종이와 비닐은 판까지 내려간 뒤 닫는 동안 팔을 그만큼 올립니다.');
  const cards = [
    ['닿음 감지', '명령한 높이와 실제 관절각으로 계산한(FK) 높이의 차가 0.5 cm를 두 번 연속 넘으면 닿음', '판 높이를 거리별 7곳 실측, 판 − 0.5 cm 아래로는 명령하지 않음'],
    ['손끝 높이 보정', '닫히면서 손끝이 최대 3.6 cm 내려옴(간격 6.0 → 5.5 cm 구간에서 2.3 cm)', '판까지 내려간 뒤 z(g) = z~0~ + d(g) − d(g~0~)로 올리며 닫음. 가짜 팔 시험에서 −0.06 ~ +0.4 cm 유지'],
    ['걸림 감지', '0.04초마다 각도를 읽어 0.12초 동안 6° 미만으로 움직이면 걸림', '명령을 걸린 각도 + 5–6°로 낮춤 → 서보가 미는 소리와 부하가 줄어듦'],
  ];
  cards.forEach((t, i) => {
    const x = 0.6 + i * 4.1;
    card(s, x, 1.45, 3.85, 3.35);
    num(s, x + 0.22, 1.65, i + 1, K.dark, 0.42);
    T(s, t[0], { x: x + 0.78, y: 1.68, w: 2.9, h: 0.4, fontSize: 16, bold: true, color: K.dark });
    T(s, t[1], { x: x + 0.22, y: 2.35, w: 3.45, h: 1.3, fontSize: 13.5 });
    T(s, t[2], { x: x + 0.22, y: 3.55, w: 3.45, h: 1.15, fontSize: 12.5, color: K.sub });
  });
  card(s, 0.6, 5.1, 12.12, 1.05, K.white, K.line);
  T(s, '잡힘 확인과 놓기', { x: 0.85, y: 5.23, w: 2.4, h: 0.35, fontSize: 14, bold: true });
  T(s, '들어올린 뒤 그리퍼가 덜 닫혔으면 잡음. 끝까지 닫혔으면 팔을 10° 돌려 찍은 사진에서 물체가 제자리에 남는지로 판단. 비닐은 활짝 벌린 뒤 손목을 ±25°로 두 번 흔들어 놓음', { x: 3.2, y: 5.23, w: 9.3, h: 0.85, fontSize: 12.5, color: K.sub });
}

// ═════════════════════ 13. Task 2 분류 ═════════════════════
pres.addSection({ title: 'LLM 분류' });
{
  const s = slide('CONTENT', '처음 보는 물건: 위치는 YOLO가, 재질은 Claude가 판단한다', 'LLM 분류',
    'Task 2에서는 YOLO가 물체의 위치와 윤곽을 찾고, 확신도가 0.93 미만이면 목표 물체에 초록 상자를 그린 사진을 Claude Opus 5.5에 보내 재질을 한 단어로 받습니다. 프롬프트 원문은 오른쪽과 같습니다. 첫 호출은 연결 때문에 3.6초가 걸려 프로그램 시작 때 한 번 미리 호출합니다.');
  const bx = (x, y, w, h, text, fill, color) => {
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, fill: { color: fill }, line: { type: 'none' }, rectRadius: 0.08 });
    s.addText(text, { x, y, w, h, fontFace: FONT, fontSize: 13, color, align: 'center', valign: 'middle', margin: 4, isTextBox: true, bold: true });
  };
  bx(0.6, 1.5, 5.6, 0.75, 'YOLO 검출(확신도 0.25 이상, 종류 무관 NMS)', K.tint, K.ink);
  arrow(s, 3.4, 2.27, 0, 0.4);
  bx(1.3, 2.7, 4.2, 0.75, 'YOLO 종류 확신도 0.93 이상?', K.amber, K.ink);
  arrow(s, 1.9, 3.47, 0, 0.55);
  arrow(s, 4.9, 3.47, 0, 0.55);
  T(s, '예', { x: 1.98, y: 3.55, w: 0.6, h: 0.3, fontSize: 12, bold: true, color: K.sub });
  T(s, '아니오', { x: 4.98, y: 3.55, w: 1.0, h: 0.3, fontSize: 12, bold: true, color: K.sub });
  bx(0.6, 4.05, 2.6, 1.05, 'YOLO 종류 사용(호출 없음)', K.tint, K.ink);
  bx(3.5, 4.05, 2.7, 1.05, '초록 상자를 그린 사진 → Claude Opus 5.5', K.dark, K.white);
  arrow(s, 4.85, 5.12, 0, 0.4);
  bx(3.5, 5.55, 2.7, 0.7, 'paper / vinyl / plastic', K.tint, K.ink);
  T(s, 'effort low · 입력 약 630토큰 · 1회 평균 1.5초 · 6초 넘으면 1번 재시도, 실패하면 YOLO 종류', { x: 0.6, y: 6.4, w: 5.9, h: 0.5, fontSize: 11, color: K.sub });
  card(s, 6.75, 1.5, 6.0, 5.1, K.white, K.line);
  T(s, '시스템 프롬프트(원문)', { x: 7.0, y: 1.65, w: 5.5, h: 0.35, fontSize: 14, bold: true, color: K.dark });
  T(s, '로봇 분리수거용 분류기. 사진의 초록 상자 안 물체 하나를 재질로 분류한다. 답은 paper, vinyl, plastic 중 한 단어만 쓴다.', { x: 7.0, y: 2.08, w: 5.5, h: 0.95, fontSize: 13 });
  T(s, 'paper: 종이, 구긴 종이, 종이팩(우유·주스팩), 종이컵, 종이상자.', { x: 7.0, y: 3.1, w: 5.5, h: 0.65, fontSize: 13, color: K.paper });
  T(s, 'vinyl: 비닐봉지, 투명 비닐, 과자·라면 봉지, 필름 포장지.', { x: 7.0, y: 3.78, w: 5.5, h: 0.65, fontSize: 13, color: K.vinyl });
  T(s, 'plastic: 페트병, 요구르트병, 플라스틱 컵·용기·뚜껑.', { x: 7.0, y: 4.46, w: 5.5, h: 0.65, fontSize: 13, color: K.plastic });
  T(s, '질문: “초록 상자 안 물체의 재질은?”', { x: 7.0, y: 5.25, w: 5.5, h: 0.4, fontSize: 13, bold: true });
  T(s, '첫 호출은 3.6초 → 프로그램 시작 때 한 번 미리 호출', { x: 7.0, y: 5.8, w: 5.5, h: 0.4, fontSize: 12, color: K.sub });
}

// ═════════════════════ 14. 분류기 비교 ═════════════════════
{
  const s = slide('CONTENT', '86장 비교: Claude Sonnet·Opus 83장, 로컬 모델은 YOLO 수준', 'LLM 분류',
    '로봇 실행 중 저장한 사진 86장(처음 보는 물건 57장)에 같은 초록 상자를 그려 같은 질문을 했습니다. YOLO만으로는 72장, Claude Sonnet과 Opus는 83장이었습니다. GPU 메모리 10 GB에 들어가는 로컬 모델 Qwen3-VL은 YOLO 수준이었고, 오답 대부분은 광택이 있는 종이팩을 비닐로 본 것입니다.');
  const lab = ['YOLO11n-seg만', 'Claude Haiku 5.5', 'Claude Sonnet 5.5', 'Claude Opus 5.5', 'YOLO 0.93↑ + Opus', 'Qwen3-VL-4B', 'Qwen3-VL-4B 4비트', 'Qwen3-VL-8B 4비트', 'YOLO 0.93↑ + Qwen-4B'];
  const val = [72, 77, 83, 83, 84, 72, 69, 63, 76];
  const col = [K.light, K.dark, K.dark, K.dark, K.amber, K.mute, K.mute, K.mute, K.mute];
  s.addChart(pres.charts.BAR, [{ name: '정답(86장 중)', labels: lab, values: val }], chartBase({
    x: 0.5, y: 1.4, w: 7.6, h: 5.25, barDir: 'bar', chartColors: col, catAxisOrientation: 'maxMin',
    showValue: true, dataLabelPosition: 'outEnd', valAxisMinVal: 0, valAxisMaxVal: 86, valAxisMajorUnit: 20, showLegend: false,
    showTitle: true, title: '정답 수(86장 중)', barGapWidthPct: 40, catAxisLabelFontSize: 11,
  }));
  const pts = [
    ['1회 시간', 'Opus 1.19초, Sonnet 1.11초, Haiku 0.98초 / Qwen3-VL-4B 0.35초'],
    ['메모리', 'Qwen3-VL은 GPU 4.4–9.0 GB 필요 → Pi에서는 실행 불가, 서버 연결 필요'],
    ['실제 Task 2 실행', '시도 14번 중 13번 정답. 틀린 1번은 YOLO가 0.95로 확신해 묻지 않은 경우'],
    ['주의', '0.93 기준은 같은 86장에서 정해 97.7%는 낙관적인 값'],
  ];
  pts.forEach((t, i) => {
    const y = 1.5 + i * 1.28;
    T(s, t[0], { x: 8.5, y, w: 4.3, h: 0.33, fontSize: 14, bold: true, color: i === 3 ? K.plastic : K.dark });
    T(s, t[1], { x: 8.5, y: y + 0.36, w: 4.3, h: 0.8, fontSize: 12.5, color: K.sub });
  });
}

// ═════════════════════ 15. 비용 절감 ═════════════════════
{
  const s = slide('CONTENT', '확신도로 나누고, Claude의 답을 모아 작은 모델을 키운다', 'LLM 분류',
    '토스의 SNAP처럼, 작은 모델이 높은 확신도로 처리할 수 있는 것부터 맡기고 나머지만 큰 LLM에 보냅니다. 86장에서 확신도 기준을 바꾸며 YOLO가 맡는 비율과 그중 정답률을 재면 왼쪽과 같습니다. 0.90이면 60%를 YOLO가 맡고 그중 98.1%가 맞습니다. Claude가 판단한 물체는 라벨로 쌓아 두었고(372장), 이것으로 로컬 모델이나 YOLO를 미세 조정하면 호출 비율을 더 낮춰 비용, 지연, 외부 LLM 감점을 줄일 수 있습니다.');
  const th = ['0.50', '0.60', '0.70', '0.80', '0.85', '0.90', '0.93', '0.95', '0.97'];
  s.addChart(pres.charts.LINE, [
    { name: 'YOLO가 맡는 비율(%)', labels: th, values: [98, 94, 87, 77, 66, 60, 49, 34, 8] },
    { name: '그중 YOLO 정답률(%)', labels: th, values: [83.3, 85.2, 86.7, 90.9, 96.5, 98.1, 97.6, 96.6, 100] },
  ], chartBase({
    x: 0.5, y: 1.4, w: 6.6, h: 4.55, chartColors: [K.dark, K.amber], lineSize: 2.5, lineDataSymbol: 'circle', lineDataSymbolSize: 7,
    valAxisMinVal: 0, valAxisMaxVal: 100, valAxisMajorUnit: 20, showLegend: true, legendPos: 't',
    showTitle: true, title: 'YOLO 확신도 기준별(86장)', catAxisTitle: '확신도 기준', showCatAxisTitle: true, catAxisTitleFontSize: 11, catAxisTitleColor: K.sub,
  }));
  T(s, '기준 0.90: YOLO가 52장(60%)을 맡아 51장 정답, Claude 호출 34번. 지금 쓰는 0.93은 호출 44번에 같은 84장', { x: 0.6, y: 6.0, w: 6.5, h: 0.65, fontSize: 12, color: K.sub });
  const cyc = [
    ['확신도 높은 것은 작은 모델', '학습한 물건 29장 중 26장, 처음 보는 물건 57장 중 16장을 YOLO가 맡음(0.93 기준)'],
    ['나머지만 Claude, 답은 라벨로 저장', '1회 약 630토큰·약 1.5초. 지금까지 물체 사진 372장에 Claude의 답을 모음'],
    ['모은 라벨로 미세 조정', '로컬 모델(Qwen3-VL) 또는 YOLO 자체를 학습 → 기준을 다시 잡아 호출 비율을 낮춤'],
  ];
  cyc.forEach((t, i) => {
    const y = 1.45 + i * 1.12;
    num(s, 7.45, y + 0.02, i + 1, K.dark, 0.4);
    T(s, t[0], { x: 7.98, y, w: 4.8, h: 0.33, fontSize: 14, bold: true });
    T(s, t[1], { x: 7.98, y: y + 0.35, w: 4.8, h: 0.7, fontSize: 12, color: K.sub });
  });
  card(s, 7.45, 4.85, 5.3, 1.8);
  T(s, '참고: 토스 SNAP[16]', { x: 7.65, y: 4.97, w: 4.9, h: 0.33, fontSize: 13, bold: true, color: K.dark });
  T(s, '작은 모델이 높은 신뢰도로 처리할 수 있는 요청부터 옮기고, 확신도가 기준 미만이면 기존 LLM으로 넘김. 목표 일치율 99.9%에서 34.74%를 처리, 운영 6일간 입력 토큰 약 76억 개 절감', { x: 7.65, y: 5.33, w: 4.95, h: 1.25, fontSize: 11.5, color: K.sub });
}

// ═════════════════════ 16. 로봇 실행 결과 ═════════════════════
pres.addSection({ title: '실험 결과' });
{
  const s = slide('CONTENT', '12월 13일 로봇 실행 결과(최근 실행부터)', '실험 결과',
    '12월 13일 실행을 최근 것부터 적었습니다. 학습한 물건은 오후 연습에서 시도 성공률이 33에서 58%였고 17시 39분 실행에서 6번 모두 성공했습니다. 20시 34분 실행은 세운 컵을 5번 놓쳐 50%였고, 컵을 빼면 7번 중 6번입니다. 처음 보는 물건은 Claude를 쓴 최근 두 실행에서 놓은 16개가 모두 맞는 칸이었습니다. 실행마다 물건과 배치가 달라 같은 조건의 반복은 아닙니다.');
  const L = [['시각', '구성', '시간', '시도', '놓음'],
    ['20:34', '6개, 컵을 세워 둠', '276 s', '12', '6'], ['20:14', '투명 비닐, 뒤집은 컵', '141 s', '8', '2'], ['20:04', '6개에 실행 중 추가', '410 s', '21', '12'],
    [{ text: '17:39', options: { bold: true } }, { text: '6개(종이 2, 비닐 3, 컵 1)', options: { bold: true } }, { text: '116 s', options: { bold: true } }, { text: '6', options: { bold: true } }, { text: '6', options: { bold: true } }],
    ['16:54', '6개', '187 s', '12', '7'], ['16:20', '6개', '197 s', '13', '7'], ['15:36', '6개', '357 s', '19', '8'], ['15:29', '6개', '131 s', '6', '2']];
  T(s, '학습한 물건(Task 1 명령)', { x: 0.6, y: 1.38, w: 6, h: 0.35, fontSize: 14, bold: true, color: K.dark });
  table(s, L, { x: 0.6, y: 1.78, w: 6.0, colW: [0.75, 2.75, 0.95, 0.75, 0.8], fontSize: 12, rowH: 0.36, align: 'center' });
  const R = [['시각', '구성', '시간', '시도', '놓음'],
    [{ text: '20:46', options: { bold: true } }, { text: '8개, Claude 분류', options: { bold: true } }, { text: '264 s', options: { bold: true } }, { text: '14', options: { bold: true } }, { text: '7', options: { bold: true } }],
    ['19:44', '여러 개, Claude 분류', '328 s', '16', '9'], ['19:40', '종이팩 3개(가로·세로·45°)', '96 s', '3', '3'], ['19:02', 'Claude 분류', '407 s', '16', '7'],
    ['18:45', 'Claude 분류', '372 s', '20', '9'], ['18:26', 'Claude 분류', '269 s', '14', '6'], ['18:02', '8종, YOLO만', '395 s', '24', '10']];
  T(s, '처음 보는 물건', { x: 6.9, y: 1.38, w: 5.8, h: 0.35, fontSize: 14, bold: true, color: K.dark });
  table(s, R, { x: 6.9, y: 1.78, w: 5.85, colW: [0.75, 2.6, 0.95, 0.75, 0.8], fontSize: 12, rowH: 0.36, align: 'center' });
  const call = [['100%', '17:39 시도 성공률(오후 연습 33–58%)', K.dark], ['16 / 16', 'Claude 분류 최근 두 실행, 놓은 것 모두 맞는 칸', K.vinyl], ['7 / 10', 'YOLO만 쓴 실행의 맞는 칸(18:02)', K.plastic]];
  call.forEach((t, i) => {
    const x = 0.6 + i * 4.08;
    card(s, x, 5.25, 3.88, 1.38);
    T(s, t[0], { x: x + 0.2, y: 5.37, w: 1.7, h: 0.6, fontSize: 26, bold: true, color: t[2], valign: 'middle' });
    T(s, t[1], { x: x + 1.9, y: 5.37, w: 1.85, h: 1.15, fontSize: 12, color: K.sub, valign: 'middle' });
  });
}

// ═════════════════════ 17. 시간과 메모리 ═════════════════════
{
  const s = slide('CONTENT', '물체 하나에 15–20초, 그중 계산은 1초 남짓', '실험 결과',
    '물체 하나를 옮기는 데 Task 1-2에서 15.2초, Task 2에서 20.5초가 걸렸습니다. 계산은 Task 1에서 1초 미만이고 나머지는 팔의 이동입니다. 한 번 놓치면 15초 이상을 잃기 때문에, 전체 시간은 계산 속도보다 첫 시도 성공률이 좌우합니다. 메모리는 최대 419 MB로 Pi 메모리의 약 10%입니다.');
  const cat = ['찾기', '분류·계획', '잡기', '확인', '놓기'];
  s.addChart(pres.charts.BAR, [
    { name: 'Task 1-2(17:39, 평균 15.2초)', labels: cat, values: [3.6, 0.0, 5.5, 1.1, 5.0] },
    { name: 'Task 2(20:46, 평균 20.5초)', labels: cat, values: [3.6, 2.0, 8.0, 1.0, 5.8] },
  ], chartBase({
    x: 0.5, y: 1.4, w: 7.4, h: 5.25, barDir: 'col', barGrouping: 'clustered', chartColors: [K.dark, K.amber],
    showValue: true, dataLabelPosition: 'outEnd', dataLabelFormatCode: '0.0', valAxisMinVal: 0, valAxisMaxVal: 10, valAxisMajorUnit: 2,
    showLegend: true, legendPos: 't', showTitle: true, title: '물체 1개당 구간별 시간(초), 옮긴 물체의 평균', barGapWidthPct: 55,
  }));
  const st = [['0.138 s', '검출 1장 중앙값(추론 + 윤곽 후처리)'], ['0.11 s', '모델 추론(PyTorch 0.8초 → NCNN)'], ['0.014 s', '잡기 계획 1회 중앙값'], ['1.5 s', 'Claude 응답 평균(13회, 0.8–2.3초)'], ['419 MB', '최대 상주 메모리(4 GB의 약 10%)'], ['11.5 MB', '모델 파일(NCNN)']];
  st.forEach((t, i) => {
    const y = 1.45 + i * 0.86;
    T(s, t[0], { x: 8.3, y, w: 1.85, h: 0.6, fontSize: 20, bold: true, color: i === 4 ? K.vinyl : K.dark, valign: 'middle' });
    T(s, t[1], { x: 10.2, y, w: 2.6, h: 0.6, fontSize: 12, color: K.sub, valign: 'middle' });
  });
}

// ═════════════════════ 18. 실패와 해결 ═════════════════════
{
  const s = slide('CONTENT', '실패 56건을 기록하고 원인부터 고쳤다', '실험 결과',
    '개발 중 기록한 실패는 56건이며 전체는 보고서의 표에 있습니다. 여기서는 결과에 영향이 컸던 여섯 가지를 골랐습니다. 다섯 번째는 개발 중 제가 만든 버그였고, 여섯 번째 세운 컵은 코드에 반영했지만 로봇 시험 전입니다.');
  const rows = [
    ['현상', '원인', '해결 → 결과'],
    ['노란 조명에서 정답률 60%', '학습 사진의 조명이 한 가지', '사진 변형 증강 → 96.9%'],
    ['종이팩의 끝·모서리를 잡음', '잘린 윤곽의 끝을 짐작, 가까운 쪽 거리표 오차 최대 3.3 cm', '카메라 모델 + 긴 변 기준 계획 → 종이팩 3개 첫 시도'],
    ['납작한 물체 위에서 그리퍼가 닫힘', '손끝 내려옴 3.6 cm만큼 위에서 멈춤', '판까지 내려간 뒤 올리며 닫기 → 담배갑 옮김'],
    ['물체 하나가 남았는데 끝없이 둘러봄', '색종이 가장자리 물체가 보는 각도마다 판정이 바뀜', '판정 영역 통일, 4번 실패 시 건너뜀 → 116초에 끝'],
    ['비닐·컵을 종이 칸에 놓음', 'Claude 답을 자리별로 재사용(수정 중 생긴 버그)', '재사용 삭제, 0.93 기준 → 다음 시험 9개 모두 맞는 칸'],
    ['세운 컵을 5번 연속 놓침', '컵 윗부분이 4–6 cm 멀리 계산되어 긴 물체로 봄', '로봇 쪽 가장자리 + 판 근처 반폭 → 코드 반영, 로봇 시험 전'],
  ].map((r, i) => (i === 0 ? r : [{ text: r[0], options: { bold: true } }, r[1], r[2]]));
  table(s, rows, { x: 0.6, y: 1.45, w: 12.15, colW: [3.3, 4.55, 4.3], fontSize: 13, rowH: 0.66 });
  T(s, '전체 56건(인식, 거리, 잡는 자리, 내려가기, 탐색, 확인·놓기, 분류, 배포)은 보고서 Table 5', { x: 0.6, y: 6.3, w: 12, h: 0.35, fontSize: 12, color: K.sub });
}

// ═════════════════════ 19. 결론 ═════════════════════
pres.addSection({ title: '결론' });
{
  const s = slide('DARK', '결론: 성공을 좌우한 것은 인식이 아니라 잡기였다', '결론',
    '세 가지를 배웠습니다. 잡는 방향과 자리는 상자가 아니라 윤곽이 있어야 계산할 수 있습니다. 처음 보는 물건은 검출과 분류를 나누는 것이 효과적이었습니다. 실패의 대부분은 거리와 높이 계산에서 나왔고, 실측을 계산에 넣을 때마다 줄었습니다. 남은 한계와 다음 단계는 아래와 같습니다.');
  const take = [
    ['윤곽이 필요하다', '손목 방향과 잡는 자리는 직사각형 상자로는 정할 수 없고, 윤곽을 판 위 좌표로 바꿔야 계산됨'],
    ['검출과 분류를 나눈다', '작은 모델은 물체를 찾지만 종류는 86장 중 72장. LLM이 83장으로 올림'],
    ['실측이 계산을 이긴다', '실패 대부분이 거리·높이 계산에서 나왔고, 카메라 모델과 그리퍼 형상을 실측해 넣을 때마다 줄어듦'],
  ];
  take.forEach((t, i) => {
    const x = 0.6 + i * 4.1;
    card(s, x, 1.45, 3.85, 1.95, K.dark2);
    T(s, t[0], { x: x + 0.22, y: 1.62, w: 3.45, h: 0.4, fontSize: 17, bold: true, color: K.white });
    T(s, t[1], { x: x + 0.22, y: 2.1, w: 3.45, h: 1.2, fontSize: 13, color: 'D5DDE2' });
  });
  T(s, '한계', { x: 0.6, y: 3.8, w: 5.8, h: 0.38, fontSize: 16, bold: true, color: K.amber });
  bullets(s, ['사진 한 장으로 높이를 몰라 키 큰 물체(세운 컵)의 거리가 틀림', '몸통 앞 약 15 cm 안쪽은 보이지 않음', '6 cm에 가까운 둥근 병, 22 cm보다 먼 비닐', '0.93 기준의 반례, 실행 수치는 반복 측정이 아님'], { x: 0.6, y: 4.25, w: 5.9, h: 2.3, fontSize: 14, color: 'E6EBEE', paraSpaceAfter: 8 });
  T(s, '다음 단계', { x: 6.9, y: 3.8, w: 5.8, h: 0.38, fontSize: 16, bold: true, color: K.amber });
  bullets(s, ['두 번째 사진(시차) 또는 두 번째 카메라로 높이 측정', '가까운 관찰 자세로 10–15 cm 구간 보기', 'Task 2는 항상 LLM에 묻고, 모은 답으로 작은 모델 미세 조정', '처음 보는 물건 사진을 학습 데이터에 추가'], { x: 6.9, y: 4.25, w: 5.85, h: 2.3, fontSize: 14, color: 'E6EBEE', paraSpaceAfter: 8 });
}

// ═════════════════════ 20. 참고문헌 ═════════════════════
{
  const s = slide('CONTENT', '참고문헌', '결론', '발표에 인용한 모델, 도구, 자료입니다. 저장소는 비공개입니다.');
  const refs1 = [
    '[1] G. Jocher, J. Qiu, “Ultralytics YOLO11,” 2024. github.com/ultralytics/ultralytics',
    '[2] T.-Y. Lin et al., “Microsoft COCO: Common Objects in Context,” ECCV, 2014.',
    '[3] N. Ravi et al., “SAM 2: Segment Anything in Images and Videos,” arXiv:2408.00714, 2024.',
    '[4] Tencent, “ncnn,” github.com/Tencent/ncnn',
    '[5] A. Buslaev et al., “Albumentations: Fast and Flexible Image Augmentations,” Information, vol. 11, no. 2, 2020.',
    '[6] G. Bradski, “The OpenCV Library,” Dr. Dobb’s Journal of Software Tools, 2000.',
    '[7] Tzutalin, “LabelImg,” github.com/HumanSignal/labelImg',
    '[8] CVHub, “X-AnyLabeling,” github.com/CVHub520/X-AnyLabeling',
  ];
  const refs2 = [
    '[9] Anthropic, “Claude API Documentation: Messages API, Vision,” docs.anthropic.com',
    '[10] Qwen Team, Alibaba Cloud, “Qwen3-VL,” huggingface.co/Qwen',
    '[11] Yahboom, “DOFBOT AI Vision Robotic Arm,” yahboom.net/study/Dofbot-Pi',
    '[12] Raspberry Pi Ltd., “Raspberry Pi 5,” raspberrypi.com',
    '[13] 피지컬 AI 수업 자료, 기말 프로젝트 과제 설명, 2026.',
    '[14] 본 팀의 프로젝트 저장소(비공개), github.com/chlwjddls0923/dofbot',
    '[15] AI Hub, “생활 폐기물 이미지,” aihub.or.kr (dataSetSn=140)',
    '[16] 김형찬, 박민우, 임민섭, “손가락 튕기기로 LLM 비용 줄이기,” 토스테크, 2026. 10. 27. toss.tech/article/snap-llm-cost-reduction',
  ];
  const mk = (arr) => arr.map((t, i) => ({ text: t, options: { breakLine: i < arr.length - 1 } }));
  s.addText(mk(refs1), { x: 0.6, y: 1.45, w: 5.95, h: 5.2, fontFace: FONT, fontSize: 12, color: K.ink, margin: 0, valign: 'top', isTextBox: true, paraSpaceAfter: 9 });
  s.addText(mk(refs2), { x: 6.85, y: 1.45, w: 5.9, h: 5.2, fontFace: FONT, fontSize: 12, color: K.ink, margin: 0, valign: 'top', isTextBox: true, paraSpaceAfter: 9 });
}

(async () => {
  await pres.writeFile({ fileName: OUT });
  await applyTheme(OUT, THEME);
  const JSZip = require(require.resolve('jszip', { paths: [require.resolve('pptxgenjs')] }));
  const zip = await JSZip.loadAsync(fs.readFileSync(OUT));
  let fixed = 0;
  for (const name of Object.keys(zip.files).filter((n) => /^ppt\/charts\/chart\d+\.xml$/.test(n))) {
    let x = await zip.file(name).async('string');
    const y = x.replace(/<c:multiLvlStrRef>\s*<c:f>([^<]*)<\/c:f>\s*<c:multiLvlStrCache>\s*(<c:ptCount val="\d+"\/>)\s*<c:lvl>([\s\S]*?)<\/c:lvl>\s*<\/c:multiLvlStrCache>\s*<\/c:multiLvlStrRef>/g,
      (m, f, cnt, pts) => { fixed += 1; return `<c:strRef><c:f>${f}</c:f><c:strCache>${cnt}${pts}</c:strCache></c:strRef>`; });
    zip.file(name, y);
  }
  fs.writeFileSync(OUT, await zip.generateAsync({ type: 'nodebuffer', compression: 'DEFLATE' }));
  console.log('written', OUT, 'slides', slideNo, 'category refs fixed', fixed);
})();
