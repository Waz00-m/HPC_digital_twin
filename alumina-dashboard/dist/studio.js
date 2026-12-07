import * as THREE from './assets/three.module.min.js';

// A small, local reflection rig gives bare aluminium something to reflect.
// It is generated once and shared by both scenes.
const width = 256;
const height = 128;
const softboxes = [
  { u: .18, v: .70, width: .035, height: .23, rgb: [210, 230, 255] },
  { u: .57, v: .78, width: .19, height: .055, rgb: [236, 222, 205] },
  { u: .84, v: .60, width: .05, height: .16, rgb: [95, 145, 240] },
];

export function createStudioEnvironment() {
  const pixels = new Uint8Array(width * height * 4);
  for (let y = 0; y < height; y++) {
    const v = (y + .5) / height;
    for (let x = 0; x < width; x++) {
      const u = (x + .5) / width;
      const channels = [11 + 30 * v, 17 + 39 * v, 27 + 53 * v];
      for (const panel of softboxes) {
        const distance = Math.abs(u - panel.u);
        const du = Math.min(distance, 1 - distance) / panel.width;
        const dv = (v - panel.v) / panel.height;
        const light = Math.exp(-2 * (Math.pow(du, 6) + Math.pow(dv, 6)));
        for (let i = 0; i < 3; i++) channels[i] += panel.rgb[i] * light;
      }
      const offset = (y * width + x) * 4;
      for (let i = 0; i < 3; i++) pixels[offset + i] = Math.min(255, channels[i]);
      pixels[offset + 3] = 255;
    }
  }
  const texture = new THREE.DataTexture(pixels, width, height, THREE.RGBAFormat);
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.mapping = THREE.EquirectangularReflectionMapping;
  texture.minFilter = THREE.LinearFilter;
  texture.magFilter = THREE.LinearFilter;
  texture.needsUpdate = true;
  return texture;
}

export function lightStudio(scene, environment, detail) {
  scene.environment = environment;
  scene.environmentIntensity = 1.4;
  scene.add(new THREE.HemisphereLight('#eaf2ff', '#344565', 1.45));
  const key = new THREE.DirectionalLight('#fff2df', 3.15);
  key.position.set(-5, 12, 7);
  if (detail) {
    key.castShadow = true;
    key.shadow.mapSize.set(1024, 1024);
    Object.assign(key.shadow.camera, { left: -6, right: 6, top: 6, bottom: -6, near: .1, far: 24 });
    key.shadow.camera.updateProjectionMatrix();
    key.shadow.normalBias = .025;
  }
  scene.add(key);
  const edge = new THREE.DirectionalLight('#82adff', 2);
  edge.position.set(7, 5, -8);
  scene.add(edge);
}

export function addContactShadow(parent, width, depth) {
  const material = new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    vertexShader: `
      varying vec2 positionOnPlane;
      void main() {
        positionOnPlane = uv * 2.0 - 1.0;
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
      }`,
    fragmentShader: `
      varying vec2 positionOnPlane;
      void main() {
        vec2 p = abs(positionOnPlane);
        float box = pow(p.x, 4.0) + pow(p.y, 4.0);
        float alpha = (1.0 - smoothstep(0.02, 1.0, box)) * 0.38;
        gl_FragColor = vec4(0.012, 0.025, 0.06, alpha);
      }`,
  });
  const shadow = new THREE.Mesh(new THREE.PlaneGeometry(width, depth), material);
  shadow.rotation.x = -Math.PI / 2;
  parent.add(shadow);
  return shadow;
}

export function createRouteLights(parent, points) {
  const path = new THREE.CurvePath();
  for (let i = 1; i < points.length; i++) {
    path.add(new THREE.LineCurve3(
      new THREE.Vector3(points[i - 1][0], -.32, points[i - 1][2]),
      new THREE.Vector3(points[i][0], -.32, points[i][2]),
    ));
  }
  const count = 36;
  const lights = new THREE.InstancedMesh(
    new THREE.BoxGeometry(.3, .025, .08),
    new THREE.MeshBasicMaterial({ color: '#89baff', toneMapped: false }),
    count,
  );
  // The moving instances always stay within the plant board.
  lights.frustumCulled = false;
  lights.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
  parent.add(lights);
  const transform = new THREE.Object3D();
  return time => {
    for (let i = 0; i < count; i++) {
      const progress = (i / count + time * .035) % 1;
      const position = path.getPoint(progress);
      const next = path.getPoint(Math.min(1, progress + .001));
      transform.position.copy(position);
      transform.rotation.y = -Math.atan2(next.z - position.z, next.x - position.x);
      transform.updateMatrix();
      lights.setMatrixAt(i, transform.matrix);
    }
    lights.instanceMatrix.needsUpdate = true;
  };
}
