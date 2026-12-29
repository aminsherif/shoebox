// Light or dark. This runs before the page is drawn, so the wrong one never flashes. Light unless this browser chose dark.
(() => {
  const KEY = 'shoebox-theme', root = document.documentElement;
  const saved = () => { try { return localStorage.getItem(KEY) === 'dark'; } catch { return false; } };
  const show = dark => { root.dataset.theme = dark ? 'dark' : 'light'; document.querySelector('.theme')?.setAttribute('aria-checked', dark); };
  show(saved());
  try { if (localStorage.getItem('shoebox-judge') === 'off') root.dataset.judge = 'off'; } catch { }      // the judges' strip was closed here before
  try { if (localStorage.getItem('shoebox-owner')) root.dataset.owner = ''; } catch { }                    // the owner signed in here before, so the visitors' parts never flash
  try { if (/^#(live|undo|inside|ripple|proof|similar)$/.test(location.hash) || sessionStorage.getItem('shoebox-tour')) root.dataset.tour = location.hash.slice(1); } catch { }      // the tour goes on, so its bar is there from the start
  addEventListener('DOMContentLoaded', () => {
    show(root.dataset.theme === 'dark');
    document.querySelector('.theme').addEventListener('click', () => { const dark = root.dataset.theme !== 'dark'; show(dark); try { localStorage.setItem(KEY, dark ? 'dark' : 'light'); } catch { } });
  });
  addEventListener('storage', e => { if (e.key === KEY) show(saved()); });      // another tab was switched
})();
