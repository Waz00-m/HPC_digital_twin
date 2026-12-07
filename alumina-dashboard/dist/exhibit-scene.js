import * as THREE from './assets/three.module.min.js';
import { createProcessModel, animateProcessModel } from './models.js';
import { createStudioEnvironment, lightStudio, addContactShadow } from './studio.js';

export const stationFlightSeconds = 2.4;
const introFlightSeconds = 4.35;
const stationSpacing = 15;

export function createExhibitScene(container) {
  const renderer = new THREE.WebGLRenderer({ alpha: true, antialias: true, powerPreference: 'low-power' });
  renderer.setPixelRatio(Math.min(devicePixelRatio, 1.5));
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.1;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;

  const scene = new THREE.Scene();
  lightStudio(scene, createStudioEnvironment(), true);
  const studioLights = scene.children.filter(object => object.isDirectionalLight);
  const lightOffsets = studioLights.map(light => light.position.x);
  studioLights.forEach(light => scene.add(light.target));
  const camera = new THREE.PerspectiveCamera(33, 1, .1, 180);
  const target = new THREE.Vector3();
  const flightStart = new THREE.Vector3();
  const targetStart = new THREE.Vector3();
  const flightEnd = new THREE.Vector3();
  const targetEnd = new THREE.Vector3();

  const models = new Map();
  let station;
  let outgoing;
  let dirty = true;
  let unavailable = false;
  let previouslyReduced = false;
  let duration = 0;
  let airborne = false;
  let viewportWidth = 1;
  let viewportHeight = 1;
  let sideFraming = 0;
  const canvas = renderer.domElement;
  canvas.setAttribute('role', 'img');
  container.append(canvas);

  function resize() {
    const width = container.clientWidth;
    const height = container.clientHeight;
    if (!width || !height) return;
    viewportWidth = container.parentElement.clientWidth;
    viewportHeight = height;
    sideFraming = container.offsetLeft + (width - viewportWidth) / 2;
    renderer.setSize(viewportWidth, viewportHeight, false);
    camera.zoom = Math.min(1.3, width / height / .99);
    dirty = true;
  }
  const observer = new ResizeObserver(resize);
  observer.observe(container);
  resize();
  canvas.addEventListener('webglcontextlost', () => {
    unavailable = true;
    container.classList.remove('webgl-ready');
    observer.disconnect();
  });

  return {
    select(index, label, { fromStage, firstReveal }) {
      if (outgoing) outgoing.visible = false;
      outgoing = fromStage && !firstReveal ? station : null;
      if (station && station !== outgoing) station.visible = false;
      if (!models.has(index)) {
        const model = createProcessModel(index);
        model.traverse(part => {
          if (part.isMesh && !part.material.transparent) {
            part.castShadow = true;
            part.receiveShadow = true;
          }
        });
        const next = new THREE.Group();
        next.position.x = index * stationSpacing;
        next.add(model);
        next.userData.model = model;
        const shadow = addContactShadow(next, 10.2, 7.2);
        shadow.position.y = -.43;
        scene.add(next);
        models.set(index, next);
      }
      station = models.get(index);
      station.visible = true;
      if (station === outgoing) outgoing = null;

      const x = station.position.x;
      flightEnd.set(x + 8.6, 6.4, 10.5);
      targetEnd.set(x, 1.05, 0);
      airborne = !!outgoing;
      duration = firstReveal ? introFlightSeconds : airborne ? stationFlightSeconds : 0;
      if (firstReveal) {
        flightStart.set(x + 12, 23, 21);
        targetStart.set(x, .25, 0);
      } else {
        flightStart.copy(camera.position);
        targetStart.copy(target);
      }
      canvas.setAttribute('aria-label', `Animated 3D model of ${label}`);
      dirty = true;
    },
    render(time, flightTime, reduceMotion) {
      if (!station || unavailable || (reduceMotion && previouslyReduced && !dirty)) return;
      previouslyReduced = reduceMotion;
      const t = reduceMotion ? 0 : time;
      const progress = reduceMotion || !duration ? 1 : Math.min(flightTime / duration, 1);
      const travel = progress * progress * (3 - 2 * progress);
      const climb = airborne ? Math.sin(Math.PI * progress) ** 2 : 0;
      // Open up the whole canvas as the camera leaves the side-by-side view.
      camera.setViewOffset(viewportWidth, viewportHeight, -sideFraming * (1 - climb), 0, viewportWidth, viewportHeight);
      camera.position.lerpVectors(flightStart, flightEnd, travel);
      camera.position.y += climb * 13;
      camera.position.z += climb * 5;
      target.lerpVectors(targetStart, targetEnd, travel);
      studioLights.forEach((light, index) => {
        light.position.x = target.x + lightOffsets[index];
        light.target.position.x = target.x;
      });
      camera.lookAt(target);
      animateProcessModel(station.userData.model, t);
      if (outgoing && progress < 1) animateProcessModel(outgoing.userData.model, t);
      else if (outgoing) {
        outgoing.visible = false;
        outgoing = null;
      }
      renderer.render(scene, camera);
      if (dirty) container.classList.add('webgl-ready');
      dirty = false;
    },
  };
}
