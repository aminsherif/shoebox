// Small helpers. Text always goes in as text, never as HTML.
export const $ = s => document.querySelector(s);
export function h(tag, props = {}, ...kids) {
  const [name, ...cls] = tag.split('.'), e = document.createElement(name || 'div');
  if (cls.length) e.className = cls.join(' ');
  if (props?.loading) e.loading = props.loading;            // before src, which starts the download at once
  for (const [k, v] of Object.entries(props || {})) {
    if (v == null || v === false) continue;
    if (k.startsWith('on')) e.addEventListener(k.slice(2), v);
    else if (k === 'style') e.style.cssText = v;
    else if (k in e && k !== 'list') e[k] = v; else e.setAttribute(k, v);
  }
  e.append(...kids.flat(9).filter(k => k != null && k !== false)); return e;
}
export const pieces = name => name.split(/(?<=[_-])/).flatMap(s => [s, h('wbr')]);      // a long file name breaks between its words
export const fill = (e, ...kids) => { e.replaceChildren(...kids.flat(9).filter(k => k != null && k !== false)); return e; };
let heard = Date.now();                                    // when the Sprite last answered
export async function api(url, body, opt = {}) {
  const o = { headers: { 'X-Shoebox': '1', ...opt.headers }, credentials: 'same-origin' };
  if (body !== undefined) { o.method = 'POST'; if (body instanceof FormData || body instanceof Blob) o.body = body; else { o.body = JSON.stringify(body); o.headers['Content-Type'] = 'application/json'; } }
  const slept = Date.now() - heard > 60000 && !/\/(date|again|album|undo|create|pull)$/.test(url) && setTimeout(() => toast('Waking up the Sprite (a few seconds)'), 1200);      // it sleeps when the page is left alone
  let r, j;
  try {
    for (let n = 0; ; n++) {
      try { r = await fetch(url, o); } catch { throw Object.assign(new Error('I can’t reach Shoebox. Check your connection and try again.'), { status: 0 }); }
      j = null; try { j = await r.json(); } catch { }
      if (r.status !== 503 || !j?.waking || n > 20) break;
      await new Promise(k => setTimeout(k, 1000));            // it said that it is still starting, and did nothing yet
    }
  } finally { clearTimeout(slept); }
  heard = Date.now();
  if (!r.ok) throw Object.assign(new Error(j?.error || 'Something went wrong. Please try again.'), { status: r.status, retry: j?.retry });
  return j;
}
// Asking again after a failure that passes by itself, like the first seconds after a deploy. Only for reading: never for a write, an upload,
// a Gemini run or an Undo. It waits here, in the open page, about 45 seconds in all, and then it stops.
const WAITS = [2, 3, 5, 8, 12, 15];
export const passing = e => e.retry !== false && [0, 502, 503, 504].includes(e.status);
export async function patiently(ask, { wait = () => { }, stop = () => false } = {}) {      // the answer, or null if it was told to stop. An answer can ask for another try with `retry`
  for (let n = 0; ; n++) {
    let r = null; try { r = await ask(); if (!r.retry || n >= WAITS.length) return r; } catch (e) { if (!passing(e) || n >= WAITS.length) throw e; }
    if (stop()) return null; wait(r); await new Promise(k => setTimeout(k, WAITS[n] * 1000)); if (stop()) return null;
  }
}
let timer;
export function toast(text) { let t = $('#toast'); if (!t) { t = h('div', { id: 'toast', role: 'status' }); document.body.append(t); } t.textContent = text; t.hidden = false; clearTimeout(timer); timer = setTimeout(() => t.hidden = true, 6000); }
export async function busy(btn, work, words) {
  const old = [...btn.childNodes]; btn.disabled = true; btn.classList.add('busy'); if (words) btn.textContent = words;
  try { return await work(); } catch (e) { toast(e.message); } finally { btn.disabled = false; btn.classList.remove('busy'); if (words) btn.replaceChildren(...old); }
}
export const MONTHS = 'January February March April May June July August September October November December'.split(' ');
export function dateFields(v = {}) {                      // years, and a month and day when it is one year
  const [y, m, d] = (v.date_from || '').split('-');
  const from = h('input', { inputMode: 'numeric', maxLength: 4, value: y || '', autocomplete: 'off' }), to = h('input', { inputMode: 'numeric', maxLength: 4, value: (v.date_to || '').slice(0, 4), autocomplete: 'off' });
  const month = h('select', {}, h('option', { value: '' }, 'Not sure'), MONTHS.map((n, i) => h('option', { value: String(i + 1).padStart(2, '0') }, n))), day = h('input', { inputMode: 'numeric', maxLength: 2, value: d ? +d : '', autocomplete: 'off' });
  month.value = m || '';
  const el = h('div.fields', {}, h('label', {}, 'Year', from), h('label', {}, 'Up to ', h('span.hint', {}, 'if unsure'), to), h('label', {}, 'Month', month), h('label', {}, 'Day', day));
  const sync = () => { const range = to.value.trim() && to.value.trim() !== from.value.trim(); month.disabled = !!range; day.disabled = !!range || !month.value; el.dispatchEvent(new Event('change')); };
  let ours = !!to.value;                                   // the end of the range came with the photo. A new year is a new answer, so that end goes, unless it was typed here
  from.addEventListener('input', () => { if (ours) { ours = false; to.value = ''; } }); to.addEventListener('input', () => ours = false);
  for (const i of [from, to, month, day]) i.addEventListener('input', sync); sync();
  const problem = () => {                                   // what can't be right, and where, by the same rules as metadata.py. Null if it is fine
    const a = from.value.trim(), b = to.value.trim(), ok = y => /^\d{4}$/.test(y) && +y >= 1826 && +y <= new Date().getFullYear(), years = `between 1826 and ${new Date().getFullYear()}`;
    if (!ok(a)) return { text: `Please write a year ${years}, like 1966.`, at: from };
    if (b && !ok(b)) return { text: `“Up to” needs a year ${years}, or leave it empty.`, at: to };
    if (b && +b < +a) return { text: `“Up to” can’t be before ${a}. Change it, or leave it empty for just one year.`, at: to };
    if (b && b !== a || !month.value) return null;
    const n = day.value.trim(), d = new Date(+a, +month.value - 1, +n || 1);
    return n && !/^\d{1,2}$/.test(n) || n && (+n < 1 || d.getMonth() !== +month.value - 1) ? { text: 'That day doesn’t exist. Please check the month and the day.', at: day } : d > new Date() ? { text: 'That date is still to come. Please check it.', at: n ? day : month } : null;
  };
  return { el, problem, get() { const a = from.value.trim(), b = to.value.trim(); if (b && b !== a) return { date_from: a, date_to: b }; return { date_from: a + (month.value ? '-' + month.value + (day.value.trim() ? '-' + day.value.trim().padStart(2, '0') : '') : ''), date_to: null }; },
    set(a, b) { const [y, m, d] = a.split('-'); from.value = y; to.value = b && b.slice(0, 4) !== y ? b.slice(0, 4) : ''; month.value = m || ''; day.value = d ? +d : ''; ours = !!to.value; sync(); } };
}
export function captionField(props = {}) {                 // grows with its text, so the whole caption always shows
  const e = h('textarea.grow', { rows: 1, maxLength: 500, ...props }), fit = () => { e.style.height = 'auto'; e.style.height = e.scrollHeight + e.offsetHeight - e.clientHeight + 'px'; };
  e.addEventListener('input', fit); let w = 0; new ResizeObserver(() => { if (e.offsetWidth !== w) { w = e.offsetWidth; fit(); } }).observe(e);      // also when it first appears, or the phone is turned
  e.addEventListener('keydown', k => { if (k.key === 'Enter' && !k.isComposing) k.preventDefault(); });                // a caption is one paragraph
  return { el: e, set(v) { e.value = v; fit(); } };
}
export function nameFields(chosen = [], known = [], changed = () => { }) {
  let names = [...chosen]; const chips = h('div.chips'), box = h('input', { placeholder: 'Type a name and press Enter', autocomplete: 'off', maxLength: 80 });
  const add = n => { n = n.trim(); if (n && !names.some(x => x.toLowerCase() === n.toLowerCase())) names.push(n); draw(); changed(); };
  const draw = () => fill(chips, ...names.map(n => h('button.on', { type: 'button', ariaLabel: `Remove ${n}`, onclick: () => { names = names.filter(x => x !== n); draw(); changed(); } }, n, ' ×')), ...known.filter(k => !names.some(n => n.toLowerCase() === k.toLowerCase())).slice(0, 8).map(k => h('button', { type: 'button', onclick: () => add(k) }, '+ ', k)));
  const take = () => { box.value.split(',').forEach(add); box.value = ''; };
  box.addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); take(); } }); draw();
  return { el: h('div.stack', { style: 'gap:8px' }, h('label', {}, 'Who is in it ', h('span.hint', {}, '(you type the names, nobody’s face is matched)'), box), chips), get() { take(); return names; }, chosen: () => names };
}
