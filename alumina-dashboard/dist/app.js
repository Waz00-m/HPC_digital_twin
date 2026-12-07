import { cycleDuration, phaseAt } from './models.js';
import { stages } from './stages.js';
import { createExhibitScene, stationFlightSeconds } from './exhibit-scene.js';
import { createStageClock } from './exhibit-clock.js';

const $ = id => document.getElementById(id);
const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)');
const exhibit = $('exhibit');
const stageScreen = $('process');
const stageTitle = $('stage-title');
const stageImage = $('process-scene').querySelector('img');
const copy = stageScreen.querySelector('.stage-copy');
const description = $('stage-description');
const clock = createStageClock(cycleDuration);
const home = -1;
const finale = stages.length;
const lastStage = finale - 1;
let current = home;
let transitioning = false;
let finaleActionPending = false;
let stageOpenedAt = 0;
let advanceAfter = 0;
let operationTime = 0;
let scene;
let lastFrame = null;
let lastRender = 0;
let activePointer = null;
let wheelTime = -Infinity;
let wheelTriggered = false;
let wheelDistance = 0;

function setDescription(value) {
  let delay = 0;
  const words = value.split(/(\s+)/).map(word => {
    if (!word.trim()) return document.createTextNode(word);
    const span = document.createElement('span');
    span.textContent = word;
    span.style.setProperty('--word-delay', `${delay}ms`);
    delay += 36;
    return span;
  });
  description.replaceChildren(...words);
  copy.style.setProperty('--word-run', `${delay}ms`);
}

function setScreen(index, focusScreen, firstReveal = false) {
  const previous = current;
  current = index;
  if (location.hash && index !== finale && index !== readDeepLink()) {
    history.replaceState(history.state, '', location.pathname + location.search);
  }
  $('home').hidden = index !== home;
  $('end').hidden = index !== finale;
  $('simulation-link').hidden = index !== home;
  $('close-exhibit').hidden = index === home || index === finale;
  stageScreen.hidden = index === home;
  stageScreen.classList.toggle('is-finale', index === finale);
  $('advance-fill').style.transform = 'scaleX(0)';
  lastFrame = null;

  if (index === home) {
    clock.reset();
    if (focusScreen) $('exhibit-title').focus();
    return;
  }
  if ((index === finale && previous === lastStage) ||
      (index === lastStage && previous === finale)) {
    // The finishing operation keeps running underneath the end controls.
    if (focusScreen) stageTitle.focus();
    return;
  }

  clock.reset();
  if (previous === home || firstReveal) operationTime = 0;
  stageOpenedAt = performance.now();
  const fromStage = previous !== home && !firstReveal;
  advanceAfter = stageOpenedAt + (fromStage ? stationFlightSeconds * 1000 : 0);
  const stage = stages[index];
  stageScreen.classList.remove('first-reveal', 'station-flight');
  copy.classList.remove('arrive');
  stageScreen.dataset.stage = index + 1;
  stageTitle.textContent = stage.title;
  setDescription(stage.description);
  $('stage-input').textContent = stage.input;
  $('stage-output').textContent = stage.output;
  $('cycle-phase').textContent = phaseAt(index, operationTime);
  stageImage.src = `./assets/stage-${index}.svg`;
  stageImage.alt = `${stage.caption} diagram`;
  // Flush the old transition before reapplying it, including on replay.
  void stageScreen.offsetWidth;
  stageScreen.classList.toggle('first-reveal', firstReveal);
  stageScreen.classList.toggle('station-flight', fromStage);
  copy.classList.add('arrive');

  if (scene === undefined) {
    try { scene = createExhibitScene($('process-scene')); }
    catch { scene = null; }
  }
  scene?.select(index, stage.caption, { fromStage, firstReveal });
  scene?.render(operationTime, 0, reducedMotion.matches);
  if (focusScreen) stageTitle.focus();
}

async function navigate(index, focusScreen = true) {
  if (transitioning || index === current || index < home || index > finale ||
      (index === finale && current !== lastStage)) return;
  if (activePointer !== null) {
    const { id } = activePointer;
    activePointer = null;
    if (exhibit.hasPointerCapture(id)) exhibit.releasePointerCapture(id);
  }
  transitioning = true;
  exhibit.setAttribute('aria-busy', 'true');
  const fade = $('fade');
  const firstReveal = index === 0 && (current === home || current === finale);
  try {
    if (firstReveal && !reducedMotion.matches) {
      await fade.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 490, easing: 'ease-in', fill: 'forwards' }).finished;
    }
    setScreen(index, focusScreen, firstReveal);
    if (firstReveal && !reducedMotion.matches) {
      await fade.animate(
        [{ opacity: 1 }, { opacity: 1, offset: .13 }, { opacity: .39, offset: .58 }, { opacity: 0 }],
        { duration: 2550, easing: 'ease-in-out', fill: 'forwards' }
      ).finished;
    }
  } finally {
    for (const animation of fade.getAnimations()) animation.cancel();
    transitioning = false;
    exhibit.removeAttribute('aria-busy');
    lastFrame = null;
  }
}

const interactive = target => target.closest('a, button, input, select, textarea');
exhibit.addEventListener('pointerdown', event => {
  if (!event.isPrimary || event.button !== 0 || interactive(event.target) || transitioning) return;
  activePointer = { id: event.pointerId, x: event.clientX, y: event.clientY };
  clock.press(performance.now());
  exhibit.setPointerCapture(event.pointerId);
});

function finishTouch(event, allowSwipe) {
  if (event.pointerId !== activePointer?.id) return;
  const dx = event.clientX - activePointer.x;
  const dy = event.clientY - activePointer.y;
  activePointer = null;
  clock.release(performance.now());
  if (allowSwipe && Math.abs(dy) >= 50 && Math.abs(dy) > Math.abs(dx) * 1.25) {
    void navigate(current + Math.sign(dy));
  }
}
exhibit.addEventListener('pointerup', event => finishTouch(event, true));
exhibit.addEventListener('pointercancel', event => finishTouch(event, false));
exhibit.addEventListener('lostpointercapture', event => finishTouch(event, false));
exhibit.addEventListener('contextmenu', event => {
  if (!interactive(event.target)) event.preventDefault();
});

exhibit.addEventListener('wheel', event => {
  event.preventDefault();
  const now = performance.now();
  if (now - wheelTime > 180) {
    wheelTriggered = false;
    wheelDistance = 0;
  }
  wheelTime = now;
  if (wheelTriggered || transitioning || activePointer) return;
  wheelDistance += event.deltaY * (event.deltaMode === 0 ? 1 : 28);
  if (Math.abs(wheelDistance) < 32) return;
  wheelTriggered = true;
  void navigate(current + Math.sign(wheelDistance));
}, { passive: false });

addEventListener('keydown', event => {
  if (event.repeat || event.altKey || event.ctrlKey || event.metaKey) return;
  if (['ArrowDown', 'PageDown'].includes(event.key)) {
    event.preventDefault();
    void navigate(current + 1);
  } else if (['ArrowUp', 'PageUp'].includes(event.key)) {
    event.preventDefault();
    void navigate(current - 1);
  } else if (['Home', 'Escape'].includes(event.key)) {
    event.preventDefault();
    void navigate(home);
  }
});
$('start').onclick = () => navigate(0);
$('previous').onclick = () => navigate(current - 1);
$('next').onclick = () => navigate(current + 1);
$('close-exhibit').onclick = () => navigate(home);

async function activateFinale(event, destination) {
  if (finaleActionPending || current !== finale) return;
  finaleActionPending = true;
  const button = event.currentTarget;
  try {
    if (!reducedMotion.matches) {
      button.classList.add('is-activating');
      const origin = event.detail ? actionPosition(button, event) : { x: 0, y: 0 };
      button.style.setProperty('--ripple-x', `${origin.x * 35}%`);
      button.style.setProperty('--ripple-y', `${origin.y * 35}%`);
      await button.querySelector('.action-ripple').animate(
        [{ opacity: .85, transform: 'scale(.3)' }, { opacity: .55, offset: .32 }, { opacity: 0, transform: 'scale(1.85)' }],
        { duration: 370, easing: 'cubic-bezier(.16,1,.3,1)' }
      ).finished;
    }
    await navigate(destination);
  } finally {
    button.classList.remove('is-activating');
    finaleActionPending = false;
  }
}

function actionPosition(button, event) {
  const bounds = button.getBoundingClientRect();
  const normalize = (pointer, start, size) => Math.max(-1, Math.min(1, (pointer - start) / size * 2 - 1));
  return { x: normalize(event.clientX, bounds.left, bounds.width), y: normalize(event.clientY, bounds.top, bounds.height) };
}

for (const id of ['replay', 'home-button']) {
  const button = $(id);
  button.addEventListener('pointermove', event => {
    if (event.pointerType === 'touch' || reducedMotion.matches) return;
    const { x, y } = actionPosition(button, event);
    button.style.setProperty('--action-tilt-x', `${-y * 30}deg`);
    button.style.setProperty('--action-tilt-y', `${x * 33}deg`);
    button.dataset.tracking = '';
  });
  button.addEventListener('pointerleave', () => { delete button.dataset.tracking; });
}
$('replay').onclick = event => activateFinale(event, 0);
$('home-button').onclick = event => activateFinale(event, home);

function draw(now) {
  requestAnimationFrame(draw);
  if (document.hidden || current === home) {
    lastFrame = null;
    return;
  }
  const delta = lastFrame === null ? 0 : (now - lastFrame) / 1000;
  lastFrame = now;
  operationTime += delta;
  const advanceDelta = !transitioning && now >= advanceAfter ? delta : 0;
  const playback = clock.tick(advanceDelta, now);
  const reduceMotion = reducedMotion.matches;
  $('advance-fill').style.transform = `scaleX(${reduceMotion ? 0 : playback.progress})`;
  if (now - lastRender >= 32) {
    lastRender = now;
    const phase = phaseAt(Math.min(current, lastStage), reduceMotion ? 0 : operationTime);
    const caption = $('cycle-phase');
    if (caption.textContent !== phase) caption.textContent = phase;
    scene?.render(operationTime, (now - stageOpenedAt) / 1000, reduceMotion);
  }
  if (current < lastStage && playback.advance && !transitioning && !reduceMotion) void navigate(current + 1, false);
}

document.addEventListener('visibilitychange', () => { lastFrame = null; });
function readDeepLink() {
  const match = location.hash.match(/^#stage-([1-9])$/);
  return match ? Number(match[1]) - 1 : location.hash === '#process' ? 0 : home;
}
setScreen(readDeepLink(), false);
addEventListener('hashchange', () => { void navigate(readDeepLink()); });
requestAnimationFrame(draw);
