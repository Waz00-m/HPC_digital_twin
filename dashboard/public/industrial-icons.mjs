const paths={
  overview:'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
  chart:'M3 3v18h18 M7 17v-4h3v4z M12 17V9h3v8z M17 17V5h3v12z',
  flask:'M9 3h6 M10 3v7l-5 9a1 1 0 0 0 1 2h12a1 1 0 0 0 1-2l-5-9V3 M8 15h8',
  bin:'M3 7l9-4 9 4-9 4z M3 7v10l9 4 9-4V7 M12 11v10',
  fleet:'M3 9l5-4 5 4v10H3z M13 11l4-3 4 3v8h-8 M6 19v-5h4v5 M16 19v-4h3v4',
  fullscreen:'M8 3H3v5 M16 3h5v5 M3 16v5h5 M21 16v5h-5',
  exit:'M3 8h5V3 M21 8h-5V3 M8 21v-5H3 M16 21v-5h5',
  close:'M6 6l12 12 M18 6 6 18',
  search:'M20 20l-4-4 M17.5 10.5a7 7 0 1 1-14 0 7 7 0 0 1 14 0z',
  filters:'M4 7h16 M4 12h16 M4 17h16 M8 5v4 M15 10v4 M10 15v4',
  back:'M20 12H4 M11 5l-7 7 7 7',
  open:'M13 4h7v16h-7 M3 12h12 M10 7l5 5-5 5',
  pause:'M8 5h2v14H8z M14 5h2v14h-2z',
  play:'M8 5l12 7-12 7z',
  reset:'M3 10a9 9 0 1 1 2 8 M3 4v6h6',
  layers:'M3 8l9-5 9 5-9 5z M3 12l9 5 9-5 M3 16l9 5 9-5',
};
export function setIcon(control,name,label) {
  const ns='http://www.w3.org/2000/svg';
  const svg=document.createElementNS(ns,'svg'), path=document.createElementNS(ns,'path');
  svg.setAttribute('viewBox','0 0 24 24');
  svg.setAttribute('aria-hidden','true');
  path.setAttribute('d',paths[name]);
  svg.append(path);
  control.classList.add('industrial-icon');
  control.setAttribute('aria-label',label);
  control.title=label;
  control.replaceChildren(svg);
}
for(const control of document.querySelectorAll('[data-icon]')) setIcon(control,control.dataset.icon,control.textContent.trim());
