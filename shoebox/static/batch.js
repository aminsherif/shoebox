// The practice batch: a Box folder is dated, checked, filed and taken back, with four public samples and the answers saved for them.
// It asks nobody anything. Every change is in this page alone, and is gone when the page is. The server draws the first view (shell.batch).
import { $, h, fill } from './common.js';

const el = $('#batch'), all = JSON.parse($('#batch-data')?.textContent || '[]'), calm = matchMedia('(prefers-reduced-motion:reduce)');
const STAGES = ['Waiting', 'Checkpoint', 'Dated', 'Approved', 'Rewound'], THIS = new Date().getFullYear();
const wait = ms => new Promise(r => setTimeout(r, calm.matches ? Math.min(ms, 120) : ms));
const two = n => String(n).padStart(2, '0'), clock = d => [d.getHours(), d.getMinutes(), d.getSeconds()].map(two).join(':');
const words = p => p.date || (p.from === p.to ? String(p.from) : `${p.from} to ${p.to}`), decade = p => `${Math.floor((p.from + p.to) / 20) * 10}s`;
const name = p => `${p.file || (p.from === p.to ? p.from : `${p.from}_to_${p.to}`)}_${p.title}.jpg`;
let stage = 0, photos = [], saved = null;

const go = $('#batch-go'), say = $('#batch-say'), rows = $('#batch-rows'), done = $('#batch-done'), index = $('#batch-index'), time = $('#batch-clock'), count = $('#batch-count'), stay = $('#batch-stay');
const mark = n => { stage = n; el.dataset.stage = n; $('#batch-stages').replaceChildren(...STAGES.map((s, i) => h('li', { ariaCurrent: i === n ? 'step' : null, className: i < n ? 'past' : '' }, s))); };
const next = (label, words, danger) => { go.textContent = label; go.className = danger ? 'danger' : 'main'; go.disabled = false; say.textContent = words; };
const tally = () => { const n = s => photos.filter(p => s.includes(p.state)).length; count.textContent = `${n(['waiting', 'looking'])} waiting, ${n(['draft'])} drafted, ${n(['filed'])} filed`; };

function row(p) {                                           // one photo in Shoebox's list
  const li = p.li ??= h('li'), about = h('div');
  const set = (from, to, by) => { Object.assign(p, { from, to, by, date: '', file: '', ask: false }); row(p); };
  if (p.state === 'waiting') fill(about, h('b', {}, p.raw), h('p.soft', {}, 'No date yet'));
  if (p.state === 'looking') fill(about, h('b', {}, p.raw), h('p.soft.busy', {}, p.step || 'Looking at the whole print'));
  if (p.state === 'draft') {
    const text = h('input', { value: words(p), ariaLabel: `Year for ${p.raw}`, maxLength: 14, autocomplete: 'off' }), wrong = h('p.bad', { role: 'alert' });
    p.use = () => {                                         // true once what was typed counts. Approving asks this too
      if (text.value.trim() === words(p)) { p.edit = false; row(p); return true; }
      const m = text.value.trim().match(/^(\d{4})(?:\s*(?:to|-|–)\s*(\d{4}))?$/), a = +m?.[1], b = +(m?.[2] || a);
      if (!m || a < 1826 || b > THIS || b < a) { wrong.textContent = 'Write a year like 1940, or a range like 1920 to 1925.'; text.focus(); return false; }
      p.edit = false; set(a, b, 'You set this date.'); return true;
    };
    fill(about, h('div.found', {}, words(p)), h('p.soft', {}, p.by || p.why), p.ask && h('p.say', {}, h('b', {}, 'Set aside for Grandma. '), p.question),
      p.edit ? h('form.row', { onsubmit: e => { e.preventDefault(); if (p.use()) li.querySelector('button').focus(); } }, text, h('button', {}, 'Use it'), wrong) : h('div.row', {}, h('button.quiet.small', { type: 'button', ariaLabel: `Change the date of ${p.raw}`, onclick: () => { p.edit = true; row(p); li.querySelector('input').select(); } }, 'Change the date'),
        p.ask && h('button.quiet.small', { type: 'button', onclick: () => { set(p.known, p.known, `Grandma’s practice answer. It is what the photo’s source says: ${p.source}.`); li.querySelector('button').focus(); } }, 'Play Grandma’s answer')));
  }
  if (p.state === 'filed') fill(about, h('div.found', {}, words(p)), h('p.good', {}, `✓ Copy filed in Finished/${decade(p)}`));
  li.className = `${p.state}`; fill(li, h('img', { src: p.small, alt: '' }), about); return li;
}
function fly(img, from) {                                   // the copy goes from the list to its folder
  if (calm.matches || !img.animate) return; const a = from.getBoundingClientRect(), b = img.getBoundingClientRect(); if (!b.width) return;
  img.animate([{ transform: `translate(${a.left - b.left}px,${a.top - b.top}px) scale(${a.width / b.width})` }, { transform: 'none' }], { duration: 750, easing: 'cubic-bezier(.3,.7,.3,1)' });
}
function shelf() {                                          // Finished, a folder for each decade
  const by = {}; for (const p of photos) if (p.copy) (by[p.copy] ??= []).push(p);
  fill(done, Object.keys(by).sort().map(d => h('div.drawer', {}, h('span', {}, d), by[d].map(p => p.img)))); if (!Object.keys(by).length) fill(done, h('p.soft', {}, 'No dated copies yet'));
}
const ledger = () => { const l = photos.filter(p => p.copy), open = photos.filter(p => p.copy && p.from !== p.to).length; fill(index, h('summary', {}, `Archive Index.md: ${l.length ? `${l.length} lines` : 'empty'}`), l.length ? h('ul', {}, l.map(p => h('li', {}, h('b', {}, p.raw), ` became ${name(p)}. ${p.by || p.why}`))) : h('p.soft', {}, 'It gets a line for each photo that is filed.'), open > 0 && h('p.soft', {}, `Needs Grandma.md lists the ${open} with only a range of years.`)); };

const small = matchMedia('(max-width:820px)'), follow = (what, block = 'start') => small.matches && what.scrollIntoView({ block, behavior: calm.matches ? 'auto' : 'smooth' }), [box, sprite] = el?.querySelectorAll('.bay') || [], after = $('#batch-after');      // on a phone the two panels are one above the other

function begin() {
  photos = all.map(p => ({ ...p, state: 'waiting' })); saved = null; fill(rows, photos.map(row)); shelf(); ledger(); time.textContent = '--:--:--'; stay.textContent = 'Untouched originals'; tally(); mark(0); after.hidden = true;
  next('Date the whole folder', 'Four prints wait in To date. None has a date.');
}
async function date() {
  follow(sprite); mark(1); saved = new Date(); time.textContent = clock(saved); say.textContent = 'First, Shoebox saves a checkpoint of its whole computer.'; await wait(1100); mark(2);
  for (const [n, p] of photos.entries()) { say.textContent = `Photo ${n + 1} of ${photos.length}. Nothing is filed yet.`; p.state = 'looking'; row(p); follow(p.li, 'nearest'); await wait(p.step ? 1200 : 700); p.state = 'draft'; row(p); tally(); follow(p.li, 'nearest'); }
  const ask = photos.filter(p => p.ask).length; next(`Approve all ${photos.length}`, `${photos.length - ask} are ready, ${ask} is for Grandma. Change any date, then approve.`);
}
async function file() {
  for (const p of photos) if (p.edit && !p.use()) { follow(p.li, 'nearest'); say.textContent = `Check the year for ${p.raw} first. Nothing was filed.`; go.disabled = false; return; }
  follow(box); mark(3); say.textContent = 'Filing a dated copy of each.';
  for (const [n, p] of photos.entries()) { const from = p.li.querySelector('img'); p.state = 'filed'; p.ask = p.edit = false; p.copy = decade(p); p.img = h('img', { src: p.thumb, alt: `${p.raw}, dated ${words(p)}`, title: name(p) }); row(p); shelf(); fly(p.img, p.li.querySelector('img') || from); tally(); await wait(420); }
  ledger(); stay.textContent = '✓ All 4 still here, unchanged'; await wait(300); next('Undo the whole batch', 'All 4 are filed by decade. Changed your mind?', true);
}
async function rewind() {
  follow(sprite); mark(4); const from = Date.now(), began = performance.now(), long = calm.matches ? 0 : 1700; say.textContent = `Going back to ${clock(saved)}.`; el.classList.add('back');
  await new Promise(ok => { const tick = () => { const f = long ? Math.min(1, (performance.now() - began) / long) : 1, left = Math.ceil(photos.length * (1 - f)); time.textContent = clock(new Date(from + (saved - from) * f)); photos.forEach((p, i) => { if (i >= left && p.state !== 'waiting') { p.state = 'waiting'; row(p); } }); tally(); f < 1 ? requestAnimationFrame(tick) : ok(); }; tick(); });
  el.classList.remove('back'); after.hidden = false; next('Start again', 'Undone. Shoebox is back, and Box kept everything.'); follow(after);
}
if (go && all.length) {
  new ResizeObserver(() => el.style.setProperty('--bar', `${go.parentElement.offsetHeight}px`)).observe(go.parentElement); begin(); go.addEventListener('click', async () => { go.disabled = true; await [date, null, file, rewind, begin][stage](); if (document.activeElement === document.body) go.focus({ preventScroll: true }); }); }
