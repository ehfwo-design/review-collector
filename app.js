/* Taskly — 잠금화면 스타일 할 일 & 플래너
   순수 JS + localStorage. 빌드 과정 없음. */

'use strict';

const DOW = ['일', '월', '화', '수', '목', '금', '토'];
const QUADS = ['urgent', 'plan', 'delegate', 'later'];
const QUAD_LABEL = { urgent: '중요·긴급', plan: '중요·여유', delegate: '위임하기', later: '나중에' };
const EV_COLORS = ['var(--ev-1)', 'var(--ev-2)', 'var(--ev-3)', 'var(--ev-4)', 'var(--ev-5)'];
const STORE_KEY = 'taskly.tasks.v1';

/* ---------- 날짜 유틸 ---------- */
const pad = (n) => String(n).padStart(2, '0');
const ymd = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
const parseYmd = (s) => { const [y, m, dd] = s.split('-').map(Number); return new Date(y, m - 1, dd); };
const startOfDay = (d) => new Date(d.getFullYear(), d.getMonth(), d.getDate());
const addDays = (d, n) => { const x = new Date(d); x.setDate(x.getDate() + n); return x; };

function relLabel(task) {
  if (!task.date) return '';
  const today = startOfDay(new Date());
  const d = startOfDay(parseYmd(task.date));
  const diff = Math.round((d - today) / 86400000);
  let day;
  if (diff === 0) day = '오늘';
  else if (diff === 1) day = '내일';
  else if (diff === -1) day = '어제';
  else day = `${d.getMonth() + 1}. ${d.getDate()}.`;
  if (task.time) {
    const [h, mm] = task.time.split(':').map(Number);
    const ampm = h < 12 ? '오전' : '오후';
    const h12 = h % 12 === 0 ? 12 : h % 12;
    return `${day} ${ampm} ${h12}:${pad(mm)}`;
  }
  return day;
}

/* ---------- 상태 ---------- */
let tasks = load();
let viewMonth = new Date();
viewMonth.setDate(1);

function load() {
  try {
    const raw = localStorage.getItem(STORE_KEY);
    if (raw) return JSON.parse(raw);
  } catch (e) { /* ignore */ }
  return seed();
}
function save() {
  try { localStorage.setItem(STORE_KEY, JSON.stringify(tasks)); } catch (e) { /* ignore */ }
}

/* 최초 실행 시 스크린샷과 비슷한 예시 데이터 (오늘 기준 상대 날짜) */
function seed() {
  const t = startOfDay(new Date());
  const on = (n) => ymd(addDays(t, n));
  let id = 1;
  const mk = (title, quad, dOff, time, extra = {}) => ({
    id: id++, title, quad, date: dOff === null ? null : on(dOff),
    time: time || null, done: false, ...extra
  });
  return [
    // 중요·긴급
    mk('월세 이체하기', 'urgent', 0, '10:00'),
    mk('최종 보고서 제출', 'urgent', 0, '14:00'),
    mk('병원 진료', 'urgent', 1, '09:30'),
    // 중요·여유
    mk('주간 계획 세우기', 'plan', 1, null),
    mk('러닝 대회 준비', 'plan', 3, null),
    mk('책 20분 읽기', 'plan', 0, null),
    mk('가족에게 전화', 'plan', 0, null),
    // 위임하기
    mk('택배 대신 받기', 'delegate', 0, '18:00'),
    mk('회의실 예약 요청', 'delegate', 1, null),
    mk('사무용품 주문', 'delegate', 1, null),
    mk('영수증 확인', 'delegate', 2, null),
    // 나중에
    mk('소품 둘러보기', 'later', null, null),
    mk('즐겨찾기 정리', 'later', null, null),
    mk('새 앱 둘러보기', 'later', null, null),
  ];
}

/* ---------- 파생 데이터 ---------- */
function colorFor(task) { return EV_COLORS[task.id % EV_COLORS.length]; }
function tasksOn(dateStr) { return tasks.filter((t) => t.date === dateStr); }

/* ---------- 렌더링 ---------- */
function renderClock() {
  const now = new Date();
  document.getElementById('dateLine').textContent =
    `${now.getMonth() + 1}월 ${now.getDate()}일 (${DOW[now.getDay()]})`;
  let h = now.getHours();
  document.getElementById('clock').textContent = `${h}:${pad(now.getMinutes())}`;
}

function renderMiniCal() {
  const now = new Date();
  const y = now.getFullYear(), m = now.getMonth();
  document.getElementById('miniCalTitle').textContent = `${m + 1}월`;
  const grid = document.getElementById('miniCalGrid');
  grid.innerHTML = '';
  DOW.forEach((d) => {
    const el = document.createElement('div');
    el.className = 'dow'; el.textContent = d; grid.appendChild(el);
  });
  const first = new Date(y, m, 1).getDay();
  const days = new Date(y, m + 1, 0).getDate();
  for (let i = 0; i < first; i++) {
    const e = document.createElement('div'); e.className = 'd empty'; e.textContent = '·'; grid.appendChild(e);
  }
  for (let d = 1; d <= days; d++) {
    const e = document.createElement('div');
    e.className = 'd' + (d === now.getDate() ? ' today' : '');
    e.textContent = d; grid.appendChild(e);
  }
}

function renderToday() {
  const list = document.getElementById('todayList');
  list.innerHTML = '';
  const todayStr = ymd(new Date());
  const items = tasks
    .filter((t) => t.date && t.date >= todayStr)
    .sort((a, b) => (a.date + (a.time || '')).localeCompare(b.date + (b.time || '')))
    .slice(0, 3);
  if (!items.length) {
    list.innerHTML = '<li class="today-empty">예정된 할 일이 없어요</li>';
    return;
  }
  items.forEach((t) => {
    const li = document.createElement('li');
    li.className = t.done ? 'done' : '';
    const d = parseYmd(t.date);
    li.innerHTML = `<span class="tick">✓</span>
      <span class="t-name">${escapeHtml(t.title)}</span>
      <span class="t-date">${d.getMonth() + 1}/${d.getDate()}</span>`;
    li.querySelector('.tick').addEventListener('click', (ev) => { ev.stopPropagation(); toggleDone(t.id); });
    li.addEventListener('click', () => openEdit(t.id));
    list.appendChild(li);
  });
}

function renderYear() {
  const now = new Date();
  const y = now.getFullYear();
  const start = new Date(y, 0, 1);
  const end = new Date(y + 1, 0, 1);
  const total = (end - start) / 86400000;
  const elapsed = (startOfDay(now) - start) / 86400000;
  const pct = Math.round((elapsed / total) * 100);
  const left = Math.round(total - elapsed);
  document.getElementById('yearNum').textContent = y;
  document.getElementById('yearPct').textContent = pct + '%';
  document.getElementById('yearFill').style.width = pct + '%';
  document.getElementById('yearElapsed').textContent = `올해의 ${pct}%가 지났어요`;
  document.getElementById('yearLeft').textContent = `${left}일 남음`;
}

function renderWeek() {
  const now = startOfDay(new Date());
  const start = addDays(now, -now.getDay()); // 이번 주 일요일
  const head = document.getElementById('weekHead');
  const body = document.getElementById('weekBody');
  head.innerHTML = ''; body.innerHTML = '';

  const days = [];
  for (let i = 0; i < 7; i++) days.push(addDays(start, i));

  days.forEach((d) => {
    const col = document.createElement('div');
    col.className = 'col' + (d.getTime() === now.getTime() ? ' today' : '');
    col.innerHTML = `<div class="wd">${DOW[d.getDay()]}</div><div class="wn">${d.getDate()}</div>`;
    head.appendChild(col);
  });

  // 각 요일별 이벤트를 최대 3개 레인으로
  const perDay = days.map((d) => tasksOn(ymd(d)).slice(0, 3));
  const maxLanes = Math.min(3, Math.max(1, ...perDay.map((a) => a.length)));
  for (let lane = 0; lane < maxLanes; lane++) {
    const row = document.createElement('div');
    row.className = 'week-lane';
    perDay.forEach((arr) => {
      const cell = document.createElement('div');
      const ev = arr[lane];
      if (ev) {
        cell.className = 'week-ev';
        cell.style.background = colorFor(ev);
        cell.textContent = ev.title;
      } else {
        cell.className = 'week-ev blank';
      }
      row.appendChild(cell);
    });
    body.appendChild(row);
  }
}

function renderMatrix() {
  QUADS.forEach((q) => {
    const list = document.getElementById('list-' + q);
    const countEl = document.getElementById('count-' + q);
    list.innerHTML = '';
    const items = tasks.filter((t) => t.quad === q);
    const active = items.filter((t) => !t.done).length;
    countEl.textContent = active;
    if (!items.length) {
      list.innerHTML = '<li class="quad-empty">비어 있음</li>';
      return;
    }
    items.forEach((t) => {
      const li = document.createElement('li');
      li.className = 'quad-item' + (t.done ? ' done' : '');
      const meta = relLabel(t);
      li.innerHTML = `<span class="quad-dot"></span>
        <div class="body">
          <div class="name">${escapeHtml(t.title)}</div>
          ${meta ? `<div class="meta">${meta}</div>` : ''}
        </div>`;
      li.querySelector('.quad-dot').addEventListener('click', (ev) => { ev.stopPropagation(); toggleDone(t.id); });
      li.addEventListener('click', () => openEdit(t.id));
      list.appendChild(li);
    });
  });
}

function renderMonth() {
  const y = viewMonth.getFullYear(), m = viewMonth.getMonth();
  document.getElementById('monthTitle').textContent = `${y}년 ${m + 1}월`;
  const dow = document.getElementById('monthDow');
  dow.innerHTML = '';
  DOW.forEach((d) => { const s = document.createElement('span'); s.textContent = d; dow.appendChild(s); });

  const grid = document.getElementById('monthGrid');
  grid.innerHTML = '';
  const first = new Date(y, m, 1);
  const startOffset = first.getDay();
  const gridStart = addDays(first, -startOffset);
  const todayStr = ymd(new Date());

  for (let i = 0; i < 42; i++) {
    const d = addDays(gridStart, i);
    const cell = document.createElement('div');
    const outside = d.getMonth() !== m;
    cell.className = 'mcell' + (outside ? ' outside' : '') + (ymd(d) === todayStr ? ' today' : '');
    const n = document.createElement('div'); n.className = 'n'; n.textContent = d.getDate();
    cell.appendChild(n);
    const evs = tasksOn(ymd(d));
    evs.slice(0, 2).forEach((ev) => {
      const chip = document.createElement('div');
      chip.className = 'mchip'; chip.style.background = colorFor(ev); chip.textContent = ev.title;
      cell.appendChild(chip);
    });
    if (evs.length > 2) {
      const more = document.createElement('div'); more.className = 'mmore'; more.textContent = `+${evs.length - 2}`;
      cell.appendChild(more);
    }
    if (i >= 35 && outside && evs.length === 0) continue; // 마지막 줄이 전부 다음달이면 비우기용 (그대로 둠)
    grid.appendChild(cell);
  }
}

function renderAll() {
  renderClock();
  renderMiniCal();
  renderToday();
  renderYear();
  renderWeek();
  renderMatrix();
  renderMonth();
}

/* ---------- 액션 ---------- */
function toggleDone(id) {
  const t = tasks.find((x) => x.id === id);
  if (!t) return;
  t.done = !t.done;
  save();
  renderAll();
}

/* ---------- 모달 ---------- */
let editingId = null;
const backdrop = document.getElementById('modalBackdrop');

function openAdd() {
  editingId = null;
  document.getElementById('modalTitle').textContent = '할 일 추가';
  document.getElementById('fTitle').value = '';
  document.getElementById('fDate').value = ymd(new Date());
  document.getElementById('fTime').value = '';
  setSeg('urgent');
  document.getElementById('btnDelete').hidden = true;
  showModal();
}

function openEdit(id) {
  const t = tasks.find((x) => x.id === id);
  if (!t) return;
  editingId = id;
  document.getElementById('modalTitle').textContent = '할 일 편집';
  document.getElementById('fTitle').value = t.title;
  document.getElementById('fDate').value = t.date || '';
  document.getElementById('fTime').value = t.time || '';
  setSeg(t.quad);
  document.getElementById('btnDelete').hidden = false;
  showModal();
}

function setSeg(v) {
  document.querySelectorAll('#fQuad .seg-btn').forEach((b) => {
    b.classList.toggle('active', b.dataset.v === v);
  });
}
function currentSeg() {
  const el = document.querySelector('#fQuad .seg-btn.active');
  return el ? el.dataset.v : 'urgent';
}

function showModal() {
  backdrop.hidden = false;
  setTimeout(() => document.getElementById('fTitle').focus(), 60);
}
function hideModal() { backdrop.hidden = true; }

function saveModal() {
  const title = document.getElementById('fTitle').value.trim();
  if (!title) { document.getElementById('fTitle').focus(); return; }
  const date = document.getElementById('fDate').value || null;
  const time = document.getElementById('fTime').value || null;
  const quad = currentSeg();
  if (editingId != null) {
    const t = tasks.find((x) => x.id === editingId);
    Object.assign(t, { title, date, time, quad });
  } else {
    const newId = tasks.reduce((mx, t) => Math.max(mx, t.id), 0) + 1;
    tasks.push({ id: newId, title, quad, date, time, done: false });
  }
  save();
  hideModal();
  renderAll();
}

function deleteModal() {
  if (editingId == null) return;
  tasks = tasks.filter((t) => t.id !== editingId);
  save();
  hideModal();
  renderAll();
}

/* ---------- 유틸 ---------- */
function escapeHtml(s) {
  return String(s).replace(/[&<>"']/g, (c) =>
    ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}

/* ---------- 이벤트 바인딩 ---------- */
document.getElementById('fab').addEventListener('click', openAdd);
document.getElementById('btnCancel').addEventListener('click', hideModal);
document.getElementById('btnSave').addEventListener('click', saveModal);
document.getElementById('btnDelete').addEventListener('click', deleteModal);
backdrop.addEventListener('click', (e) => { if (e.target === backdrop) hideModal(); });
document.querySelectorAll('#fQuad .seg-btn').forEach((b) =>
  b.addEventListener('click', () => setSeg(b.dataset.v)));
document.getElementById('fTitle').addEventListener('keydown', (e) => {
  if (e.key === 'Enter') saveModal();
});
document.getElementById('prevMonth').addEventListener('click', () => {
  viewMonth.setMonth(viewMonth.getMonth() - 1); renderMonth();
});
document.getElementById('nextMonth').addEventListener('click', () => {
  viewMonth.setMonth(viewMonth.getMonth() + 1); renderMonth();
});

/* 시계 매 분 갱신 */
renderAll();
setInterval(renderClock, 15000);
