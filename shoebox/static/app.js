import { $, h, fill, api, toast, busy, passing, patiently, captionField, dateFields, nameFields, MONTHS } from './common.js';

let S = null, stream = null;
const table = $('#scan'), MB = 1048576;
const put = (...kids) => { table.replaceChildren(h('div.table', {}, ...kids)); };
const top = (title, ...right) => h('div.top', {}, h('h2', {}, title), h('div.row', {}, ...right));
const over = () => h('button.quiet', { onclick: start }, 'Start over');
const jump = () => table.scrollIntoView({ behavior: matchMedia('(prefers-reduced-motion:reduce)').matches ? 'auto' : 'smooth' });

// ---- the box -----------------------------------------------------------------------------------------------------

const shelf = () => S.archive.name || 'the archive';               // Box or Tigris, whichever is really in use
let shown = null, waiting = null, edits = null;                     // the public shelf, the photos waiting in Box, and changes read from the family timeline
const inBox = () => S.archive.name === 'Box';
async function load() { S = await api('/api/state'); draw(); if (S.folder?.running) follow(); if (S.search_soon) searchBack(); }
async function fromBox() {                                  // once per visit. After that, only when a button is pressed
  if (S.owner) { if (inBox() && !waiting) { waiting = await api('/api/to-date', {}).catch(e => ({ error: e.message })); draw(); } return; }
  if (shown) return; const got = await patiently(() => api('/api/samples'), { stop: () => S.owner, wait: r => { if (r && !shown) { shown = r; draw(); } } }).catch(() => null); if (got) { shown = got; draw(); }
}

function draw() {
  try { S.owner ? localStorage.setItem('shoebox-owner', '1') : localStorage.removeItem('shoebox-owner'); } catch { } delete document.documentElement.dataset.owner;      // theme.js looks at this on the next visit
  const all = (S.owner ? S.family : [...S.demo.filter(p => !shown || shown.ids.includes(p.id)), ...S.mine]).slice().sort((a, b) => a.taken_at.localeCompare(b.taken_at));
  const ys = all.map(p => +p.taken_at.slice(0, 4));
  $('#span').textContent = ys.length ? (ys[0] === ys.at(-1) ? ys[0] : `${ys[0]}–${ys.at(-1)}`) : 'Empty'; $('#many').textContent = all.length;
  const peek = $('#peek'), three = [.08, .45, .9].map(f => all[Math.floor(f * all.length)]);      // for the owner, three prints sticking out of the lid
  peek.hidden = !S.owner || all.length < 3; if (!peek.hidden) fill(peek, three.map(p => h('img', { src: p.thumb, alt: '' })));
  const by = {}; for (const p of all) (by[p.decade] ??= []).push(p);
  const names = Object.keys(by).sort();
  fill($('#box'), 
    h('h2', {}, S.owner ? 'In the box' : 'The sample box'),
    !S.owner && h('p.soft', { style: 'margin-top:6px' }, 'Public domain photos to open and try. Anything you scan joins them on this device only, for a day. ', h('a', { href: '/demo/album.pdf' }, 'See them as a printed album (PDF)'), '.'),
    !S.owner && shown && h('p.soft', { style: 'margin-top:6px' }, h('span.badge', { className: shown.from ? 'badge live' : 'badge' }, shown.badge), ' ', shown.from ? `Checked against a public shelf in Box on ${clock(shown.read_at)}. ${shown.ids.length < shown.of ? `${shown.of - shown.ids.length} of ${shown.of} didn’t match Shoebox’s own copy exactly, so ${shown.of - shown.ids.length === 1 ? 'it isn’t' : 'they aren’t'} shown.` : `All ${shown.of} match Shoebox’s own copies exactly.`}` : shown.answered ? `Box answered on ${clock(shown.read_at)}, but no sample on its public shelf matched, so these are Shoebox’s own copies.` : `The shelf in Box can’t be read right now, so ${shown.cached ? `this is what was there on ${clock(shown.read_at)}, shown from Shoebox’s own copies.` : 'these are Shoebox’s own copies.'}`, shown.retry && h('button.quiet.small', { onclick: () => { shown = null; fromBox(); } }, 'Try again')),
    !all.length && h('div.empty', { style: 'margin-top:20px' }, 'Nothing here yet. Scan your first print above, and its decade will appear here.'),
    !S.owner && h('div.prints.flat', {}, [...all.filter(p => p.scope !== 'demo'), ...all.filter(p => p.scope === 'demo')].map(print)),
    ...(S.owner ? names : []).map((d, i) => h('section.divider', { style: `--at:${Math.min(i % 6 * 13, 78)}%`, ariaLabel: `The ${d}` }, h('h3', {}, d), h('div.prints', {}, by[d].map(print)))) ,
  );
  if (all.length) $('#box').querySelectorAll('.divider').forEach((e, i) => e.style.marginTop = i ? '62px' : '70px');
  const on = S.sprite, both = on.connected.join(', ').replace(/, ([^,]*)$/, ' and $1');
  $('#sprite').hidden = !on.own; if (on.own) $('#sprite').textContent = `This page runs on its own Sprite, a small Fly.io computer that sleeps when nobody is here${on.spend ? ` and stops at $${on.spend} a month` : ''}. ${both ? `Connected: ${both}. Their keys are kept outside the Sprite, never on it.` : 'No service is connected right now. Keys are kept outside the Sprite, never on it.'}`;
  if (S.front) { $('#sprite').hidden = false; $('#sprite').textContent = `You are at the front door, a small Fly.io computer of its own. It holds no family photos and has no connectors. It passes your scan on to Shoebox’s main Sprite through one internal service.${both ? ` Only that one may use ${both}.` : ''}`; }
  document.querySelectorAll('.guest, .judge').forEach(e => e.hidden = S.owner); finder(); folder(); things(); foot();
}

const print = (p, i) => h('button.print', { style: `--tilt:${[-.9, .6, -.3, 1][i % 4]}deg`, onclick: () => look(p) },
  h('div.pic', {}, h('img', { src: p.thumb, alt: p.caption || 'Photo with no caption', loading: 'lazy' })), h('div.when', {}, cap(p.date)), h('div.cap', {}, p.caption || 'No caption yet'),
  p.people.length > 0 && h('div.who', {}, p.people.join(', ')), p.scope === 'family' && !p.in_box && h('div.wait', {}, `Waiting to go to ${shelf()}`));
const record = p => p.record?.length > 0 && h('ul.clues.soft', { ariaLabel: 'How this photo got its date' }, p.record.map(l => h('li', {}, l)));
const cap = t => t[0].toUpperCase() + t.slice(1);

function look(p) {
  const d = $('#look'), x = () => d.close();
  const inside = h('div.in', {}, h('div.row', { style: 'justify-content:space-between' }, h('h2', {}, cap(p.date)), h('button', { onclick: x }, 'Close')), h('img.big', { src: p.view, alt: p.caption || '' }));
  if (p.scope === 'demo') inside.append(h('p', { style: 'font:400 1.3rem/1.4 var(--hand)' }, p.caption), record(p), h('p.soft', {}, p.credit, ' ', h('a', { href: p.source, target: '_blank', rel: 'noopener' }, 'Where it comes from')), h('div.row', {}, h('button.main', { onclick: () => { x(); sample(p.id); } }, 'Scan this one yourself'), h('button', { onclick: () => { x(); sample(p.id, 'live'); } }, 'Run it live'), alikeButton(p, x)));
  else {
    const when = dateFields(p), who = nameFields(p.people, S.names || []), words = captionField({ value: p.caption }).el, past = h('div');
    const save = h('button.main', { onclick: () => busy(save, async () => { await api(`/api/photo/${p.id}/edit`, { ...when.get(), caption: words.value, people: who.get() }); x(); toast('Saved as a new copy. The old one is kept.'); await load(); }, 'Writing the file') }, 'Save the correction');
    inside.append(record(p), when.el, h('label', {}, 'Caption', words), who.el, h('div.row', {}, save, h('a.btn', { href: `/photo/${p.id}/download` }, 'Download the photo'), p.box_link && h('a.btn', { href: p.box_link, target: '_blank', rel: 'noopener' }, 'Open in Box'), p.scope === 'family' && alikeButton(p, x),
      h('button.quiet', { onclick: async () => { const l = await api(`/api/photo/${p.id}/history`); fill(past, h('ul', {}, l.map(v => h('li', {}, `${v.why} on ${new Date(v.at).toLocaleString()}: ${v.date}. ${v.caption}`)))); } }, 'Show its history')), past);
    if (p.scope === 'family') { const said = h('div.stack', {}); past.before(said); api(`/api/photo/${p.id}/voices`).then(l => fill(said, l.map(v => voiceNote(v)))).catch(() => { }); }
  }
  d.replaceChildren(inside); d.showModal();
}

// ---- photos that are alike, by Pinecone --------------------------------------------------------------------------

const alikeButton = (p, close) => S.search && h('button', { onclick: () => { close(); alike(p); } }, 'Find photos like this');
function finder() {
  const off = !S.search, like = $('#similar-like'); $('#similar').hidden = S.owner && off; like.hidden = !!S.owner; like.disabled = off; $('#similar-text').disabled = off; canFind();
  $('#similar-note').textContent = S.owner ? 'This searches your own photos. Their captions, names, dates and clues are kept in your Pinecone index, apart from the public samples.' : 'Visitors search the 12 public samples only. What you type is sent to Pinecone, so please leave out anything private.';
  if (off && !S.owner) fill($('#similar-note'), asking ? 'Pinecone isn’t answering yet. Trying again by itself.' : ['The search is off, because Pinecone isn’t answering or isn’t connected. Everything else works. ', h('button.quiet.small', { type: 'button', onclick: searchBack }, 'Try again')]);
  $('#similar-chips').hidden = !!S.owner; $('#similar-chips').querySelectorAll('button').forEach(b => b.disabled = off); const say = $('#similar-say'); say.hidden = off; say.textContent = S.owner ? 'Type what you remember.' : 'Type or tap a suggestion.';
}
const canFind = () => $('#similar-form button').disabled = $('#similar-text').disabled || !$('#similar-text').value.trim();
$('#similar-text').addEventListener('input', canFind); canFind();      // also what the browser kept in the box after a reload
let looking = 0, asking = false;
async function searchBack() {                               // it only asks whether Pinecone is connected yet, and searches for nothing
  if (asking || S.search) return; asking = true; finder();
  const r = await patiently(async () => { const r = await api('/api/search'); return { ...r, retry: !r.search && r.soon }; }, { stop: () => S.search }).catch(() => null); asking = false; if (r) S.search = r.search; finder();
}
async function results(title, get) {
  const mine = ++looking, el = $('#similar-found'); fill(el, h('p', {}, h('span.busy', { style: 'display:inline-flex' }), ' Asking Pinecone'));
  try {
    const r = await patiently(get, { stop: () => mine !== looking, wait: () => fill(el, h('p', {}, h('span.busy', { style: 'display:inline-flex' }), ' Pinecone isn’t answering yet. Trying again by itself.')) }); if (mine !== looking) return; const all = S.owner && r.searched === 'family' ? S.family : S.demo;
    fill(el, h('h3', {}, title), h('p.soft', {}, h('span.badge.live', {}, S.stand_ins ? 'Live, with a stand-in for Pinecone' : 'Live from Pinecone'), ` ${r.hits.length} found in ${r.ms} ms. ${r.first?.length ? `Photos from the ${r.first.join(' and ')} come first, then the strongest matches.` : 'The strongest match comes first.'}`),
      r.hits.length ? h('div.shots', {}, r.hits.map(p => { const c = all.find(q => q.id === p.id); return h('button.hit', { disabled: !c, onclick: () => look(c) }, h('img', { src: p.thumb, alt: '', loading: 'lazy' }), h('b', {}, cap(p.date)), h('span', {}, p.caption || 'No caption yet'), h('span.soft', {}, p.reason)); })) : h('p', {}, 'Nothing yet. New photos take a few seconds to show up.'));
  } catch (e) { if (mine !== looking) return; if (passing(e)) return fill(el, h('p.say.warn', {}, 'Pinecone didn’t answer just now. Everything else works. ', h('button.quiet.small', { onclick: () => results(title, get) }, 'Try again'))); fill(el); toast(e.message); if (e.status === 503) { S.search = false; finder(); } }
}
const find = async text => { fill($('#similar-found'), h('p', {}, h('span.busy', { style: 'display:inline-flex' }), ' Waking up the search')); await loaded; if (!S.search) return fill($('#similar-found')); return results(`“${text}”`, () => api('/api/search', { text })); };
function alike(p) { $('#similar').scrollIntoView({ behavior: matchMedia('(prefers-reduced-motion:reduce)').matches ? 'auto' : 'smooth' }); return results(`Photos like “${p.caption || cap(p.date)}”`, () => api(`/api/similar/${p.id}`)); }
$('#similar-form').addEventListener('submit', e => { e.preventDefault(); const t = $('#similar-text').value.trim(); if (t) find(t); });
$('#similar-chips').addEventListener('click', e => { if (e.target.tagName !== 'BUTTON') return; $('#similar-text').value = e.target.textContent; canFind(); find(e.target.textContent); });
const showAlike = async () => { await loaded; if (S.search && !S.owner) alike(S.demo.find(p => p.id === LIVE)); };      // only a click asks Pinecone, never opening the page
$('#similar-like').addEventListener('click', showAlike);

// ---- scanning ----------------------------------------------------------------------------------------------------

const firstSample = () => S.demo.filter(p => p.pick).sort((a, b) => a.pick - b.pick)[0];
const LIVE = 'whinery-family';                               // the first step for judges
$('#try').onclick = () => whinery('saved');
const runLive = () => whinery('live');                       // the only way from the front of the page to Gemini, and only from a click
async function whinery(how) { if (busyLive) return; busyLive = true; jump(); try { await loaded; if (S.owner) return; stopCamera(); await sample(LIVE, how); } finally { busyLive = false; } }
let busyLive = false;
$('#go').addEventListener('click', e => { e.preventDefault(); runLive(); });
function ready() {                                           // what #live shows: the photo, waiting for a click. Nothing is sent
  if (busyLive || S.owner) return; stopCamera(); const run = h('button.main', { id: 'run-live', onclick: runLive }, 'Run it live'); $('#try').parentElement.hidden = true; const p = S.demo.find(p => p.id === LIVE);
  put(top('Date a photo live', h('button.quiet', { onclick: () => { document.documentElement.dataset.tour = ''; start(); } }, 'Use another print')), h('div.two', {}, h('div.view', {}, h('img', { src: p.view, alt: p.caption, width: 904, height: 701, style: 'height:auto' })), h('div.stack', {}, h('p', {}, h('b', {}, p.caption), '. When was it taken?'),
    h('p', {}, 'Gemini looks at the photo and decides for itself where to look closer. Each step shows up here as it happens.'), h('div.row', {}, run, h('button', { onclick: () => whinery('saved') }, 'See the saved answer')), h('p.soft', {}, S.ai.live > 0 ? 'Nothing is sent until you press it.' : 'Today’s live runs are used up, so you’ll get the saved answer.')))); run.scrollIntoView({ block: 'center' }); run.focus({ preventScroll: true });      // the button itself, on a phone too, where the photo stands above it
}
const toLive = async () => { await loaded; ready(); };
document.querySelector('.judge a[href="#live"]').addEventListener('click', toLive);
addEventListener('hashchange', () => { if (location.hash === '#live') toLive(); });
function stopCamera() { stream?.getTracks().forEach(t => t.stop()); stream = null; }
function start() {
  stopCamera(); $('#try').parentElement.hidden = false;
  const file = pick(f => send(f));
  put(top(S.owner ? 'Scan a print' : 'Try it with a print'),
    h('div.row', {}, h('button.main', { onclick: () => camera('Hold the print flat, fill the frame, and keep your fingers on the edges.', send) }, 'Hold it up to the camera'), h('button', { onclick: () => file.click() }, 'Choose a photo of it'), file),
    S.demo.length > 0 && !S.owner && h('div.near', {}, h('h3', {}, 'No print nearby? Pick one off our table.'), h('div.samples', {}, S.demo.filter(p => p.pick).sort((a, b) => a.pick - b.pick).map(p => h('button', { onclick: () => sample(p.id), ariaLabel: `Scan this sample: ${p.caption}` }, h('img', { src: p.small, alt: '', loading: 'lazy' }))))), !S.owner && h('p.soft.foot', {}, 'A photo of your own is private to you here, and is cleared after a day.'));
}
function pick(done) { return h('input', { type: 'file', accept: 'image/jpeg,image/png,image/webp', hidden: true, onchange: e => { const f = e.target.files[0]; e.target.value = ''; if (f) done(f); } }); }

async function shrink(file) {                              // only when a photo is over the 8 MB limit
  if (file.size <= 8 * MB) return file;
  const im = await createImageBitmap(file).catch(() => { throw new Error('That file is bigger than 8 MB and I can’t open it here to shrink it.'); });
  const s = Math.min(1, 4000 / Math.max(im.width, im.height)), c = h('canvas', { width: im.width * s, height: im.height * s }); c.getContext('2d').drawImage(im, 0, 0, c.width, c.height);
  toast('That photo was over 8 MB, so I made it a little smaller first.'); return new Promise(r => c.toBlob(r, 'image/jpeg', .9));
}

async function camera(advice, done) {
  stopCamera();
  if (!navigator.mediaDevices?.getUserMedia) return toast('This browser won’t give me the camera. Choose a photo instead.');
  try { stream = await navigator.mediaDevices.getUserMedia({ audio: false, video: { width: { ideal: 1920 }, height: { ideal: 1080 }, facingMode: { ideal: 'environment' } } }); }
  catch (e) { return toast(e.name === 'NotAllowedError' ? 'The camera is blocked for this page. Allow it in your browser, or choose a photo instead.' : 'I couldn’t find a camera. Choose a photo instead.'); }
  const v = h('video', { autoplay: true, muted: true, playsInline: true, srcObject: stream }), n = h('div.count.stamp', { hidden: true }), note = h('p.soft');
  v.onloadedmetadata = () => { if (Math.max(v.videoWidth, v.videoHeight) < 1600) note.textContent = `This camera sees ${v.videoWidth} × ${v.videoHeight}. That is fine for dating and sharing. A phone photo of the print will be sharper for printing.`; };
  const go = async wait => { shoot.disabled = later.disabled = true; for (let i = wait; i; i--) { n.hidden = false; n.textContent = i; await new Promise(r => setTimeout(r, 1000)); } n.hidden = true; const b = await sharpest(v); stopCamera(); done(b); };
  const shoot = h('button.main', { onclick: () => go(0) }, 'Take it'), later = h('button', { onclick: () => go(3) }, 'Take it in 3 seconds');
  put(top('Show me the print', over()), h('div.stack', {}, h('div.view', {}, v, n), h('p', {}, advice), h('div.row', {}, shoot, later), note)); jump();
}
async function sharpest(v) {                                // a few frames, and the one with the least shake wins
  let best, most = -1; const c = h('canvas', { width: v.videoWidth, height: v.videoHeight }), s = h('canvas', { width: 320, height: Math.round(320 * v.videoHeight / v.videoWidth) }), g = s.getContext('2d', { willReadFrequently: true });
  for (let k = 0; k < 6; k++) {
    g.drawImage(v, 0, 0, s.width, s.height); const d = g.getImageData(0, 0, s.width, s.height).data; let e = 0;
    for (let i = 8; i < d.length - 4 * s.width; i += 4) e += (d[i] - d[i - 4]) ** 2 + (d[i] - d[i + 4 * s.width]) ** 2;
    if (e > most) { most = e; c.getContext('2d').drawImage(v, 0, 0); best = await new Promise(r => c.toBlob(r, 'image/jpeg', .95)); }
    await new Promise(r => setTimeout(r, 90));
  }
  return best;
}

const wait = words => { put(h('div.row', {}, h('span.busy', { style: 'display:inline-flex' }), h('h3', {}, words))); jump(); };
async function send(file) {
  wait(S.owner && !S.batch?.open ? 'Saving a checkpoint first, then finding the edges' : 'Finding the edges');
  try { const f = new FormData(); f.append('front', await shrink(file), 'front.jpg'); corners(await api('/api/scan', f)); } catch (e) { toast(e.message); start(); }
}
async function sample(id, how) {                             // with 'live' or 'saved', straight on to that answer when the edges are clear
  wait('Finding the edges');
  try {
    const scan = { ...await api(`/api/scan/sample/${id}`, {}), sent: `/demo/photo/${id}.jpg`, demo: id, known: S.demo.find(p => p.id === id)?.date };
    if (!how || !scan.sure) return corners(scan);
    await api(`/api/scan/${scan.id}/crop`, { corners: scan.corners, turn: 0, clean: true }); await details(scan, scan.corners, how);
  } catch (e) {                                              // the message stays, with a button. It never tries again by itself
    const again = h('button.main', { onclick: () => sample(id, how) }, 'Try again');
    put(top('That sample didn’t open', over()), h('div.stack', {}, h('p.say.warn', { role: 'alert' }, e.message), h('p.soft', {}, 'The Sprite may still be waking up. No Gemini run was used.'), h('div.row', {}, again))); jump(); again.focus({ preventScroll: true });
  }
}

async function pickUp(f) { wait('Getting it from Box, then finding the edges'); try { corners({ ...await api('/api/to-date/open', { id: f.id }), box: f.id }); } catch (e) { toast(e.message); start(); } }

function corners(scan) {
  let pts = scan.corners.map(p => [...p]), turn = 0;
  const img = h('img', { src: `/photo/${scan.id}/table.jpg`, alt: 'Your picture, with the edges of the print marked', draggable: false });
  const poly = document.createElementNS('http://www.w3.org/2000/svg', 'polygon'), svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg'); svg.setAttribute('viewBox', '0 0 1 1'); svg.setAttribute('preserveAspectRatio', 'none'); svg.append(poly);
  const names = ['Top left', 'Top right', 'Bottom right', 'Bottom left'];
  const hs = pts.map((_, i) => h('button.handle', { ariaLabel: `${names[i]} corner. Drag it, or use the arrow keys.`,
    onpointerdown: e => { e.preventDefault(); e.currentTarget.setPointerCapture(e.pointerId); e.currentTarget.focus(); },
    onpointermove: e => { if (!e.currentTarget.hasPointerCapture(e.pointerId)) return; const r = img.getBoundingClientRect(); move(i, (e.clientX - r.left) / r.width, (e.clientY - r.top) / r.height); },
    onkeydown: e => { const s = e.shiftKey ? .02 : .003, d = { ArrowLeft: [-s, 0], ArrowRight: [s, 0], ArrowUp: [0, -s], ArrowDown: [0, s] }[e.key]; if (d) { e.preventDefault(); move(i, pts[i][0] + d[0], pts[i][1] + d[1]); } } }));
  const move = (i, x, y) => { pts[i] = [Math.min(1, Math.max(0, x)), Math.min(1, Math.max(0, y))]; show(); };
  const show = () => { poly.setAttribute('points', pts.map(p => p.join()).join(' ')); hs.forEach((e, i) => { e.style.left = pts[i][0] * 100 + '%'; e.style.top = pts[i][1] * 100 + '%'; }); };
  show();
  const next = h('button.main', { onclick: () => busy(next, async () => { await api(`/api/scan/${scan.id}/crop`, { corners: pts, turn: 0, clean: true }); details(scan, pts); }, 'Straightening') }, 'Cut it out');
  put(top(scan.sure ? 'I found the print' : 'Where are the edges?', over()), h('div.two', {}, h('div.view', {}, h('div.fit', {}, img, svg, hs)),
    h('div.stack', {}, scan.sure ? h('p', {}, 'If a corner is off, drag it to the corner of the print.') : h('p.say.warn', {}, 'I’m not sure where this print ends. Please drag the four dots to its corners.'), h('div.row', {}, next)))); jump();
}

function details(scan, pts, how) {
  let turn = 0, clean = true, v = 0, guess = null, asked = 0;
  const pic = h('img', { alt: 'The straightened print' }), show = () => pic.src = `/photo/${scan.id}/${clean ? 'clean' : 'plain'}.jpg?v=${++v}`; show();
  const recrop = () => api(`/api/scan/${scan.id}/crop`, { corners: pts, turn, clean }).then(show);
  const rot = h('button', { onclick: () => busy(rot, () => { turn = (turn + 90) % 360; mark(); return recrop(); }) }, 'Turn it'), fade = h('input', { type: 'checkbox', checked: true, onchange: () => { clean = fade.checked; recrop().catch(e => toast(e.message)); } });
  const backNote = h('span.soft'), sendBack = async b => { try { const f = new FormData(); f.append('back', await shrink(b), 'back.jpg'); await api(`/api/scan/${scan.id}/back`, f); scan.has_back = true; backNote.textContent = 'I have the back.'; if (guess?.need_back && !gem.disabled) gem.click(); } catch (e) { toast(e.message); } }, bf = pick(sendBack);
  const rule = h('div.stack', { style: 'gap:8px', role: 'status' }); let soon;           // the fixed rules look again whenever a year or a name changes
  const recheck = () => { clearTimeout(soon); soon = setTimeout(async () => { const d = when.get(); if (!/^\d{4}/.test(d.date_from)) return fill(rule); try { const c = await api(`/api/scan/${scan.id}/check`, { ...d, people: who.chosen(), caption: words.value }); fill(rule, c.lines.filter(l => l.kind !== 'ok').map(l => h('p.say', { className: l.kind === 'clash' ? 'say warn' : 'say' }, l.text, l.year && h('button.quiet', { style: 'min-height:0;padding-block:0;margin-left:0', onclick: () => when.set(String(l.year)) }, `Use ${l.year}`))), c.narrow && h('button', { onclick: () => when.set(String(c.narrow[0]), String(c.narrow[1])) }, `Use ${c.narrow[0]} to ${c.narrow[1]}`)); } catch { fill(rule); } }, 350); };
  const when = dateFields(), who = nameFields([], S.names || [], recheck), { el: words, set: setWords } = captionField({ placeholder: 'What is happening here?' }), answer = h('div.stack', { tabIndex: -1 }), rest = h('div.stack', { hidden: true });
  const band = h('div.band'), LO = 1840, HI = new Date().getFullYear(), at = y => (Math.min(HI, Math.max(LO, y)) - LO) / (HI - LO) * 100;
  const years = h('div.years', { ariaHidden: 'true' }, h('div.rule'), [1840, 1880, 1920, 1960, 2000].map(y => h('div.tick', { style: `left:${at(y)}%` }, h('b', { style: y === 1840 ? 'left:0;transform:none' : '' }, y))), band);
  when.el.addEventListener('change', () => { const d = when.get(), a = parseInt(d.date_from), b = parseInt(d.date_to || d.date_from); if (a > 1800 && b >= a) { band.style.left = at(a) + '%'; band.style.width = at(b) - at(a) + '%'; } });
  when.el.addEventListener('change', recheck); words.addEventListener('change', recheck);
  const did = h('ol.steps', { ariaLabel: 'What Gemini did' }), step = s => h('li', {}, s.did, s.why && h('span.soft', {}, ': ' + s.why), (s.place || s.box) && closer(s, scan.sent || `/photo/${scan.id}/${s.side === 'back' ? 'back-view' : 'plain'}.jpg?s=${asked}`));
  const follow = l => { for (const s of l.slice(did.children.length)) did.append(step(s)); };          // each step shows up as Gemini takes it
  const zoomed = h('div', { hidden: true }), mark = () => {              // where Gemini chose to look closer, drawn on the photo itself
    const s = turn === 0 && guess?.steps?.find(s => (s.place || s.box) && s.side !== 'back'); zoomed.hidden = !s; if (!s) return; const [x, y, w, t] = area(s);
    zoomed.className = 'zoomed'; zoomed.style.cssText = `left:${x * 100}%;top:${y * 100}%;width:${w * 100}%;height:${t * 100}%`; fill(zoomed, h('b', {}, `Gemini zoomed in here${scan.sample ? guess.live ? S.stand_ins ? ' (a stand-in)' : ' (live)' : ' (saved answer)' : ''}`));
  };
  const see = () => (matchMedia('(max-width:820px)').matches ? answer : table).scrollIntoView({ behavior: matchMedia('(prefers-reduced-motion:reduce)').matches ? 'auto' : 'smooth' });
  const ask = async (ai, live) => {
    asked++; zoomed.hidden = true; if (!more.hidden) { more.open = false; see(); }
    let going = ai && (!scan.sample || live); if (going) { rough.disabled = gem.disabled = run.disabled = true; did.replaceChildren(); fill(answer, live && h('p.soft', {}, 'Gemini is looking at it now. Each step shows up here as it happens.'), did); }
    const watch = async () => { while (going) { await new Promise(r => setTimeout(r, 600)); if (going) await api(`/api/scan/${scan.id}/steps`).then(r => going && follow(r.steps)).catch(() => { }); } }; watch();
    try { guess = await api(`/api/scan/${scan.id}/date`, { ai, live }); } catch (e) {                                              // said here, beside a button. A live run starts again only from a click
      const again = h('button', { onclick: () => busy(again, () => ask(ai, live), 'Asking again') }, live ? 'Run it live again' : 'Try again');
      return fill(answer, h('p.say.warn', { role: 'alert' }, e.message), h('div.row', {}, again, live && h('button', { onclick: () => ask(true) }, 'See the saved answer')));
    } finally { going = false; rough.disabled = false; if (scan.sample) gem.disabled = run.disabled = false; else gem.disabled = !ok.checked; }
    did.replaceChildren(); follow(guess.steps || []); mark(); const back = guess.need_back && !scan.sample && !scan.has_back;
    if (guess.caption && !words.value) setWords(guess.caption);
    const less = !guess.exact && guess.check.narrow;                                 // what the rules leave of the range
    if (guess.exact) when.set(guess.exact); else when.set(...(less || [guess.from, guess.to]).map(String));
    if (guess.how !== 'rough') rough.hidden = true;                                  // a rough guess has nothing to add to a real answer
    const line = guess.exact ? inWords(guess.exact) : guess.from === guess.to ? String(guess.from) : `${guess.from} to ${guess.to}`, onIt = guess.how === 'stamp' && guess.stamp_text, back_ = guess.how === 'back' && guess.back_text;
    const why = less && h('p', {}, `Rule check: ${guess.check.lines.filter(l => l.kind === 'narrow').map(l => l.text).join(' ')} So I put in ${less[0] === less[1] ? less[0] : `${less[0]} to ${less[1]}`}.`);
    const lead = onIt ? ['The print says ', h('b', {}, `“${guess.stamp_text}”`), '.'] : back_ ? ['The back says ', h('b', {}, `“${guess.back_text}”`), '.'] : guess.clues.length > 0 && ['One clue: ', guess.clues[0], '.'];
    fill(answer, [scan.sample && h('p', {}, h('span.badge', { className: guess.live ? 'badge live' : 'badge' }, guess.live ? S.stand_ins ? 'Live run, with a stand-in for Gemini' : 'Live answer from Gemini, just now' : 'Saved answer, not live')), guess.note && h('p.say.warn', {}, guess.note),
      h('div.result', {}, h('span', {}, guess.exact ? 'Shoebox found' : guess.from === guess.to ? 'Shoebox thinks' : 'Shoebox’s best answer'), h('div.found', {}, line), lead && h('p.lead', {}, lead), guess.how !== 'back' && clueUp(scan, guess, asked), scan.sample && scan.known && h('p.good', {}, `The source says ${scan.known}.`)),
      scan.demo && h('div.row', {}, h('a.btn.main', { href: '#proof' }, 'Next: see Grandma’s copy refused'), S.search && h('button', { type: 'button', onclick: () => alike(S.demo.find(p => p.id === scan.demo)) }, 'Find photos like this one')), why,
      did.children.length > 0 && h('div.path', {}, h('b', {}, 'Where Gemini looked'), did), guess.stamp_text && !onIt && h('p', {}, 'The print says ', h('b', {}, `“${guess.stamp_text}”`)), guess.back_text && !back_ && h('p', { style: 'font-family:var(--hand)' }, `“${guess.back_text}”`), guess.clues.length > (onIt || back_ ? 0 : 1) && h('div', {}, h('b', {}, 'Other clues'), h('ul.clues', {}, guess.clues.slice(onIt || back_ ? 0 : 1).map(c => h('li', {}, c)))),
      h('p.soft', {}, `From ${guess.by}.${guess.learned ? ` It took ${guess.learned} of your past corrections into account.` : ''}`),
      (back || guess.question) && h('div.say.stack', { style: 'gap:6px' }, back && h('p', {}, 'Gemini would like to see the back. ', h('button.quiet', { style: 'min-height:0;padding-block:0', onclick: () => bf.click() }, 'Add it and ask again')),
        guess.question && h('p', {}, `Worth asking your family: ${guess.question}`), guess.question && S.owner && h('p.soft', {}, 'Save a range of years and Grandma will see this on her page.'))]);
    const here = asks.contains(document.activeElement); rest.hidden = more.hidden = false; more.append(asks); if (here) answer.focus({ preventScroll: true }); see();      // what was asked before the answer is folded away below it
  };
  const ok = h('input', { type: 'checkbox', onchange: () => gem.disabled = !ok.checked });
  const gem = h('button.main', { disabled: !scan.sample, onclick: () => busy(gem, () => ask(true), 'Working it out') }, scan.sample ? 'When was it taken?' : 'Ask Gemini'), rough = h('button', { onclick: () => busy(rough, () => ask(false)) }, 'Guess without AI'), known = h('button.quiet', { onclick: () => { rest.hidden = false; when.el.querySelector('input').focus(); } }, 'I know the date');
  const consent = scan.sample ? h('p.soft', {}, '“When was it taken?” shows an answer saved earlier, and nothing is sent anywhere. “Run it live” sends this public photo to Google’s Gemini now, and uses one of today’s few live runs.') : h('label.row', { style: 'flex-wrap:nowrap;align-items:flex-start;font-weight:400' }, ok, h('span', {}, `Send this photo to Google’s Gemini to date it${S.owner ? ', with the family names, captions and dates saved here' : ''}. It uses the free tier, and Google may use what is sent to improve its products.`));
  const run = h('button', { onclick: () => busy(run, () => ask(true, true), 'Asking Gemini') }, 'Run it live');
  const save = h('button.main', { onclick: () => busy(save, async () => { const p = await api(`/api/scan/${scan.id}/save`, { ...when.get(), caption: words.value, people: who.get() }); if (scan.box && waiting?.items) { waiting.waiting--; waiting.items = waiting.items.filter(f => f.id !== scan.box); } done(p); load().catch(() => { }); }, 'Writing the date into the file') }, 'Put it in the box');
  const asks = h('div.stack', {}, !scan.sample && h('div.stack', { style: 'gap:8px' }, h('p', {}, 'Is there writing on the back? It often has the date.'), h('div.row', {}, h('button', { onclick: () => bf.click() }, 'Add a photo of the back'), bf, backNote)), consent, h('div.row', {}, gem, scan.sample && run, rough, known));
  const more = h('details.more', { hidden: true }, h('summary', {}, scan.sample ? 'Ask again' : 'Ask again, or add the back'));
  rest.append(years, when.el, rule, h('label', {}, 'Caption', words), who.el, h('div.row', {}, save));
  put(top('When was this?', over()), h('div.two', {}, h('div.stack', {}, h('div.view', {}, h('div.fit', {}, pic, zoomed)), h('div.row', {}, rot, h('label.row', { style: 'font-weight:400' }, fade, 'Lift faded colours')), h('p.soft', {}, 'This changes colour and contrast only. It never redraws a face.')),
h('div.stack', {}, asks, answer, rest, more))); jump();
  if (how) return how === 'live' ? busy(run, () => ask(true, true), 'Asking Gemini') : busy(gem, () => ask(true), 'Working it out');
}

const inWords = v => { const [y, m, d] = v.split('-'); return [d && +d, m && MONTHS[m - 1], y].filter(Boolean).join(' '); };
// Where the date is on two samples, cut out by us, for when an answer reads it there: a picture, or a part of the photo
const CLUES = { 'whinery-family': { src: '/static/calendar.webp', alt: 'The calendar on the wall, up close. It says Greetings 1940.', year: '1940' }, 'brooklyn-street': { box: [.75, .935, .18, .062], alt: 'The corner of the print, up close. It says May 1973.', year: '1973' } };
function clueUp(scan, guess, n) {                           // the clue itself, close up, if we know where it is
  const c = CLUES[scan.demo], s = guess.steps?.findLast(s => s.box && s.side !== 'back'), src = scan.sent || `/photo/${scan.id}/plain.jpg?s=${n}`;
  if (guess.how === 'stamp' && c && (guess.stamp_text || '').includes(c.year)) return c.src ? h('img.clue-up', { src: c.src, alt: c.alt, width: 780, height: 198 }) : h('div.clue-up', { role: 'img', ariaLabel: c.alt }, piece(c, src));
  return s && closer(s, src);
}
const PLACES = { 'top left': [0, 0], 'top right': [1, 0], 'bottom left': [0, 1], 'bottom right': [1, 1], middle: [.5, .5] };
const area = s => { if (s.box) return s.box; const [x, y] = PLACES[s.place] || PLACES.middle; return [x * .45, y * .45, .55, .55]; };      // the same piece Gemini was sent (dating.enlarge), as left, top, width and height
function piece(s, src) { const [x, y, w, t] = area(s), box = h('span.piece', {}, h('img', { src, alt: '', style: `width:${100 / w}%;height:${100 / t}%;left:${-x / w * 100}%;top:${-y / t * 100}%`, onload: e => box.style.aspectRatio = `${e.target.naturalWidth * w}/${e.target.naturalHeight * t}` })); return box; }
function closer(s, src) {
  return h('button.closer', { ariaLabel: `${s.did}. See it bigger`, onclick: () => { const d = $('#look'); d.replaceChildren(h('div.in', {}, h('div.row', { style: 'justify-content:space-between' }, h('h2', {}, 'What Gemini looked at'), h('button', { onclick: () => d.close() }, 'Close')), piece(s, src))); d.showModal(); } }, piece(s, src));
}

function done(p) {
  const [y, m, d] = p.date_from.split('-'), film = p.date_to ? p.date_from.slice(0, 4) + '-' + p.date_to.slice(2, 4) : m && d ? `${y.slice(2)} ${+m} ${+d}` : y, now = new Date().toLocaleDateString(undefined, { day: 'numeric', month: 'long', year: 'numeric' });
  const where = p.scope === 'family' ? (p.in_box ? `Filed in ${p.archive} under ${p.decade}. The untouched capture is there too.` : S.archive.name ? `It’s safe here, and waiting to go to ${S.archive.name}.` : 'It’s safe here. No archive is connected yet, so it waits.') : 'Yours to download. Shoebox doesn’t file visitors’ photos anywhere, and clears this one after a day.';
  const next = p.scope === 'family' && waiting?.items?.find(f => !f.why);
  put(top(p.scope === 'family' ? 'It’s in the box' : 'Your photo is ready'), h('div.two', {}, h('div', {}, h('div.stamped', {}, h('img', { src: p.view, alt: p.caption || 'The finished photo' }), h('span.stamp', { ariaHidden: 'true' }, film))),
    h('div.stack', {}, h('div.was', {}, h('div', {}, h('span', {}, 'A scanning app says'), h('s', {}, now)), h('div.found', {}, cap(p.date))), h('p', {}, 'That date and your caption are now inside the file, where Windows and Google Photos look for them. The stamp is only drawn on this page.'), h('p.soft', {}, where), record(p),
      h('div.row', {}, p.scope !== 'family' && h('a.btn.main', { href: `/photo/${p.id}/download` }, 'Download your photo'), next && h('button.main', { onclick: () => pickUp(next) }, 'Next one from Box'), h(p.scope === 'family' && !next ? 'button.main' : 'button', { onclick: start }, 'Scan another'), p.scope === 'family' && h('a.btn', { href: `/photo/${p.id}/download` }, 'Download the photo'))))); jump();
}

// ---- the owner's things ------------------------------------------------------------------------------------------

const undoButton = () => {
  const b = S.batch, undo = h('button.danger', { disabled: !b?.changes || !b.possible || S.folder?.running, onclick: () => { if (confirm(`Take back ${b.changes} photo${b.changes === 1 ? '' : 's'}? The whole computer goes back to how it was at ${clock(b.started_at)}. Visitors’ scans since then go too.`)) busy(undo, rewind); } }, 'Undo this batch');
  return undo;
};
function things() {
  const el = $('#things'); el.hidden = !S.owner; if (!S.owner) return el.replaceChildren();
  const b = S.batch, r = S.review, a = S.album, all = S.fixes.filter(f => f.review_id !== 'again');
  const undo = undoButton();
  const grandma = h('button.main', { onclick: () => { if (!r || confirm('This ends the old link and removes that copy. Fixes and recordings you haven’t fetched will be lost. Carry on?')) busy(grandma, async () => { await api('/api/review/create', {}); await load(); }, 'Copying the computer'); } }, r ? 'Make a new link' : 'Make a link to send');
  const pull = h('button.main', { onclick: () => busy(pull, async () => { const f = await api('/api/review/pull', {}); toast(f.missing ? `${f.missing} recording${f.missing === 1 ? '' : 's'} didn’t come over. Fetch again before you end her link.` : f.new ? `${f.new} new fix${f.new === 1 ? '' : 'es'}.` : 'Nothing new yet.'); await load(); }, 'Asking the copy') }, 'Fetch the fixes');
  const title = h('input', { value: 'Our family album', maxLength: 60 }), alb = h('button.main', { disabled: !S.family.length, onclick: () => busy(alb, async () => { let j = await api('/api/album', { title: title.value }); while (j.state === 'working') { await new Promise(k => setTimeout(k, 1200)); j = await api('/api/album'); } if (j.state === 'failed') throw new Error('The album didn’t work. Please try again.'); await load(); }, 'Sticking photos in') }, 'Make the album');
  const moving = h('p.say', { hidden: true }); if (S.archive.to_copy || S.archive.check || S.archive.running) setTimeout(() => copyToBox(moving));
  const url = r && new URL(r.url, location).href;
  fill(el, moving, S.archive.unlisted && h('p.say.warn', { style: 'margin-bottom:20px' }, 'Tigris won’t let me list its files. If you undid a batch before connecting Box, copies from that batch may still be only in Tigris.'), h('div.owner', {},
    h('div', {}, h('h3', {}, 'This batch'), b ? h('p', {}, `${b.changes} photo${b.changes === 1 ? '' : 's'} changed since ${clock(b.started_at)}.`) : h('p', {}, 'The computer saves itself before your first scan, so you can take the whole batch back.'), b && !b.possible && h('p.soft', {}, 'Shoebox was updated after this batch, so it can’t be undone.'), b && h('div.row', {}, undo, b.open && h('button', { onclick: async () => { await api('/api/session/end', {}); load(); } }, 'Finish it')),
      S.waiting > 0 && h('p.say.warn', {}, `${S.waiting} waiting to go to ${shelf()}. ${{ space: 'The free space in Tigris is nearly used up. ', requests: 'This month’s free Tigris requests are nearly used up. ' }[S.archive.name === 'Tigris' && S.archive.full] || ''}`, h('button.quiet', { onclick: async e => busy(e.target, async () => { const w = (await api('/api/archive/retry', {})).waiting; toast(!w ? 'All filed.' : S.archive.name ? `${S.archive.name} didn’t take them all. They are still safe here.` : 'No archive is connected yet. They are still safe here.'); load(); }) }, 'Try now'))),
    h('div', {}, h('h3', {}, 'Ask Grandma'), h('p', {}, r ? (r.mode === 'fork' ? 'She has her own copy of this computer, with no way into your archive. Nothing changes here until you say so.' : r.why) : 'Send her a link to her own copy of this computer. She can fix names and dates without touching yours.'), r && h('a.link', { href: url, target: '_blank', rel: 'noopener' }, url),
      h('div.row', {}, r && h('button', { onclick: () => navigator.clipboard.writeText(url).then(() => toast('Link copied.')) }, 'Copy link'), r?.mode === 'fork' && pull, r ? h('button.quiet', { onclick: e => { if (confirm('End the link and remove the copy? Fixes and recordings you haven’t fetched will be lost.')) busy(e.target, async () => { await api('/api/review/close', {}); await load(); }); } }, 'End the link') : grandma)),
    h('div', {}, h('h3', {}, 'Family album'), h('label', {}, 'Title', title), h('div.row', {}, alb, a.state === 'ready' && h('a.btn', { href: '/album.pdf' }, 'Download it')), a.state === 'ready' && h('p.soft', {}, `${a.photos} photos. ${a.archive ? `Saved to ${a.archive} too.` : 'The archive didn’t take it, so it’s only here.'}`)), toDate(), weekly(), familyYears(), remembers()),
    S.fixes.length > 0 && h('div.table', { style: 'margin-top:20px' }, h('div.top', {}, h('h2', {}, 'What your family says'), S.fixes.some(f => !OWN.includes(f.review_id)) && h('label.row', { style: 'flex-wrap:nowrap;align-items:flex-start;font-weight:400' }, h('input', { type: 'checkbox', checked: again, onchange: e => again = e.target.checked }), h('span', {}, 'After I accept, let Gemini look again at up to three similar photos. One request, with their dates, names and captions, and no pictures. Google may use what is sent.')), all.length > 0 && h('button.main', { onclick: e => decide(e.target, all.map(f => f.id), true) }, all.length < S.fixes.length ? `Accept the first ${all.length}` : 'Accept them all')), S.search && S.fixes.some(f => !OWN.includes(f.review_id)) && h('p.soft', {}, 'When you accept a new date, Pinecone looks for similar photos, by their descriptions. New dates for those wait here, and each needs its own yes.'), [...all, ...S.fixes.filter(f => f.review_id === 'again')].map(fixRow)),
    S.voices.length > 0 && h('div.table', { style: 'margin-top:20px' }, h('h2', {}, 'Voice notes to finish'), S.voices.map(v => { const p = S.family.find(p => p.id === v.photo_id); return h('div.fix', {}, h('img', { src: p.thumb, alt: p.caption }), voiceNote(v)); })));
}
let copied = false, again = false;

// ---- date the whole folder: one yes to Gemini, one checkpoint, one list to accept ----------------------------------

const GROUPS = [['ready', 'Ready'], ['corners', 'Needs your corners'], ['ask', 'Ask Grandma'], ['working', 'Working on it'], ['waiting', 'Still waiting in Box'], ['failed', 'Couldn’t date these'], ['saved', 'Dated and saved']];
const many = n => `${n} photo${n === 1 ? '' : 's'}`;
let following = false, drawn = '';
async function follow() {                                   // only while it works, so an open page doesn't keep the Sprite awake
  if (following) return; following = true;
  try {
    let missed = 0;
    while (S.folder?.running) { await new Promise(r => setTimeout(r, 900)); try { S.folder = await api('/api/folder'); missed = 0; } catch (e) { if (++missed > 5) throw e; } folder(); }
    waiting = null; await load(); await fromBox();
  } catch (e) { toast(e.message); } finally { following = false; }
}
function folder() {
  const el = $('#folder'), f = S.owner && inBox() ? S.folder : null, left = S.owner && inBox() && waiting?.waiting || 0, held = f?.held || 0, now = JSON.stringify([f, left, S.batch, S.owner]);
  el.hidden = !f && !left; if (el.hidden) { drawn = ''; return el.replaceChildren(); } if (now === drawn) return; drawn = now;      // redrawn only when something changed, so pictures don't flicker
  const go = async (what, b, body, words) => busy(b, async () => { if (what === 'put-back') typed.clear(); else if (!await keepTyped()) return; S.folder = await api(`/api/folder/${what}`, body); if (S.folder?.running) { folder(); follow(); } else { waiting = null; await load(); fromBox(); } }, words);
  const done = f?.items.filter(i => i.state === 'saved').length || 0, unfiled = f?.items.filter(i => i.state === 'saved' && !i.filed).length || 0, ranges = f?.items.filter(i => i.state === 'ask' && !i.clash).length || 0, tried = f?.items.filter(i => !['waiting', 'working'].includes(i.state)).length || 0, rest = Math.max(0, left - held), fresh = !f || f.state !== 'working' && f.state !== 'filing';
  const ok = h('input', { type: 'checkbox', onchange: () => run.disabled = !ok.checked }), run = h('button.main', { disabled: true, onclick: () => go('start', run, { ai: ok.checked }, 'Saving a checkpoint first') }, held ? 'Carry on with the rest' : 'Date the whole folder');
  const yes = h('button.main', { disabled: !f?.can_accept, onclick: () => go('accept', yes, {}, 'Filing them') }, `Accept all${f?.can_accept ? ` (${f.can_accept})` : ''}`), back = h('button.quiet', { onclick: () => { if (!held || confirm('Throw these results away? The photos stay in Box and wait again.')) go('put-back', back, {}); } }, held ? 'Put them back' : 'Close this list');
  const line = !f ? `${many(left)} waiting in Box. Shoebox saves one checkpoint, works through up to 10 of them, and shows you one list.` : f.running ? (f.state === 'filing' ? 'Writing the dates into the files and filing them in Box.' : `Photo ${Math.min(tried + 1, f.items.length)} of ${f.items.length}. Nothing is filed until you accept.`)
    : held ? `Nothing here has been filed yet. ${f.can_accept ? `Accept all puts ${many(f.can_accept)} in Box${held > f.can_accept ? ', and leaves the ones that need you' : ''}. ${ranges ? `${ranges} of them ${ranges === 1 ? 'goes' : 'go'} in as a range of years. ` : ''}If a date is wrong, change it here first.` : 'These need you first.'}` : unfiled ? `${many(unfiled)} saved here, but Box hasn’t taken ${unfiled === 1 ? 'it' : 'them'} yet. Press Try now below.` : done ? `${many(done)} filed in Box.` : 'Nothing is left to accept.';
  fill(el, h('div.table', {}, h('div.top', {}, h('h2', {}, 'Date the whole folder'), h('div.row', {}, f && !f.running && back, held > 0 && !f.running && yes)), h('p', { role: 'status', className: f?.running ? 'row busy' : '' }, line),
    f?.note && h('p.say.warn', { style: 'margin-top:12px' }, f.note),
    f && GROUPS.map(([k, name]) => { const l = f.items.filter(i => i.state === k); return l.length > 0 && h('div.group', {}, h('h3', {}, `${name} (${l.length})`), l.map(folderRow)); }),
    done > 0 && !f.running && S.batch?.id === f.session && h('div.say.stack', { style: 'margin-top:18px;gap:10px' }, h('p', {}, 'Undo rewinds Shoebox to just before this batch, and these photos wait to be dated again. Box doesn’t rewind: your originals there are untouched, and the finished copies stay in Box until you delete them there.'), h('div.row', {}, undoButton())),
    fresh && rest > 0 && held < 10 && h('div.stack', { style: 'margin-top:18px' }, h('label.row', { style: 'flex-wrap:nowrap;align-items:flex-start;font-weight:400' }, ok, h('span', {}, `Send ${held || rest > 10 ? `up to ${10 - held} of these photos` : rest === 1 ? 'this photo' : `these ${rest} photos`} to Google’s Gemini to date them, with the family names, captions and dates saved here. It uses the free tier, and Google may use what is sent to improve its products.`)), h('div.row', {}, run))));
}
const typed = new Map();                                    // the editors that are open in the list, by photo. They live through a redraw
const now = d => JSON.stringify([d.when.get(), d.text.value]);
async function keep(id) { const d = typed.get(id); S.folder = await api('/api/folder/edit', { box_id: id, ...d.when.get(), caption: d.text.value }); typed.delete(id); }
async function keepTyped() {                                // before anything is filed: what was typed counts, or it stops at the one that can't be right
  for (const [id, d] of [...typed]) {
    if (now(d) === d.was || !S.folder?.items.some(i => i.box_id === id && ['ready', 'ask'].includes(i.state))) { typed.delete(id); continue; }
    try { await keep(id); } catch (e) { folder(); d.wrong.textContent = `${e.message} Nothing was filed.`; d.when.el.querySelector('input').focus(); return false; }
  }
  return true;
}
function folderRow(i) {
  const held = ['ready', 'corners', 'ask'].includes(i.state), open = () => corners({ id: i.id, corners: i.corners, sure: i.state !== 'corners', box: i.box_id }), about = h('div'), mend = h('button', { onclick: () => edit() }, 'Change the date');
  const edit = () => {                                      // the photo bigger, with its date and caption beside it. It stays a draft
    let d = typed.get(i.box_id); const fresh = !d; if (fresh) { d = { when: dateFields(i), text: captionField({ value: i.caption }).el, wrong: h('p.bad', { role: 'alert' }) }; d.was = now(d); typed.set(i.box_id, d); }
    const use = h('button.main', { onclick: () => busy(use, async () => { try { await keep(i.box_id); } catch (e) { d.wrong.textContent = e.message; return; } folder(); }, 'Checking it') }, 'Use this date');
    row.classList.add('open'); fill(about, h('img.big', { src: i.thumb, alt: i.caption || i.name }), i.question && h('p.say', {}, i.question), d.when.el, h('label', {}, 'Caption', d.text), d.wrong, h('div.row', {}, use, h('button', { onclick: () => { typed.delete(i.box_id); row.classList.remove('open'); show(); mend.focus(); } }, 'Leave it'))); if (fresh) d.when.el.querySelector('input').focus();
  };
  const show = () => fill(about, i.when && i.state !== 'waiting' ? h('div.found', {}, cap(i.when)) : h('b', {}, i.name), i.when && i.state !== 'waiting' && h('p', { style: 'font-family:var(--hand)' }, i.caption),
    i.state === 'saved' && !i.filed && h('p.bad', {}, 'Safe here, and waiting to go to Box.'), i.state === 'working' && !i.why && h('p.soft', {}, i.steps?.length ? i.steps.at(-1) : i.thumb ? 'Looking at it' : 'Getting it from Box'), i.why && i.state !== 'saved' && h('p', { className: i.clash ? 'bad' : 'soft' }, i.why), i.did?.length > 0 && held && h('p.soft', {}, `${i.did.join('. ')}.`),
    i.state === 'ask' && i.question && h('p', {}, `Worth asking her: ${i.question}`), i.state === 'ask' && h('p.soft', {}, i.clash ? 'It won’t be filed until you change the date.' : 'Accept it as a range, and Grandma will see it on her page when you make her link.')); show();
  const row = h('div.fix', {}, i.thumb ? h('img', { src: i.thumb, alt: i.caption || i.name }) : h('div.blank'), about, h('div.row', {}, held && !S.folder.running && i.state !== 'corners' && mend, held && !S.folder.running && h(i.state === 'corners' ? 'button' : 'button.quiet', { onclick: open }, i.state === 'corners' ? 'Set the corners' : 'Open it')));
  if (typed.has(i.box_id) && held && i.state !== 'corners' && !S.folder.running) edit(); return row;
}
function toDate() {                                         // photos the owner dropped in Shoebox/To date. They stay there, and Shoebox remembers which are done
  if (!inBox()) return false;
  const w = waiting, b = h('button', { onclick: () => busy(b, async () => { waiting = await api('/api/to-date', {}); draw(); }, 'Looking in Box') }, 'Look again');
  return h('div', {}, h('h3', {}, 'To date'), h('p', {}, 'Put photos in the folder Shoebox/To date in Box. Date them all together above, or press one here to do it yourself. The originals stay in that folder, unchanged.'),
    !w ? h('p.soft', {}, 'Looking in Box.') : w.error ? h('p.say.warn', {}, w.error) : h('p', {}, h('b', {}, w.waiting ? `${w.waiting} photo${w.waiting === 1 ? ' is' : 's are'} waiting.` : 'Nothing is waiting.'), w.waiting + w.others > w.items.length && (w.items.length ? ` Here are the first ${w.items.length}.` : ' Press Look again to see the next ones.')),
    w?.items?.length > 0 && h('ul.clues.files', {}, w.items.map(f => h('li', {}, f.why ? [f.name, ' ', h('span.soft', {}, f.why)] : h('button.quiet', { ariaLabel: `Date ${f.name}`, onclick: () => pickUp(f) }, f.name)))), h('div.row', {}, b));
}
function weekly() {
  const q = S.questions, b = h('button', { disabled: !S.family.length, onclick: () => busy(b, async () => { const r = await api('/api/weekly', {}); toast(r.items.length ? `${r.items.length} question${r.items.length === 1 ? '' : 's'} ready for Grandma.` : 'Nothing left to ask. Every photo has a year, or was asked about already.'); await load(); }, 'Looking through the box') }, 'Run it now');
  return h('div', {}, h('h3', {}, 'Questions for Grandma'), h('p', {}, 'Shoebox picks up to three photos it is still unsure about: once a week if the schedule is on, or when you press the button. They come first when you next make her link. This uses no Gemini.'),
    q && h('p.soft', {}, `Last run ${clock(q.at)}, ${q.by === 'schedule' ? 'by itself' : 'by you'}.${q.sent ? ` ${q.sent} went along with her link.` : q.items.length ? '' : ' Nothing to ask.'}`), q?.items.length > 0 && h('ul.clues', {}, q.items.map(i => h('li', {}, i.question, ' ', h('span.soft', {}, S.family.find(p => p.id === i.id)?.date || '')))), h('div.row', {}, b));
}
function familyYears() {
  const kind = h('select', { ariaLabel: 'What happened' }, h('option', { value: 'birth' }, 'Born'), h('option', { value: 'wedding' }, 'Wedding')), who = h('input', { maxLength: 80, autocomplete: 'off' }), year = h('input', { inputMode: 'numeric', maxLength: 4, autocomplete: 'off' });
  const told = r => [r.suggested && `${r.suggested} photo${r.suggested === 1 ? ' has' : 's have'} a new suggested date, in the list below.`, r.clash && `${r.clash} photo${r.clash === 1 ? '' : 's'} no longer fit${r.clash === 1 ? 's' : ''} these years. Open ${r.clash === 1 ? 'it' : 'them'} to see why.`].filter(Boolean).join(' ');
  const change = async (url, b) => { try { const r = await api(url, b), t = told(r); if (t) toast(t); await load(); } catch (e) { toast(e.message); } };
  const born = c => `${c.who}, ${c.kind === 'birth' ? 'born' : 'wedding'} `, file = S.papers;
  const sync = h('button', { onclick: () => busy(sync, async () => { const r = await api('/api/timeline/sync', {}); edits = r.token && r; toast(r.token ? 'The file in Box has changes. Look at them before you accept.' : r.state !== 'filed' ? 'Box didn’t take the file. Please try again.' : r.made ? 'Family timeline.md is now in Box, in the Shoebox folder.' : 'Nothing new in Box.'); await load(); }, 'Reading the file') }, 'Sync from Box');
  const yes = h('button.main', { onclick: () => busy(yes, async () => { const t = edits.token; edits = null; try { const r = await api('/api/timeline/apply', { token: t }); toast(told(r) || 'Done. No photo needs a new date.'); } finally { await load(); } }, 'Applying') }, 'Accept these');
  const box = inBox() && h('div.stack', { style: 'gap:10px' }, edits ? h('div.say.stack', { style: 'gap:8px' }, h('b', {}, 'Changed in Box'), h('ul.clues', {}, edits.changes.map(c => h('li', {}, born(c), c.was && h('del', {}, c.was), c.was && ' ', c.now ? h('b', {}, c.now) : 'taken out'))), h('div.row', {}, yes, h('button', { onclick: () => { edits = null; draw(); } }, 'Not now')))
    : file.timeline === 'changed' ? h('p.say.warn', {}, 'Family timeline.md was changed in Box. Shoebox won’t write over it. Sync first.') : file.timeline === 'filed' ? h('p.soft', {}, 'Also in Box as Family timeline.md, where you can edit it.') : h('p.soft', {}, 'Not in Box yet. Sync puts them there.'),
    file.timeline && !file.record && h('p.soft', {}, 'Family record.md in Box isn’t up to date. Sync tries again.'), file.edited?.length > 0 && h('p.soft', {}, `Somebody changed ${file.edited.join(' and ')} in Box, so Shoebox leaves ${file.edited.length > 1 ? 'them' : 'it'} alone. Rename ${file.edited.length > 1 ? 'them' : 'it'} there and sync to get a fresh one.`), h('div.row', {}, sync));
  return h('div', {}, h('h3', {}, 'Family years'), h('p', {}, 'Shoebox checks every date against these. The years are never sent to Gemini. If its first answer breaks one, it hears only “too early” or “too late” and tries once more.'), S.memory.facts.length > 0 && h('ul.clues', {}, S.memory.facts.map(f => h('li', {}, `${f.who}, ${f.kind === 'birth' ? 'born' : 'wedding'} ${f.year} `, h('button.quiet', { style: 'min-height:0;padding-block:0;margin-left:0', ariaLabel: `Remove ${f.who}, ${f.year}`, onclick: () => change(`/api/facts/${f.id}/remove`, {}) }, 'Remove')))),
    h('form.stack', { onsubmit: e => { e.preventDefault(); change('/api/facts', { kind: kind.value, who: who.value, year: year.value }); } }, kind, h('label', {}, 'Name ', h('span.hint', {}, '(for a wedding: Sara and Abebe)'), who), h('label', {}, 'Year', year), h('div.row', {}, h('button', {}, 'Add it'))), box);
}
function remembers() {
  const m = S.memory;
  return h('div', {}, h('h3', {}, 'What Shoebox remembers'), h('p', {}, `${m.dated} photo${m.dated === 1 ? '' : 's'} dated${m.unsure ? `, ${m.unsure} still between two years` : ''}.`), h('p', {}, S.names.length ? `Names: ${S.names.join(', ')}.` : 'No names yet.'),
    m.learned.length ? h('details', {}, h('summary', {}, `What it learned from ${S.corrections} correction${S.corrections === 1 ? '' : 's'}`), h('ul.clues', {}, m.learned.map(c => h('li', {}, `${cap(c.print)}: guessed ${c.guessed}, really ${c.really}${c.caption ? `. ${c.caption}` : ''}`)))) : h('p.soft', {}, 'Nothing corrected yet.'));
}
async function copyToBox(p) {                               // Box was connected after Tigris was used: bring everything over, once per visit
  const again = h('button.quiet', { onclick: () => { copied = false; copyToBox(p); } }, 'Try again'); p.style.marginBottom = '20px';
  try {
    let a = S.archive; if (!copied && !a.running) { copied = true; a = await api('/api/archive/copy', {}); }
    while (a.running) { p.hidden = false; p.textContent = `Copying your files from Tigris to Box. ${a.to_copy} to go. Nothing is removed from Tigris.`; await new Promise(r => setTimeout(r, 2000)); if (!p.isConnected) return; a = await api('/api/archive'); }
    p.hidden = false; fill(p, a.to_copy ? `${a.to_copy} file${a.to_copy === 1 ? ' is' : 's are'} still only in Tigris. ` : 'Everything in Tigris is now in Box too.', a.to_copy > 0 && again); S.archive = a;
  } catch (e) { p.hidden = false; fill(p, e.message, ' ', again); }
}
const clock = t => new Date(t).toLocaleString(undefined, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
const OWN = ['again', 'timeline'], dates = {};              // Shoebox's own suggestions, and the date she says in a recording, by fix
const said = {};                                          // what the owner wrote for a recording, by fix, until it is accepted
const decide = (b, ids, accept) => (accept || !S.fixes.some(f => ids.includes(f.id) && f.recording && !f.recording.accepted) || confirm('Dismiss this answer? Its recording is deleted here too.')) && busy(b, async () => { const r = await api('/api/review/decide', { ids, accept, ai: again, words: accept ? said : undefined, dates: accept ? dates : undefined }); toast(!accept ? 'Left as it was.' : ['Done. The files have the new dates.', r.suggested && `I looked again at similar photos, and have ${r.suggested} suggestion${r.suggested === 1 ? '' : 's'} for you.`, r.note].filter(Boolean).join(' ')); await load(); });
// One of Grandma's recordings: listen, and read or mend its words. In a new answer the words go along with Accept. Later they have a button of their own.
function voiceNote(v, fix) {
  const box = h('div.voice', {}), late = !fix || v.accepted;
  const draw = v => {
    const text = h('textarea', { rows: 3, maxLength: 5000, value: (fix && said[fix.id]) ?? v.words ?? v.heard ?? '', oninput: () => { if (!late) said[fix.id] = text.value; } });
    const again = words => h('button.small', { onclick: e => busy(e.target, async () => { const r = await api(`/api/voice/${v.id}/again`, {}); if (r.heard == null && !r.words) toast('Deepgram isn’t answering. The recording is safe here.'); else if (r.accepted && !r.in_box) toast('Box isn’t answering. The recording is safe here.'); if (fix) return load(); draw({ ...v, ...r }); }) }, words);
    const keep = h('button.small', { onclick: () => busy(keep, async () => { draw(await api(`/api/voice/${v.id}/words`, { text: text.value })); toast('Saved.'); }) }, 'Save the words');
    const none = v.heard == null && !v.words;
    fill(box, h('b', {}, `${fix ? 'Voice note' : `Voice note from ${v.who || 'a relative'}`}, in ${v.language}`), h('audio', { controls: true, preload: 'none', src: v.audio, ariaLabel: `Voice note from ${v.who || 'a relative'}` }),
      none && h('p.soft', {}, 'Not transcribed yet. '), v.heard === '' && !v.words && h('p.soft', {}, 'Deepgram heard no words in it.'), h('label', {}, none ? 'You can write the words yourself' : v.words ? 'The words' : 'What Deepgram heard. Please mend any mistakes', text),
      v.accepted && h('p.soft', {}, v.in_box ? 'In Box, in the folder “Grandma’s voice”.' : 'Not saved to Box yet. It is safe here.'),
      h('div.row', {}, late && keep, none ? again('Transcribe it now') : v.accepted && !v.in_box && again('Try Box again')));
  }; draw(v); return box;
}
function fixRow(f) {
  const span = x => x.date_to ? `${x.date_from} to ${x.date_to}` : x.date_from, line = (a, b) => a === b ? null : h('div', {}, h('del', {}, a || 'nothing'), ' ', h('ins', {}, b || 'nothing'));
  if (f.says && (!dates[f.id] || !dates[f.id].mine)) dates[f.id] = { ...f.says };
  const year = (k, label) => h('label', {}, label, h('input', { value: dates[f.id][k], maxLength: 10, inputMode: 'numeric', style: 'width:130px', oninput: e => { dates[f.id][k] = e.target.value; dates[f.id].mine = true; } }));
  return h('div.fix', {}, h('img', { src: f.photo.thumb, alt: f.photo.caption }), h('div', {}, h('b', {}, f.review_id === 'again' ? 'Shoebox looked again' : f.review_id === 'timeline' ? 'Your family years changed' : f.who || 'A relative'), line(span(f.photo), span(f)), line(f.photo.caption, f.caption), line(f.photo.people.join(', '), f.people.join(', ')), f.note && h('p', { style: 'font-family:var(--hand)' }, '“' + f.note + '”'), f.recording && voiceNote(f.recording, f),
    f.says && h('div.stack', { style: 'gap:6px' }, h('div.row', {}, year('from', 'The date she says'), year('to', 'to, if unsure')), h('p.soft', {}, f.says.from ? 'Read from her words. Check it, or clear it to keep the date as it is.' : 'Fill this in if she says a date. Empty keeps the date as it is.' + (f.recording.language === 'Amharic' ? ' If she counts in the Ethiopian calendar, write the Gregorian year.' : '')))),
    h('div.row', {}, h('button.main', { onclick: e => decide(e.target, [f.id], true) }, 'Accept'), h('button', { onclick: e => decide(e.target, [f.id], false) }, 'Dismiss')));
}
function foot() {
  const code = h('input', { type: 'password', autocomplete: 'current-password', placeholder: 'Passcode', ariaLabel: 'Owner passcode', style: 'width:220px' });
  fill($('#foot'), [S.stand_ins && h('p.say', {}, 'This is practice, on one computer. The archive, Gemini and the Sprites are stand-ins.'),
    S.owner ? h('div.row', {}, h('span', {}, `${S.corrections} correction${S.corrections === 1 ? '' : 's'} and ${S.names.length} name${S.names.length === 1 ? '' : 's'} remembered.`), h('button.quiet', { onclick: async () => { await api('/api/logout', {}); waiting = edits = null; await load(); fromBox(); start(); } }, 'Sign out')) :
      S.front ? h('p.soft', {}, 'The owner opens the box at its own private address, not here.') : h('form.row', { onsubmit: async e => { e.preventDefault(); try { await api('/api/login', { passcode: code.value }); await load(); fromBox(); await comeBack(); start(); scrollTo(0, 0); } catch (x) { toast(x.message); } } }, h('span', {}, 'Is this your box?'), code, h('button', {}, 'Open it'))]);
}

// ---- Undo: the computer goes away and comes back -----------------------------------------------------------------

const KEEP = 'shoebox-undo', kept = () => { try { return JSON.parse(localStorage.getItem(KEEP)); } catch { return null; } };
async function rewind() {
  const since = S.batch.started_at, before = (await api('/api/health')).boot, r = await api('/api/undo', {});
  localStorage.setItem(KEEP, JSON.stringify({ ticket: r.ticket, boot: before, since, at: Date.now() })); await watch(kept());
}
async function watch(k) {
  const t = h('div.clock.stamp', { ariaHidden: 'true' }), title = h('h2', {}, 'The computer is rewinding'), say = h('p', {}, 'It is going back to just before this batch. This page will reconnect by itself.'), more = h('div.row'), el = h('div', { id: 'rewind', role: 'alertdialog', ariaLabel: 'The computer is rewinding' }, h('div.stack', {}, t, title, say, more));
  document.body.append(el); $('#toast')?.remove();
  const from = k.at, to = Date.parse(k.since), begun = Date.now(), two = n => String(n).padStart(2, '0'); let quiet = false;
  const tick = () => { const f = 1 - Math.exp(-(Date.now() - begun) / 7000), d = new Date(from + (to - from) * f); t.textContent = `${d.getFullYear()}-${two(d.getMonth() + 1)}-${two(d.getDate())} ${two(d.getHours())}:${two(d.getMinutes())}:${two(d.getSeconds())}`; };
  tick(); const spin = setInterval(tick, 70), stop = () => clearInterval(spin);
  for (; ;) {
    await new Promise(r => setTimeout(r, 900));
    const c = new AbortController(), kill = setTimeout(() => c.abort(), 5000); let s = null;
    try { const r = await fetch('/api/health', { signal: c.signal, cache: 'no-store' }); if (r.ok) s = await r.json(); } catch { } clearTimeout(kill);
    if (!s) { if (!quiet) { quiet = true; title.textContent = 'It has gone quiet'; say.textContent = 'That is the rewind. It will be back in a moment.'; } }
    else if (s.undo?.state === 'moved') { stop(); localStorage.removeItem(KEEP); location.href = s.undo.url + '/#undo=' + encodeURIComponent(k.ticket); return; }
    else if (s.undo?.state === 'failed') { stop(); localStorage.removeItem(KEEP); title.textContent = 'It didn’t rewind'; say.textContent = 'Nothing was lost, and your photos are as they were. You can correct them one by one, or try again.'; more.append(h('button', { onclick: () => location.reload() }, 'Go back to the box')); return; }
    else if (s.boot !== k.boot && !s.undo) { stop(); title.textContent = 'It’s back'; say.textContent = 'Opening the box.'; waiting = edits = null; try { await load(); fromBox(); await comeBack(); } catch (e) { toast(e.message); } el.remove(); start(); scrollTo(0, 0); return; }
    if (Date.now() - begun > 180000 && !more.childNodes.length) { say.textContent = 'This is taking longer than it should. You can keep waiting, or reload the page.'; more.append(h('button', { onclick: () => location.reload() }, 'Reload')); }
  }
}
async function comeBack() {                                 // hand the ticket back, so the archive matches the rewound catalog
  const here = location.hash.match(/^#undo=(.+)$/), ticket = here ? decodeURIComponent(here[1]) : kept()?.ticket; if (!ticket || !S.owner) return;
  try { const r = await api('/api/undo/finish', { ticket }); localStorage.removeItem(KEEP); if (here) history.replaceState(null, '', '/'); await load(); if (!r.again) toast(r.files ? `That batch is undone. Its copies stay in ${r.in_tigris ? 'Tigris' : 'Box'}, with a list of them under Undo history.` : 'That batch is undone.'); }
  catch (e) { if (e.status === 400) localStorage.removeItem(KEEP); throw e; }
}

const loaded = load();
(async () => {
  try {
    await loaded; if (!busyLive) { start(); if (location.hash === '#live') ready(); } document.dispatchEvent(new Event('settled')); const k = kept(); fromBox();
    if (k && S.owner && S.boot === k.boot) await watch(k); else await comeBack();
    if (location.hash.startsWith('#undo=') && !S.owner) toast('Sign in at the bottom of the page to finish the Undo.');
  } catch (e) { put(h('p', {}, e.message), h('button', { onclick: () => location.reload() }, 'Try again')); }
})();
addEventListener('pagehide', stopCamera);
