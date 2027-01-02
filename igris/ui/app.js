{
const $ = id => document.getElementById(id);
let state = null, quiet = 0, still = 0, grown = '';

const post = async (path, body = {}) => {
  const r = await fetch('/api/' + path, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)});
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(d.error || 'Igris did not answer.');
  return d;
};
const el = (tag, text, cls) => { const e = document.createElement(tag); if (text) e.textContent = text; if (cls) e.className = cls; return e; };

// his words: one line at a time, like in a film
const say = (text, stay, small) => {
  clearTimeout(quiet);
  $('say').replaceChildren(text); if (small) $('say').append(el('small', small));
  document.body.classList.add('talking');
  if (!stay) quiet = setTimeout(hush, Math.max(5000, text.length * 75));
};
const hush = () => { clearTimeout(quiet); document.body.classList.remove('talking'); if (state?.pending) ask(); };
const ask = () => say(state.pending.ask, true, state.voice ? 'Say yes or no' : 'Press Y for yes or N for no');

// the room behind
const open = page => {
  if (!page) return $('room').close();
  for (const s of document.querySelectorAll('#room section')) s.hidden = s.id !== page;
  for (const b of document.querySelectorAll('nav button')) b.dataset.page === page ? b.setAttribute('aria-current', 'page') : b.removeAttribute('aria-current');
  if (!$('room').open) $('room').showModal();
};
for (const b of document.querySelectorAll('nav button')) b.onclick = () => open(b.dataset.page);
$('room').onclick = e => { if (e.target === $('room')) open(''); };

// typing anywhere does the same as speaking
const answer = yes => post('answer', {id: state.pending.id, yes}).catch(() => {});
addEventListener('keydown', e => {
  if ($('room').open || e.ctrlKey || e.altKey || e.metaKey) return;  // Esc closes the room by itself
  if (e.target === $('line')) {
    if (e.key === 'Escape') { $('line').value = ''; $('line').hidden = true; }
    if (e.key === 'Enter') {
      const text = $('line').value.trim();
      $('line').value = ''; $('line').hidden = true;
      if (text) post('say', {text}).catch(x => say(x.message));
    }
    return;
  }
  if (e.key === 'Escape') { e.preventDefault(); return open('brain'); }
  if (e.key.length !== 1 || e.key === ' ') return;
  if (state?.pending && /^[yn]$/i.test(e.key)) { e.preventDefault(); return answer(/y/i.test(e.key)); }
  $('line').hidden = false; $('line').focus();
});
$('line').onblur = () => { if (!$('line').value) $('line').hidden = true; };
addEventListener('mousemove', () => { document.body.classList.add('moving'); clearTimeout(still); still = setTimeout(() => document.body.classList.remove('moving'), 2500); });
document.addEventListener('visibilitychange', () => { if (!document.hidden) document.title = 'Igris'; });
const chime = () => { try {
  const c = new AudioContext(), g = c.createGain(); g.connect(c.destination); g.gain.setValueAtTime(.18, c.currentTime); g.gain.exponentialRampToValueAtTime(.001, c.currentTime + 1.4);
  for (const f of [392, 587]) { const o = c.createOscillator(); o.frequency.value = f; o.connect(g); o.start(); o.stop(c.currentTime + 1.4); }
} catch { /* no sound is fine */ } };

// lists: the second press on the red button is the Monarch's yes
const remove = (word, go) => {
  const b = el('button', word);
  b.type = 'button';
  b.onclick = () => { if (b.dataset.sure) { b.disabled = true; go().catch(() => {}).finally(() => { b.disabled = false; }); } else { b.dataset.sure = 1; b.textContent = 'Sure?'; b.classList.add('sure'); setTimeout(() => { delete b.dataset.sure; b.textContent = word; b.classList.remove('sure'); }, 4000); } };
  return b;
};
const list = (ul, rows, empty, make) => {
  const key = JSON.stringify(rows);
  if (ul.dataset.key === key) return;
  ul.dataset.key = key;
  ul.replaceChildren(...(rows.length ? rows.map(make) : [el('li', empty)]));
};
const item = (text, small, ...more) => { const li = el('li'), s = el('span', text); if (small) s.append(el('small', small)); li.append(s, ...more); return li; };
$('meform').onsubmit = async e => {
  e.preventDefault();
  try { await post('settings', {me: $('me').value}); $('setsay').textContent = 'Saved.'; } catch (x) { $('setsay').textContent = x.message; }
};

// repair
const job = (id, path) => { $(id).onclick = async () => {
  for (const b of ['docheck', 'dorepair', 'doupdate', 'dotricks']) $(b).disabled = true;
  $('healthsay').textContent = 'Looking.';
  try { $('healthsay').textContent = (await post(path)).text; if (path === 'check_update' && state.new_version) { await post('install_update'); open(''); } }
  catch (x) { $('healthsay').textContent = x.message; }
  for (const b of ['docheck', 'dorepair', 'doupdate', 'dotricks']) $(b).disabled = false;
}; };
job('docheck', 'check_self'); job('dorepair', 'repair_self'); job('doupdate', 'check_update'); job('dotricks', 'test_tricks');

// brain
const brains = rows => {
  const box = $('brains');
  if (!box.children.length) for (const b of rows) {
    const d = el('div', '', 'brain'), p = el('p'), f = el('form', '', 'row'), i = el('input'), s = el('button', 'Save key'), a = el('a', 'Get a free key');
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

// voice
const hearHim = async (id, out) => {
  out.textContent = 'Listen.';
  try { const r = await post('try_voice', {id}); out.textContent = r.problem ? 'Problem: ' + r.problem + '.' : 'That was this voice.'; } catch (x) { out.textContent = x.message; }
};
const voice = s => {
  const v = s.speech, e = $('voicesay');
  if (!v) return e.textContent = 'His voice part did not start. The reason is in igris.log.';
  e.textContent = v.possible ? 'Not possible here: ' + v.possible + '.' : v.fetching !== null ? 'Fetching his voice: ' + Math.round(v.fetching * 100) + ' percent.' : !v.there ? 'His voice is not on this laptop yet. It is one download of about 700 MB.'
    : v.trouble ? v.trouble[0].toUpperCase() + v.trouble.slice(1) + '.' : !v.up ? 'He is getting ready.' : !v.listen ? 'The microphone is off.' : v.mic === 'ok' ? 'He hears you.' : v.mic ? 'He does not hear you: ' + v.mic + '.' : 'Looking for the microphone.';
  $('voiceget').hidden = !!v.possible || v.there || v.fetching !== null;
  $('talk').checked = v.talk; $('listen').checked = v.listen;
  list($('voicelist'), v.voices, 'They show up here when his voice is in place.', x => {
    const left = x.limit ? (x.limit - x.used).toLocaleString('en') + ' of ' + x.limit.toLocaleString('en') + ' letters left this month.' : '';
    const say = x.problem ? 'Problem: ' + x.problem + '.' : x.ready ? 'Ready. ' + left : left || 'Needs a key.', li = item(x.name, say), b = el('button', 'Hear it');
    b.type = 'button'; b.onclick = () => hearHim(x.id, li.querySelector('small')); li.append(b);
    return li;
  });
  if (!$('elevensay').textContent || !$('elevensay').dataset.busy) $('elevensay').textContent = 'Only you can make it: sign in at elevenlabs.io with the account that has the voice Igris, make a key that may use Text to Speech, and paste it here. It is locked with your Windows account.';
};
$('getvoice').onclick = async () => { try { await post('set_up_voice'); } catch (x) { $('voicesay').textContent = x.message; } };
for (const k of ['talk', 'listen']) $(k).onchange = () => post('settings', {[k]: $(k).checked}).catch(() => {});
$('elevendrop').append(remove('Remove', () => post('key', {id: 'elevenlabs', key: ''})));
$('elevenform').onsubmit = async e => {
  e.preventDefault(); const k = $('elevenkey'), out = $('elevensay'); if (!k.value.trim()) return;
  out.dataset.busy = 1; out.textContent = 'Trying the key. You should hear him in a moment.';
  try { const r = await post('key', {id: 'elevenlabs', key: k.value}); k.value = ''; out.textContent = r.problem ? 'Saved, but there is a problem: ' + r.problem + '.' : 'Saved. That was his real voice.'; } catch (x) { out.textContent = x.message; }
};

// what he sees: the pages of his hidden helpers, or the screen he works on. Each picture asks for the next one when it has arrived.
let gone = 0;
const look = (img, n) => {
  const next = new Image();
  next.onload = () => { if (!img.isConnected) return; img.src = next.src; img.parentElement.classList.add('seen'); setTimeout(() => look(img, n), 350); };
  next.onerror = () => { if (img.isConnected) setTimeout(() => look(img, n), 500); };
  next.src = '/api/eye/' + n + '?' + Date.now();
};
const eyes = labels => {
  const box = $('panes');
  clearTimeout(gone);
  if (!labels.length) { gone = setTimeout(() => { box.replaceChildren(); box.hidden = true; $('blind').hidden = false; }, 1200); return; }
  box.hidden = false; $('blind').hidden = true;
  while (box.children.length > labels.length) box.lastChild.remove();
  labels.forEach((label, n) => {
    let f = box.children[n];
    if (!f) { f = el('figure'); const img = el('img'); img.alt = ''; f.append(img, el('figcaption')); box.append(f); look(img, n); }
    if (f.lastChild.textContent !== label) f.lastChild.textContent = label;
  });
  box.dataset.n = Math.min(labels.length, 4);
};

const draw = s => {
  const asked = state?.pending?.id;
  state = {...state, ...s};
  document.body.dataset.mood = !s.awake ? 'resting' : s.mood === 'resting' ? 'calm' : s.mood;
  $('call').textContent = s.voice ? 'Say Arise' : 'Type Arise, then press Enter';
  if (s.pending && s.pending.id !== asked) ask(); else if (!s.pending && asked) hush();
  list($('facts'), s.facts, 'Nothing yet. Tell him something about your home.', f => item(f.text, {place: 'Place', person: 'Person', thing: 'Thing', habit: 'Habit', other: 'Other'}[f.about], remove('Forget', () => post('forget', {id: f.id}))));
  list($('orderlist'), s.orders, 'No orders yet.', o => item(o.text, o.time ? (o.repeat === 'daily' ? 'Every day at ' : o.day ? 'On ' + o.day + ' at ' : 'Once at ') + o.time : 'Always', remove('Cancel', () => post('cancel_order', {id: o.id}))));
  list($('toollist'), s.tools, 'No tools yet. They come by themselves when something took long.', t => item(t.name, 'Say "' + t.say + '". Used ' + t.uses + (t.uses === 1 ? ' time' : ' times') + (t.seconds ? ', ' + t.seconds + ' seconds instead of ' + t.before : '') + '.', remove('Forget', () => post('forget_tool', {id: t.id}))));
  list($('speedlist'), s.speed, 'Nothing measured yet.', r => item(r[0], '', el('b', r[1] + ' s')));
  eyes(s.sees || []);
  $('owl').checked = s.owl;
  list($('rulelist'), s.rules, '', r => item(r[0], r[1]));
  list($('healthlist'), s.health, 'Not checked yet.', h => { const li = item(h.name, h.text); li.className = h.ok ? 'ok' : 'bad'; return li; });
  $('version').textContent = 'Version ' + s.version + (s.new_version ? '. Version ' + s.new_version + ' is ready.' : '');
  brains(s.brains); voice(s);
  if (document.activeElement !== $('me')) $('me').value = s.me;
};
$('auto').onchange = () => post('settings', {autostart: $('auto').checked}).catch(x => { $('setsay').textContent = x.message; });
$('owl').onchange = () => post('settings', {owl: $('owl').checked}).catch(x => { $('setsay').textContent = x.message; });
$('restore').append(remove('Bring back the last copy', async () => { $('healthsay').textContent = (await post('restore_backup')).text; }));
$('clear').append(remove('Clear our talk', () => post('clear_talk')));
$('icon').onclick = async () => { $('setsay').textContent = 'One moment.'; try { $('setsay').textContent = (await post('icon')).text; } catch (x) { $('setsay').textContent = x.message; } };
$('quit').onclick = async () => { await post('quit').catch(() => {}); };

let lost = false;
const load = async () => {
  const r = await fetch('/api/state');
  if (!r.ok) throw new Error();
  const s = await r.json();
  if (state && state.version !== s.version) return location.reload();  // he has updated himself
  draw(s);
  $('autorow').hidden = s.autostart === null; $('auto').checked = !!s.autostart;
  if (lost) { lost = false; hush(); }
};
const ears = new EventSource('/api/events');
ears.addEventListener('hello', () => load().catch(() => {}));
ears.addEventListener('state', e => draw(JSON.parse(e.data)));
ears.addEventListener('talk', e => {
  const m = JSON.parse(e.data);
  grown = '';
  if (m.who === 'me') return;
  if (m.who === 'reminder') { chime(); if (document.hidden) document.title = 'Reminder from Igris'; }
  if (!state?.pending) say(m.text, m.who === 'reminder');
});
ears.addEventListener('part', e => { if (!state?.pending) say(grown = (grown + ' ' + JSON.parse(e.data)).trim(), true); });  // one of several answers, before the others are there
ears.addEventListener('page', e => open(JSON.parse(e.data)));
if (document.getElementById(location.hash.slice(1))?.matches('#room section')) { open(location.hash.slice(1)); history.replaceState(null, '', '/'); }
ears.onerror = () => { lost = true; document.body.dataset.mood = 'resting'; $('call').textContent = ''; say('Igris is not running. Open him with his icon on your desktop.', true); };
}
