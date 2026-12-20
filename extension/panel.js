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
  if (m.type === 'ss-ready') { ready = true; loaded = loading = null; check(); }
  else if (m.type === 'ss-loaded') { loading = null; loaded = m.ok === false ? null : m.url; }
  else if (m.type === 'ss-shot-done') shotBusy = false;
});

chrome.tabs.onActivated.addListener(i => { if (i.windowId === winId) check(); });
chrome.tabs.onUpdated.addListener((id, ch, t) => {
  if (t.active && t.windowId === winId && (ch.url || ch.status === 'complete')) check();
});

if (testWin) { winId = testWin; check(); }
else chrome.windows.getCurrent().then(w => { winId = w.id; check(); });

// Offline message
const show = () => { off.hidden = navigator.onLine; };
document.getElementById('retry').addEventListener('click', () => { if (navigator.onLine) app.src = app.src; show(); });
addEventListener('online', () => { app.src = app.src; show(); });
addEventListener('offline', show);
show();
