// What a visitor can try without signing in: the sample timeline and the safety proof. None of it touches the owner's Box.
import { $, h, fill, api, toast, busy } from './common.js';

// ---- the judges' strip -------------------------------------------------------------------------------------------

$('#judge-off').onclick = () => { document.documentElement.dataset.judge = 'off'; try { localStorage.setItem('shoebox-judge', 'off'); } catch { } };
const openProof = () => { if (location.hash === '#proof') $('#proof details').open = true; };
addEventListener('hashchange', openProof); openProof();
document.querySelector('.judge a[href="#proof"]').addEventListener('click', () => $('#proof details').open = true);      // also when the address already ends in #proof

// ---- inside Box --------------------------------------------------------------------------------------------------

const clock = t => new Date(t).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });
function inside(s, asking) {
  const el = $('#inside-box'), by = {}; for (const p of s.photos) (by[p.decade] ??= []).push(p);
  const unsure = s.photos.filter(p => p.range), pane = h('div.pane.stack', { role: 'region', ariaLabel: 'What is in it', tabIndex: -1 }), home = 'Shoebox / Public samples';
  const badge = live => h('span', { className: live ? 'badge live' : 'badge' }, live ? 'Live from Box' : 'Saved copy');
  const says = (live, what) => h('p.soft', {}, badge(live), ' ', live ? `Box listed ${what} at ${clock(s.read_at)}. The SHA-1 fingerprints match Shoebox’s own copies, which are shown here.` : asking ? 'Asking Box for the live folder.' : `This is what Shoebox puts there. ${s.read_at ? `Box didn’t confirm all of it when last asked. It last answered at ${clock(s.read_at)}.` : 'Box hasn’t confirmed it yet.'}`);
  const prints = (l, name) => h('div.shots', {}, l.map(p => h('figure', {}, h('img', { src: p.thumb, alt: p.caption, loading: 'lazy' }), h('figcaption', {}, name(p)))));
  const views = [
    ['To date', '', s.live.to_date, `${home}`, 'the 12 prints', () => [h('p', {}, 'New prints start here, with no date. A family drops theirs in Shoebox / To date. The samples wait on this public shelf instead. The originals are never changed.'), prints(s.photos, p => p.raw)]],
    ...Object.keys(by).sort().map(d => [d, d, s.live.finished, `${home} / Finished / ${d}`, 'this folder', () => [h('p', {}, 'A dated copy goes in the folder of its decade. The date is inside the photo file, where Windows and Google Photos look for it.'), prints(by[d], p => [h('b', {}, `Date taken: ${p.date}`), h('br'), p.file])]]),
    ['Archive Index.md', 'md', s.live.index, `${home} / Archive Index.md`, 'this file', () => [h('p', {}, 'Which untouched original belongs to which dated copy, and why. A new Shoebox can rebuild its catalog from a file like this, with no AI.'),
      h('div.sheet', { tabIndex: 0, role: 'region', ariaLabel: 'Archive Index.md' }, h('table', {}, h('thead', {}, h('tr', {}, ['Untouched original', 'Box file ID', 'SHA-1', 'Dated copy', 'Date in the file', 'Why'].map(t => h('th', { scope: 'col' }, t)))), h('tbody', {}, s.photos.map(p => h('tr', {}, h('th', { scope: 'row' }, p.raw), h('td', {}, p.raw_id || 'given by Box'), h('td', { title: p.sha1 }, p.sha1.slice(0, 10) + '…'), h('td', {}, p.file), h('td', {}, p.date), h('td', {}, p.why))))))]],
    ['Needs Grandma.md', 'md', s.live.grandma, `${home} / Needs Grandma.md`, 'this file', () => [h('p', {}, `Of these samples, ${unsure.length} have only a range of years. Each comes with what Gemini saw and a question for a relative.`),
      unsure.map(p => h('article.ripple', {}, h('img', { src: p.thumb, alt: p.caption, loading: 'lazy' }), h('div.stack', { style: 'gap:4px' }, h('b', {}, p.when[0].toUpperCase() + p.when.slice(1)), h('p', {}, h('b', {}, 'Question: '), p.question), h('p.soft', {}, `What was enlarged: ${p.looked.join('; ') || 'nothing'}`), h('p.soft', {}, `Clues: ${p.clues.join('; ')}`))))]],
  ];
  const tabs = views.map(([name, kind, live], i) => h('button', { className: kind === 'md' ? 'file' : kind ? 'folder' : 'folder all', ariaPressed: 'false', onclick: () => open(i) }, h('span', {}, name), h('span.many', {}, kind === 'md' ? '' : kind ? by[kind].length : s.photos.length)));
  const open = i => { inside.at = i; tabs.forEach((t, n) => t.setAttribute('aria-pressed', n === i)); const [, , live, path, what, draw] = views[i]; fill(pane, h('p.path', {}, path), says(live, what), draw()); };
  fill(el, h('div.box', {}, h('div.tree', { role: 'group', ariaLabel: 'Folders and files' }, h('b.step', {}, '1. New prints'), tabs[0], h('b.step', {}, '2. Finished, by decade'), tabs.slice(1, -2), h('b.step', {}, '3. Files anyone can read'), tabs.slice(-2)), pane)); open(inside.at ?? views.findIndex(v => v[1] === '1940s'));
}
const saved = async () => { const r = await fetch('/demo/inside.json'); if (!r.ok) throw new Error('The folder can’t be shown right now.'); return r.json(); };
(async () => {                                              // the saved copy first, and Box's own answer when it comes
  const s = await saved(); inside(s, true);
  for (let n = 0, got; n < 6; n++) {
    got = await api('/api/inside').catch(() => s); inside(got, got.reading); if (!got.reading) return;
    await new Promise(r => setTimeout(r, 2500));            // another visitor's page is asking Box right now
  }
})().catch(e => fill($('#inside-box'), h('p.say.warn', {}, e.message)));

// ---- one line in a file ------------------------------------------------------------------------------------------

const put = (text, lines) => {                              // a line for the same name is replaced, and a new one goes under Births
  const all = text.split('\n');
  for (const l of lines) { const who = l.slice(0, l.lastIndexOf(':') + 1), at = all.findIndex(x => x.startsWith(who)); if (at >= 0) all[at] = l; else all.splice(all.indexOf('## Births') + 1, 0, l); }
  return all.join('\n');
};
const count = (n, one, more) => `${n} ${n === 1 ? one : more}`;

function card(p) {
  const now = p.change === 'clash' ? h('p.say.warn', {}, `No longer fits. ${p.why}`) : p.after ? h('div', {}, h('div.found', {}, h('del', {}, p.before), ' ', p.after), h('p.soft', {}, p.why)) : h('div.found', {}, p.before);
  const right = p.after ? p.holds : p.held;
  return h('article.ripple', { className: p.change ? 'ripple hit' : 'ripple' }, h('img', { src: p.thumb, alt: p.caption, loading: 'lazy' }), h('div.stack', { style: 'gap:6px' }, h('b', {}, p.caption), p.who.length > 0 && h('p.soft', {}, `In the photo: ${p.who.join(', ')}.`), now,
    p.change !== 'clash' && h('p', { className: right ? 'good' : 'bad' }, `${right ? '✓ Fits' : '✗ Misses'} the real date: ${p.known}`)));
}

async function ripple() {
  const el = $('#ripple-try'), s = await api('/api/ripple'), file = h('textarea.file', { value: s.text, rows: 11, spellcheck: false, maxLength: 4000, ariaLabel: 'Family timeline.md, a sample you can edit' });
  const diff = h('div'), out = h('div', { role: 'status' }), photos = h('div.stack', {}, s.photos.map(card)); let turn = 0, soon;
  const yes = h('button.main', { disabled: true, onclick: () => busy(yes, async () => {
    const r = await api('/api/ripple', { was: s.text, text: file.value, approve: true }), wide = r.photos.filter(p => p.change === 'widened').length, clash = r.photos.filter(p => p.change === 'clash').length;
    fill(photos, [...r.photos, ...s.photos.filter(p => !r.photos.some(q => q.id === p.id))].map(card));
    fill(out, h('p.tally', {}, h('b', {}, `${r.narrowed} of ${r.checked} dates narrowed`), wide > 0 && h('b', {}, `${count(wide, 'range', 'ranges')} reopened`), clash > 0 && h('b', {}, `${count(clash, 'photo', 'photos')} no longer fit${clash === 1 ? 's' : ''}`), h('span', {}, '0 AI calls'), h('span', {}, `${r.ms} ms`), h('span', {}, '$0.00')));
  }) }, 'Approve & re-date (0 AI calls)');
  const preview = async () => {
    const mine = ++turn; fill(out); fill(photos, s.photos.map(card));
    if (file.value === s.text) { yes.disabled = true; return fill(diff, h('p.soft', {}, 'No changes yet. Press an edit above, or type in the file.')); }
    try {
      const r = await api('/api/ripple', { was: s.text, text: file.value }); if (mine !== turn) return;
      yes.disabled = !r.changes.length;
      fill(diff, h('pre.diff', { ariaLabel: 'What changed in the file' }, r.diff.map(l => h('span', { className: { '+': 'add', '-': 'cut' }[l[0]] || '' }, l || ' '))), !r.changes.length && h('p.soft', {}, 'No year changed, so there is nothing to check again.'));
    } catch (e) { if (mine === turn) { yes.disabled = true; fill(diff, h('p.say.warn', {}, e.message)); } }
  };
  file.addEventListener('input', () => { yes.disabled = true; clearTimeout(soon); soon = setTimeout(preview, 300); });
  const set = t => { file.value = t; clearTimeout(soon); return preview(); };
  fill(el, h('div.two', {}, h('div.stack', {}, h('div.chips', {}, s.presets.map(p => h('button', { onclick: () => set(put(s.text, p.lines)) }, p.label)), h('button', { onclick: () => set(s.text) }, 'Start again')), h('label', {}, 'Family timeline.md', file), diff, h('div.row', {}, yes)), h('div.stack', {}, out, photos)));
  preview();
}
ripple().catch(e => fill($('#ripple-try'), h('p.say.warn', {}, e.message)));

// ---- the safety proof --------------------------------------------------------------------------------------------

async function proof() {
  const r = await fetch('/demo/safety-proof.log'); if (!r.ok) throw new Error('There is no saved proof to show right now.');
  const lines = (await r.text()).trimEnd().split('\n'), ok = lines.filter(l => /^  ok /.test(l)).length;
  $('#proof-count').textContent = `${count(ok, 'check', 'checks')} passed`;
  document.querySelectorAll('#keys li').forEach(li => {      // only what this log really shows
    const right = lines.some(l => l.startsWith(`  ok    ${li.dataset.key}: the main Sprite gets`)); li.append(h('span', { className: right ? 'good' : 'soft' }, right ? ' ✓ in this proof' : ' (connected later, not in this proof yet)'));
  });
  fill($('#proof-log'), h('div.log', {}, lines.map(l => /^  ok /.test(l) ? h('p.good', {}, `✓ ok  ${l.slice(4).trim()}`) : h('p', { className: /^\S/.test(l) ? 'head' : 'soft' }, l.trim()))));
}
proof().catch(e => fill($('#proof-log'), h('p.say.warn', {}, e.message)));
