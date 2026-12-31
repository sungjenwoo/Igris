{
const $ = id => document.getElementById(id);
let state = null, shown = 0;

const post = async (path, body = {}) => {
  const r = await fetch('/api/' + path, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)});
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(d.error || 'Igris did not answer.');
  return d;
};
const el = (tag, text, cls) => { const e = document.createElement(tag); if (text) e.textContent = text; if (cls) e.className = cls; return e; };

// Igris's face
const face = async (name, again) => {
  if ($('helm').dataset.face === name && !again) return;
  $('helm').dataset.face = name;
  if (name && !name.endsWith('.svg')) { const i = el('img'); i.src = '/design/' + name + '?' + Date.now(); i.alt = ''; return $('helm').replaceChildren(i); }
  const svg = new DOMParser().parseFromString(await (await fetch(name ? '/design/' + name : '/igris.svg')).text(), 'image/svg+xml').documentElement;
  $('helm').replaceChildren(document.importNode(svg, true));
};

// his colours
const dark = c => [1, 3, 5].reduce((n, i, k) => n + parseInt(c.slice(i, i + 2), 16) * [.299, .587, .114][k], 0) < 150;
const look = l => {
  const st = document.documentElement.style;
  for (const k of ['side', 'red']) l[k] ? st.setProperty('--' + k, l[k]) : st.removeProperty('--' + k);
  l.side ? st.setProperty('--onside', dark(l.side) ? '#fff' : '#15171a') : st.removeProperty('--onside');
  for (const [k, first] of [['side', '#8e1024'], ['red', '#d3223b']]) if (document.activeElement !== $(k)) $(k).value = l[k] || first;
};

// pages
const open = page => {
  for (const s of document.querySelectorAll('main section')) s.hidden = s.id !== page;
  for (const b of document.querySelectorAll('nav button')) b.dataset.page === page ? b.setAttribute('aria-current', 'page') : b.removeAttribute('aria-current');
  if (page === 'talk') { $('log').scrollTop = $('log').scrollHeight; $('words').focus(); }
};
for (const b of document.querySelectorAll('nav button')) b.onclick = () => open(b.dataset.page);

// talk
const line = m => {
  if (m.id <= shown) return;
  shown = m.id;
  const d = el('div', m.text, m.who), t = el('time', new Date(m.at * 1000).toLocaleString([], {day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit'}));
  d.append(t); $('log').append(d); $('log').scrollTop = $('log').scrollHeight;
  document.title = m.who === 'reminder' && document.hidden ? 'Reminder from Igris' : 'Igris';
};
document.addEventListener('visibilitychange', () => { if (!document.hidden) document.title = 'Igris'; });
const chime = () => { try {
  const c = new AudioContext(), g = c.createGain(); g.connect(c.destination); g.gain.setValueAtTime(.18, c.currentTime); g.gain.exponentialRampToValueAtTime(.001, c.currentTime + 1.4);
  for (const f of [392, 587]) { const o = c.createOscillator(); o.frequency.value = f; o.connect(g); o.start(); o.stop(c.currentTime + 1.4); }
} catch { /* no sound is fine */ } };

$('say').onsubmit = async e => {
  e.preventDefault();
  const text = $('words').value.trim();
  if (!text) return;
  $('words').value = '';
  try { await post('say', {text}); } catch { $('words').value = text; }
};
$('wake').onclick = () => { open('talk'); post(state?.awake ? 'rest' : 'wake').catch(() => {}); };
$('yes').onclick = () => post('answer', {id: state.pending.id, yes: true}).catch(() => {});
$('no').onclick = () => post('answer', {id: state.pending.id, yes: false}).catch(() => {});

// lists: the second press on the red button is the Monarch's yes
const remove = (word, go) => {
  const b = el('button', word);
  b.type = 'button';
  b.onclick = () => { if (b.dataset.sure) { b.disabled = true; go().catch(() => {}).finally(() => { b.disabled = false; }); } else { b.dataset.sure = 1; b.textContent = 'Sure?'; b.classList.add('main'); setTimeout(() => { delete b.dataset.sure; b.textContent = word; b.classList.remove('main'); }, 4000); } };
  return b;
};
const list = (ul, rows, empty, make) => {
  const key = JSON.stringify(rows);
  if (ul.dataset.key === key) return;
  ul.dataset.key = key;
  ul.replaceChildren(...(rows.length ? rows.map(make) : [el('li', empty)]));
};
const item = (text, small, ...more) => { const li = el('li'), s = el('span', text); if (small) s.append(el('small', small)); li.append(s, ...more); return li; };
const send = (form, err, path, body, clear) => {
  $(form).onsubmit = async e => {
    e.preventDefault(); $(err).textContent = '';
    try { await post(path, body()); clear?.(); } catch (x) { $(err).textContent = x.message; }
  };
};
send('addfact', 'facterr', 'remember', () => ({text: $('fact').value, about: $('about').value}), () => { $('fact').value = ''; });
send('addorder', 'ordererr', 'add_order', () => ({text: $('order').value, time: $('time').value, repeat: $('repeat').value}), () => { $('order').value = ''; $('time').value = ''; });
send('meform', 'moreerr', 'settings', () => ({me: $('me').value}));

// repair
const job = (id, path) => { $(id).onclick = async () => {
  for (const b of ['check', 'repair', 'update']) $(b).disabled = true;
  $('healthsay').textContent = 'Looking.';
  try { $('healthsay').textContent = (await post(path)).text; if (path === 'check_update' && state.new_version) { await post('install_update'); open('talk'); } }
  catch (x) { $('healthsay').textContent = x.message; }
  for (const b of ['check', 'repair', 'update']) $(b).disabled = false;
}; };
job('check', 'check_self'); job('repair', 'repair_self'); job('update', 'check_update');

// brain
const brains = rows => {
  const box = $('brains');
  if (!box.children.length) for (const b of rows) {
    const d = el('div', '', 'brain'), p = el('p'), f = el('form', '', 'row'), i = el('input'), s = el('button', 'Save key', 'main'), a = el('a', 'Get a free key');
    d.id = 'b-' + b.id; i.type = 'password'; i.autocomplete = 'off'; i.id = 'k-' + b.id; i.placeholder = 'Paste the key here'; i.setAttribute('aria-label', b.name + ' key');
    a.href = b.get; a.target = '_blank'; a.rel = 'noreferrer';
    f.append(i, s, remove('Remove', () => post('key', {id: b.id, key: ''})), a);
    f.onsubmit = async e => {
      e.preventDefault(); if (!i.value.trim()) return;
      s.disabled = true; p.textContent = 'Trying the key.';
      try { const r = await post('key', {id: b.id, key: i.value}); i.value = ''; if (r.problem) p.textContent = 'Saved, but there is a problem: ' + r.problem + '.'; }
      catch (x) { p.textContent = x.message; }
      s.disabled = false;
    };
    d.append(el('b', b.name), p, f); box.append(d);
  }
  for (const b of rows) {
    const t = b.problem ? 'Problem: ' + b.problem + '.' : b.key ? 'Key saved.' + (b.model ? ' Uses ' + b.model + '.' : '') : 'No key yet.';
    $('b-' + b.id).querySelector('p').textContent = t;
    $('b-' + b.id).querySelectorAll('button')[1].hidden = !b.key;
  }
};

const MOODS = {resting: 'Resting', calm: 'Awake and on guard', thinking: 'Thinking'};
const draw = s => {
  state = {...state, ...s};
  document.body.dataset.mood = s.awake || s.mood === 'thinking' ? s.mood : 'resting';
  $('mood').textContent = MOODS[document.body.dataset.mood] || 'Awake and on guard';
  $('wake').textContent = s.awake ? 'Rest' : 'Arise';
  $('words').placeholder = s.awake ? 'Talk to Igris' : 'Type Arise to wake him';
  $('ask').hidden = !s.pending; if (s.pending) $('ask').firstElementChild.textContent = s.pending.ask;
  list($('facts'), s.facts, 'Nothing yet. Tell him something about your home.', f => item(f.text, {place: 'Place', person: 'Person', thing: 'Thing', habit: 'Habit', other: 'Other'}[f.about], remove('Forget', () => post('forget', {id: f.id}))));
  list($('orderlist'), s.orders, 'No orders yet.', o => item(o.text, o.time ? (o.repeat === 'daily' ? 'Every day at ' : 'Once at ') + o.time : 'Always', remove('Cancel', () => post('cancel_order', {id: o.id}))));
  list($('rulelist'), s.rules, '', r => item(r[0], r[1]));
  list($('healthlist'), s.health, 'Not checked yet.', h => { const li = item(h.name, h.text); li.className = h.ok ? 'ok' : 'bad'; return li; });
  $('version').textContent = 'Version ' + s.version + (s.new_version ? '. Version ' + s.new_version + ' is ready.' : '');
  brains(s.brains); look(s.look);
  if (document.activeElement !== $('me')) $('me').value = s.me;
};
$('auto').onchange = () => post('settings', {autostart: $('auto').checked}).catch(x => { $('moreerr').textContent = x.message; });
$('restore').append(remove('Bring back the last copy', async () => { $('healthsay').textContent = (await post('restore_backup')).text; }));
$('clear').append(remove('Clear our talk', () => post('clear_talk')));
$('pick').onclick = () => $('file').click();
$('file').onchange = async () => {
  const f = $('file').files[0]; $('file').value = '';
  if (!f) return;
  if (f.size > 12e6) { $('looksay').textContent = 'That picture is too big. Please choose one under 12 MB.'; return; }
  try {
    const r = await fetch('/api/face', {method: 'POST', headers: {'Content-Type': 'application/octet-stream'}, body: f}), d = await r.json();
    if (!r.ok) throw new Error(d.error);
    await face(d.face, true); $('looksay').textContent = 'This is my new face.';
  } catch (x) { $('looksay').textContent = x.message || 'That did not work.'; }
};
for (const k of ['side', 'red']) $(k).onchange = () => post('settings', {look: {[k]: $(k).value}}).catch(() => {});
$('first').onclick = async () => { await post('first_look'); await face('', true); $('looksay').textContent = 'My first look is back.'; };
$('design').onclick = async () => { $('looksay').textContent = 'The folder is ' + (await post('design')).folder; };
$('icon').onclick = async () => { $('iconsay').textContent = 'One moment.'; try { $('iconsay').textContent = (await post('icon')).text; } catch (x) { $('iconsay').textContent = x.message; } };
$('fresh').onclick = () => location.reload();
$('quit').onclick = async () => { await post('quit').catch(() => {}); };

const load = async () => {
  const r = await fetch('/api/state');
  if (!r.ok) throw new Error();
  const s = await r.json();
  if (state && state.version !== s.version) return location.reload();  // he has updated himself
  draw(s); s.talk.forEach(line); face(s.face);
  $('autorow').hidden = s.autostart === null; $('auto').checked = !!s.autostart;
  $('gone').hidden = true;
};
const ears = new EventSource('/api/events');
ears.addEventListener('hello', () => load().catch(() => {}));
ears.addEventListener('state', e => draw(JSON.parse(e.data)));
ears.addEventListener('talk', e => { const m = JSON.parse(e.data); line(m); if (m.who === 'reminder') { chime(); open('talk'); } });
ears.addEventListener('cleared', () => { shown = 0; $('log').replaceChildren(); load().catch(() => {}); });
ears.onerror = () => { $('gone').hidden = false; };
open('talk');
}
