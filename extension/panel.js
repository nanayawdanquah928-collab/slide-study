// Slide study side panel: shows the tutor, sends it the PDF open in this window's
// current tab, and keeps telling it what the tab shows so it can follow the page.
const ORIGIN = 'https://nanayawdanquah928-collab.github.io';
const app = document.getElementById('app'), off = document.getElementById('off');
const testWin = +new URLSearchParams(location.search).get('win') || null; // used by automated tests only

let ready = false, winId = null, cur = null, loaded = null, loading = null;
let shotBusy = false, shotAt = 0, lastImg = '';
const typeCache = new Map();

const send = (m, transfer) => { if (ready) app.contentWindow.postMessage(m, ORIGIN, transfer || []); };
const fileAccess = () => chrome.extension.isAllowedFileSchemeAccess();

function fileName(url, title) {
  try {
    const last = decodeURIComponent(new URL(url).pathname.split('/').pop() || '');
    if (/\.pdf$/i.test(last)) return last;
  } catch (e) {}
  return (title || 'slides').replace(/\.pdf$/i, '') + '.pdf';
}

async function isPdf(url) {
  let u;
  try { u = new URL(url); } catch (e) { return false; }
  if (/\.pdf$/i.test(u.pathname)) return true;
  if (!/^https?:$/.test(u.protocol)) return false;
  if (typeCache.has(url)) return typeCache.get(url);
  let yes = false;
  try {
    const r = await fetch(url, { method: 'HEAD', credentials: 'include' });
    yes = /pdf/i.test(r.headers.get('content-type') || '');
  } catch (e) {}
  typeCache.set(url, yes);
  return yes;
}

const getBytes = url => new Promise((ok, no) => {
  const x = new XMLHttpRequest();
  x.open('GET', url);
  x.responseType = 'arraybuffer';
  x.withCredentials = true;
  x.onload = () => (x.status === 200 || x.status === 0) && x.response && x.response.byteLength
    ? ok(x.response) : no(new Error('status ' + x.status));
  x.onerror = () => no(new Error('network error'));
  x.send();
});

async function activeTab() {
  const [t] = await chrome.tabs.query({ active: true, windowId: winId });
  return t;
}

async function check() {
  if (!ready || winId == null) return;
  const t = await activeTab();
  const url = (t && t.url) || '';
  if (!(await isPdf(url))) { cur = null; send({ type: 'ss-status', state: 'nopdf' }); return; }
  if (url.startsWith('file:') && !(await fileAccess())) { cur = null; send({ type: 'ss-status', state: 'nofile' }); return; }
  cur = url;
  if (url === loading) return;
  if (url === loaded) { lastImg = ''; return; }
  loading = url;
  const name = fileName(url, t.title);
  send({ type: 'ss-status', state: 'loading', name });
  try {
    const buf = await getBytes(url);
    if (cur !== url) { loading = null; return; }
    lastImg = '';
    send({ type: 'ss-file', url, name, buf }, [buf]);
  } catch (e) {
    loading = null;
    send({ type: 'ss-status', state: 'error', text: "Couldn't read this PDF. Try downloading it, then open the downloaded file." });
  }
}

// Every second or so, look at the PDF tab and let the tutor work out the page.
setInterval(async () => {
  if (shotBusy && Date.now() - shotAt > 8000) shotBusy = false;
  if (!ready || !cur || cur !== loaded || shotBusy || (document.hidden && !testWin)) return;
  try {
    const t = await activeTab();
    if (!t || t.url !== cur) { check(); return; }
    shotBusy = true; shotAt = Date.now();
    const img = await chrome.tabs.captureVisibleTab(winId, { format: 'jpeg', quality: 85 });
    if (img === lastImg) { shotBusy = false; return; }
    lastImg = img;
    send({ type: 'ss-shot', img });
  } catch (e) { shotBusy = false; }
}, 1200);

addEventListener('message', e => {
  if (e.source !== app.contentWindow || e.origin !== ORIGIN) return;
  const m = e.data || {};
  if (m.type === 'ss-ready') { ready = true; loaded = loading = null; send({ type: 'ss-hello' }); check(); }
  else if (m.type === 'ss-ai') askClaude(m);
  else if (m.type === 'ss-ai-stop') { const c = running.get(m.id); if (c) c.abort(); }
  else if (m.type === 'ss-keyui') showKey(true);
  else if (m.type === 'ss-loaded') { loading = null; loaded = m.ok === false ? null : m.url; }
  else if (m.type === 'ss-shot-done') shotBusy = false;
});

chrome.tabs.onActivated.addListener(i => { if (i.windowId === winId) check(); });
chrome.tabs.onUpdated.addListener((id, ch, t) => {
  if (t.active && t.windowId === winId && (ch.url || ch.status === 'complete')) check();
});

if (testWin) { winId = testWin; check(); }
else chrome.windows.getCurrent().then(w => { winId = w.id; check(); });

// ---------- Claude, with the student's own API key ----------
const API = 'https://api.anthropic.com/v1';
const MODEL = 'claude-opus-5-5';
const store = chrome.storage.local;
const running = new Map();
let noFallbacks = false; // set if the API ever rejects the fallback option
const kb = document.getElementById('keybox'), kf = document.getElementById('kform'), kin = document.getElementById('key'),
  kerr = document.getElementById('kerr'), ksave = document.getElementById('ksave');

const headers = key => ({
  'x-api-key': key, 'anthropic-version': '2023-06-01',
  'anthropic-dangerous-direct-browser-access': 'true', 'content-type': 'application/json'
});

function load(mode) {
  const want = ORIGIN + '/slide-study/?panel=1' + (mode === 'claude' ? '&api=1' : '');
  ready = false; app.src = want;
}

async function start() {
  const { key, mode } = await store.get(['key', 'mode']);
  if (mode === 'free') load('free');
  else if (key) load('claude');
  else showKey(false);
}

async function showKey(fromApp) {
  const { key } = await store.get('key');
  kerr.textContent = ''; kin.value = '';
  kin.placeholder = key ? 'Paste a new key to replace yours' : 'sk-ant-…';
  document.getElementById('kdel').hidden = !key;
  document.getElementById('kback').hidden = !(fromApp && app.src);
  document.getElementById('kfree').hidden = false;
  kb.hidden = false; kin.focus();
}

kf.addEventListener('submit', async e => {
  e.preventDefault();
  const key = kin.value.trim().replace(/\s+/g, '');
  if (!key) { kerr.textContent = 'Paste your key first.'; return; }
  if (!key.startsWith('sk-ant-')) { kerr.textContent = "That doesn't look like a Claude API key. It should start with sk-ant-"; return; }
  ksave.disabled = true; ksave.textContent = 'Checking your key…'; kerr.textContent = '';
  try {
    const r = await fetch(API + '/models?limit=1', { headers: headers(key) });
    if (r.status === 401 || r.status === 403) throw new Error("That key didn't work. Copy it again from console.anthropic.com and paste it here.");
    if (!r.ok && r.status !== 429 && r.status < 500) throw new Error('Claude said: ' + (await errMsg(r)));
    await store.set({ key, mode: 'claude' });
    kin.value = ''; kb.hidden = true; load('claude');
  } catch (x) {
    kerr.textContent = x instanceof TypeError ? "Couldn't reach Claude. Check your internet, then try again." : x.message;
  } finally { ksave.disabled = false; ksave.textContent = 'Save and use Claude'; }
});
document.getElementById('kfree').addEventListener('click', async () => {
  await store.set({ mode: 'free' }); kb.hidden = true;
  if (!app.src || app.src.includes('api=1')) load('free');
});
document.getElementById('kdel').addEventListener('click', async () => {
  await store.remove('key'); await store.set({ mode: 'free' }); kb.hidden = true; load('free');
});
document.getElementById('kback').addEventListener('click', () => { kb.hidden = true; });

async function errMsg(r) {
  try { const j = await r.json(); return (j.error && j.error.message) || r.statusText; } catch (e) { return r.statusText || ('error ' + r.status); }
}

function toBlocks(input, images) {
  const imgs = (images || []).map(d => {
    const c = d.indexOf(',');
    return { type: 'image', source: { type: 'base64', media_type: d.slice(5, d.indexOf(';')), data: d.slice(c + 1) } };
  });
  let msgs = typeof input === 'string' ? [{ role: 'user', content: input }]
    : input.map(m => ({ role: m.role, content: m.content }));
  if (imgs.length) {
    const i = msgs.findIndex(m => m.role === 'user');
    msgs[i] = { role: 'user', content: [...imgs, { type: 'text', text: String(msgs[i].content) }] };
  }
  return msgs;
}

function parseJson(t) {
  t = t.trim().replace(/^```(?:json)?\s*/i, '').replace(/```\s*$/, '');
  try { return JSON.parse(t); } catch (e) {}
  const a = t.indexOf('{'), b = t.lastIndexOf('}');
  if (a >= 0 && b > a) return JSON.parse(t.slice(a, b + 1));
  throw new Error('bad json');
}

async function askClaude(m) {
  const id = m.id, reply = x => send({ id, ...x });
  const fail = (code, message) => reply({ type: 'ss-ai-err', code, message });
  const { key } = await store.get('key');
  if (!key) { fail('nokey', 'Add your Claude API key first.'); showKey(true); return; }
  const body = {
    model: MODEL, max_tokens: m.json ? 16000 : 8000, stream: true,
    output_config: { effort: 'medium' },
    cache_control: { type: 'ephemeral' },
    messages: toBlocks(m.input, m.images)
  };
  if (m.json) body.system = 'Reply with one valid JSON object only. No Markdown fences and no other text.';
  const ctl = new AbortController(); running.set(id, ctl);
  try {
    let r, tries = 0;
    for (;;) {
      const b = { ...body }, h = headers(key);
      if (!noFallbacks) { b.fallbacks = 'default'; h['anthropic-beta'] = 'server-side-fallback-2026-07-01'; }
      r = await fetch(API + '/messages', { method: 'POST', headers: h, body: JSON.stringify(b), signal: ctl.signal });
      if (r.ok) break;
      const msg = await errMsg(r);
      if (r.status === 400 && !noFallbacks && /fallback|beta/i.test(msg)) { noFallbacks = true; continue; }
      if ((r.status === 529 || r.status >= 500) && tries++ < 2) { await new Promise(ok => setTimeout(ok, 1500 * tries)); continue; }
      if (r.status === 401 || r.status === 403) return fail('badkey', "Your Claude key didn't work. Tap Claude at the top to paste it again.");
      if (/credit balance|billing/i.test(msg)) return fail('nocredit', 'Your Claude account is out of credit. Add some under Billing on console.anthropic.com, then try again.');
      if (r.status === 429) return fail('rate_limited', 'Too many questions at once. Wait a minute, then try again.');
      if (r.status === 529 || r.status >= 500) return fail('busy', 'Claude is very busy right now. Try again in a minute.');
      if (r.status === 413 || /too long|too large|prompt is too/i.test(msg)) return fail('toolong', 'These slides are too big to send in one go. Try a smaller PDF.');
      return fail('api', 'Claude said: ' + msg);
    }
    // Read the streamed answer
    const rd = r.body.getReader(), dec = new TextDecoder();
    let buf = '', text = '', stop = '', last = 0;
    for (;;) {
      const { value, done } = await rd.read();
      if (done) break;
      buf += dec.decode(value, { stream: true });
      let i;
      while ((i = buf.indexOf('\n\n')) >= 0) {
        const chunk = buf.slice(0, i); buf = buf.slice(i + 2);
        const line = chunk.split('\n').find(l => l.startsWith('data:'));
        if (!line) continue;
        let ev; try { ev = JSON.parse(line.slice(5)); } catch (e) { continue; }
        if (ev.type === 'content_block_delta' && ev.delta && ev.delta.type === 'text_delta') {
          text += ev.delta.text;
          if (!m.json && Date.now() - last > 80) { last = Date.now(); reply({ type: 'ss-ai-text', text }); }
        } else if (ev.type === 'message_delta' && ev.delta && ev.delta.stop_reason) stop = ev.delta.stop_reason;
        else if (ev.type === 'error') {
          const em = (ev.error && ev.error.message) || '';
          return fail(/overload/i.test(em) ? 'busy' : 'api', /overload/i.test(em) ? 'Claude is very busy right now. Try again in a minute.' : 'Claude stopped: ' + em);
        }
      }
    }
    if (stop === 'refusal') return fail('refusal', "Claude won't answer that one. Try asking it a different way.");
    if (m.json) {
      let data;
      try { data = parseJson(text); } catch (e) { return fail('api', 'Claude sent back something unreadable. Try again.'); }
      reply({ type: 'ss-ai-done', data });
    } else {
      if (!text.trim()) return fail('api', 'Claude sent back an empty answer. Try again.');
      reply({ type: 'ss-ai-done', text });
    }
  } catch (x) {
    if (x && x.name === 'AbortError') return fail('stopped', 'Stopped.');
    fail('net', "Couldn't reach Claude. Check your internet, then try again.");
  } finally { running.delete(id); }
}

start();

// Offline message
const show = () => { off.hidden = navigator.onLine; };
document.getElementById('retry').addEventListener('click', () => { if (navigator.onLine && app.src) app.src = app.src; show(); });
addEventListener('online', () => { if (app.src) app.src = app.src; show(); });
addEventListener('offline', show);
show();
