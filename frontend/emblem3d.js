// CartheX home emblem: a polished-metal crescent and star, extruded in 3D, turning 360° without end.
// Built into static/js/emblem3d.js by `npm run build` (self-hosted: fits the site's CSP, no CDN).
//
// Performance choices (it must stay smooth on mid-range Android phones):
// - lighting comes from one pre-filtered environment map + one directional light (no point lights)
// - MeshStandardMaterial instead of MeshPhysicalMaterial (no clearcoat pass)
// - moderate tessellation; geometry built once
// - pixel ratio capped and lowered automatically if frames get slow
// - rotation driven by elapsed time, not accumulated deltas: perfectly even speed
// - stops rendering when off-screen or when the tab is hidden
import {
  ACESFilmicToneMapping, BackSide, BoxGeometry, Clock, Color, DirectionalLight, DoubleSide, ExtrudeGeometry,
  Group, Mesh, MeshBasicMaterial, MeshStandardMaterial, PerspectiveCamera, PlaneGeometry,
  PMREMGenerator, Scene, Shape, SRGBColorSpace, WebGLRenderer,
} from 'three';

const OASIS = 0x0c3b2e;
const FERN = 0x1f6b4f;
const MINT = 0xbfe6cb;

function crescentShape(R = 1, r = 0.84, d = 0.4) {
  const x0 = (R * R - r * r + d * d) / (2 * d);
  const y0 = Math.sqrt(R * R - x0 * x0);
  const theta = Math.atan2(y0, x0);
  const phi = Math.atan2(y0, x0 - d);
  const s = new Shape();
  s.moveTo(x0, y0);
  s.absarc(0, 0, R, theta, Math.PI * 2 - theta, false);
  s.absarc(d, 0, r, -phi, phi, true);
  return s;
}

function starShape(outer = 0.36, inner = 0.145, points = 5) {
  const s = new Shape();
  for (let i = 0; i <= points * 2; i++) {
    const rad = i % 2 === 0 ? outer : inner;
    const a = Math.PI / 2 + (i * Math.PI) / points;
    if (i === 0) s.moveTo(Math.cos(a) * rad, Math.sin(a) * rad);
    else s.lineTo(Math.cos(a) * rad, Math.sin(a) * rad);
  }
  return s;
}

// Reflections for a light page: a pale studio with dark green and black "flags".
// Polished metal on white only reads as metal if it reflects something dark.
function studio() {
  const room = new Scene();
  room.add(new Mesh(new BoxGeometry(30, 30, 30), new MeshBasicMaterial({ color: 0x6f7c76, side: BackSide })));
  const panel = (w, h, color, power, pos) => {
    const m = new Mesh(new PlaneGeometry(w, h),
      new MeshBasicMaterial({ color: new Color(color).multiplyScalar(power), side: DoubleSide }));
    m.position.set(...pos);
    m.lookAt(0, 0, 0);
    room.add(m);
  };
  panel(14, 4, 0xffffff, 2.6, [0, 9, 4]);      // overhead softbox
  panel(16, 3.2, 0xffffff, 1.6, [0, 2.6, 12]); // camera-side light band
  panel(16, 2.4, OASIS, 1, [0, -1.2, 12]);     // dark green band: gives the face its depth
  panel(16, 3, 0x050807, 1, [0, -5, 10]);      // black floor flag
  panel(5, 14, 0x0b130f, 1, [-9, 0, 3]);       // dark side flag (left edge contrast)
  panel(5, 14, 0x0b130f, 1, [9, 0, -3]);       // dark side flag (right)
  panel(0.9, 14, 0xffffff, 3.2, [8, 1, 5]);    // bright strip (edge highlight)
  panel(0.9, 14, 0xffffff, 2.2, [-8, 1, -5]);  // second strip for the far side
  panel(14, 1.4, MINT, 2.2, [0, -1, -9]);      // light-green rim from behind
  panel(12, 5, FERN, 1.4, [0, -9, 0]);         // green bounce from below
  return room;
}

function build(host) {
  const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  let renderer;
  try {
    renderer = new WebGLRenderer({ antialias: true, alpha: true, powerPreference: 'high-performance', stencil: false });
  } catch (e) {
    return; // no WebGL: the poster image stays
  }
  const maxDpr = Math.min(window.devicePixelRatio || 1, 1.75);
  let dpr = maxDpr;
  renderer.setPixelRatio(dpr);
  renderer.outputColorSpace = SRGBColorSpace;
  renderer.toneMapping = ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.0;
  renderer.domElement.setAttribute('aria-hidden', 'true');
  renderer.domElement.className = 'emblem3d__canvas';
  host.appendChild(renderer.domElement);

  const scene = new Scene();
  const pmrem = new PMREMGenerator(renderer);
  scene.environment = pmrem.fromScene(studio(), 0.015).texture;
  pmrem.dispose();

  const camera = new PerspectiveCamera(28, 1, 0.1, 50);

  const metal = new MeshStandardMaterial({ color: new Color(0xdfe6e2), metalness: 1, roughness: 0.16, envMapIntensity: 1 });
  const starMetal = new MeshStandardMaterial({ color: new Color(0xeef3f0), metalness: 1, roughness: 0.1, envMapIntensity: 1.05 });

  const bevel = { bevelEnabled: true, bevelThickness: 0.05, bevelSize: 0.03, bevelSegments: 4 };
  const crescentGeo = new ExtrudeGeometry(crescentShape(), { depth: 0.26, curveSegments: 72, ...bevel });
  const starGeo = new ExtrudeGeometry(starShape(), { depth: 0.22, curveSegments: 1, ...bevel, bevelSegments: 3 });
  crescentGeo.center();
  starGeo.center();

  const crescent = new Mesh(crescentGeo, metal);
  const star = new Mesh(starGeo, starMetal);
  crescent.position.x = -0.18;
  star.position.set(0.56, 0.04, 0.02);
  star.rotation.z = -0.32;

  const emblem = new Group();
  emblem.add(crescent, star);
  const tilt = new Group();
  tilt.add(emblem);
  scene.add(tilt);

  const key = new DirectionalLight(0xffffff, 1.1);
  key.position.set(3, 4, 5);
  scene.add(key);

  function resize() {
    const w = host.clientWidth || 1;
    const h = host.clientHeight || 1;
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    camera.position.set(0, 0, w / h < 0.9 ? 6.6 : 5.6);
    camera.updateProjectionMatrix();
  }
  resize();
  new ResizeObserver(resize).observe(host);

  const target = { x: 0, y: 0 };
  if (!reduce && window.matchMedia('(pointer: fine)').matches) {
    window.addEventListener('pointermove', (e) => {
      target.y = ((e.clientX / window.innerWidth) - 0.5) * 0.3;
      target.x = ((e.clientY / window.innerHeight) - 0.5) * 0.2;
    }, { passive: true });
  }

  const clock = new Clock(false);
  const SPEED = (Math.PI * 2) / 10; // one full turn every 10 s
  let visible = true;
  let onScreen = true;

  // Adaptive resolution: if the average frame takes too long, render fewer pixels.
  let acc = 0;
  let n = 0;
  let last = performance.now();
  function adapt(now) {
    acc += now - last;
    last = now;
    if (++n < 45) return;
    const avg = acc / n;
    acc = 0; n = 0;
    if (avg > 21 && dpr > 1) { dpr = Math.max(1, dpr - 0.25); renderer.setPixelRatio(dpr); resize(); }
    else if (avg < 13 && dpr < maxDpr) { dpr = Math.min(maxDpr, dpr + 0.25); renderer.setPixelRatio(dpr); resize(); }
  }

  function frame(now) {
    const t = clock.getElapsedTime();
    emblem.rotation.y = t * SPEED - 0.5;          // continuous, even 360°
    emblem.rotation.x = Math.sin(t * 0.55) * 0.07;
    emblem.position.y = Math.sin(t * 0.8) * 0.05;
    tilt.rotation.x += (target.x - tilt.rotation.x) * 0.06;
    tilt.rotation.y += (target.y - tilt.rotation.y) * 0.06;
    renderer.render(scene, camera);
    adapt(now);
  }

  let elapsed = 0; // keeps the angle when paused, so it resumes where it stopped
  function sync() {
    const run = visible && onScreen && !reduce;
    if (run && !clock.running) {
      clock.start(); clock.elapsedTime = elapsed; last = performance.now();
      renderer.setAnimationLoop(frame);
    } else if (!run && clock.running) {
      elapsed = clock.getElapsedTime(); clock.stop(); renderer.setAnimationLoop(null);
    }
  }

  if (reduce) {
    emblem.rotation.y = -0.5;
    renderer.render(scene, camera);
  } else {
    new IntersectionObserver((entries) => { onScreen = entries[0].isIntersecting; sync(); }).observe(host);
    document.addEventListener('visibilitychange', () => { visible = !document.hidden; sync(); });
    emblem.rotation.y = -0.5;
    renderer.render(scene, camera);
    sync();
  }
  requestAnimationFrame(() => host.classList.add('is-live'));
}

document.querySelectorAll('[data-emblem3d]').forEach(build);
