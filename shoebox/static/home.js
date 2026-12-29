// What a visitor can try without signing in: the tour, Inside Box and the sample timeline. None of it touches the owner's files.
import { $, h, fill, pieces, api, busy, patiently } from './common.js';

// ---- the 60-second tour ------------------------------------------------------------------------------------------

$('#judge-off').onclick = () => { document.documentElement.dataset.judge = 'off'; try { localStorage.setItem('shoebox-judge', 'off'); } catch { } };
const KEPT = 'shoebox-tour', stops = () => [...document.querySelectorAll('.judge .stops a[data-say]')];
let stop = '#live', started = false, touched = false;
function tour(to) {                                         // it only says where you are. The links do what they do
  if (to) { stop = to; started = true; try { sessionStorage.setItem(KEPT, to); } catch { } }
  const all = stops(), at = Math.max(0, all.findIndex(a => a.hash === stop)), text = all[at].textContent.replace(/^\d+\. /, '');
  all.forEach((a, n) => n === at && started ? a.setAttribute('aria-current', 'step') : a.removeAttribute('aria-current')); if (to) $('#stops').scrollTo({ left: all[at].offsetLeft - 14 });
  $('#tour').classList.toggle('on', started); fill($('#tour-say'), h('b', {}, `Step ${at + 1} of ${all.length}${started ? `, ${text[0].toLowerCase() + text.slice(1)}` : ''}.`), ` `, h('span.tip', {}, all[at].dataset.say));
  $('#tour-back').disabled = at === 0; $('#tour-next').disabled = at === all.length - 1; document.documentElement.style.setProperty('--tour', started ? `${$('#tour').offsetHeight}px` : '0px');
}
const move = by => { const all = stops(); all[all.findIndex(a => a.hash === stop) + by]?.click(); };
$('#tour-back').onclick = () => move(-1); $('#tour-next').onclick = () => move(1);
const known = (to = location.hash) => [...document.querySelectorAll('.judge .stops a[data-say]')].some(a => a.hash === to);
document.addEventListener('click', e => { const a = e.target.closest?.('a[href^="#"]'); if (a && a.id !== 'go' && known(a.hash)) { touched = true; tour(a.hash); } });      // before the browser goes there, so that the bar covers nothing. Also for links drawn later
addEventListener('hashchange', () => known() && tour(location.hash)); addEventListener('resize', () => tour()); document.addEventListener('stops', () => tour());
let kept = null; try { kept = sessionStorage.getItem(KEPT); } catch { } tour(known() ? location.hash : known(kept) ? kept : null);
['wheel', 'touchmove', 'keydown', 'pointerdown'].forEach(k => addEventListener(k, () => touched = true, { once: true, passive: true }));
const settle = () => { if (!touched && /^#[a-z]+$/.test(location.hash)) (location.hash === '#live' && $('#run-live') ? $('#run-live').scrollIntoView({ block: 'center' }) : $(location.hash)?.scrollIntoView()); };      // the page above grew after the browser went to the link's place

const strip = $('#stops'), more = () => $('.judge').classList.toggle('end', strip.scrollLeft + strip.clientWidth > strip.scrollWidth - 8);      // the arrow shows that the strip goes on
strip.addEventListener('scroll', more, { passive: true }); addEventListener('resize', more); more();
document.querySelector('a[href="#accuracy"]')?.addEventListener('click', () => $('#accuracy').open = true);
$('#stops-more').onclick = () => strip.scrollBy({ left: strip.clientWidth * .8, behavior: matchMedia('(prefers-reduced-motion:reduce)').matches ? 'auto' : 'smooth' });

// ---- inside Box --------------------------------------------------------------------------------------------------

const clock = t => new Date(t).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });
const TRYING = { asking: () => 'Asking Box now.', again: () => 'Box isn’t answering yet. Trying again by itself.', stopped: () => ['Box didn’t answer just now. ', h('button.quiet.small', { onclick: askBox }, 'Try again')] };
function inside(s, how) {                                   // how: where the asking is, as in TRYING, or nothing once Box has answered
  const el = $('#inside-box'), by = {}; for (const p of s.photos) (by[p.decade] ??= []).push(p);
  const unsure = s.photos.filter(p => p.range), pane = h('div.pane.stack', { role: 'region', ariaLabel: 'What is in it', tabIndex: -1 }), home = 'Shoebox / Public samples';
  const badge = live => h('span', { className: live ? 'badge live' : 'badge' }, live ? 'Live from Box' : how === 'asking' || how === 'again' ? 'Checking Box…' : 'Saved copy');
  const says = (live, what) => h('p.soft.says', {}, badge(live), ' ', live ? `Box listed ${what} at ${clock(s.read_at)}, and the fingerprints match. The pictures come from Shoebox’s own copies.` : how ? ['The pictures are Shoebox’s own copies. ', TRYING[how]()] : `This is Shoebox’s own copy of what it puts there. ${s.read_at ? `Box didn’t confirm all of it when last asked. It last answered at ${clock(s.read_at)}.` : 'Box hasn’t confirmed it yet.'}`);
  const prints = (l, name) => h('div.shots', {}, l.map(p => h('figure', {}, h('img', { src: p.thumb, alt: p.caption, loading: 'lazy' }), h('figcaption', {}, name(p)))));
  const views = [
    ['To date', '', s.live.to_date, `${home}`, 'the 12 prints', () => [h('p', {}, 'New prints wait here, with no date. The originals are never changed.'), prints(s.photos, p => pieces(p.raw))]],
    ...Object.keys(by).sort().map(d => [d, d, s.live.finished, `${home} / Finished / ${d}`, 'this folder', () => [prints(by[d], p => [h('b', {}, `Date taken: ${p.when}`), h('br'), pieces(p.file)]), h('p.soft', {}, 'The date is inside each file. Photo apps need one exact day to sort by, so a year alone is stored as 1 July.')]]),
    ['Archive Index.md', 'md', s.live.index, `${home} / Archive Index.md`, 'this file', () => [h('p', {}, 'Each line says which original became which dated copy, and why. That is enough to rebuild the catalog, with no AI.'),
      h('div.sheet.index', { tabIndex: 0, role: 'region', ariaLabel: 'Archive Index.md' }, h('table', {}, h('thead', {}, h('tr', {}, ['Untouched original', 'Dated copy', 'Date', 'Why', 'Box file ID', 'Fingerprint (SHA-1)'].map(t => h('th', { scope: 'col' }, t)))), h('tbody', {}, s.photos.map(p => h('tr', {}, h('th', { scope: 'row' }, pieces(p.raw)), [['Dated copy', pieces(p.file)], ['Date', p.when], ['Why', p.why], ['Box file ID', h('span.id', {}, p.raw_id || 'given by Box')], ['Fingerprint', h('span.id', { title: p.sha1 }, p.sha1.slice(0, 10) + '…')]].map(([k, v]) => h('td', { 'data-label': k }, h('span', {}, v))))))))]],
    ['Needs Grandma.md', 'md', s.live.grandma, `${home} / Needs Grandma.md`, 'this file', () => [h('p', {}, `Of these samples, ${unsure.length} have only a range of years. Each comes with what Gemini saw and a question for a relative.`),
      unsure.map(p => h('article.ripple', {}, h('img', { src: p.thumb, alt: p.caption, loading: 'lazy' }), h('div.stack', { style: 'gap:4px' }, h('b', {}, p.when[0].toUpperCase() + p.when.slice(1)), h('p', {}, h('b', {}, 'Question: '), p.question), h('p.soft', {}, `What was enlarged: ${p.looked.join('; ') || 'nothing'}`), h('p.soft', {}, `Clues: ${p.clues.join('; ')}`))))]],
  ];
  const tabs = views.map(([name, kind, live], i) => h('button', { className: kind === 'md' ? 'file' : kind ? 'folder' : 'folder all', ariaPressed: 'false', onclick: () => open(i) }, h('span', {}, name), h('span.many', {}, kind === 'md' ? '' : kind ? by[kind].length : s.photos.length)));
  const open = i => { inside.at = i; inside.now = [views[i][2], views[i][4]]; tabs.forEach((t, n) => t.setAttribute('aria-pressed', n === i)); const strip = tabs[i].parentElement; requestAnimationFrame(() => strip && (strip.scrollLeft = tabs[i].offsetLeft - 40)); const [, , live, path, what, draw] = views[i]; fill(pane, h('p.path', {}, path), says(live, what), draw()); };
  fill(el, h('div.box', {}, h('div.tree', { role: 'group', ariaLabel: 'Folders and files' }, h('b.step', {}, '1. New prints'), tabs[0], h('b.step', {}, '2. Finished, by decade'), tabs.slice(1, -2), h('b.step', {}, '3. Files anyone can read'), tabs.slice(-2)), pane)); inside.names = views.map(v => v[0]); inside.open = open; open(inside.at ?? inside.names.indexOf('1940s'));
  inside.how = to => { how = to; $('#inside-box .says').replaceWith(says(...inside.now)); marks(); };
  const marks = () => {                                     // the heading, and the line at the top of the page. shell.py says the same before any script runs
    const b = badge(s.live.to_date && s.live.finished && s.live.index); b.id = 'way-badge'; $('#way-badge').replaceWith(b); const n = Object.values(s.live).filter(Boolean).length, all = Object.keys(s.live).length;
    $('#box-line').textContent = n ? `Box is ${n === all ? 'live, and all' : `partly live, and ${n} of`} ${all} parts matched at ${clock(s.read_at)}.` : how === 'asking' || how === 'again' ? 'Box is being checked now.' : 'Box couldn’t be confirmed just now, so a saved copy is shown.';
  }; marks();
}
const saved = async () => { const r = await fetch('/demo/inside.json'); if (!r.ok) throw Object.assign(new Error('The folder can’t be shown right now.'), { status: r.status }); return r.json(); };
let first = null;                                           // the saved copy, once it is drawn
async function askBox() {                                   // Box's own answer when it comes. If it doesn't, the saved copy stays, and says so
  inside.how('asking'); let r = null;
  try { r = await patiently(async () => { const r = await api('/api/inside'); return { ...r, retry: r.reading || r.retry }; }, { wait: () => inside.how('again') }); } catch { }
  if (r && Object.values(r.live).some(Boolean)) inside(r, r.retry ? 'stopped' : ''); else if (r && !r.retry) inside(r); else inside({ ...first, live: none(first), read_at: r?.read_at ?? first.read_at }, 'stopped');
}
const none = s => Object.fromEntries(Object.keys(s.live).map(k => [k, false]));
patiently(saved).then(s => {                                // what the server already knew from Box, in the last ten minutes, stays on the page while Box is asked again
  const { live, at } = $('#inside-box').dataset, l = live.split(' '); first = { ...s, live: Object.fromEntries(Object.keys(s.live).map(k => [k, l.includes(k)])), read_at: at || null }; inside(first, 'asking'); return askBox();
}).catch(e => first || fill($('#inside-box'), h('p.say.warn', {}, e.message)));

// ---- one line in a file ------------------------------------------------------------------------------------------

const put = (text, lines) => {                              // a line for the same name is replaced, and a new one goes under Births
  const all = text.split('\n');
  for (const l of lines) { const who = l.slice(0, l.lastIndexOf(':') + 1), at = all.findIndex(x => x.startsWith(who)); if (at >= 0) all[at] = l; else all.splice(all.indexOf('## Births') + 1, 0, l); }
  return all.join('\n');
};
const count = (n, one, more) => `${n} ${n === 1 ? one : more}`;

function card(p) {
  const now = p.change === 'clash' ? h('p.say.warn', {}, `No longer fits. ${p.why}`) : p.after ? h('div', {}, h('div.turned', {}, h('div', {}, h('span', {}, 'Before'), h('del', {}, p.before)), h('div', {}, h('span', {}, 'After'), h('b', {}, p.after))), h('p.soft', {}, p.why)) : h('div.found', {}, p.before);
  const right = p.after ? p.holds : p.held;
  return h('article.ripple', { className: p.change ? 'ripple hit' : 'ripple' }, h('img', { src: p.thumb, alt: p.caption, loading: 'lazy' }), h('div.stack', { style: 'gap:6px' }, h('b', {}, p.caption), p.who.length > 0 && h('p.soft', {}, `In the photo: ${p.who.join(', ')}.`), now,
    p.change !== 'clash' && h('p', { className: right ? 'good' : 'bad' }, `${right ? '✓ Fits' : '✗ Misses'} the real date: ${p.known}`), !p.change && !p.held && h('p.soft', {}, 'The planted mistake is to blame: the file says she was born in 1938.')));
}

async function ripple() {
  const el = $('#ripple-try'), s = await api('/api/ripple'), file = h('textarea.file', { value: s.text, rows: 11, spellcheck: false, maxLength: 4000, ariaLabel: 'Family timeline.md, a sample you can edit' });
  const diff = h('div'), out = h('div', { role: 'status' }), photos = h('div.stack', {}, s.photos.map(card)); let turn = 0, soon;
  const yes = h('button.main', { disabled: true, onclick: () => busy(yes, async () => {
    const r = await api('/api/ripple', { was: s.text, text: file.value, approve: true }), wide = r.photos.filter(p => p.change === 'widened').length, clash = r.photos.filter(p => p.change === 'clash').length;
    fill(photos, [...r.photos, ...s.photos.filter(p => !r.photos.some(q => q.id === p.id))].map(card));
    fill(out, h('p.tally', {}, h('b', {}, `${r.photos.length} of ${r.checked} photos dated again`), r.narrowed > 0 && h('b', {}, `${count(r.narrowed, 'range', 'ranges')} narrowed`), wide > 0 && h('b', {}, `${count(wide, 'wrong limit', 'wrong limits')} lifted`), clash > 0 && h('b', {}, `${count(clash, 'photo', 'photos')} no longer fit${clash === 1 ? 's' : ''}`), h('span', {}, '0 AI calls'), h('span', {}, `${r.ms} ms`), h('span', {}, '$0.00')), r.photos.length > 0 && h('p.soft', {}, 'These were worked out by fixed rules, like “nobody is in a photo before they are born”.')); out.scrollIntoView({ block: 'nearest' });
  }) }, 'Approve, and date again (0 AI calls)');
  const preview = async () => {
    const mine = ++turn; fill(out); fill(photos, s.photos.map(card));
    if (file.value === s.text) { yes.disabled = true; return fill(diff, h('p.soft', {}, 'No change yet. Start with “Fix the wrong year”, or type in the file.')); }
    try {
      const r = await api('/api/ripple', { was: s.text, text: file.value }); if (mine !== turn) return;
      yes.disabled = !r.changes.length;
      fill(diff, h('pre.diff', { ariaLabel: 'What changed in the file' }, r.diff.map(l => h('span', { className: { '+': 'add', '-': 'cut' }[l[0]] || '' }, l || ' '))), !r.changes.length && h('p.soft', {}, 'No year changed, so there is nothing to check again.'));
    } catch (e) { if (mine === turn) { yes.disabled = true; fill(diff, h('p.say.warn', {}, e.message)); } }
  };
  file.addEventListener('input', () => { yes.disabled = true; clearTimeout(soon); soon = setTimeout(preview, 300); });
  const set = t => { file.value = t; clearTimeout(soon); return preview(); };
  fill(el, h('div.two', {}, h('div.stack', {}, h('div.chips', {}, s.presets.map((p, i) => h('button', { className: i ? '' : 'on', onclick: () => set(put(s.text, p.lines)) }, p.label)), h('button', { onclick: () => set(s.text) }, 'Start again')), h('label', {}, 'Family timeline.md', file), diff, h('div.row', {}, yes)), h('div.stack', {}, out, photos)));
  preview();
}
// ---- one correction, and what it suggests. Yes and no stay in this page --------------------------------------------

const SAID = { 'lee-county-wagon': 'That was the summer of 1935.', 'proctor-family': 'It was 1940.', 'gainesville-studio': 'It was 1902.' };
$('#learn-photo').addEventListener('change', e => { $('#learn-said').value = SAID[e.target.value]; fill($('#learn-out')); });
$('#learn-form').addEventListener('submit', e => { e.preventDefault(); busy($('#learn-go'), learn, 'Working it out'); });
async function learn() {
  const el = $('#learn-out'); let r; fill(el);
  try { r = await api('/api/learn', { id: $('#learn-photo').value, said: $('#learn-said').value }); } catch (e) { return fill(el, h('p.say.warn', {}, e.message)); }
  const tally = h('p.soft'), done = new Map(), count_ = () => { const n = v => [...done.values()].filter(x => x === v).length; tally.textContent = `${n(true)} approved, ${n(false)} dismissed. Only on this page: nothing was saved or filed.`; };
  const one = p => {
    const box = h('article.ripple'), draw = () => {
      const yes = done.get(p.id), pick = v => () => { v === undefined ? done.delete(p.id) : done.set(p.id, v); draw(); count_(); box.querySelector('button').focus({ preventScroll: true }); }, fits = yes ? p.holds : p.held; box.className = yes ? 'ripple hit' : 'ripple';
      fill(box, h('img', { src: p.thumb, alt: p.caption, loading: 'lazy' }), h('div.stack', { style: 'gap:6px' }, h('b', {}, p.caption),
        yes === false ? h('div.found', {}, p.before) : h('div.turned', {}, h('div', {}, h('span', {}, 'Now'), h('del', {}, p.before)), h('div', {}, h('span', {}, yes ? 'Approved' : 'Suggested'), h('b', {}, p.after))), h('p.soft', {}, p.why),
        yes !== undefined && h('p', { className: fits ? 'good' : 'bad' }, `${fits ? '✓ Fits' : '✗ Misses'} the real date: ${p.known}`),
        yes && h('p.soft', {}, p.decades[0] === p.decades[1] ? `For the family, a new dated copy would go to Box, still in ${p.decades[1]}.` : `For the family, a new dated copy would go to Box in ${p.decades[1]} instead of ${p.decades[0]}. The old copy would stay.`),
        h('div.row', {}, yes === undefined ? [h('button.main', { onclick: pick(true) }, 'Approve'), h('button', { onclick: pick(false) }, 'Dismiss')] : h('button', { onclick: pick(undefined) }, 'Undo'))));
    }; draw(); return box;
  };
  const source = r.clash ? null : h('p.soft', {}, r.pinecone ? (r.stand_in ? 'A local stand-in for Pinecone searched the public samples.' : 'Live: Pinecone searched the public samples.') : 'Pinecone wasn’t used this time, so Shoebox compared words the public descriptions share.');
  count_(); fill(el, source, h('p', {}, h('b', {}, `Shoebox read ${r.date} in that.`), ' ', r.clash ? `${r.clash} So it suggests nothing from it.` : r.photos.length ? 'These are only suggestions, and one can be wrong.' : 'No similar sample gets better years from it.'), r.photos.map(one), r.photos.length > 0 && tally);
}

const drawn = ripple().catch(e => fill($('#ripple-try'), h('p.say.warn', {}, e.message)));
Promise.all([drawn, new Promise(r => document.addEventListener('settled', r, { once: true }))]).then(settle);
