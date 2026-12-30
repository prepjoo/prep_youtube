'use strict';
const $ = (id) => document.getElementById(id);
const STEPS = ['script', 'paragraphs', 'summary'];
const NAMES = { script: '완전한 스크립트', paragraphs: '문단별 구조화', summary: '전체 요약' };
const EMPTY = { script: '링크나 스크립트를 넣고 ‘구조화하기’를 누르세요.', paragraphs: '문단마다 맞는 형식을 골라 여기에 보여 줍니다.', summary: '전체를 한 단락으로 요약해 여기에 보여 줍니다.' };
const FORMS = { PREP: '프렙', AWHA: '아하', CRIB: '크립' };
let item = null, items = [], working = '', sound = true, audio = null;
try { sound = localStorage.getItem('sound') !== 'off'; } catch (e) {}

// 글자는 모두 textContent로 넣습니다. (자막에 태그가 있어도 실행되지 않음)
function el(tag, cls, ...kids) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  e.append(...kids);
  return e;
}
const formName = (f) => `${FORMS[f] || ''} ${f}`.trim();
const dot = (r) => el('b', 'n' + r.num, String(r.num)); // 번호 색: 1 빨강, 2 파랑, 3 초록

async function api(path, method = 'GET', body) {
  let r;
  try {
    r = await fetch('/api/items' + path, { method, headers: { 'X-Prep': '1', 'Content-Type': 'application/json' }, body: body && JSON.stringify(body) });
  } catch (e) { throw new Error('프로그램이 꺼져 있습니다. 다시 실행한 뒤 새로고침해 주세요.'); }
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.error || '처리하지 못했습니다. 다시 해 주세요.');
  return data;
}

function say(text, bad) {
  $('msg').hidden = !text;
  $('msg').textContent = text || '';
  $('msg').className = bad ? 'bad' : '';
}

// ---------- 종소리 ----------
function wakeAudio() {
  try { audio = audio || new AudioContext(); audio.resume(); } catch (e) {}
}
function ding() {
  if (!sound || !audio) return;
  for (const [freq, vol] of [[1318, 0.16], [2637, 0.05]]) {
    const o = audio.createOscillator(), g = audio.createGain(), t = audio.currentTime;
    o.frequency.value = freq;
    g.gain.setValueAtTime(vol, t);
    g.gain.exponentialRampToValueAtTime(0.0001, t + 1.2);
    o.connect(g).connect(audio.destination);
    o.start(t); o.stop(t + 1.25);
  }
}

// 네 칸 밖에 덧붙인 것은 번호 대신 +로 보입니다.
const rowName = (r) => (r.extra ? `+ ${r.extra}` : `${r.num} ${r.name}`);
const whyText = (r) => (r.extra ? ` (덧붙인 까닭: ${r.why})` : '');
const drawRow = (r) => (r.extra
  ? el('div', 'row plus', el('b', '', '+'), el('div', '', el('small', '', `덧붙임 · ${r.extra}`), r.text, el('p', 'why', `덧붙인 까닭: ${r.why}`)))
  : el('div', `row r${r.num}${r.empty ? ' gap' : ''}`, dot(r), el('div', '', el('small', '', `${r.name} · ${r.k}`), r.text)));

// ---------- 텍스트로 바꾸기 (복사·내보내기) ----------
function toText(step, md) {
  const h = (s) => (md ? '## ' : '') + s, b = (s) => (md ? `**${s}**` : s);
  if (step === 'script') return item.script.map((p) => `${h(p.title)}${p.time ? ` (${p.time})` : ''}\n${md ? '\n' : ''}${p.text}${p.flag ? `\n${md ? '\n> ' : ''}확인 필요: ${p.flag}` : ''}`).join('\n\n');
  if (step === 'paragraphs') return item.paragraphs.map((p) => `${h(`${p.title} [${formName(p.form)}]`)}\n${md ? '\n' : ''}` + p.rows.map((r) => `${md ? '- ' : ''}${b(rowName(r))}: ${r.text}${whyText(r)}`).join('\n')).join('\n\n');
  return `${h(`전체 요약 [${formName(item.summary.form)}]`)}\n${md ? '\n' : ''}` + item.summary.rows.map((r) => (md ? `**${rowName(r)}** ` : `(${rowName(r)}) `) + r.text + whyText(r)).join(' ');
}
async function copy(step, btn) {
  const text = toText(step);
  try { await navigator.clipboard.writeText(text); }
  catch (e) {
    const t = el('textarea'); t.value = text; document.body.append(t); t.select(); document.execCommand('copy'); t.remove();
  }
  btn.textContent = '복사됨';
  setTimeout(() => { btn.textContent = '텍스트 복사'; }, 1500);
}
function download(step, ext) {
  const md = ext === 'md';
  const top = `${md ? '# ' : ''}${item.title}\n${item.url ? item.url + '\n' : ''}${item.created}\n\n`;
  const a = el('a');
  a.href = URL.createObjectURL(new Blob(['\ufeff' + top + toText(step, md) + '\n'], { type: 'text/plain;charset=utf-8' }));
  a.download = `${item.title.replace(/[\\/:*?"<>|\n]/g, ' ').trim().slice(0, 60)} - ${NAMES[step]}.${ext}`;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 5000);
}

// ---------- 화면 ----------
for (const step of STEPS) {
  const acts = el('div', 'acts'), menu = el('div', 'menu');
  const mk = (label, act, fn) => { const b = el('button', '', label); b.type = 'button'; b.dataset.act = act; b.dataset.step = step; b.onclick = () => fn(b); return b; };
  menu.hidden = true;
  menu.append(mk('텍스트 (.txt)', 'save', () => { menu.hidden = true; download(step, 'txt'); }), mk('마크다운 (.md)', 'save', () => { menu.hidden = true; download(step, 'md'); }));
  acts.append(
    mk('재실행', 'run', () => { wakeAudio(); run([step]); }),
    mk('텍스트 복사', 'copy', (b) => copy(step, b)),
    mk('내보내기', 'export', () => { menu.hidden = !menu.hidden; }), menu);
  $(step).closest('section').querySelector('.head').append(acts);
}
document.addEventListener('click', (e) => {
  for (const m of document.querySelectorAll('.menu')) if (!m.parentElement.contains(e.target)) m.hidden = true;
});

const DRAW = {
  script: () => item.script.map((p) => {
    const h = el('h3', '', p.title + ' ', el('small', '', p.time || ''));
    const a = el('article', '', h, el('p', 'text', p.text));
    if (p.flag) a.append(el('p', 'flag', el('strong', '', '확인 필요 '), p.flag));
    return a;
  }),
  paragraphs: () => item.paragraphs.map((p) => el('article', '',
    el('div', 'name', el('h3', '', p.title), el('span', 'form', formName(p.form))),
    el('p', 'why', p.reason),
    ...p.rows.map(drawRow))),
  summary: () => [el('div', '',
    el('p', 'why', el('span', 'form', formName(item.summary.form)), ' ' + item.summary.reason),
    el('p', 'one', ...item.summary.rows.flatMap((r) => [r.extra ? el('b', 'plus', '+') : dot(r), el('span', r.empty ? 'gap' : '', r.text), ' '])),
    ...item.summary.rows.filter((r) => r.extra).map((r) => el('p', 'why', `+ ${r.extra} · 덧붙인 까닭: ${r.why}`)))],
};
function draw() {
  $('now').hidden = !item;
  if (item) {
    $('title').textContent = item.title;
    $('link').textContent = item.url; $('link').href = item.url || '#'; $('link').hidden = !item.url;
  }
  for (const step of STEPS) {
    const ready = item && item[step];
    const wait = working === step ? '만드는 중입니다. 긴 영상은 몇 분 걸릴 수 있습니다.' : item && !working ? '아직 결과가 없습니다. ‘재실행’을 누르면 만듭니다.' : EMPTY[step];
    $(step).replaceChildren(...(ready && working !== step ? DRAW[step]() : [el('p', 'empty', wait)]));
  }
  for (const b of document.querySelectorAll('.acts [data-act]')) {
    const { act, step } = b.dataset;
    b.disabled = act === 'run' ? !!working || !item || (step !== 'script' && !item.script) : !item || !item[step] || working === step;
    if (act === 'run') b.textContent = working === step ? '만드는 중…' : '재실행';
  }
  $('go').disabled = !!working;
  $('go').textContent = working ? '만드는 중…' : '구조화하기';
  drawList();
}
function drawList() {
  const q = $('find').value.trim().toLowerCase();
  const shown = items.filter((x) => x.title.toLowerCase().includes(q));
  $('list').replaceChildren(...shown.map((x) => {
    const pick = el('button', 'pick', x.created, el('b', '', x.title));
    pick.type = 'button'; pick.disabled = !!working; pick.onclick = () => open(x.id);
    const foot = el('div', 'foot');
    if (x.url) { const a = el('a', '', x.url.replace('https://www.', '')); a.href = x.url; a.target = '_blank'; a.rel = 'noopener'; foot.append(a); } else foot.append(el('span', '', '링크 없음'));
    const del = el('button', 'del', '삭제');
    del.type = 'button'; del.disabled = !!working; del.setAttribute('aria-label', `${x.title} 삭제`);
    del.onclick = () => remove(x);
    foot.append(del);
    return el('li', item && item.id === x.id ? 'on' : '', pick, foot);
  }));
  if (!shown.length) $('list').append(el('p', 'empty', q ? '찾는 제목이 없습니다.' : '정리한 영상이 여기에 쌓입니다.'));
}
function tab(name) {
  document.body.dataset.tab = name;
  for (const b of $('tabs').children) b.setAttribute('aria-pressed', b.dataset.tab === name);
}

// ---------- 동작 ----------
async function refresh() {
  const r = await api('');
  items = r.items;
  if (!r.hasKey) say('Claude API 키가 없습니다. 프로그램을 끄고 다시 켜서 키를 입력해 주세요.', true);
}
async function open(id) {
  try { item = await api('/' + id); say(''); if (document.body.dataset.tab === 'list') tab('paragraphs'); draw(); }
  catch (e) { say(e.message, true); }
}
async function remove(x) {
  if (!confirm(`‘${x.title}’ 기록을 지울까요? 되돌릴 수 없습니다.`)) return;
  try { await api('/' + x.id, 'DELETE'); if (item && item.id === x.id) item = null; await refresh(); draw(); }
  catch (e) { say(e.message, true); }
}
async function run(steps) {
  // 스크립트를 다시 만들면 뒤의 구조화도 새 내용으로 이어서 만듭니다.
  if (steps[0] === 'script') steps = STEPS;
  try {
    for (const step of steps) {
      working = step;
      say(`${NAMES[step]} 만드는 중… (${STEPS.indexOf(step) + 1}/3단계)`);
      draw();
      item = await api(`/${item.id}/${step}`, 'POST');
    }
    say('완료했습니다.');
  } catch (e) { say(e.message, true); }
  working = '';
  const bad = $('msg').className === 'bad';
  await refresh().catch(() => {});
  if (bad) { try { item = await api('/' + item.id); } catch (e) {} }
  draw();
  ding();
}
$('form').onsubmit = async (e) => {
  e.preventDefault();
  if (working) return;
  wakeAudio();
  const prev = item;
  item = null; working = 'load'; draw();
  say($('raw').value.trim() ? '저장하는 중…' : '유튜브에서 제목과 자막을 가져오는 중…');
  try {
    item = await api('', 'POST', { url: $('url').value, script: $('raw').value });
    $('url').value = ''; $('raw').value = '';
  } catch (err) { item = prev; working = ''; draw(); say(err.message, true); ding(); return; }
  if (document.body.dataset.tab === 'list') tab('paragraphs');
  await run(['script']);
};
$('sound').onclick = () => { sound = !sound; try { localStorage.setItem('sound', sound ? 'on' : 'off'); } catch (e) {} showSound(); wakeAudio(); ding(); };
function showSound() { $('sound').textContent = sound ? '완료 종소리 켜짐' : '완료 종소리 꺼짐'; $('sound').setAttribute('aria-pressed', sound); }
$('find').oninput = drawList;
$('toList').onclick = () => tab('list');
for (const b of $('tabs').children) b.onclick = () => tab(b.dataset.tab);
showSound(); tab('paragraphs'); draw();
refresh().then(() => { if (items[0]) return open(items[0].id); }).then(draw).catch((e) => say(e.message, true));
