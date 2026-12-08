(() => {
  // 1) Load the 3D styles (served from the same folder as index.html)
  const css = document.createElement('style');
  css.textContent = `/* ===== 3D hero scene + motion polish — append to END of styles.css ===== */

/* --- Scene stage --- */
.warehouse-scene { left:14%; right:20%; opacity:1; }
.iso-stage { position:absolute; inset:0; perspective:1300px; display:grid; place-items:center; }
.iso-world { position:relative; width:0; height:0; transform-style:preserve-3d;
  transform:translateY(50px) rotateX(58deg) rotateZ(-38deg); animation:isoSway 14s ease-in-out infinite alternate; }
@keyframes isoSway { from { transform:translateY(50px) rotateX(58deg) rotateZ(-41deg); } to { transform:translateY(50px) rotateX(56deg) rotateZ(-35deg); } }

.iso-ground { position:absolute; left:-290px; top:-200px; width:580px; height:380px; border:1px solid #2b8bd8; border-radius:10px; overflow:hidden;
  background:
    linear-gradient(#35a8ff30 1px,transparent 1px) 0 0/38px 38px,
    linear-gradient(90deg,#35a8ff30 1px,transparent 1px) 0 0/38px 38px,
    radial-gradient(ellipse at center,#1a5fa0,#0b2547 70%);
  box-shadow:0 0 50px #0a84ff80, inset 0 0 40px #4cb4ff40; }
.iso-scan { position:absolute; left:0; right:0; height:46px; background:linear-gradient(transparent,#23c4ff55,transparent); animation:isoScan 5s linear infinite; }
@keyframes isoScan { from { top:-50px; } to { top:100%; } }

/* --- Warehouse cuboids (W130 × D100 × H60) --- */
.wh { --W:130px; --D:100px; --H:60px; position:absolute; width:var(--W); height:var(--D); transform-style:preserve-3d; }
.wh-b { --W:140px; --H:80px; }
.wh .f { position:absolute; border:1px solid color-mix(in srgb,var(--c) 70%,#9fd6ff); }
.wh .top { inset:0; transform:translateZ(var(--H)); background:linear-gradient(135deg,#4d77a3,#1d3a5e);
  box-shadow:inset 0 0 22px color-mix(in srgb,var(--c) 45%,transparent); }
.wh .left { left:0; top:0; width:var(--D); height:var(--H); transform-origin:0 0; transform:rotateZ(90deg) rotateX(90deg);
  background:linear-gradient(180deg,#27486f,#0d2038); }
.wh .front { left:0; top:var(--D); width:var(--W); height:var(--H); transform-origin:0 0; transform:rotateX(90deg);
  background:linear-gradient(180deg,#34608e,#12294a); box-shadow:0 0 26px color-mix(in srgb,var(--c) 55%,transparent); }
.wh .front b { position:absolute; top:6px; left:8px; color:#eaf6ff; font-size:1.05rem; text-shadow:0 0 10px var(--c); }
.wh .front i { position:absolute; bottom:5px; width:22%; height:46%; border:1px solid #8cd3ff; border-radius:3px 3px 1px 1px;
  background:linear-gradient(180deg,#0f2440 0 28%,var(--c) 29%); box-shadow:0 0 14px var(--c); animation:binGlow 2.6s ease-in-out infinite; }
.wh .front i:nth-of-type(1){ left:8%; } .wh .front i:nth-of-type(2){ left:39%; animation-delay:.4s; } .wh .front i:nth-of-type(3){ left:70%; animation-delay:.8s; }
@keyframes binGlow { 50% { filter:brightness(1.5); box-shadow:0 0 24px var(--c); } }

/* --- Floating billboard labels (face the camera) --- */
.wh-tag { position:absolute; left:50%; top:50%; white-space:nowrap; padding:.35rem .65rem; border:1px solid #2f6aa3; border-radius:.55rem;
  color:#f0f7ff; font-size:.78rem; font-weight:650; line-height:1.15; background:#071427e6; box-shadow:0 0 16px color-mix(in srgb,var(--c) 50%,transparent);
  transform:translate(-50%,-50%) translateZ(calc(var(--H) + 38px)) rotateZ(38deg) rotateX(-58deg);
  animation:tagFloat 3.4s ease-in-out infinite alternate; }
.wh-tag small { display:block; color:#a8bdd8; font-weight:450; font-size:.68rem; }
.wh-tag span { display:inline-block; width:.55rem; height:.55rem; margin-right:.4rem; border-radius:50%; background:var(--c); box-shadow:0 0 10px var(--c); }
@keyframes tagFloat { to { transform:translate(-50%,-50%) translateZ(calc(var(--H) + 52px)) rotateZ(38deg) rotateX(-58deg); } }

/* --- Forklift --- */
.iso-fork { position:absolute; left:-230px; top:95px; width:26px; height:16px; background:#ffc21a; border-radius:3px;
  transform:translateZ(6px); box-shadow:0 0 12px #ffc21a99, 0 6px 8px #0008; animation:forkDrive 9s ease-in-out infinite alternate; }
@keyframes forkDrive { to { left:190px; } }

/* --- Live panel motion --- */
.overview-hero { animation:heroBorder 6s ease-in-out infinite alternate; }
@keyframes heroBorder { to { border-color:#2a95e8; box-shadow:0 18px 50px #0008,0 0 36px #087cff40,inset 0 1px #92caff33; } }
.hero-summary,.warehouse-section,.filters { backdrop-filter:blur(6px); }
.summary-fill,.detail-meter span,.capacity-meter .fill { position:relative; overflow:hidden; }
.summary-fill::after,.detail-meter span::after,.capacity-meter .fill::after { content:""; position:absolute; inset:0;
  background:linear-gradient(90deg,transparent,#ffffff80,transparent); transform:translateX(-100%); animation:shimmer 2.8s ease-in-out infinite; }
@keyframes shimmer { to { transform:translateX(100%); } }
.mqtt-dot { animation:livePulse 1.6s ease-in-out infinite; }
@keyframes livePulse { 50% { transform:scale(1.6); opacity:.45; } }

/* --- Bin art (rendered by your JS) --- */
.bin-art { animation:binFloat 4s ease-in-out infinite; }
.warehouse-focus-art { position:relative; perspective:700px; }
.warehouse-focus-art::after { content:""; position:absolute; bottom:8px; width:62%; height:18px; border-radius:50%;
  border:2px solid #08dca088; box-shadow:0 0 22px #08dca0aa; animation:ringPulse 2.4s ease-out infinite; }
@keyframes binFloat { 50% { transform:translateY(-8px) rotateY(8deg); } }
@keyframes ringPulse { from { transform:scale(.7); opacity:1; } to { transform:scale(1.25); opacity:0; } }
.bin-mini { transition:transform .25s, border-color .25s, background .25s; }
.bin-mini:hover { transform:translateY(-5px) scale(1.04); }
.bin-art-mini { transition:transform .35s; }
.bin-mini:hover .bin-art-mini { transform:rotateY(18deg) scale(1.06); }
.warehouse-section,.bin-record { transition:transform .25s, box-shadow .25s; }
.warehouse-section:hover { box-shadow:0 14px 40px #0006,0 0 26px #087cff30,inset 0 1px #b7d9ff1c; }

@media (max-width:800px) { .warehouse-scene { left:5%; right:0; opacity:.45; } .iso-world { scale:.7; } }
@media (prefers-reduced-motion:reduce) { .iso-world,.iso-scan,.iso-fork,.wh-tag,.wh .front i,.overview-hero,.mqtt-dot,.bin-art,
  .warehouse-focus-art::after,.summary-fill::after,.detail-meter span::after,.capacity-meter .fill::after { animation:none !important; } }
`;
  document.head.append(css);

  // 2) Replace the flat hero image with the 3D scene
  const holder = document.querySelector('.warehouse-scene');
  if (holder) {
    const wh = (cls, color, left, top, letter) => `
      <div class="wh ${cls}" style="--c:${color};left:${left}px;top:${top}px">
        <div class="f top"></div><div class="f left"></div>
        <div class="f front"><b>${letter}</b><i></i><i></i><i></i></div>
        <div class="wh-tag"><span></span>Warehouse ${letter}<small>3 bins</small></div>
      </div>`;
    holder.innerHTML = `<div class="iso-stage"><div class="iso-world">
      <div class="iso-ground"><span class="iso-scan"></span></div>
      ${wh('wh-a', '#12e6a0', -215, -70, 'A')}${wh('wh-b', '#ffb51d', -70, -100, 'B')}${wh('wh-c', '#ff3657', 75, -70, 'C')}
      <div class="iso-fork"></div></div></div>`;
  }

  // 3) Glass 3D bin with glowing pellets (same signature as the original)
  let artId = 0;
  window.makeBinArt = function (bin, mini) {
    const svg = svgEl('svg', { viewBox: '0 0 180 250', class: mini ? 'bin-art bin-art-mini' : 'bin-art', 'aria-hidden': 'true' });
    svg.style.animationDelay = -(performance.now() % 4000) + 'ms'; // bins rebuild every refresh; keep float continuous
    const colors = { normal: '#06e2a0', attention: '#ffb72d', 'over-capacity': '#ff3e5d', 'awaiting-reading': '#4caeff', unconfigured: '#4caeff' };
    const color = colors[bin.status] || '#4caeff', id = 'a' + (++artId);
    const ratio = bin.hasReading ? Math.min(1.2, Math.max(0, bin.weightKg / bin.capacityKg)) : 0;
    const fh = Math.min(104, ratio * 104);
    const leftFill = 'M49 ' + (171 - fh) + ' 84 ' + (187 - fh) + ' 84 188 49 172Z';
    const rightFill = 'M98 ' + (188 - fh) + ' 131 ' + (172 - fh) + 'v16l-33 16v-16Z';
    const defs = svgEl('defs');
    const pellet = svgEl('radialGradient', { id: id + 'p', cx: .35, cy: .3, r: .8 });
    pellet.append(svgEl('stop', { offset: 0, 'stop-color': '#fff', 'stop-opacity': .9 }), svgEl('stop', { offset: .4, 'stop-color': color }), svgEl('stop', { offset: 1, 'stop-color': color, 'stop-opacity': .7 }));
    const glass = svgEl('linearGradient', { id: id + 'g', x1: 0, y1: 0, x2: 1, y2: 1 });
    glass.append(svgEl('stop', { offset: 0, 'stop-color': '#d6f1ff', 'stop-opacity': .38 }), svgEl('stop', { offset: .5, 'stop-color': '#5fb8ff', 'stop-opacity': .05 }), svgEl('stop', { offset: 1, 'stop-color': '#d6f1ff', 'stop-opacity': .2 }));
    const clip = svgEl('clipPath', { id: id + 'c' }); clip.append(svgEl('path', { d: leftFill }), svgEl('path', { d: rightFill }));
    defs.append(pellet, glass, clip); svg.append(defs);
    svg.append(svgEl('ellipse', { cx: 90, cy: 228, rx: 70, ry: 12, fill: 'none', stroke: color, 'stroke-width': 2.5, opacity: .8 }));
    svg.append(svgEl('ellipse', { cx: 90, cy: 226, rx: 64, ry: 11, fill: color, opacity: .25, filter: 'blur(8px)' }));
    svg.append(svgEl('path', { d: 'M39 35 90 18l51 17-51 18-51-18Z', fill: '#6ca6d8', stroke: '#b7e7ff', 'stroke-width': 3 }));
    svg.append(svgEl('path', { d: 'M39 35v151l51 24V53L39 35Z', fill: '#102a46', stroke: '#83cfff', 'stroke-width': 3, 'fill-opacity': .86 }));
    svg.append(svgEl('path', { d: 'M90 53v157l51-24V35L90 53Z', fill: '#173957', stroke: '#83cfff', 'stroke-width': 3, 'fill-opacity': .76 }));
    svg.append(svgEl('path', { d: 'M47 67v105l37 17V84L47 67Z', fill: '#071a2b', stroke: '#4abaff', 'stroke-width': 2, 'fill-opacity': .82 }));
    svg.append(svgEl('path', { d: 'M96 84v105l37-17V67L96 84Z', fill: '#0a2035', stroke: '#4abaff', 'stroke-width': 2, 'fill-opacity': .82 }));
    if (fh) {
      svg.append(svgEl('path', { d: leftFill, fill: color, opacity: .55 }), svgEl('path', { d: rightFill, fill: color, opacity: .4 }));
      const g = svgEl('g', { 'clip-path': 'url(#' + id + 'c)' }), step = mini ? 12 : 9, r = mini ? 5.6 : 4.4;
      for (let y = 190, row = 0; y > 186 - fh - 12; y -= step * .86, row++)
        for (let x = 46 + (row % 2) * step / 2; x < 136; x += step) g.append(svgEl('circle', { cx: x.toFixed(1), cy: y.toFixed(1), r, fill: 'url(#' + id + 'p)' }));
      svg.append(g);
    }
    svg.append(svgEl('path', { d: 'M47 67v105l37 17V84L47 67Z', fill: 'url(#' + id + 'g)' }), svgEl('path', { d: 'M96 84v105l37-17V67L96 84Z', fill: 'url(#' + id + 'g)' }));
    svg.append(svgEl('path', { d: 'M34 33 90 13l56 20v13l-56 20-56-20V33Z', fill: '#315778', stroke: '#d4f1ff', 'stroke-width': 3 }));
    svg.append(svgEl('path', { d: 'm48 33 42-15 43 15-43 15-42-15Z', fill: '#0c2036', stroke: '#65bcfa', 'stroke-width': 2 }));
    svg.append(svgEl('path', { d: 'M74 33l16-6 16 6-16 6z', fill: color, opacity: .9 }));
    svg.append(svgEl('path', { d: 'M31 190 90 216l59-26v14l-59 29-59-29v-14Z', fill: '#294b68', stroke: '#9bdbff', 'stroke-width': 3 }));
    svg.append(svgEl('path', { d: 'M63 218h54v11H63z', fill: color, opacity: .92 }));
    svg.append(svgEl('path', { d: 'M54 58v117m72-117v117', stroke: '#c5eaff', 'stroke-opacity': .65, 'stroke-width': 2 }));
    return svg;
  };

  // 4) Colour the 3D warehouses from live data after every existing render
  const heroColors = { normal: '#12e6a0', attention: '#ffb51d', 'over-capacity': '#ff3657' };
  const heroRank = { normal: 0, attention: 1, 'over-capacity': 2 };
  function renderHeroScene() {
    const scene = [...document.querySelectorAll('.iso-world .wh')];
    fleet.warehouses.slice(0, scene.length).forEach((w, i) => {
      const node = scene[i], bins = fleet.bins.filter(b => b.warehouseId === w.id);
      const worst = bins.reduce((a, b) => (heroRank[b.status] ?? -1) > (heroRank[a] ?? -1) ? b.status : a, 'normal');
      node.style.setProperty('--c', heroColors[worst] || '#4caeff');
      node.querySelectorAll('.front i').forEach((cube, j) => {
        const bin = bins[j]; cube.style.display = bin ? '' : 'none';
        if (bin) cube.style.setProperty('--c', heroColors[bin.status] || '#4caeff');
      });
      const letter = node.querySelector('.front b'); if (letter) setText(letter, w.name.trim().slice(-1).toUpperCase());
      const tag = node.querySelector('.wh-tag'), key = w.name + '|' + bins.length;
      if (tag.dataset.key !== key) { tag.dataset.key = key; tag.replaceChildren(el('span'), document.createTextNode(w.name), el('small', bins.length + ' bins')); }
    });
  }
  const baseRender = window.renderOverview;
  window.renderOverview = function () { baseRender(); try { renderHeroScene(); } catch (e) { console.warn('hero scene', e); } };
  if (typeof fleet !== 'undefined' && fleet) window.renderOverview();
})();