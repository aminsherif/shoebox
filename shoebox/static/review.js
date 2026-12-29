import { $, h, fill, api, passing, patiently, toast, busy, captionField, dateFields, nameFields } from './common.js';
import { recorder } from './voice.js';
const TRY = location.pathname === '/try/grandma', token = location.pathname.split('/')[2], headers = { 'X-Review-Token': token }, pic = u => TRY ? u : `${u}&k=${token}`;
const LANGS = [['en', 'English'], ['am', 'አማርኛ']]; let lang = 'en'; try { if (localStorage.getItem('lang') === 'am') lang = 'am'; } catch { }
const speak = () => h('fieldset.speak', {}, h('legend', {}, 'If you record your voice, which language will you speak?'), LANGS.map(([k, name]) => h('label', { lang: k }, h('input', { type: 'radio', name: 'lang', value: k, checked: lang === k, onchange: () => { lang = k; try { localStorage.setItem('lang', k); } catch { } if (tongues.some(t => t() && t() !== k)) toast('That is for new recordings. To change one you already made, use the choice under it.'); } }), name)));
const tongues = [];                                       // for each photo, the language of its recording, if it has one
const SAMPLE = 'We took that one in the summer. My uncle had the camera, and nobody could stand still.';
const heard = async id => { const r = await fetch(`/api/review/voice/${id}`, { headers }); if (!r.ok) throw new Error(); return r.blob(); };
const years = v => v.date_to ? `${v.date_from} to ${v.date_to}` : v.date_from || 'no year';

function ask(p, names, canFix) {
  const f = p.fix || p, img = h('img', { src: pic(p.view), alt: p.caption || 'An old family photo', loading: 'lazy' });
  if (!canFix) return h('article.ask', {}, img, h('div.stack', {}, h('h2', {}, p.date[0].toUpperCase() + p.date.slice(1)), h('p', { style: 'font-family:var(--hand)' }, p.caption || 'No caption yet'), h('p', {}, p.people.join(', ') || 'No names yet')));
  const when = dateFields(f), who = nameFields(f.people, names), words = captionField({ value: f.caption }).el, note = h('textarea', { rows: 2, maxLength: 500, value: p.fix?.note || '' }), state = h('p.soft', { role: 'status' }, p.fix ? 'You have told us about this one. Thank you.' : '');
  const voice = recorder({ about: TRY ? 'On this sample page your recording stays in this browser. It isn’t sent to anybody.' : 'Up to a minute. The owner gets your recording, and a service called Deepgram turns it into text for them.', load: p.fix?.voice && (() => heard(p.id)), onchange: () => { mine = voice.get() ? lang : ''; tongue(); TRY || (state.textContent = 'Not sent yet. Press “Send this” when you are ready.'); } });
  let mine = p.fix?.voice ? p.fix.lang || 'en' : '';        // the language of this one recording. Only the choice under it changes it
  const pickLang = h('fieldset.speak', { hidden: true }), tongue = () => { pickLang.hidden = TRY || !mine; if (!pickLang.hidden) fill(pickLang, h('legend', {}, 'This voice note is in'), LANGS.map(([k, name]) => h('label', { lang: k }, h('input', { type: 'radio', name: `lang-${p.id}`, value: k, checked: mine === k, onchange: () => { mine = k; state.textContent = 'Not sent yet. Press “Send this” when you are ready.'; } }), name))); };
  tongues.push(() => mine); tongue();
  const spoken = async () => {                              // the recording goes first, and the answer then says which one belongs to it
    const v = voice.get(); if (!v) return null; if (v === 'kept') return { sha: p.fix.voice, lang: mine };
    return { sha: (await api(`/api/review/voice/${p.id}`, v, { headers })).sha, lang: mine };
  };
  const send = h('button.main', { onclick: () => voice.busy() ? toast('Press Stop first, then send it.') : !dateOk() ? null : TRY ? show() : busy(send, async () => { const said = await spoken(), me = $('#me').value; try { localStorage.setItem('who', me); } catch { } await api('/api/review/fix', { photo_id: p.id, who: me, ...when.get(), caption: words.value, people: who.get(), note: note.value, voice: said }, { headers }); p.fix = { ...p.fix, voice: said?.sha, lang: said?.lang }; voice.sent(); state.textContent = 'Thank you. That’s saved. The owner will see it and decide what to change.'; toast('Thank you. That’s saved.'); }) }, 'Send this');
  const was = JSON.stringify(when.get()), wrong = h('p.bad', { role: 'alert', hidden: true }); when.el.addEventListener('change', () => wrong.hidden = true);
  const dateOk = () => {                                    // looked at before anything is sent, the recording too. A date she didn't touch is always fine
    const e = JSON.stringify(when.get()) !== was && when.problem(); wrong.hidden = !e; if (!e) return true;
    wrong.textContent = e.text; state.className = 'soft'; state.textContent = 'Not sent yet.'; if (extra.contains(e.at)) extra.open = true; e.at.focus(); return false;
  };
  const later = [...when.el.children].slice(2), dated = /-/.test(f.date_from || '');      // the month and day stay in sight when there is one, so a new year never keeps an old month unseen
  const extra = h('details.more', { open: !!p.fix && !!(p.fix.caption !== p.caption || p.fix.note || p.fix.people?.length) }, h('summary', {}, 'Add names, a story or more'), h('div.stack', {}, !dated && h('div.fields', {}, later), h('label', {}, 'What is happening?', words), who.el, h('label', {}, 'Anything else you remember', note)));
  const show = () => {                                      // the sample page: nothing leaves this browser
    const now = when.get(), rows = [[years(p), years(now)], [p.caption, words.value.trim()], ['', who.get().join(', ')]].filter(([a, b]) => a !== b), said = note.value.trim(), spoke = voice.get();
    state.className = 'say'; state.replaceChildren(...rows.length || said || spoke ? [h('div', {}, h('b', {}, 'Thank you! This is what the owner would see:')), ...rows.map(([a, b]) => h('div.change', {}, a && h('del', {}, a), a && ' ', h('ins', {}, b || 'nothing'))), said && h('div', { style: 'font-family:var(--hand)' }, `“${said}”`), spoke && h('div', {}, h('p', {}, 'Your voice note, to listen to, with its words written out. Yours stayed in this browser, so here is a saved sample instead:'), h('p', {}, h('span.badge', {}, 'Sample transcript, written by us'), ' ', h('span', { style: 'font-family:var(--hand)' }, `“${SAMPLE}”`))), h('ol.reach', {}, h('li', {}, 'Your answer waits on her copy.'), h('li', {}, 'The owner fetches it and sees it beside the photo.'), h('li', {}, 'Nothing changes until the owner accepts it.'))].filter(Boolean) : ['Change something or record a voice note first, then send it.']);
  };
  return h('article.ask', {}, img, h('div.stack', {}, h('h2', {}, p.question || 'What year was this?'), p.caption && h('p', { style: 'font-family:var(--hand)' }, p.caption), when.el, wrong, voice.el, pickLang, extra, send, state));
}
const say = (words, button) => fill($('#photos'), h('div.stack', { style: 'margin-top:26px' }, h('p.say', { role: 'status' }, words), button && h('div.row', {}, button)));
async function open() {                                     // only this first reading is tried again by itself, about 45 seconds in all. Nothing she sends is
 try {
  const s = await patiently(() => api(TRY ? '/api/try/grandma' : '/api/review/photos', undefined, { headers }), { wait: () => say('Shoebox isn’t answering yet. Trying again by itself.') }); let who = ''; try { who = localStorage.getItem('who') || ''; } catch { }
  $('#sub').textContent = TRY ? 'A sample of Grandma’s page, with public photos. Nothing you type or record is sent or saved.' : s.can_fix ? 'Fix any year, name or caption that is wrong, or just tell the story out loud. This is your own copy, so you can’t break anything. Skip the ones you don’t know.' : 'This page is for looking. If a year or a name is wrong, please tell the person who sent you the link.';
  const f = TRY && s.proof, box = f?.box && f.undo?.original_unchanged && f.duplicate === 409;                    // an older proof knew only Gemini and Tigris
  const made = f && h('p', { style: 'margin-top:14px' }, `This page is only a sample. A real copy of Shoebox was tested on ${new Date(f.at).toLocaleDateString(undefined, { day: 'numeric', month: 'long', year: 'numeric' })}: it asked for ${box && f.pinecone ? 'Gemini, Tigris, Box and Pinecone, and all four' : box ? 'Gemini, Tigris and Box, and all three' : 'Gemini and Tigris, and both'} refused it. ${box ? 'On the main computer, an Undo of an empty batch left an untouched original in Box exactly as it was, and Box refused a second file with the same name (409). ' : ''}`, h('a', { href: '/demo/safety-proof.log' }, 'See the log'));
  if (made) $('#safety').append(made);
  fill($('#photos'), ...[s.can_fix && !TRY && h('div.two.even.first', {}, h('label', {}, 'Your name', h('input', { id: 'me', value: who, maxLength: 60, autocomplete: 'name' })), speak()), ...s.photos.map(p => ask(p, s.names, s.can_fix))].filter(Boolean));
 } catch (e) {
  $('#sub').textContent = 'The photos couldn’t be opened.'; const again = h('button.main', { onclick: () => busy(again, open, 'Trying again') }, 'Try again');
  say(e.message, (passing(e) || !(e.status < 500)) && again);
 }
}
await open();
