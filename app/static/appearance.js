(() => {
  const root = document.documentElement;
  const narrow = matchMedia('(max-width: 820px)');
  const dark = matchMedia('(prefers-color-scheme: dark)');
  function read(key) {
    try { return localStorage.getItem('desk.' + key); } catch { return null; }
  }
  function save(key, value) {
    try { localStorage.setItem('desk.' + key, value); } catch { /* session only */ }
  }
  let theme = read('theme');
  if (!['light', 'dark'].includes(theme)) theme = 'system';
  function paint() {
    root.dataset.theme = theme === 'system' ? (dark.matches ? 'dark' : 'light') : theme;
  }
  paint();
  dark.addEventListener('change', paint);
  document.addEventListener('DOMContentLoaded', () => {
    const choice = document.getElementById('theme');
    const toggle = document.getElementById('toggle-nav');
    const rail = document.getElementById('navigation');
    choice.value = theme;
    choice.onchange = () => { theme = choice.value; save('theme', theme); paint(); };
    function setOpen(open) {
      rail.hidden = !open;
      toggle.setAttribute('aria-expanded', String(open));
      document.body.classList.toggle('compact', !open);
    }
    function layout() { setOpen(!narrow.matches && read('menu') !== 'closed'); }
    layout();
    narrow.addEventListener('change', layout);
    toggle.onclick = () => {
      setOpen(rail.hidden);
      if (!narrow.matches) save('menu', rail.hidden ? 'closed' : 'open');
      if (!rail.hidden) rail.querySelector('[aria-current], a.brand').focus();
    };
    rail.addEventListener('keydown', e => {
      if (e.key === 'Escape') { setOpen(false); toggle.focus(); }
    });
    rail.addEventListener('click', e => {
      if (narrow.matches && e.target.closest('a')) {
        setOpen(false);
        document.getElementById('view').focus();
      }
    });
  });
})();
