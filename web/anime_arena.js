import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { EffectComposer } from "three/addons/postprocessing/EffectComposer.js";
import { RenderPass } from "three/addons/postprocessing/RenderPass.js";
import { UnrealBloomPass } from "three/addons/postprocessing/UnrealBloomPass.js";
import { OutputPass } from "three/addons/postprocessing/OutputPass.js";
import { ShaderPass } from "three/addons/postprocessing/ShaderPass.js";
import { createAnimeSkyDome, AnimeCinemaShader } from "/anime_shaders.js";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { VRMLoaderPlugin, VRMUtils } from "/vendor/three-vrm/three-vrm.module.min.js";
import { VectorArenaRenderer } from "/vector_renderer.js";
import { AnimeFxDirector } from "/anime_fx_director.js";
import { AnimeAudioSynth } from "/anime_audio.js";
import { AnimeCombatRig } from "/anime_combat_rig.js";
import { DomainClashVfx } from "/domain_clash_vfx.js";
import { CinematicCameraRig } from "/cinematic_camera_rig.js";
import { HackathonShowcase } from "/hackathon_showcase.js";
import { FpsHandRig } from "/fps_hand_rig.js";

const $ = (selector) => document.querySelector(selector);
const ui = {
  loading: $("#loading"),
  fatal: $("#fatal"),
  socketDot: $("#socket-dot"),
  socketStatus: $("#socket-status"),
  fps: $("#fps-label"),
  time: $("#time-label"),
  phaseValue: $("#phase-value"),
  phaseLabel: $("#phase-label"),
  phaseRail: [...document.querySelectorAll(".phase-rail i")],
  domainMeter: $("#domain-meter"),
  domainA: $("#domain-a"),
  domainB: $("#domain-b"),
  gojoHealth: $("#gojo-health"),
  gojoDelay: $("#gojo-delay"),
  gojoHp: $("#gojo-hp"),
  gojoTags: $("#gojo-tags"),
  sukunaHealth: $("#sukuna-health"),
  sukunaDelay: $("#sukuna-delay"),
  sukunaHp: $("#sukuna-hp"),
  sukunaTags: $("#sukuna-tags"),
  slowmo: $("#slowmo-btn"),
  camera: $("#camera-btn"),
  cameraModeLabel: $("#camera-mode-label"),
  vector: $("#vector-btn"),
  vectorModeLabel: $("#vector-mode-label"),
  fixedCam: $("#fixed-cam-btn"),
  reset: $("#reset-btn"),
  scene: $("#scene-select"),
  prompt: $("#prompt-form"),
  promptInput: $("#prompt-input"),
  message: $("#message-pill"),
  winner: $("#winner-banner"),
  impact: $("#impact-frame"),
  speedLines: $("#speed-lines"),
  toast: $("#toast"),
  ruleLog: $("#rule-log"),
  ruleProvider: $("#rule-provider"),
  ruleJson: $("#rule-json"),
  playerHint: $("#player-hint"),
  dropVeil: $("#drop-veil"),
};

const COLORS = {
  cyan: 0x5cf4ff,
  cyanHot: 0xd9feff,
  red: 0xff315f,
  gold: 0xffd45c,
  violet: 0xb78cff,
  ink: 0x050711,
  white: 0xffffff,
};

const captureMode = new URLSearchParams(location.search).has("capture");
const renderer = new THREE.WebGLRenderer({
  canvas: $("#stage"),
  antialias: true,
  powerPreference: "high-performance",
  stencil: false,
  preserveDrawingBuffer: captureMode,
});
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.08;
renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.25));
renderer.setSize(window.innerWidth, window.innerHeight, false);

const scene = new THREE.Scene();
scene.background = new THREE.Color(0x03050c);
scene.fog = new THREE.FogExp2(0x080b18, 0.0045);
const vectorRenderer = new VectorArenaRenderer(scene);
const fxDirector = new AnimeFxDirector(scene);
const domainClashVfx = new DomainClashVfx(scene);
const animeAudio = new AnimeAudioSynth();
const combatRigs = new Map();
let vectorMode = true;

const camera = new THREE.PerspectiveCamera(46, window.innerWidth / window.innerHeight, 0.1, 420);
camera.position.set(0.5, 7.0, 15);

const controls = new OrbitControls(camera, renderer.domElement);
controls.target.set(0, 3.4, -4);
scene.add(camera);
const cinematicRig = new CinematicCameraRig(camera, controls);
const fpsHands = new FpsHandRig(camera);
let fpsYaw = 0;
let fpsPitch = -0.05;
let fpsDashCooldownUntil = 0;

// Crosshair & compact First-Person 6-skill hotbar (visible ONLY in First-Person Player mode)
const fpsUi = (() => {
  const cross = document.createElement("div");
  cross.id = "fps-crosshair";
  cross.innerHTML = "<span></span>";
  document.body.appendChild(cross);

  const bar = document.createElement("div");
  bar.id = "fps-skillbar";
  document.body.appendChild(bar);

  const btn = document.createElement("button");
  btn.id = "fps-toggle-btn";
  btn.className = "utility-button";
  btn.type = "button";
  btn.title = "P：进入/退出第一视角结印操控";
  btn.innerHTML = "<kbd>P</kbd><span>第一视角</span><b>FPS</b>";
  const utilPanel = document.querySelector(".utility-panel");
  if (utilPanel) utilPanel.prepend(btn);

  return { cross, bar, btn };
})();

function renderFpsSkillbar(preset) {
  const isSukuna = preset === "ryomen_sukuna";
  const slots = isSukuna
    ? [["1","解"],["2","捌"],["3","灶·开"],["4","黑闪"],["5","伏魔御厨子"],["6","世界斩"],["R","反转"],["G","换五条"]]
    : [["1","苍"],["2","赫"],["3","虚式茈"],["4","黑闪"],["5","无量空处"],["6","无限制茈"],["R","反转"],["G","换宿傩"]];
  fpsUi.bar.innerHTML = `<span class="fps-who">${isSukuna ? "两面宿傩" : "五条悟"} · 第一视角</span>` +
    slots.map(([k, lbl]) => `<span class="fps-slot"><kbd>${k}</kbd>${lbl}</span>`).join("") +
    `<span class="fps-slot"><kbd>LMB</kbd>平A</span><span class="fps-slot"><kbd>Space</kbd>瞬步</span>`;
}
renderFpsSkillbar("gojo_satoru");
controls.enableDamping = true;
controls.dampingFactor = 0.08;
controls.enablePan = true;
controls.screenSpacePanning = true;
controls.panSpeed = 1.15;
controls.minDistance = 2.0;
controls.maxDistance = 220;
controls.minPolarAngle = 0.03;
controls.maxPolarAngle = Math.PI * 0.85;
controls.rotateSpeed = 0.85;
controls.zoomSpeed = 1.15;

const composer = new EffectComposer(
  renderer,
  new THREE.WebGLRenderTarget(window.innerWidth, window.innerHeight, {
    type: THREE.HalfFloatType,
    samples: 2,
  }),
);
composer.setPixelRatio(renderer.getPixelRatio());
composer.setSize(window.innerWidth, window.innerHeight);
composer.addPass(new RenderPass(scene, camera));
const bloom = new UnrealBloomPass(
  new THREE.Vector2(window.innerWidth, window.innerHeight),
  0.15,
  0.16,
  0.94,
);
composer.addPass(bloom);
const cinemaPass = new ShaderPass(AnimeCinemaShader);
composer.addPass(cinemaPass);
composer.addPass(new OutputPass());

const animeSky = createAnimeSkyDome();
scene.add(animeSky.mesh);
let impactFlashTimer = 0;
let chromaTimer = 0;

const gradient = makeToonGradient();
const clock = new THREE.Clock();
const actors = new Map();
const buildings = new Map();
const projectiles = new Map();
const blackHoles = new Map();
const domains = new Map();
const shockRings = new Map();
const slashEffects = new Map();
const ghosts = [];
const lightning = [];
const floatingLayer = document.createElement("div");
floatingLayer.id = "floating-layer";
document.body.append(floatingLayer);

let socket = null;
let state = null;
let reconnectTimer = null;
let messageTimer = null;
let toastTimer = null;
let currentScene = "shibuya_crossing";
let currentPhase = 1;
let lastMessage = "";
let lastImpactKey = "";
let lastImpactKind = "";
let hitstopUntil = 0;
let cameraShake = 0;
let manualCameraUntil = 0;
let cinematicImpactUntil = 0;
let cinematicDomainUntil = 0;
let smoothedFps = 60;
let dragDepth = 0;
let externalModel = null;
let externalVRM = null;
let firstStateReceived = false;
let cameraMode = "cinematic";
let playerActorId = "";
const pressedKeys = new Set();
let lastPlayerCommand = 0;
let lastPlayerSkill = "";

const performanceProbe = {
  frameCount: 0,
  windowStarted: performance.now(),
  fps: 0,
  renderedFrames: 0,
  lastFrameMs: 0,
};

function makeToonGradient() {
  const data = new Uint8Array([
    30, 30, 34, 255,
    118, 118, 124, 255,
    255, 255, 255, 255,
  ]);
  const texture = new THREE.DataTexture(data, 3, 1, THREE.RGBAFormat);
  texture.minFilter = THREE.NearestFilter;
  texture.magFilter = THREE.NearestFilter;
  texture.generateMipmaps = false;
  texture.needsUpdate = true;
  return texture;
}

function toon(color, options = {}) {
  return new THREE.MeshToonMaterial({
    color,
    gradientMap: gradient,
    side: options.side ?? THREE.FrontSide,
    transparent: options.transparent ?? false,
    opacity: options.opacity ?? 1,
    emissive: options.emissive ?? 0x000000,
    emissiveIntensity: options.emissiveIntensity ?? 1,
  });
}

function outlinedMesh(geometry, material, { outline = true, scale = 1.035 } = {}) {
  const mesh = new THREE.Mesh(geometry, material);
  mesh.castShadow = false;
  mesh.receiveShadow = false;
  if (outline) {
    const shell = new THREE.Mesh(
      geometry,
      new THREE.MeshBasicMaterial({
        color: 0x000000,
        side: THREE.BackSide,
        transparent: material.transparent,
        opacity: material.transparent ? 0.38 : 1,
        depthWrite: false,
      }),
    );
    shell.scale.multiplyScalar(scale);
    mesh.add(shell);
  }
  return mesh;
}

function taper(parent, color, top, bottom, height, y, sides = 7, outline = true) {
  const mesh = outlinedMesh(
    new THREE.CylinderGeometry(top, bottom, height, sides, 1),
    toon(color),
    { outline },
  );
  mesh.position.y = y;
  parent.add(mesh);
  return mesh;
}

function limb(parent, color, length, radius, x, y) {
  const pivot = new THREE.Group();
  pivot.position.set(x, y, 0);
  parent.add(pivot);
  const mesh = outlinedMesh(
    new THREE.CapsuleGeometry(radius, Math.max(0.08, length - radius * 2), 4, 8),
    toon(color),
  );
  mesh.position.y = -length * 0.5;
  pivot.add(mesh);
  return pivot;
}

function addHairSpikes(head, color, count, length, spread) {
  const material = toon(color, { emissive: color, emissiveIntensity: 0.07 });
  for (let index = 0; index < count; index += 1) {
    const angle = (index / count) * Math.PI * 2 + (index % 2) * 0.17;
    const spike = outlinedMesh(
      new THREE.ConeGeometry(0.12 + (index % 3) * 0.018, length * (0.72 + (index % 4) * 0.1), 5),
      material,
      { outline: true, scale: 1.08 },
    );
    spike.position.set(Math.cos(angle) * spread, 0.38 + (index % 3) * 0.08, Math.sin(angle) * spread);
    spike.rotation.z = -Math.cos(angle) * 0.44;
    spike.rotation.x = Math.sin(angle) * 0.44;
    head.add(spike);
  }
  const crown = outlinedMesh(
    new THREE.ConeGeometry(0.25, 0.76, 6),
    material,
    { scale: 1.08 },
  );
  crown.position.set(0.04, 0.63, 0);
  crown.rotation.z = -0.16;
  head.add(crown);
}

function addFace(head, eyeColor, tattoo = false) {
  const eyeMaterial = new THREE.MeshBasicMaterial({
    color: new THREE.Color(eyeColor).multiplyScalar(2.7),
  });
  for (const side of [-1, 1]) {
    const eye = new THREE.Mesh(new THREE.BoxGeometry(0.16, 0.045, 0.018), eyeMaterial);
    eye.position.set(side * 0.17, 0.05, -0.34);
    head.add(eye);
  }
  if (tattoo) {
    const points = [];
    for (const side of [-1, 1]) {
      points.push(
        new THREE.Vector3(side * 0.08, 0.18, -0.345),
        new THREE.Vector3(side * 0.30, 0.00, -0.335),
        new THREE.Vector3(side * 0.13, -0.14, -0.34),
      );
    }
    const line = new THREE.LineSegments(
      new THREE.BufferGeometry().setFromPoints(points),
      new THREE.LineBasicMaterial({ color: 0x260009 }),
    );
    head.add(line);
  }
}

function baseRig(preset, palette) {
  const root = new THREE.Group();
  root.name = preset;
  const visual = new THREE.Group();
  root.add(visual);
  const hips = new THREE.Group();
  hips.position.y = 2.58;
  visual.add(hips);
  const torso = new THREE.Group();
  hips.add(torso);
  taper(torso, palette.body, 0.52, 0.38, 1.55, 0.77, 7);
  const neck = new THREE.Mesh(
    new THREE.CylinderGeometry(0.14, 0.17, 0.32, 7),
    toon(palette.skin),
  );
  neck.position.y = 1.64;
  torso.add(neck);
  const head = new THREE.Group();
  head.position.y = 2.08;
  torso.add(head);
  const headMesh = outlinedMesh(
    new THREE.SphereGeometry(0.36, 12, 8),
    toon(palette.skin),
  );
  headMesh.scale.set(0.92, 1.06, 0.9);
  head.add(headMesh);

  const leftLeg = limb(hips, palette.legs, 1.28, 0.17, -0.29, -0.02);
  const rightLeg = limb(hips, palette.legs, 1.28, 0.17, 0.29, -0.02);
  const leftKnee = limb(leftLeg, palette.legs, 1.22, 0.145, 0, -1.28);
  const rightKnee = limb(rightLeg, palette.legs, 1.22, 0.145, 0, -1.28);
  for (const [leg, x] of [[leftKnee, -0.02], [rightKnee, 0.02]]) {
    const foot = outlinedMesh(
      new THREE.BoxGeometry(0.38, 0.20, 0.72),
      toon(palette.boots),
    );
    foot.position.set(x, -1.18, -0.19);
    leg.add(foot);
  }

  const leftArm = limb(torso, palette.sleeves, 1.25, 0.14, -0.62, 1.24);
  const rightArm = limb(torso, palette.sleeves, 1.25, 0.14, 0.62, 1.24);
  leftArm.rotation.z = -0.11;
  rightArm.rotation.z = 0.11;
  const leftElbow = limb(leftArm, palette.sleeves, 1.12, 0.115, 0, -1.25);
  const rightElbow = limb(rightArm, palette.sleeves, 1.12, 0.115, 0, -1.25);
  const hands = [];
  for (const arm of [leftElbow, rightElbow]) {
    const hand = outlinedMesh(
      new THREE.SphereGeometry(0.17, 8, 6),
      toon(palette.skin),
    );
    hand.position.y = -1.08;
    arm.add(hand);
    hands.push(hand);
  }

  const belt = outlinedMesh(
    new THREE.CylinderGeometry(0.55, 0.55, 0.16, 8),
    toon(palette.accent, { emissive: palette.accent, emissiveIntensity: 0.12 }),
  );
  belt.position.y = -0.09;
  hips.add(belt);

  return {
    root,
    visual,
    hips,
    torso,
    head,
    headMesh,
    limbs: { leftArm, rightArm, leftElbow, rightElbow, leftLeg, rightLeg, leftKnee, rightKnee },
    hands,
    baseHeight: 5.4,
    pose: "idle",
    time: 0,
  };
}

function coatTails(parent, color, sideCount = 4) {
  const material = toon(color, { side: THREE.DoubleSide });
  for (let index = 0; index < sideCount; index += 1) {
    const angle = (index / sideCount) * Math.PI * 2;
    const panel = outlinedMesh(
      new THREE.ConeGeometry(0.25, 1.6, 4, 1, true, angle, 0.7),
      material,
      { scale: 1.025 },
    );
    panel.position.set(Math.cos(angle) * 0.25, -0.75, Math.sin(angle) * 0.2);
    panel.rotation.y = angle;
    parent.add(panel);
  }
}

function makeGojo() {
  const rig = baseRig("gojo_satoru", {
    body: 0x1d2231,
    legs: 0x11141c,
    boots: 0x07090e,
    sleeves: 0x252b3b,
    skin: 0xf1d4c2,
    accent: 0x7deeff,
  });
  addHairSpikes(rig.head, 0xf5f5f2, 11, 0.75, 0.31);
  const blindfold = outlinedMesh(
    new THREE.BoxGeometry(0.74, 0.16, 0.10),
    toon(0x05060a),
  );
  blindfold.position.set(0, 0.06, -0.38);
  rig.head.add(blindfold);
  coatTails(rig.hips, 0x10131c, 5);
  const collar = outlinedMesh(
    new THREE.TorusGeometry(0.3, 0.055, 5, 12, Math.PI),
    toon(0x263042),
  );
  collar.rotation.x = Math.PI * 0.5;
  collar.position.y = 1.54;
  rig.torso.add(collar);
  return rig;
}

function makeSukuna() {
  const rig = baseRig("ryomen_sukuna", {
    body: 0x251020,
    legs: 0x110a13,
    boots: 0x09070c,
    sleeves: 0xc21640,
    skin: 0xe9c9b6,
    accent: 0xff315f,
  });
  addHairSpikes(rig.head, 0xee8fa1, 12, 0.78, 0.33);
  addFace(rig.head, 0xff315f, true);
  taper(rig.torso, 0x8f0a2a, 0.45, 0.66, 1.05, 0.25, 5);
  coatTails(rig.hips, 0x7f0a25, 6);
  const obi = outlinedMesh(
    new THREE.TorusGeometry(0.49, 0.08, 4, 12),
    toon(0x12090f),
  );
  obi.rotation.x = Math.PI * 0.5;
  obi.position.y = -0.08;
  rig.hips.add(obi);
  return rig;
}

function makeMahoraga() {
  const root = new THREE.Group();
  const visual = new THREE.Group();
  root.add(visual);
  const hips = new THREE.Group();
  hips.position.y = 2.65;
  visual.add(hips);
  const torso = new THREE.Group();
  hips.add(torso);
  taper(torso, 0xe5e1d8, 0.58, 0.38, 1.55, 0.78, 5);
  const head = new THREE.Group();
  head.position.y = 2.02;
  torso.add(head);
  const skull = outlinedMesh(new THREE.OctahedronGeometry(0.5, 0), toon(0xeeeae0));
  skull.scale.set(0.88, 1.15, 0.82);
  head.add(skull);
  addFace(head, 0xffd45c);
  const wheel = new THREE.Group();
  wheel.position.set(0, 0.62, 0.34);
  head.add(wheel);
  const rim = new THREE.Mesh(
    new THREE.TorusGeometry(0.88, 0.055, 6, 32),
    new THREE.MeshBasicMaterial({ color: new THREE.Color(COLORS.gold).multiplyScalar(2.5) }),
  );
  wheel.add(rim);
  for (let index = 0; index < 8; index += 1) {
    const spoke = new THREE.Mesh(
      new THREE.CylinderGeometry(0.025, 0.035, 0.76, 5),
      new THREE.MeshBasicMaterial({ color: COLORS.gold }),
    );
    spoke.rotation.z = (index / 8) * Math.PI * 2;
    spoke.position.set(Math.cos((index / 8) * Math.PI) * 0.4, Math.sin((index / 8) * Math.PI) * 0.4, 0);
    wheel.add(spoke);
  }

  const leftArm = limb(torso, 0xd8d3ca, 1.48, 0.18, -0.72, 1.25);
  const rightArm = limb(torso, 0xd8d3ca, 1.48, 0.18, 0.72, 1.25);
  const leftElbow = limb(leftArm, 0xc9c4bc, 1.30, 0.15, 0, -1.48);
  const rightElbow = limb(rightArm, 0xc9c4bc, 1.30, 0.15, 0, -1.48);
  const leftLeg = limb(hips, 0xcec9c1, 1.34, 0.20, -0.35, -0.05);
  const rightLeg = limb(hips, 0xcec9c1, 1.34, 0.20, 0.35, -0.05);
  const leftKnee = limb(leftLeg, 0xbab5ad, 1.18, 0.16, 0, -1.34);
  const rightKnee = limb(rightLeg, 0xbab5ad, 1.18, 0.16, 0, -1.34);
  const sword = outlinedMesh(
    new THREE.BoxGeometry(0.18, 4.4, 0.08),
    toon(0x9ea6ae, { emissive: 0xcceeff, emissiveIntensity: 0.13 }),
  );
  sword.position.set(0.05, -1.65, 0.15);
  sword.rotation.z = 0.10;
  rightElbow.add(sword);
  return {
    root, visual, hips, torso, head, headMesh: skull, wheel,
    limbs: { leftArm, rightArm, leftElbow, rightElbow, leftLeg, rightLeg, leftKnee, rightKnee },
    hands: [],
    baseHeight: 5.6,
    pose: "idle",
    time: 0,
  };
}

function triangleGeometry(a, b, c) {
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute("position", new THREE.Float32BufferAttribute([
    ...a, ...b, ...c,
  ], 3));
  geometry.computeVertexNormals();
  return geometry;
}

function makeAgito() {
  const rig = baseRig("merged_beast_agito", {
    body: 0x071a25,
    legs: 0x0a1b25,
    boots: 0x061119,
    sleeves: 0x0c3444,
    skin: 0x9ad7e1,
    accent: 0x5cf4ff,
  });
  addFace(rig.head, 0xcaffff);
  const wingMaterial = toon(0x2c9db5, {
    side: THREE.DoubleSide,
    emissive: 0x0b6178,
    emissiveIntensity: 0.55,
  });
  for (const side of [-1, 1]) {
    const wing = outlinedMesh(
      triangleGeometry(
        [0, 0, 0],
        [side * 3.15, 1.25, 0.4],
        [side * 1.65, -1.75, -0.15],
      ),
      wingMaterial,
      { scale: 1.018 },
    );
    wing.position.set(side * 0.28, 1.12, 0.16);
    rig.torso.add(wing);
  }
  const tailCurve = new THREE.CatmullRomCurve3([
    new THREE.Vector3(0, -0.2, 0.3),
    new THREE.Vector3(0.55, -0.25, 1.3),
    new THREE.Vector3(-0.8, -0.15, 2.4),
    new THREE.Vector3(1.3, -0.08, 3.4),
  ]);
  const tail = outlinedMesh(
    new THREE.TubeGeometry(tailCurve, 20, 0.14, 6, false),
    toon(0x2f7886),
  );
  rig.hips.add(tail);
  const antlers = new THREE.Group();
  for (const side of [-1, 1]) {
    const antler = outlinedMesh(
      new THREE.ConeGeometry(0.06, 1.25, 4),
      toon(0xffd45c, { emissive: 0xffb52e, emissiveIntensity: 0.3 }),
    );
    antler.position.set(side * 0.27, 0.70, 0.05);
    antler.rotation.z = side * 0.26;
    antlers.add(antler);
  }
  rig.head.add(antlers);
  return rig;
}

function makeUnknown(preset) {
  const rig = baseRig(preset, {
    body: 0x273348,
    legs: 0x151c2a,
    boots: 0x0c1019,
    sleeves: 0x36465f,
    skin: 0xd9c3b2,
    accent: 0xb78cff,
  });
  addHairSpikes(rig.head, 0x7d87a4, 8, 0.48, 0.3);
  addFace(rig.head, 0xb78cff);
  return rig;
}

function normalizeExternalModel(source, vrm = null) {
  const model = vrm ? source : source.clone(true);
  if (vrm) VRMUtils.rotateVRM0(vrm);
  const bounds = new THREE.Box3().setFromObject(model);
  const size = bounds.getSize(new THREE.Vector3());
  const scale = 5.5 / Math.max(0.001, size.y);
  model.scale.multiplyScalar(scale);
  const scaledBounds = new THREE.Box3().setFromObject(model);
  model.position.y -= scaledBounds.min.y;
  const meshes = [];
  model.traverse((child) => {
    if (child.isMesh) meshes.push(child);
  });
  for (const child of meshes) {
    const sourceMaterial = Array.isArray(child.material) ? child.material : [child.material];
    const converted = sourceMaterial.map((old) => {
      if (!old) return old;
      const color = old.color?.clone?.() ?? new THREE.Color(0x8290aa);
      const peak = Math.max(color.r, color.g, color.b);
      if (peak > 0.62) color.multiplyScalar(0.62 / peak);
      const material = toon(color.getHex(), {
        side: old.side,
        transparent: old.transparent,
        opacity: old.opacity,
      });
      for (const property of [
        "map",
        "alphaMap",
        "normalMap",
        "aoMap",
        "vertexColors",
        "alphaTest",
        "depthWrite",
      ]) {
        if (old[property] !== undefined) material[property] = old[property];
      }
      material.name = old.name || "ExternalToon";
      return material;
    });
    child.material = Array.isArray(child.material) ? converted : converted[0];
    if (!child.material?.transparent) {
      const outlineMaterial = new THREE.MeshBasicMaterial({
        color: 0x000000,
        side: THREE.BackSide,
        depthWrite: false,
      });
      const shell = child.isSkinnedMesh
        ? new THREE.SkinnedMesh(child.geometry, outlineMaterial)
        : new THREE.Mesh(child.geometry, outlineMaterial);
      if (child.isSkinnedMesh) {
        shell.bind(child.skeleton, child.bindMatrix);
        shell.bindMode = child.bindMode;
      }
      shell.scale.multiplyScalar(1.018);
      child.add(shell);
    }
  }
  const wrapper = new THREE.Group();
  wrapper.add(model);
  const humanoidBones = {};
  if (vrm?.humanoid?.getNormalizedBoneNode) {
    for (const name of [
      "hips",
      "spine",
      "chest",
      "neck",
      "head",
      "leftUpperArm",
      "rightUpperArm",
      "leftLowerArm",
      "rightLowerArm",
      "leftUpperLeg",
      "rightUpperLeg",
      "leftLowerLeg",
      "rightLowerLeg",
    ]) {
      const node = vrm.humanoid.getNormalizedBoneNode(name);
      if (node) {
        humanoidBones[name] = {
          node,
          rest: node.quaternion.clone(),
        };
      }
    }
  }
  return { wrapper, model, vrm, humanoidBones };
}

function createActorModel(preset) {
  if (preset === "gojo_satoru" && externalModel) {
    const normalized = normalizeExternalModel(externalModel, externalVRM);
    const root = normalized.wrapper;
    const rig = {
      root,
      visual: root,
      hips: root,
      torso: root,
      head: root,
      limbs: {},
      hands: [],
      baseHeight: 5.5,
      pose: "idle",
      time: 0,
      external: true,
      vrm: normalized.vrm,
      humanoidBones: normalized.humanoidBones,
      model: normalized.model,
    };
    return rig;
  }
  if (preset === "gojo_satoru") return makeGojo();
  if (preset === "ryomen_sukuna") return makeSukuna();
  if (preset === "mahoraga") return makeMahoraga();
  if (preset === "merged_beast_agito") return makeAgito();
  return makeUnknown(preset);
}

function syncActors(nextState) {
  const visible = new Set(nextState.actors.map((actor) => actor.preset));
  for (const [preset, model] of actors) {
    if (!visible.has(preset)) {
      scene.remove(model.root);
      actors.delete(preset);
    }
  }
  for (const actorState of nextState.actors) {
    let model = actors.get(actorState.preset);
    if (!model) {
      model = createActorModel(actorState.preset);
      model.root.position.set(...actorState.pos);
      model.root.rotation.y = actorState.yaw;
      scene.add(model.root);
      actors.set(actorState.preset, model);
    }
  }
}

function dampAngle(current, target, lambda, dt) {
  let delta = ((target - current + Math.PI) % (Math.PI * 2)) - Math.PI;
  if (delta < -Math.PI) delta += Math.PI * 2;
  return current + delta * (1 - Math.exp(-lambda * dt));
}

function resetPoseTargets(rig) {
  if (!rig.limbs || !rig.torso) return;
  rig.torso.rotation.set(0, 0, 0);
  rig.hips.rotation.set(0, 0, 0);
  rig.limbs.leftArm.rotation.set(0, 0, -0.11);
  rig.limbs.rightArm.rotation.set(0, 0, 0.11);
  rig.limbs.leftElbow.rotation.set(0, 0, 0);
  rig.limbs.rightElbow.rotation.set(0, 0, 0);
  rig.limbs.leftLeg.rotation.set(0, 0, 0);
  rig.limbs.rightLeg.rotation.set(0, 0, 0);
  rig.limbs.leftKnee.rotation.set(0, 0, 0);
  rig.limbs.rightKnee.rotation.set(0, 0, 0);
}

function applyExternalPose(model, actorState, dt) {
  const bones = model.humanoidBones;
  if (!bones || !Object.keys(bones).length) return;
  for (const { node, rest } of Object.values(bones)) {
    node.quaternion.copy(rest);
  }
  const pose = actorState.pose || "idle";
  const breathing = Math.sin(model.time * 2.1) * 0.025;
  const setBone = (name, x = 0, y = 0, z = 0) => {
    const bone = bones[name];
    if (!bone) return;
    const offset = new THREE.Quaternion().setFromEuler(
      new THREE.Euler(x, y, z, "XYZ"),
    );
    bone.node.quaternion.multiply(offset);
  };

  setBone("spine", breathing * 0.25, 0, 0);
  setBone("chest", -0.035 + breathing, 0, 0);
  setBone("leftUpperArm", 0.04, 0, -1.16);
  setBone("rightUpperArm", 0.04, 0, 1.16);
  setBone("leftLowerArm", -0.12, 0, -0.10);
  setBone("rightLowerArm", -0.12, 0, 0.10);

  if (pose === "run") {
    const stride = Math.sin(model.time * 10.5) * 0.72;
    setBone("leftUpperLeg", stride);
    setBone("rightUpperLeg", -stride);
    setBone("leftLowerLeg", Math.max(0, -stride) * 0.55);
    setBone("rightLowerLeg", Math.max(0, stride) * 0.55);
    setBone("leftUpperArm", -stride * 0.58, 0, -1.12);
    setBone("rightUpperArm", stride * 0.58, 0, 1.12);
  } else if (pose === "windup") {
    setBone("spine", -0.50);
    setBone("chest", -0.12, 0, 0);
    setBone("leftUpperArm", 0.58, 0, -0.70);
    setBone("rightUpperArm", 0.58, 0, 0.70);
    setBone("leftLowerArm", -0.46, 0, -0.18);
    setBone("rightLowerArm", -0.46, 0, 0.18);
  } else if (pose === "dash") {
    setBone("spine", -0.43);
    setBone("leftUpperLeg", 0.68);
    setBone("rightUpperLeg", -0.58);
    setBone("leftLowerLeg", 0.26);
    setBone("rightLowerLeg", 0.48);
    setBone("leftUpperArm", -0.82, 0, -0.85);
    setBone("rightUpperArm", -0.52, 0, 0.88);
  } else if (pose.startsWith("combo")) {
    const combo = Number(pose.slice(-1));
    const swing = combo === 1 ? -1 : combo === 2 ? 1 : 0.7;
    setBone("chest", -0.12, -swing * 0.34, 0);
    setBone("rightUpperArm", swing * 1.08, 0, 0.44);
    setBone("rightLowerArm", -0.62, 0, 0.12);
    setBone("leftUpperArm", -swing * 0.34, 0, -1.02);
  } else if (pose === "jump") {
    setBone("spine", -0.20);
    setBone("leftUpperLeg", -0.44);
    setBone("rightUpperLeg", -0.26);
    setBone("leftLowerLeg", 0.84);
    setBone("rightLowerLeg", 0.70);
    setBone("leftUpperArm", -0.34, 0, -0.66);
    setBone("rightUpperArm", -0.34, 0, 0.66);
  } else if (pose === "hit") {
    setBone("spine", 0.30, 0, Math.sin(model.time * 38) * 0.055);
    setBone("leftUpperArm", 0, 0, -1.36);
    setBone("rightUpperArm", 0, 0, 1.36);
  } else if (pose === "stun") {
    setBone("chest", 0, 0, Math.sin(model.time * 12) * 0.04);
    setBone("head", 0, 0, Math.sin(model.time * 8.5) * 0.08);
    setBone("leftUpperArm", 0, 0, -1.32);
    setBone("rightUpperArm", 0, 0, 1.32);
  } else {
    setBone("leftUpperArm", Math.sin(model.time * 1.8) * 0.035, 0, -1.16);
    setBone("rightUpperArm", -Math.sin(model.time * 1.8) * 0.035, 0, 1.16);
  }
  model.model.rotation.x *= Math.exp(-8 * dt);
}

function updateActor(model, actorState, rawDt) {
  const dt = performance.now() < hitstopUntil ? 0 : Math.min(rawDt, 0.05);
  model.time += dt;
  const actorScale = THREE.MathUtils.clamp(Number(actorState.scale) || 1, 0.35, 3);
  model.root.scale.lerp(new THREE.Vector3(actorScale, actorScale, actorScale), 1 - Math.exp(-9 * dt));
  const target = new THREE.Vector3(...actorState.pos);
  model.root.position.lerp(target, 1 - Math.exp(-14 * dt));
  model.root.rotation.y = dampAngle(model.root.rotation.y, actorState.yaw, 16, dt);

  const pose = actorState.pose || "idle";
  if (model.pose !== pose) {
    if (pose === "dash" || (pose.startsWith("combo") && !model.pose.startsWith("combo"))) {
      spawnAfterimages(model, actorState);
    }
    model.pose = pose;
  }
  if (model.external) {
    applyExternalPose(model, actorState, dt);
    if (model.vrm?.update) model.vrm.update(dt);
    return;
  }
  if (!model.limbs?.leftArm || !model.torso) return;
  resetPoseTargets(model);
  const breathe = Math.sin(model.time * 2.1) * 0.025;
  model.torso.position.y = breathe;
  model.head.rotation.z = Math.sin(model.time * 1.4) * 0.018;

  if (pose === "run") {
    const stride = Math.sin(model.time * 10.5) * 0.72;
    model.limbs.leftLeg.rotation.x = stride;
    model.limbs.rightLeg.rotation.x = -stride;
    model.limbs.leftKnee.rotation.x = Math.max(0, -stride) * 0.55;
    model.limbs.rightKnee.rotation.x = Math.max(0, stride) * 0.55;
    model.limbs.leftArm.rotation.x = -stride * 0.64;
    model.limbs.rightArm.rotation.x = stride * 0.64;
  } else if (pose === "windup") {
    model.torso.rotation.x = -0.61;
    model.hips.rotation.x = 0.12;
    model.limbs.leftArm.rotation.x = 0.64;
    model.limbs.rightArm.rotation.x = 0.64;
    model.limbs.leftElbow.rotation.x = -0.54;
    model.limbs.rightElbow.rotation.x = -0.54;
  } else if (pose === "dash") {
    model.visual.rotation.x = -0.52;
    model.limbs.leftLeg.rotation.x = 0.72;
    model.limbs.rightLeg.rotation.x = -0.55;
    model.limbs.leftArm.rotation.x = -0.85;
    model.limbs.rightArm.rotation.x = -0.55;
  } else if (pose.startsWith("combo")) {
    const combo = Number(pose.slice(-1));
    const swing = combo === 1 ? -1 : combo === 2 ? 1 : 0.7;
    model.hips.rotation.y = -swing * 0.28;
    model.torso.rotation.y = -swing * 0.38;
    model.limbs.rightArm.rotation.x = swing * 1.15;
    model.limbs.rightElbow.rotation.x = -0.68;
    model.limbs.leftArm.rotation.x = -swing * 0.46;
  } else if (pose === "jump") {
    model.hips.position.y = 2.58 + Math.sin(model.time * 10) * 0.05;
    model.limbs.leftLeg.rotation.x = -0.42;
    model.limbs.rightLeg.rotation.x = -0.25;
    model.limbs.leftKnee.rotation.x = 0.85;
    model.limbs.rightKnee.rotation.x = 0.72;
    model.limbs.leftArm.rotation.z -= 0.42;
    model.limbs.rightArm.rotation.z += 0.42;
  } else if (pose === "hit") {
    model.torso.rotation.x = 0.32;
    model.torso.rotation.z = Math.sin(model.time * 38) * 0.07;
    model.limbs.leftArm.rotation.z -= 0.35;
    model.limbs.rightArm.rotation.z += 0.35;
  } else if (pose === "stun") {
    model.torso.rotation.z = Math.sin(model.time * 12) * 0.04;
    model.head.rotation.z += Math.sin(model.time * 8.5) * 0.08;
    model.limbs.leftArm.rotation.z -= 0.25;
    model.limbs.rightArm.rotation.z += 0.25;
  } else {
    model.limbs.leftArm.rotation.x = Math.sin(model.time * 1.8) * 0.035;
    model.limbs.rightArm.rotation.x = -Math.sin(model.time * 1.8) * 0.035;
  }
  if (model.wheel) {
    model.wheel.rotation.z += dt * (1.4 + (actorState.tags.some((tag) => tag.startsWith("WHEEL")) ? 1.3 : 0));
  }
  model.visual.rotation.x *= Math.exp(-8 * dt);
  model.hips.rotation.y *= Math.exp(-7 * dt);
  model.torso.rotation.y *= Math.exp(-6 * dt);
}

function spawnAfterimages(model, actorState) {
  if (afterimages.length >= 2) return;
  for (let index = 0; index < 1; index += 1) {
    const clone = model.visual.clone(true);
    clone.position.copy(model.root.position);
    clone.rotation.copy(model.root.rotation);
    clone.position.x -= Math.sin(actorState.yaw) * 0.75;
    clone.position.z -= Math.cos(actorState.yaw) * 0.75;
    clone.traverse((child) => {
      if (!child.isMesh) return;
      child.material = new THREE.MeshBasicMaterial({
        color: actorState.preset === "ryomen_sukuna" ? COLORS.red : COLORS.cyan,
        transparent: true,
        opacity: 0.12,
        depthWrite: false,
        side: THREE.DoubleSide,
      });
    });
    scene.add(clone);
    ghosts.push({ object: clone, life: 0.34 + index * 0.03, maxLife: 0.34 + index * 0.03 });
  }
}

function updateGhosts(dt) {
  for (let index = ghosts.length - 1; index >= 0; index -= 1) {
    const ghost = ghosts[index];
    ghost.life -= dt;
    ghost.object.traverse((child) => {
      if (child.isMesh) child.material.opacity = Math.max(0, ghost.life / ghost.maxLife) * 0.20;
    });
    if (ghost.life <= 0) {
      scene.remove(ghost.object);
      ghosts.splice(index, 1);
    }
  }
}

function setupLighting() {
  scene.add(new THREE.HemisphereLight(0x8ebdff, 0x07040b, 1.05));
  const moon = new THREE.DirectionalLight(0xbadaff, 3.15);
  moon.position.set(-32, 54, 22);
  scene.add(moon);
  const cyan = new THREE.PointLight(COLORS.cyan, 75, 62, 1.7);
  cyan.position.set(-18, 8, -6);
  scene.add(cyan);
  const red = new THREE.PointLight(COLORS.red, 92, 72, 1.8);
  red.position.set(18, 7, 6);
  scene.add(red);
  const gold = new THREE.PointLight(COLORS.gold, 35, 44, 2);
  gold.position.set(0, 4, -24);
  scene.add(gold);
}

function makeNeonTexture(seed, baseColor, glassColor) {
  const canvas = document.createElement("canvas");
  canvas.width = 384;
  canvas.height = 1024;
  const ctx = canvas.getContext("2d");
  ctx.fillStyle = baseColor;
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  const random = mulberry32(seed);
  const palettes = ["#67eaff", "#ff5c77", "#ffd876", "#be98ff"];
  for (let row = 0; row < 44; row += 1) {
    for (let col = 0; col < 12; col += 1) {
      const lit = random() > 0.38;
      ctx.fillStyle = lit ? palettes[Math.floor(random() * palettes.length)] : glassColor;
      ctx.globalAlpha = lit ? 0.72 + random() * 0.28 : 0.18;
      ctx.fillRect(12 + col * 30, 10 + row * 21, 17, 9);
    }
  }
  ctx.globalAlpha = 1;
  ctx.fillStyle = "rgba(255,255,255,.15)";
  ctx.fillRect(0, 8, 2, 1008);
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.anisotropy = Math.min(8, renderer.capabilities.getMaxAnisotropy());
  return texture;
}

function mulberry32(seed) {
  let value = seed >>> 0;
  return () => {
    value += 0x6D2B79F5;
    let t = value;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function buildCity(description) {
  for (const model of buildings.values()) scene.remove(model);
  buildings.clear();
  for (const item of description) {
    const [width, height, depth] = item.size;
    const facade = makeNeonTexture(item.seed, item.base_color, item.glass_color);
    const material = new THREE.MeshToonMaterial({
      color: 0x354159,
      gradientMap: gradient,
      map: facade,
      emissive: 0xffffff,
      emissiveMap: facade,
      emissiveIntensity: 0.72,
      roughness: 1,
    });
    const geometry = new THREE.BoxGeometry(width, height, depth);
    const mesh = outlinedMesh(geometry, material, { scale: 1.006 });
    mesh.position.set(0, height * 0.5, 0);
    const root = new THREE.Group();
    root.position.set(item.pos[0], 0, item.pos[2]);
    root.add(mesh);
    const roof = outlinedMesh(
      new THREE.BoxGeometry(width * 0.23, 3.4, depth * 0.23),
      toon(0x172134),
    );
    roof.position.set(0, height + 1.7, 0);
    root.add(roof);
    const antenna = new THREE.Mesh(
      new THREE.CylinderGeometry(0.05, 0.08, 10, 6),
      new THREE.MeshBasicMaterial({ color: new THREE.Color(COLORS.red).multiplyScalar(1.5) }),
    );
    antenna.position.set(0, height + 8.2, 0);
    root.add(antenna);
    root.userData = { ...item, mesh, roof, antenna, material, baseHeight: height };
    scene.add(root);
    buildings.set(item.id, root);
  }
}

function updateBuildings(description) {
  if (vectorRenderer && vectorRenderer.envEnabled) {
    // 100% real cel-shaded vector/voxel destructible skyscrapers!
    vectorRenderer.buildVectorCity(description);
    for (const root of buildings.values()) root.visible = false;
    return;
  }
  if (buildings.size === 0) buildCity(description);
  for (const item of description) {
    const root = buildings.get(item.id);
    if (!root) continue;
    root.visible = true;
    const integrity = Math.max(0.08, item.integrity);
    const targetScale = 0.10 + integrity * 0.90;
    const mesh = root.userData.mesh;
    mesh.scale.y = THREE.MathUtils.lerp(mesh.scale.y, targetScale, 0.12);
    mesh.position.y = (root.userData.baseHeight * mesh.scale.y) * 0.5;
    root.userData.mesh.material.emissiveIntensity = integrity < 0.65 ? 0.22 : 0.72;
  }
}

function buildGround() {
  const groundMaterial = toon(0x111725);
  const ground = new THREE.Mesh(new THREE.PlaneGeometry(330, 330, 1, 1), groundMaterial);
  ground.rotation.x = -Math.PI * 0.5;
  ground.position.y = -0.58;
  scene.add(ground);

  const roadMaterial = toon(0x090d16);
  for (const [x, z, w, d] of [[0, 0, 24, 330], [0, 0, 330, 24]]) {
    const road = new THREE.Mesh(new THREE.PlaneGeometry(w, d), roadMaterial);
    road.rotation.x = -Math.PI * 0.5;
    road.position.set(x, 0.012, z);
    scene.add(road);
  }
  const stripeMaterial = new THREE.MeshBasicMaterial({ color: 0xddeaff });
  for (let index = -7; index <= 7; index += 1) {
    for (const axis of ["x", "z"]) {
      const stripe = new THREE.Mesh(
        new THREE.PlaneGeometry(axis === "x" ? 5.2 : 0.65, axis === "x" ? 0.65 : 5.2),
        stripeMaterial,
      );
      stripe.rotation.x = -Math.PI * 0.5;
      if (axis === "x") stripe.position.set(index * 1.45, 0.025, 18);
      else stripe.position.set(-18, 0.025, index * 1.45);
      scene.add(stripe);
    }
  }

  const grid = new THREE.GridHelper(300, 60, 0x17253c, 0x0d1422);
  grid.position.y = 0.015;
  grid.material.transparent = true;
  grid.material.opacity = 0.15;
  scene.add(grid);

  const shrine = new THREE.Group();
  const toriiMaterial = toon(0x3b0916);
  for (const x of [-4.2, 4.2]) {
    const pillar = outlinedMesh(new THREE.BoxGeometry(0.72, 7.2, 0.72), toriiMaterial);
    pillar.position.set(x, 3.6, 0);
    shrine.add(pillar);
  }
  const top = outlinedMesh(new THREE.BoxGeometry(11.2, 0.66, 0.82), toriiMaterial);
  top.position.y = 7.05;
  shrine.add(top);
  const beam = outlinedMesh(new THREE.BoxGeometry(8.2, 0.49, 0.64), toriiMaterial);
  beam.position.y = 5.72;
  shrine.add(beam);
  shrine.position.set(0, 0, -27);
  scene.add(shrine);
}

function syncRigidBlocks(blocks) {
  const wanted = new Set(blocks.map((block) => block.id));
  for (const [id, object] of projectiles.rigidBlocks ?? []) {
    if (!wanted.has(id)) {
      scene.remove(object);
      projectiles.rigidBlocks.delete(id);
    }
  }
  if (!projectiles.rigidBlocks) projectiles.rigidBlocks = new Map();
  for (const block of blocks) {
    let mesh = projectiles.rigidBlocks.get(block.id);
    if (!mesh) {
      mesh = outlinedMesh(
        new THREE.BoxGeometry(block.size[0], block.size[1], block.size[2]),
        toon(new THREE.Color(block.color).getHex()),
        { scale: 1.025 },
      );
      scene.add(mesh);
      projectiles.rigidBlocks.set(block.id, mesh);
    }
    mesh.position.set(...block.pos);
    mesh.rotation.x += block.spin[0] * 0.016;
    mesh.rotation.y += block.spin[1] * 0.016;
    mesh.rotation.z += block.spin[2] * 0.016;
    mesh.scale.set(1, 1, 1);
  }
}

function syncProjectiles(items) {
  const wanted = new Set(items.map((item) => item.id));
  for (const [id, object] of projectiles) {
    if (id === "rigidBlocks") continue;
    if (!wanted.has(id)) {
      scene.remove(object.group);
      projectiles.delete(id);
    }
  }
  for (const item of items) {
    let object = projectiles.get(item.id);
    if (!object) {
      object = makeProjectile(item);
      projectiles.set(item.id, object);
      scene.add(object.group);
    }
    object.group.position.set(...item.pos);
    const positions = [];
    for (const point of item.trail) positions.push(new THREE.Vector3(...point));
    positions.push(new THREE.Vector3(...item.pos));
    object.trail.geometry.setFromPoints(positions);
    object.core.rotation.y += 0.22;
    object.core.rotation.x += 0.09;
  }
}

function makeProjectile(item) {
  const group = new THREE.Group();
  const color = new THREE.Color(item.color);
  const core = new THREE.Mesh(
    new THREE.IcosahedronGeometry(item.radius * 0.85, 2),
    new THREE.MeshBasicMaterial({
      color: color.clone().multiplyScalar(1.15),
      transparent: true,
      opacity: 0.95,
    }),
  );
  const shell = new THREE.Mesh(
    new THREE.SphereGeometry(item.radius * 1.25, 14, 10),
    new THREE.MeshBasicMaterial({
      color,
      transparent: true,
      opacity: 0.16,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
    }),
  );
  const halo = new THREE.Object3D();
  const light = new THREE.Object3D();
  const trail = new THREE.Line(
    new THREE.BufferGeometry(),
    new THREE.LineBasicMaterial({
      color,
      transparent: true,
      opacity: 0.34,
      blending: THREE.AdditiveBlending,
    }),
  );
  group.add(core, shell);
  scene.add(trail);
  return { group, core, shell, halo, trail, light };
}

function slashSignature(arc) {
  return `${arc.origin.map((v) => v.toFixed(1)).join(",")}|${arc.target.map((v) => v.toFixed(1)).join(",")}|${arc.combo}`;
}

function syncSlashArcs(items) {
  const now = performance.now();
  for (const item of items) {
    const key = slashSignature(item);
    if (slashEffects.has(key)) continue;
    if (slashEffects.size >= 3) {
      const oldestKey = slashEffects.keys().next().value;
      const oldest = slashEffects.get(oldestKey);
      if (oldest) scene.remove(oldest.group);
      slashEffects.delete(oldestKey);
    }
    const effect = makeSlashEffect(item);
    slashEffects.set(key, effect);
    scene.add(effect.group);
    setTimeout(() => {
      const current = slashEffects.get(key);
      if (!current) return;
      scene.remove(current.group);
      slashEffects.delete(key);
    }, Math.min(190, Math.max(110, item.duration * 1000)));
  }
  for (const [key, effect] of slashEffects) {
    effect.group.children.forEach((child) => {
      if (child.material) child.material.opacity *= 0.92;
    });
    if (now - effect.created > 420) {
      scene.remove(effect.group);
      slashEffects.delete(key);
    }
  }
}

function makeSlashEffect(item) {
  const group = new THREE.Group();
  const start = new THREE.Vector3(...item.origin);
  const end = new THREE.Vector3(...item.target);
  start.y += 2.6;
  end.y += 2.6;
  const color = new THREE.Color(item.color || "#ff2e55");
  const isGojoLimitless = color.b > color.r * 1.15;

  if (isGojoLimitless) {
    // Clean single Limitless spatial distortion ring (no bloated 5-mesh neon cloud)
    const ring = new THREE.Mesh(
      new THREE.TorusGeometry(0.95, 0.032, 6, 28),
      new THREE.MeshBasicMaterial({
        color: 0x52e8ff,
        transparent: true,
        opacity: 0.56,
        blending: THREE.AdditiveBlending,
        depthWrite: false,
      }),
    );
    ring.position.copy(end);
    ring.lookAt(start);
    group.add(ring);
    return { group, created: performance.now(), kind: "limitless" };
  }

  // Refined Sukuna Dismantle (long-range parallel triple arcs) vs Cleave (close-range spiderweb cross-grid)
  const distSq = start.distanceToSquared(end);
  const isDismantle = distSq > 64.0;
  const bladeMat = new THREE.MeshBasicMaterial({
    color: isDismantle ? 0xff3b5c : 0xff143c,
    transparent: true,
    opacity: 0.72,
    side: THREE.DoubleSide,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
  });
  const blackEdgeMat = new THREE.MeshBasicMaterial({
    color: 0x09030a,
    transparent: true,
    opacity: 0.85,
    side: THREE.DoubleSide,
    depthWrite: false,
  });
  if (isDismantle) {
    for (let i = -1; i <= 1; i += 1) {
      const slash = new THREE.Mesh(new THREE.PlaneGeometry(5.6, 0.07), bladeMat);
      slash.position.copy(end);
      slash.position.y += i * 0.45;
      slash.rotation.set(0.06, 0.18, 0.34);
      group.add(slash);
    }
  } else {
    for (const [angZ, angY, len] of [[0.58, 0.12, 3.8], [-0.58, -0.12, 3.8], [0.02, 0.25, 3.2]]) {
      const slash = new THREE.Mesh(new THREE.PlaneGeometry(len, 0.065), bladeMat);
      slash.position.copy(end);
      slash.rotation.set(0.05, angY, angZ);
      group.add(slash);
      const slit = new THREE.Mesh(new THREE.PlaneGeometry(len * 0.85, 0.022), blackEdgeMat);
      slit.position.copy(end);
      slit.rotation.set(0.05, angY, angZ);
      group.add(slit);
    }
  }
  return { group, created: performance.now(), kind: "sukuna_slash" };
}

function syncShockRings(items) {
  for (const [key, ring] of shockRings) {
    ring.life -= 0.016;
    const ratio = Math.max(0, ring.life / ring.maxLife);
    ring.mesh.scale.setScalar(1 + (1 - ratio) * 1.45);
    ring.mesh.material.opacity = ratio * 0.28;
    if (ring.life <= 0) {
      scene.remove(ring.mesh);
      shockRings.delete(key);
    }
  }
  for (const item of items) {
    if ((item.max_radius || 0) < 6.5) continue;
    const key = `${item.center.join(",")}|${item.max_radius}`;
    if (shockRings.has(key)) continue;
    if (shockRings.size >= 2) {
      const oldestKey = shockRings.keys().next().value;
      const oldest = shockRings.get(oldestKey);
      if (oldest) scene.remove(oldest.mesh);
      shockRings.delete(oldestKey);
    }
    const mesh = new THREE.Mesh(
      new THREE.RingGeometry(0.95, 1.0, 48),
      new THREE.MeshBasicMaterial({
        color: new THREE.Color(item.color),
        transparent: true,
        opacity: 0.28,
        side: THREE.DoubleSide,
        blending: THREE.AdditiveBlending,
        depthWrite: false,
      }),
    );
    mesh.rotation.x = -Math.PI * 0.5;
    mesh.position.set(item.center[0], item.center[1] + 0.08, item.center[2]);
    mesh.scale.setScalar(item.max_radius * 0.24);
    scene.add(mesh);
    shockRings.set(key, { mesh, life: Math.min(0.45, item.duration), maxLife: Math.min(0.45, item.duration), maxRadius: item.max_radius });
  }
}

function syncBlackHoles(items) {
  const wanted = new Set(items.map((item) => `${item.center.join(",")}|${item.radius}`));
  for (const [key, item] of blackHoles) {
    if (!wanted.has(key)) {
      scene.remove(item.group);
      blackHoles.delete(key);
    }
  }
  for (const field of items) {
    const key = `${field.center.join(",")}|${field.radius}`;
    if (blackHoles.has(key)) continue;
    const group = new THREE.Group();
    group.position.set(field.center[0], field.center[1] + 5.6, field.center[2]);
    const horizon = new THREE.Mesh(
      new THREE.SphereGeometry(Math.min(4.8, field.radius * 0.34), 32, 22),
      new THREE.MeshBasicMaterial({ color: 0x000000 }),
    );
    group.add(horizon);
    const disk = new THREE.Mesh(
      new THREE.TorusGeometry(field.radius * 0.43, 0.16, 8, 80),
      new THREE.MeshBasicMaterial({
        color: new THREE.Color(COLORS.violet).multiplyScalar(3),
        transparent: true,
        opacity: 0.78,
        blending: THREE.AdditiveBlending,
        depthWrite: false,
      }),
    );
    disk.rotation.x = Math.PI * 0.5;
    group.add(disk);
    for (let index = 0; index < 4; index += 1) {
      const orbit = new THREE.Mesh(
        new THREE.TorusGeometry(field.radius * (0.48 + index * 0.055), 0.035, 4, 72),
        new THREE.MeshBasicMaterial({
          color: new THREE.Color(index % 2 ? COLORS.cyan : COLORS.violet).multiplyScalar(2.2),
          transparent: true,
          opacity: 0.52 - index * 0.08,
          blending: THREE.AdditiveBlending,
          depthWrite: false,
        }),
      );
      orbit.rotation.set(Math.PI * 0.5 + index * 0.3, index * 0.54, 0);
      group.add(orbit);
    }
    scene.add(group);
    blackHoles.set(key, { group, disk });
    triggerSpeedLines(0.31);
  }
}

function makeDomain(item) {
  const group = new THREE.Group();
  group.position.set(...item.center);
  const kind = item.id;
  if (kind === "unlimited_void") {
    const horizon = new THREE.Mesh(
      new THREE.SphereGeometry(6.8, 40, 28),
      new THREE.MeshBasicMaterial({ color: 0x000000 }),
    );
    group.add(horizon);
    for (let index = 0; index < 7; index += 1) {
      const ring = new THREE.Mesh(
        new THREE.TorusGeometry(7.2 + index * 0.42, 0.045 + index * 0.006, 5, 80),
        new THREE.MeshBasicMaterial({
          color: new THREE.Color(index % 2 ? COLORS.cyan : COLORS.cyanHot).multiplyScalar(2.8),
          transparent: true,
          opacity: 0.75 - index * 0.065,
          blending: THREE.AdditiveBlending,
          depthWrite: false,
        }),
      );
      ring.rotation.set(Math.PI * 0.5 + index * 0.11, index * 0.37, index * 0.21);
      group.add(ring);
    }
    const veil = new THREE.Mesh(
      new THREE.SphereGeometry(18, 32, 18),
      new THREE.MeshBasicMaterial({
        color: 0x0c2262,
        wireframe: true,
        transparent: true,
        opacity: 0.08,
        blending: THREE.AdditiveBlending,
      }),
    );
    group.add(veil);
  } else {
    const bloodMoon = new THREE.Mesh(
      new THREE.CircleGeometry(9.5, 64),
      new THREE.MeshBasicMaterial({
        color: new THREE.Color(0xa9082b).multiplyScalar(1.55),
        transparent: true,
        opacity: 0.72,
        side: THREE.DoubleSide,
      }),
    );
    bloodMoon.position.set(0, 18, -22);
    group.add(bloodMoon);
    const shrineMaterial = new THREE.MeshBasicMaterial({ color: 0x070104 });
    for (const x of [-5, 5]) {
      const pillar = new THREE.Mesh(new THREE.BoxGeometry(0.9, 10, 0.9), shrineMaterial);
      pillar.position.set(x, 5, 1);
      group.add(pillar);
    }
    for (const [y, width] of [[9.8, 13], [7.8, 9.5], [2.3, 11]]) {
      const beam = new THREE.Mesh(new THREE.BoxGeometry(width, 0.62, 0.8), shrineMaterial);
      beam.position.set(0, y, 1);
      group.add(beam);
    }
    const floor = new THREE.Mesh(
      new THREE.RingGeometry(5, 20, 80),
      new THREE.MeshBasicMaterial({
        color: new THREE.Color(COLORS.red).multiplyScalar(1.3),
        transparent: true,
        opacity: 0.18,
        side: THREE.DoubleSide,
        blending: THREE.AdditiveBlending,
        depthWrite: false,
      }),
    );
    floor.rotation.x = -Math.PI * 0.5;
    floor.position.y = 0.12;
    group.add(floor);
    const whiteCut = new THREE.Mesh(
      new THREE.BoxGeometry(58, 0.07, 0.07),
      new THREE.MeshBasicMaterial({
        color: new THREE.Color(0xffffff).multiplyScalar(4),
        transparent: true,
        opacity: 0.42,
        blending: THREE.AdditiveBlending,
      }),
    );
    whiteCut.position.set(0, 4.2, -2);
    whiteCut.rotation.z = -0.18;
    group.add(whiteCut);
    triggerSpeedLines(0.42);
  }
  group.userData.kind = kind;
  group.userData.rings = [...group.children].filter((child) => child.geometry?.type === "TorusGeometry");
  return group;
}

function syncDomains(items) {
  const freshDomain = domainClashVfx.sync(items);
  if (freshDomain) {
    if (cameraMode === "cinematic") {
      cinematicDomainUntil = performance.now() + 3400;
    }
    triggerImpact("domain");
    if (items.length >= 2) {
      triggerSpeedLines(0.55);
    }
  }
}

let lastImpactOverlayAt = 0;
let lastSpeedLinesAt = 0;

function triggerImpact(kind) {
  const now = performance.now();
  lastImpactKind = kind;
  const blackFlash = kind === "black_flash";
  hitstopUntil = now + (blackFlash ? 110 : 70);
  cameraShake = Math.max(cameraShake, blackFlash ? 0.36 : 0.16);
  cinematicImpactUntil = now + 220;
  if (now - lastImpactOverlayAt >= 3500) {
    lastImpactOverlayAt = now;
    ui.impact.className = `impact-frame ${blackFlash ? "black-flash" : kind}`;
    ui.impact.querySelector(".impact-word").textContent = blackFlash
      ? "BLACK FLASH"
      : kind === "domain"
        ? "DOMAIN"
        : "WORLD CUT";
    void ui.impact.offsetWidth;
    ui.impact.classList.add("fire");
  }
  // V21: Single-pass MAPPA B&W Impact Frame (75-85ms) + Radial RGB Split + Zoom Blur
  impactFlashTimer = blackFlash ? 0.088 : (kind === "world" ? 0.082 : 0.055);
  chromaTimer = blackFlash ? 0.34 : (kind === "world" ? 0.30 : 0.22);
  if (blackFlash) {
    spawnBlackFlashLightning();
    triggerSpeedLines(0.24);
  }
}

function spawnBlackFlashLightning() {
  const duelists = state?.actors?.slice(0, 2) ?? [];
  if (duelists.length < 2) return;
  const start = new THREE.Vector3(...duelists[0].pos);
  const end = new THREE.Vector3(...duelists[1].pos);
  start.y += 3.2;
  end.y += 3.2;
  const points = [];
  for (let index = 0; index <= 11; index += 1) {
    const t = index / 11;
    const point = start.clone().lerp(end, t);
    if (index > 0 && index < 11) {
      point.x += (Math.random() - 0.5) * 1.9;
      point.y += (Math.random() - 0.5) * 1.6;
      point.z += (Math.random() - 0.5) * 1.4;
    }
    points.push(point);
  }
  // Authentic JJK Black Flash: jagged pitch-black void core wrapped in razor-thin crimson electricity!
  const curve = new THREE.CatmullRomCurve3(points);
  const blackCore = new THREE.Mesh(
    new THREE.TubeGeometry(curve, 28, 0.095, 5, false),
    new THREE.MeshBasicMaterial({
      color: 0x050208,
      transparent: true,
      opacity: 0.98,
      depthWrite: false,
    }),
  );
  scene.add(blackCore);
  lightning.push({ mesh: blackCore, life: 0.22 });

  const redOutline = new THREE.Mesh(
    new THREE.TubeGeometry(curve, 28, 0.145, 5, false),
    new THREE.MeshBasicMaterial({
      color: 0xff1638,
      transparent: true,
      opacity: 0.85,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
    }),
  );
  scene.add(redOutline);
  lightning.push({ mesh: redOutline, life: 0.22 });
}

function triggerSpeedLines(strength = 0.24) {
  const now = performance.now();
  if (now - lastSpeedLinesAt < 4000) return;
  lastSpeedLinesAt = now;
  ui.speedLines.style.setProperty("--strength", Math.min(0.24, strength));
  ui.speedLines.classList.remove("fire");
  void ui.speedLines.offsetWidth;
  ui.speedLines.classList.add("fire");
}

function updateLightning(dt) {
  for (let index = lightning.length - 1; index >= 0; index -= 1) {
    const item = lightning[index];
    item.life -= dt;
    item.mesh.material.opacity = Math.max(0, item.life / 0.18);
    if (item.life <= 0) {
      scene.remove(item.mesh);
      lightning.splice(index, 1);
    }
  }
}

function updateFloatingTexts(items) {
  const active = new Set(items.map((item) => `${item.text}|${Math.round(item.pos[0])}|${Math.round(item.pos[2])}`));
  for (const child of [...floatingLayer.children]) {
    const key = child.dataset.key;
    if (!active.has(key) || Number(child.dataset.until) < performance.now()) {
      child.remove();
    }
  }
  const existing = new Set([...floatingLayer.children].map((node) => node.dataset.key));
  for (const item of items) {
    const key = `${item.text}|${Math.round(item.pos[0])}|${Math.round(item.pos[2])}`;
    if (!existing.has(key)) {
      const node = document.createElement("div");
      node.className = "floating-text";
      node.textContent = item.text;
      node.style.color = item.color;
      node.dataset.key = key;
      node.dataset.until = String(performance.now() + item.remaining * 1000);
      node.dataset.world = item.pos.join(",");
      floatingLayer.append(node);
      if (/BLACK FLASH/i.test(item.text)) triggerImpact("black_flash");
    }
  }
  for (const node of floatingLayer.children) {
    const [x, y, z] = node.dataset.world.split(",").map(Number);
    const projected = new THREE.Vector3(x, y + 0.8, z).project(camera);
    const visible = projected.z < 1 && Math.abs(projected.x) < 1.25 && Math.abs(projected.y) < 1.25;
    node.style.opacity = visible ? "1" : "0";
    node.style.transform = `translate(-50%, -50%) translate(${(projected.x * 0.5 + 0.5) * innerWidth}px, ${(-projected.y * 0.5 + 0.5) * innerHeight}px)`;
  }
}

const cameraModes = [
  ["cinematic", "电影运镜"],
  ["fixed", "固定视角"],
  ["orbit", "自由环绕"],
  ["player", "玩家控制"],
];

function setCameraMode(mode) {
  const next = cameraModes.find(([key]) => key === mode);
  if (!next) return;
  if (cameraMode === "player" && next[0] !== "player" && playerActorId) {
    send({ type: "player_control", actor_id: playerActorId, active: false });
  }
  cameraMode = next[0];
  ui.cameraModeLabel.textContent = next[1];
  controls.enabled = cameraMode !== "player";
  const isFps = cameraMode === "player";
  document.body.classList.toggle("fps-mode", isFps);
  fpsHands.setVisible(isFps);
  if (fpsUi.btn) fpsUi.btn.classList.toggle("active", isFps);
  if (isFps) {
    const controlled = state?.actors?.find((a) => a.id === playerActorId)
      ?? state?.actors?.find((a) => a.preset === "gojo_satoru")
      ?? state?.actors?.[0];
    if (controlled) {
      playerActorId = controlled.id;
      fpsHands.setPreset(controlled.preset);
      renderFpsSkillbar(controlled.preset);
      const opp = state?.actors?.find((a) => a.id !== controlled.id);
      if (opp) {
        fpsYaw = Math.atan2(controlled.pos[0] - opp.pos[0], controlled.pos[2] - opp.pos[2]);
      }
      fpsPitch = -0.04;
    }
    send({ type: "player_control", actor_id: playerActorId, active: true });
    showToast("🎮 已进入第三人称人偶操控！WASD移动 · 鼠标左键/J连击 · Space冲刺 · 1-5术式 · R反转术式 · G换人 · P退出");
  } else {
    if (document.pointerLockElement === renderer.domElement) {
      document.exitPointerLock?.();
    }
  }
  if (ui.fixedCam) ui.fixedCam.classList.toggle("active", cameraMode === "fixed");
  ui.camera.classList.toggle("active", cameraMode !== "cinematic");
  // Free camera fly with Arrow keys + Q/E in orbit or fixed mode
  if (cameraMode === "orbit" || cameraMode === "fixed") {
    const flySpeed = 28.0 * dt;
    const forward = new THREE.Vector3();
    camera.getWorldDirection(forward);
    forward.y = 0;
    if (forward.lengthSq() > 1e-4) forward.normalize();
    const right = new THREE.Vector3().crossVectors(forward, new THREE.Vector3(0, 1, 0)).normalize();
    const delta = new THREE.Vector3();
    if (pressedKeys.has("arrowup")) delta.addScaledVector(forward, flySpeed);
    if (pressedKeys.has("arrowdown")) delta.addScaledVector(forward, -flySpeed);
    if (pressedKeys.has("arrowright")) delta.addScaledVector(right, flySpeed);
    if (pressedKeys.has("arrowleft")) delta.addScaledVector(right, -flySpeed);
    if (pressedKeys.has("e")) delta.y += flySpeed * 0.8;
    if (pressedKeys.has("q")) delta.y -= flySpeed * 0.8;
    if (delta.lengthSq() > 0) {
      camera.position.add(delta);
      controls.target.add(delta);
    }
    camera.position.y = Math.max(0.45, camera.position.y);
    controls.update();
    return;
  }
  const activeChant = state?.director?.chant;
  if (cameraMode === "cinematic" && activeChant && !activeChant.released) {
    const casterPos = new THREE.Vector3(...activeChant.origin);
    const targetPos = new THREE.Vector3(...activeChant.target);
    const lookDir = targetPos.clone().sub(casterPos);
    lookDir.y = 0;
    if (lookDir.lengthSq() < 0.01) lookDir.set(0, 0, -1);
    lookDir.normalize();
    const side = new THREE.Vector3(-lookDir.z, 0, lookDir.x);
    const orbitAngle = (activeChant.progress ?? 0) * 0.85;
    const heroCam = casterPos.clone()
      .addScaledVector(lookDir, 15.5 * Math.cos(orbitAngle))
      .addScaledVector(side, 11.5 * Math.sin(orbitAngle + 0.55))
      .add(new THREE.Vector3(0, -1.8, 0));
    heroCam.y = Math.max(4.5, heroCam.y);
    camera.position.lerp(heroCam, 1 - Math.exp(-6.5 * dt));
    controls.target.lerp(casterPos, 1 - Math.exp(-8.5 * dt));
    camera.lookAt(controls.target);
    controls.update();
    return;
  }
  if (cameraMode === "player") {
    const gojo = state?.actors?.find((actor) => actor.preset === "gojo_satoru");
    playerActorId = gojo?.id ?? playerActorId;
    if (playerActorId) {
      send({ type: "player_control", actor_id: playerActorId, active: true });
    }
  }
}

function cycleCameraMode() {
  const index = cameraModes.findIndex(([key]) => key === cameraMode);
  setCameraMode(cameraModes[(index + 1) % cameraModes.length][0]);
}

function sendPlayerMovement() {
  if (cameraMode !== "player") return;
  if (!playerActorId || !(["w", "a", "s", "d"].some((k) => pressedKeys.has(k)))) return;
  const now = performance.now();
  if (now - lastPlayerCommand < 45) return;
  lastPlayerCommand = now;
  const forward = (pressedKeys.has("w") ? 1 : 0) - (pressedKeys.has("s") ? 1 : 0);
  const strafe = (pressedKeys.has("d") ? 1 : 0) - (pressedKeys.has("a") ? 1 : 0);
  const nowMs = performance.now();
  const dash = pressedKeys.has(" ") && nowMs > fpsDashCooldownUntil;
  if (dash) fpsDashCooldownUntil = nowMs + 520;
  send({
    type: "player_control",
    actor_id: playerActorId,
    forward,
    strafe,
    yaw: fpsYaw,
    dash,
    active: true,
  });
}

function updateCamera(dt) {
  if (!state?.actors?.length) {
    controls.update();
    return;
  }
  if (cameraMode === "player") {
    const actor = state.actors.find((item) => item.id === playerActorId)
      ?? state.actors.find((item) => item.preset === "gojo_satoru")
      ?? state.actors[0];
    playerActorId = actor.id;
    if (fpsHands?.group) fpsHands.group.visible = false;
    const lookDir = new THREE.Vector3(
      -Math.sin(fpsYaw) * Math.cos(fpsPitch),
      Math.sin(fpsPitch),
      -Math.cos(fpsYaw) * Math.cos(fpsPitch),
    ).normalize();
    const rightVec = new THREE.Vector3().crossVectors(lookDir, new THREE.Vector3(0, 1, 0)).normalize();
    const baseY = Math.max(0, actor.pos[1] - 3.4);
    // 3rd-Person Over-the-Shoulder Action Puppet Camera (see your fighter punch & launch!)
    const targetCamPos = new THREE.Vector3(actor.pos[0], baseY + 5.2, actor.pos[2])
      .addScaledVector(lookDir, -11.5)
      .addScaledVector(rightVec, 1.85);
    targetCamPos.y = Math.max(2.2, targetCamPos.y);
    camera.position.lerp(targetCamPos, 1 - Math.exp(-14 * dt));
    const aimPoint = new THREE.Vector3(actor.pos[0], baseY + 3.0, actor.pos[2])
      .addScaledVector(lookDir, 18.0);
    camera.lookAt(aimPoint);
  } else {
    const now = performance.now();
    const domainWide = cameraMode === "cinematic" && now < cinematicDomainUntil;
    const impactClose = cameraMode === "cinematic" && now < cinematicImpactUntil;
    if (cameraShake > 0.05) {
      cinematicRig.addTrauma(Math.min(0.45, cameraShake * 0.32));
      cameraShake = 0;
    }
    // Full WASD + QE + Shift Free-Camera Flight Control whenever not in Player Control mode!
    const moveFwd = (pressedKeys.has("w") || pressedKeys.has("arrowup") ? 1 : 0)
      - (pressedKeys.has("s") || pressedKeys.has("arrowdown") ? 1 : 0);
    const moveRight = (pressedKeys.has("d") || pressedKeys.has("arrowright") ? 1 : 0)
      - (pressedKeys.has("a") || pressedKeys.has("arrowleft") ? 1 : 0);
    const moveUp = (pressedKeys.has("e") ? 1 : 0) - (pressedKeys.has("q") ? 1 : 0);
    if (moveFwd !== 0 || moveRight !== 0 || moveUp !== 0) {
      if (cameraMode === "cinematic") setCameraMode("orbit");
      manualCameraUntil = performance.now() + 8000;
      const flySpeed = (pressedKeys.has("shift") ? 95.0 : 44.0) * dt;
      const forward = new THREE.Vector3();
      camera.getWorldDirection(forward);
      forward.y = 0;
      if (forward.lengthSq() > 1e-5) forward.normalize();
      const right = new THREE.Vector3().crossVectors(forward, new THREE.Vector3(0, 1, 0)).normalize();
      const delta = new THREE.Vector3()
        .addScaledVector(forward, moveFwd * flySpeed)
        .addScaledVector(right, moveRight * flySpeed)
        .add(new THREE.Vector3(0, moveUp * flySpeed * 0.85, 0));
      camera.position.add(delta);
      controls.target.add(delta);
      controls.update();
      return;
    }
    const handled = cinematicRig.update(dt, state, {
      cameraMode,
      now,
      domainWide,
      impactClose,
    });
    if (!handled) {
      controls.update();
    }
  }
}

function updateHud(nextState) {
  const gojo = nextState.actors.find((actor) => actor.preset === "gojo_satoru");
  const sukuna = nextState.actors.find((actor) => actor.preset === "ryomen_sukuna");
  updateFighterUi(gojo, ui.gojoHealth, ui.gojoDelay, ui.gojoHp, ui.gojoTags);
  updateFighterUi(sukuna, ui.sukunaHealth, ui.sukunaDelay, ui.sukunaHp, ui.sukunaTags, true);
  currentPhase = nextState.battle_phase;
  ui.phaseValue.textContent = String(currentPhase);
  ui.phaseLabel.textContent = nextState.battle_phase_label;
  ui.phaseRail.forEach((item, index) => item.classList.toggle("active", index < currentPhase));
  if (nextState.domains.length >= 2) {
    const first = nextState.domains.find((domain) => domain.side === "A") ?? nextState.domains[0];
    const second = nextState.domains.find((domain) => domain.side === "B") ?? nextState.domains[1];
    ui.domainMeter.hidden = false;
    ui.domainMeter.style.setProperty("--clash", `${first.clash_percent}%`);
    ui.domainA.textContent = first.id === "unlimited_void" ? "VOID" : "SHRINE";
    ui.domainB.textContent = second.id === "malevolent_shrine" ? "SHRINE" : "VOID";
  } else {
    ui.domainMeter.hidden = true;
  }
  ui.slowmo.classList.toggle("active", nextState.time_scale < 0.99);
  ui.time.textContent = `${Number(nextState.time_scale).toFixed(2)}×`;
  document.body.classList.toggle("slowmo", nextState.time_scale < 0.99);
  if (nextState.message !== lastMessage) {
    lastMessage = nextState.message;
    if (/WORLD CUTTING|空间斩|世界斩/i.test(lastMessage)) {
      triggerImpact("world");
    } else if (/DOMAIN CLASH|BREAK|击碎|破防/i.test(lastMessage)) {
      triggerImpact("domain");
    }
    ui.message.textContent = lastMessage;
    ui.message.classList.add("visible");
    clearTimeout(messageTimer);
    messageTimer = setTimeout(() => ui.message.classList.remove("visible"), 3200);
  }
  if (nextState.winner) {
    ui.winner.querySelector("strong").textContent = nextState.winner;
    ui.winner.classList.add("show");
  } else {
    ui.winner.classList.remove("show");
  }
  if (nextState.impact_flash) {
    const key = `${nextState.impact_flash.kind}|${nextState.message}`;
    if (key !== lastImpactKey) {
      lastImpactKey = key;
      triggerImpact(nextState.impact_flash.kind);
    }
  }
}

function updateFighterUi(actor, bar, delay, text, tags, reverse = false) {
  if (!actor) {
    bar.style.transform = "scaleX(0)";
    delay.style.transform = "scaleX(0)";
    text.textContent = "DEFEATED";
    return;
  }
  const ratio = Math.max(0, Math.min(1, actor.hp / Math.max(1, actor.max_hp)));
  bar.style.transform = `scaleX(${ratio})`;
  delay.style.transform = `scaleX(${ratio})`;
  text.textContent = `${Math.ceil(actor.hp)} / ${Math.ceil(actor.max_hp)}`;
  tags.textContent = actor.tags.join(" · ") || (reverse ? "CURSED KING" : "INFINITY");
}

function syncRenderModeVisibility() {
  const vectorCityActive = vectorMode && vectorRenderer.hasReceivedFrame;
  const useVrmForActors = Boolean(externalModel);
  // Real 24,711-voxel destructible city ALWAYS active in vectorMode;
  // 18-joint articulated AnimeCombatRig drives martial-arts 平A, dashes & skill casting poses!
  vectorRenderer.setMode({
    envEnabled: vectorCityActive,
    actorsEnabled: false,
  });
  for (const root of buildings.values()) {
    root.visible = !vectorCityActive;
  }
  if (projectiles.rigidBlocks) {
    for (const mesh of projectiles.rigidBlocks.values()) {
      mesh.visible = true;
    }
  }
  for (const [preset, rig] of combatRigs) {
    rig.root.visible = !useVrmForActors;
  }
  for (const [preset, model] of actors) {
    model.root.visible = useVrmForActors;
  }
}

function toggleVectorMode() {
  vectorMode = !vectorMode;
  if (ui.vector) ui.vector.classList.toggle("active", vectorMode);
  if (ui.vectorModeLabel) {
    ui.vectorModeLabel.textContent = vectorMode ? "向量引擎" : "简模对照";
  }
  syncRenderModeVisibility();
  if (payload.director) {
    fxDirector.sync(payload.director);
    animeAudio.consumeCues(payload.director.audio_cues);
  }
  showToast(vectorMode ? "向量引擎：日漫赛璐珞体素 + 真实建筑破坏" : "已切换至程序化简模对照");
}

function connectWebSocket() {
  clearTimeout(reconnectTimer);
  if (socket && socket.readyState < 2) socket.close();
  ui.socketDot.classList.remove("online");
  ui.socketStatus.textContent = "连接领域规则引擎";
  const protocol = location.protocol === "https:" ? "wss" : "ws";
  socket = new WebSocket(`${protocol}://${location.host}/ws?vector=1`);
  socket.binaryType = "arraybuffer";
  socket.addEventListener("open", () => {
    ui.socketDot.classList.add("online");
    ui.socketStatus.textContent = "规则引擎在线 · 60Hz";
  });
  socket.addEventListener("message", (event) => {
    if (event.data instanceof ArrayBuffer) {
      if (vectorRenderer.applyBinaryFrame(event.data)) {
        syncRenderModeVisibility();
      }
      return;
    }
    let payload;
    try {
      payload = JSON.parse(event.data);
    } catch {
      return;
    }
    if (payload.type === "ack") {
      showToast(payload.message || "术式注入成功");
      if (payload.rule) {
        ui.ruleProvider.textContent = String(payload.provider ?? "LOCAL").toUpperCase();
        ui.ruleJson.textContent = JSON.stringify(payload.rule, null, 2);
        ui.ruleLog.classList.add("live");
        clearTimeout(ui.ruleLog._hideTimer);
        ui.ruleLog._hideTimer = setTimeout(
          () => ui.ruleLog.classList.remove("live"),
          8000,
        );
      }
      return;
    }
    if (payload.type === "error") {
      showToast(`规则拒绝：${payload.message}`);
      return;
    }
    state = payload;
    playerActorId = payload.actors.find((actor) => actor.preset === "gojo_satoru")?.id
      ?? playerActorId;
    applyState(payload);
  });
  socket.addEventListener("close", () => {
    ui.socketDot.classList.remove("online");
    ui.socketStatus.textContent = "重连领域规则引擎";
    reconnectTimer = setTimeout(connectWebSocket, 1600);
  });
  socket.addEventListener("error", () => socket.close());
}

function send(command) {
  if (!socket || socket.readyState !== WebSocket.OPEN) {
    showToast("规则引擎尚未连接");
    return false;
  }
  socket.send(JSON.stringify(command));
  return true;
}


// --- Live 100-Rule Vector Engine Telemetry HUD (bottom-left, clean & non-intrusive) ---
const vectorRuleHud = (() => {
  const box = document.createElement("div");
  box.id = "vector-rule-hud";
  box.style.cssText = [
    "position:fixed", "left:12px", "bottom:10px", "width:286px",
    "background:rgba(10,14,24,0.58)", "backdrop-filter:blur(5px)",
    "border:1px solid rgba(92,232,255,0.24)", "border-radius:8px",
    "padding:6px 9px", "color:#e2f1ff", "font:11px/1.38 ui-monospace,Consolas,monospace",
    "pointer-events:none", "z-index:25", "opacity:0.84",
  ].join(";");
  // V21: Clean Player Puppet Control toggle (zero command-console clutter on screen!)
  const puppetBtn = document.createElement("button");
  puppetBtn.id = "prompt-toggle-btn";
  puppetBtn.type = "button";
  puppetBtn.textContent = "🎮 操控人偶 [P]";
  puppetBtn.addEventListener("click", () => {
    setCameraMode(cameraMode === "player" ? "cinematic" : "player");
    puppetBtn.textContent = cameraMode === "player" ? "🎬 退出操控 [P]" : "🎮 操控人偶 [P]";
  });
  document.body.appendChild(puppetBtn);
  window.addEventListener("keydown", (ev) => {
    if (ev.target && /INPUT|TEXTAREA|SELECT/.test(ev.target.tagName)) return;
    if (ev.key === "p" || ev.key === "P") {
      setTimeout(() => {
        puppetBtn.textContent = cameraMode === "player" ? "🎬 退出操控 [P]" : "🎮 操控人偶 [P]";
      }, 0);
    } else if (ev.key === "h" || ev.key === "H") {
      document.body.classList.toggle("cinema-clean");
    } else if (ev.key === "x" || ev.key === "X") {
      window.__vectorXRay = !window.__vectorXRay;
      if (scene.fog) scene.fog.density = window.__vectorXRay ? 0.0005 : 0.0032;
      scene.background = new THREE.Color(window.__vectorXRay ? 0x02050d : 0x091122);
      showToast(window.__vectorXRay ? "⚡ 向量力场透视模式已开启 (X)" : "已切回日漫三渲二渲染 (X)");
    }
  });
  box.innerHTML = `<div class="vr-head" style="display:flex;justify-content:space-between;align-items:center;margin-bottom:4px;font-weight:700;color:#66e8ff;letter-spacing:0.3px;">
    <span>⚡ 向量规则引擎 (100 Rules)</span>
    <span class="vr-count" style="color:#ffd870;font-size:11px;">激活 0/100</span>
  </div>
  <div class="vr-list" style="display:flex;flex-direction:column;gap:2px;font-size:11px;color:#cfe4f7;">
    <div style="opacity:0.65;">等待矢量交锋触发...</div>
  </div>`;
  document.body.appendChild(box);
  let lastSig = "";
  return {
    update(vr) {
      if (!vr) return;
      const recent = Array.isArray(vr.recent) ? vr.recent.slice(-3).reverse() : [];
      const sig = `${vr.active_rules || 0}|${vr.total_triggers || 0}|${recent.map((r) => `${r.t}:${r.rule}`).join(",")}`;
      if (sig === lastSig) return;
      lastSig = sig;
      const headCount = box.querySelector(".vr-count");
      if (headCount) {
        const simdTxt = vr.last_simd_ms > 0 ? ` · SIMD ${vr.last_simd_ms.toFixed(2)}ms` : ''; headCount.textContent = `激活 ${vr.active_rules || 0}/${vr.total_rules || 100} · ${vr.total_triggers || 0}次${simdTxt}`;
      }
      const list = box.querySelector(".vr-list");
      if (list && recent.length > 0) {
        list.innerHTML = recent.map((ev) => {
          const badgeCol = ev.outcome === "cancelled" || ev.outcome === "fusion"
            ? "#d88aff"
            : ev.outcome === "collapse"
              ? "#ffb84d"
              : ev.outcome === "domain"
                ? "#ff5c8a"
                : "#5ce8ff";
          return `<div style="white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">
            <span style="color:${badgeCol};font-weight:700;">[${ev.rule}]</span> ${ev.text}
          </div>`;
        }).join("");
      }
    },
  };
})();


// --- PvE Mode Switcher + Wave Banner + Interactive 1-5 Skill Bar ---
const pveUi = (() => {
  const nav = document.querySelector(".utility-panel");
  const modeBtn = document.createElement("button");
  modeBtn.id = "pve-mode-btn";
  modeBtn.className = "utility-button";
  modeBtn.type = "button";
  modeBtn.title = "一键切换 BvB 巅峰观战 / PvE 玩家闯关";
  modeBtn.innerHTML = `<kbd>P</kbd><span id="pve-mode-label">PvE 闯关</span><b>MODE</b>`;

  const heroSelect = document.createElement("select");
  heroSelect.id = "pve-hero-select";
  heroSelect.setAttribute("aria-label", "PvE 角色选择");
  heroSelect.innerHTML = `<option value="gojo_satoru">操控：五条悟</option><option value="ryomen_sukuna">操控：两面宿傩</option>`;
  if (nav) {
    nav.prepend(heroSelect);
    nav.prepend(modeBtn);
  }

  // Compact bottom-center PvE Skill Bar (shown ONLY in PvE mode)
  const bar = document.createElement("div");
  bar.id = "pve-skill-bar";
  bar.style.cssText = [
    "position:fixed", "left:50%", "bottom:12px", "transform:translateX(-50%)",
    "display:none", "align-items:center", "gap:6px", "z-index:30",
    "background:rgba(10,14,24,0.74)", "backdrop-filter:blur(6px)",
    "border:1px solid rgba(92,232,255,0.32)", "border-radius:10px",
    "padding:6px 10px", "font:600 12px/1.2 system-ui,sans-serif", "color:#e8f6ff",
  ].join(";");
  document.body.appendChild(bar);

  // Compact PvE Wave Pill (top-center below VS, shown ONLY in PvE mode)
  const wavePill = document.createElement("div");
  wavePill.id = "pve-wave-pill";
  wavePill.style.cssText = [
    "position:fixed", "left:50%", "top:62px", "transform:translateX(-50%)",
    "display:none", "z-index:26", "pointer-events:none",
    "background:rgba(14,18,32,0.76)", "border:1px solid rgba(255,210,102,0.42)",
    "border-radius:999px", "padding:4px 14px", "color:#ffe28a",
    "font:700 12px/1.3 system-ui,sans-serif", "letter-spacing:0.4px",
  ].join(";");
  document.body.appendChild(wavePill);

  let isPveActive = false;
  let lastHero = "";

  const startOrTogglePve = (forcePve = null) => {
    const targetPve = forcePve !== null ? forcePve : !isPveActive;
    const hero = heroSelect.value || "gojo_satoru";
    send({ type: "set_game_mode", mode: targetPve ? "pve" : "bvb", hero });
    if (targetPve) {
      setCameraMode("player");
      showToast(`进入 PvE 闯关模式（${hero === "gojo_satoru" ? "五条悟" : "两面宿傩"}）· WASD移动 J/左键连招 1-5技能`);
    } else {
      setCameraMode("cinematic");
      showToast("已切回 BvB 巅峰观战模式（WASD 可自由飞行镜头）");
    }
  };

  modeBtn.addEventListener("click", () => startOrTogglePve());
  heroSelect.addEventListener("change", () => {
    if (isPveActive) startOrTogglePve(true);
  });
  window.addEventListener("keydown", (ev) => {
    if (ev.target && /INPUT|TEXTAREA|SELECT/.test(ev.target.tagName)) return;
    if (ev.key === "p" || ev.key === "P") {
      ev.preventDefault();
      startOrTogglePve();
    }
  });

  return {
    update(pve) {
      const active = Boolean(pve?.active);
      if (active !== isPveActive) {
        isPveActive = active;
        modeBtn.classList.toggle("active", active);
        const lbl = modeBtn.querySelector("#pve-mode-label");
        if (lbl) lbl.textContent = active ? "切回 BvB" : "PvE 闯关";
        bar.style.display = active ? "flex" : "none";
        wavePill.style.display = active ? "block" : "none";
        if (active && pve.player_actor_id) {
          playerActorId = pve.player_actor_id;
          if (cameraMode !== "player") setCameraMode("player");
        }
      }
      if (!active) return;
      if (pve.player_actor_id) playerActorId = pve.player_actor_id;
      wavePill.textContent = `${pve.wave_title || `WAVE ${pve.wave}/${pve.total_waves}`} · 剩余 ${pve.enemies_left} · 击杀 ${pve.kills} · 积分 ${pve.score}`;
      if (pve.hero !== lastHero && Array.isArray(pve.skills)) {
        lastHero = pve.hero;
        heroSelect.value = pve.hero;
        bar.innerHTML = `<span style="color:#7eeeff;font-size:11px;margin-right:4px;">WASD移动 · J连招 · Space瞬步</span>` +
          pve.skills.map((sk) =>
            `<button type="button" data-pve-key="${sk.key}" style="background:rgba(32,48,80,0.85);color:#fff;border:1px solid rgba(92,232,255,0.4);border-radius:6px;padding:4px 9px;cursor:pointer;font:600 11px/1.2 system-ui;">[${sk.key}] ${sk.label}</button>`
          ).join("");
        bar.querySelectorAll("[data-pve-key]").forEach((btn) => {
          btn.addEventListener("click", () => {
            send({ type: "player_control", actor_id: playerActorId, skill_key: btn.dataset.pveKey, active: true });
          });
        });
      }
    },
  };
})();

const hackathonShowcase = new HackathonShowcase({
  sendPrompt: (prompt) => send({ type: "prompt_rule", prompt }),
  onToggleXRay: (xray) => {
    if (scene.background?.setHex) scene.background.setHex(xray ? 0x02050c : 0x0b1224);
    if (scene.fog) scene.fog.density = xray ? 0.0012 : 0.0042;
    for (const [, rig] of combatRigs) {
      rig.root.traverse((child) => {
        if (child.isMesh && child.material && "wireframe" in child.material) {
          child.material.wireframe = xray;
        }
      });
    }
  },
  showToast,
});

function applyState(payload) {
  if (payload.scene_id !== currentScene) {
    currentScene = payload.scene_id;
    for (const [preset, model] of actors) {
      scene.remove(model.root);
      actors.delete(preset);
    }
    domainClashVfx.clear();
    for (const object of projectiles.values()) scene.remove(object.group);
    projectiles.clear();
    for (const object of blackHoles.values()) scene.remove(object.group);
    blackHoles.clear();
    for (const ring of shockRings.values()) scene.remove(ring.mesh);
    shockRings.clear();
    for (const effect of slashEffects.values()) scene.remove(effect.group);
    slashEffects.clear();
    floatingLayer.replaceChildren();
    cinematicImpactUntil = 0;
    cinematicDomainUntil = 0;
    manualCameraUntil = 0;
    currentPhase = 0;
    vectorRenderer.clear();
  }
  updateBuildings(payload.buildings);
  syncActors(payload);
  if (payload.vector_rules) vectorRuleHud.update(payload.vector_rules);
  hackathonShowcase.update(payload);
  if (payload.pve) pveUi.update(payload.pve);
  syncRigidBlocks(payload.rigid_blocks);
  syncProjectiles(payload.projectiles);
  syncBlackHoles(payload.black_holes);
  syncSlashArcs(payload.slash_arcs);
  syncShockRings(payload.shock_rings);
  syncDomains(payload.domains);
  syncRenderModeVisibility();
  updateFloatingTexts(payload.floating_texts);
  updateHud(payload);
  if (!firstStateReceived) {
    firstStateReceived = true;
    ui.loading.classList.add("done");
  }
}

function showToast(message) {
  ui.toast.textContent = message;
  ui.toast.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => ui.toast.classList.remove("show"), 2400);
}

function animate() {
  requestAnimationFrame(animate);
  const frameStart = performance.now();
  const dt = Math.min(0.05, clock.getDelta());
  if (state?.actors) {
    const alivePresets = new Set(state.actors.map((a) => a.preset));
    for (const [preset, rig] of combatRigs) {
      if (!alivePresets.has(preset)) {
        rig.dispose();
        combatRigs.delete(preset);
      }
    }
    const actionsMap = state.director?.actor_actions || {};
    for (const actorState of state.actors) {
      const model = actors.get(actorState.preset);
      if (model && model.root.visible) updateActor(model, actorState, dt);
      let rig = combatRigs.get(actorState.preset);
      if (!rig) {
        rig = new AnimeCombatRig(actorState.preset, scene);
        rig.root.visible = !Boolean(externalModel);
        combatRigs.set(actorState.preset, rig);
      }
      rig.root.visible = !Boolean(externalModel);
      rig.update(actorState, actionsMap[actorState.id], dt);
    }
  }
  updateCamera(dt);
  sendPlayerMovement();
  updateGhosts(dt);
  updateLightning(dt);
  fxDirector.update(dt);

  for (const [key, effect] of slashEffects) {
    effect.group.children.forEach((child) => {
      if (child.material?.transparent) child.material.opacity *= 0.92;
    });
    if (frameStart - effect.created > 450) {
      scene.remove(effect.group);
      slashEffects.delete(key);
    }
  }
  for (const [key, ring] of shockRings) {
    ring.life -= dt;
    const ratio = Math.max(0, ring.life / ring.maxLife);
    ring.mesh.scale.setScalar(0.25 + (1 - ratio) * 2.8);
    ring.mesh.material.opacity = ratio * 0.28;
    if (ring.life <= 0) {
      scene.remove(ring.mesh);
      shockRings.delete(key);
    }
  }
  domainClashVfx.update(dt);
  for (const field of blackHoles.values()) {
    field.disk.rotation.z += 0.018;
    field.group.rotation.y += 0.003;
  }

  // V21: Animate Shibuya Night Sky Dome + Single-Pass MAPPA Impact Frame & Chroma Shader
  if (animeSky?.material?.uniforms) {
    animeSky.material.uniforms.uTime.value += dt;
    const domActive = Boolean(state?.domain?.active);
    const domOwner = state?.domain?.owner_preset || "";
    const targetMix = domActive ? 0.55 : 0.0;
    animeSky.material.uniforms.uDomainMix.value += (targetMix - animeSky.material.uniforms.uDomainMix.value) * Math.min(1, dt * 4.0);
    if (domActive) {
      animeSky.material.uniforms.uDomainTint.value.setHex(domOwner === "gojo_satoru" ? 0x0b2a5c : 0x3b0812);
    }
  }
  if (cinemaPass?.uniforms) {
    if (impactFlashTimer > 0) {
      impactFlashTimer = Math.max(0, impactFlashTimer - dt);
      cinemaPass.uniforms.uImpact.value = impactFlashTimer > 0 ? 0.88 : 0.0;
    } else {
      cinemaPass.uniforms.uImpact.value = 0.0;
    }
    if (chromaTimer > 0) {
      chromaTimer = Math.max(0, chromaTimer - dt);
      const tNorm = Math.min(1, chromaTimer / 0.32);
      cinemaPass.uniforms.uChroma.value = tNorm * 0.014;
      cinemaPass.uniforms.uRadialBlur.value = tNorm * 0.022;
    } else {
      cinemaPass.uniforms.uChroma.value = 0.0;
      cinemaPass.uniforms.uRadialBlur.value = 0.0;
    }
  }

  composer.render();
  performanceProbe.renderedFrames += 1;
  performanceProbe.frameCount += 1;
  performanceProbe.lastFrameMs = performance.now() - frameStart;
  const elapsed = performance.now() - performanceProbe.windowStarted;
  if (elapsed >= 1000) {
    performanceProbe.fps = (performanceProbe.frameCount * 1000) / elapsed;
    performanceProbe.frameCount = 0;
    performanceProbe.windowStarted = performance.now();
    smoothedFps = smoothedFps * 0.68 + performanceProbe.fps * 0.32;
    ui.fps.textContent = `${Math.round(smoothedFps)} FPS`;
  }
}

function bindUi() {
  window.addEventListener("resize", () => {
    camera.aspect = innerWidth / innerHeight;
    camera.updateProjectionMatrix();
    renderer.setSize(innerWidth, innerHeight, false);
    composer.setSize(innerWidth, innerHeight);
  });
  window.addEventListener("keydown", (event) => {
    if (event.target instanceof HTMLInputElement) return;
    const key = event.key.toLowerCase();
    if (["w", "a", "s", "d", "q", "e", "arrowup", "arrowdown", "arrowleft", "arrowright"].includes(key)) {
      pressedKeys.add(key);
      event.preventDefault();
    } else if (key === "j") {
      event.preventDefault();
      send({ type: "player_attack", actor_id: playerActorId });
    } else if (key === " " || key === "shift") {
      event.preventDefault();
      const forward = (pressedKeys.has("w") ? 1 : 0) - (pressedKeys.has("s") ? 1 : 0);
      const strafe = (pressedKeys.has("d") ? 1 : 0) - (pressedKeys.has("a") ? 1 : 0);
      send({ type: "player_dash", actor_id: playerActorId, forward, strafe });
    } else if (key === "f") {
      event.preventDefault();
      setCameraMode(cameraMode === "fixed" ? "cinematic" : "fixed");
      showToast(cameraMode === "fixed" ? "已锁定固定视角 (F)" : "已切回电影运镜 (F)");
    } else if (key === "t") {
      event.preventDefault();
      send({ type: "toggle_slowmo" });
    } else if (key === "r") {
      event.preventDefault();
      send({ type: "reset" });
    } else if (key === "c") {
      event.preventDefault();
      cycleCameraMode();
    } else if (key === "v") {
      event.preventDefault();
      toggleVectorMode();
    } else if (key === "m") {
      event.preventDefault();
      const muted = animeAudio.toggleMute();
      showToast(muted ? "音效已静音 (M)" : "日漫吟唱音效已开启 (M)");
    } else if (key === "r") {
      event.preventDefault();
      if (playerActorId) {
        fpsHands.triggerGesture("sign_rct", 0.8);
        send({ type: "rct_ct_recovery", actor_id: playerActorId });
        showToast("反转术式 · 强行修复熔断术式 (R)");
      }
    } else if (key === "p") {
      event.preventDefault();
      setCameraMode(cameraMode === "player" ? "cinematic" : "player");
    } else if (key === "g" && cameraMode === "player") {
      event.preventDefault();
      const nextActor = state?.actors?.find((a) => a.id !== playerActorId && (a.preset === "gojo_satoru" || a.preset === "ryomen_sukuna"));
      if (nextActor) {
        playerActorId = nextActor.id;
        fpsHands.setPreset(nextActor.preset);
        renderFpsSkillbar(nextActor.preset);
        send({ type: "player_control", actor_id: playerActorId, active: true });
        showToast(`已切换第一视角操控：${nextActor.preset === "ryomen_sukuna" ? "两面宿傩" : "五条悟"}`);
      }
    } else if (key === "j" && cameraMode === "player") {
      event.preventDefault();
      fpsHands.triggerGesture("punch");
      if (playerActorId) send({ type: "player_attack", actor_id: playerActorId });
    } else if (["1", "2", "3", "4", "5", "6"].includes(key)) {
      event.preventDefault();
      if (cameraMode !== "player") setCameraMode("player");
      lastPlayerSkill = key;
      const curActor = state?.actors?.find((a) => a.id === playerActorId);
      const isSukuna = curActor?.preset === "ryomen_sukuna";
      const gestureMap = isSukuna
        ? { "1": ["sign_dismantle", 0.55], "2": ["sign_cleave", 0.55], "3": ["sign_fuga", 2.1], "4": ["sign_black_flash", 0.65], "5": ["sign_shrine_seal", 2.2], "6": ["sign_world_slash", 2.3] }
        : { "1": ["sign_blue", 1.8], "2": ["sign_red", 1.8], "3": ["sign_purple", 2.6], "4": ["sign_black_flash", 0.65], "5": ["sign_void_seal", 2.2], "6": ["sign_unlimited_purple", 2.6] };
      const [gName, gDur] = gestureMap[key] || ["punch", 0.4];
      fpsHands.triggerGesture(gName, gDur);
      send({
        type: "player_control",
        actor_id: playerActorId,
        skill_key: key,
        yaw: fpsYaw,
        active: true,
      });
    }
  });
  window.addEventListener("keyup", (event) => {
    pressedKeys.delete(event.key.toLowerCase());
  });
  window.addEventListener("blur", () => pressedKeys.clear());
  if (fpsUi.btn) {
    fpsUi.btn.addEventListener("click", () => {
      setCameraMode(cameraMode === "player" ? "cinematic" : "player");
    });
  }
  window.addEventListener("mousemove", (e) => {
    if (cameraMode !== "player") return;
    const locked = document.pointerLockElement === renderer.domElement;
    if (!locked && (e.buttons & 2) === 0) return;
    fpsYaw -= e.movementX * 0.0024;
    fpsPitch = Math.max(-1.05, Math.min(1.05, fpsPitch - e.movementY * 0.0022));
  });
  renderer.domElement.addEventListener("mousedown", (e) => {
    if (cameraMode === "player" && e.button === 0 && document.pointerLockElement === renderer.domElement) {
      fpsHands.triggerGesture("punch");
      if (playerActorId) send({ type: "player_attack", actor_id: playerActorId });
    }
  });
  ui.camera.addEventListener("click", cycleCameraMode);
  if (ui.vector) ui.vector.addEventListener("click", toggleVectorMode);
  if (ui.fixedCam) {
    ui.fixedCam.addEventListener("click", () => {
      setCameraMode(cameraMode === "fixed" ? "cinematic" : "fixed");
      showToast(cameraMode === "fixed" ? "已锁定固定视角 (F)" : "已切回电影运镜 (F)");
    });
  }
  let pointerDownPos = null;
  renderer.domElement.addEventListener("pointerdown", (e) => {
    if (e.button === 0) pointerDownPos = [e.clientX, e.clientY];
  });
  renderer.domElement.addEventListener("pointerup", (e) => {
    if (e.button !== 0 || !pointerDownPos) return;
    const dist = Math.hypot(e.clientX - pointerDownPos[0], e.clientY - pointerDownPos[1]);
    pointerDownPos = null;
    if (cameraMode === "player") {
      if (document.pointerLockElement !== renderer.domElement) {
        renderer.domElement.requestPointerLock?.();
      }
      if (dist < 10 && playerActorId) {
        fpsHands.triggerGesture("punch");
        send({ type: "player_attack", actor_id: playerActorId });
      }
    } else if (dist < 6 && playerActorId) {
      send({ type: "player_attack", actor_id: playerActorId });
    }
  });
  ui.slowmo.addEventListener("click", () => send({ type: "toggle_slowmo" }));
  ui.reset.addEventListener("click", () => send({ type: "reset" }));
  ui.scene.addEventListener("change", () => send({
    type: "switch_scene",
    scene_id: ui.scene.value,
  }));
  ui.prompt.addEventListener("submit", (event) => {
    event.preventDefault();
    const prompt = ui.promptInput.value.trim();
    if (!prompt) return;
    send({ type: "prompt_rule", prompt });
    ui.promptInput.value = "";
  });
  document.querySelectorAll("[data-prompt]").forEach((button) => {
    button.addEventListener("click", () => {
      send({ type: "prompt_rule", prompt: button.dataset.prompt });
    });
  });
  controls.addEventListener("start", () => {
    if (cameraMode === "cinematic") setCameraMode("orbit");
    manualCameraUntil = performance.now() + 6500;
    ui.message.classList.remove("visible");
  });

  window.addEventListener("dragenter", (event) => {
    event.preventDefault();
    dragDepth += 1;
    ui.dropVeil.classList.add("active");
  });
  window.addEventListener("dragover", (event) => event.preventDefault());
  window.addEventListener("dragleave", (event) => {
    event.preventDefault();
    dragDepth = Math.max(0, dragDepth - 1);
    if (dragDepth === 0) ui.dropVeil.classList.remove("active");
  });
  window.addEventListener("drop", async (event) => {
    event.preventDefault();
    dragDepth = 0;
    ui.dropVeil.classList.remove("active");
    const file = event.dataTransfer?.files?.[0];
    if (file) await loadExternalModel(file);
  });
}

async function loadExternalModel(file) {
  const extension = file.name.split(".").pop()?.toLowerCase();
  if (!["glb", "vrm"].includes(extension)) {
    showToast("仅支持拖入 .glb / .vrm 模型");
    return;
  }
  const url = URL.createObjectURL(file);
  try {
    const loader = new GLTFLoader();
    loader.register((parser) => new VRMLoaderPlugin(parser));
    const gltf = await loader.loadAsync(url);
    externalModel = gltf.scene;
    externalVRM = gltf.userData.vrm ?? null;
    const gojo = actors.get("gojo_satoru");
    if (gojo) {
      scene.remove(gojo.root);
      actors.delete("gojo_satoru");
    }
    showToast(
      `${file.name} 已载入 · ${externalVRM ? "VRM 骨骼运行时" : "GLB 模型"}已替换五条悟外观`,
    );
  } catch (error) {
    console.error(error);
    showToast("模型解析失败，请检查 GLB/VRM 文件");
  } finally {
    URL.revokeObjectURL(url);
  }
}

function showFatal(error) {
  console.error(error);
  ui.fatal.hidden = false;
  ui.fatal.textContent = `无法启动 WebGL 战场\n${error?.message ?? error}`;
  ui.loading.classList.add("done");
}

window.__ANIME_ARENA__ = {
  get ready() {
    return firstStateReceived && !!state;
  },
  get state() {
    return state;
  },
  get diagnostics() {
    return {
      ready: firstStateReceived,
      scene: currentScene,
      phase: currentPhase,
      fps: smoothedFps,
      qualityDowngrades: 0,
      renderedFrames: performanceProbe.renderedFrames,
      lastFrameMs: performanceProbe.lastFrameMs,
      actors: [...actors.keys()],
      buildings: buildings.size,
      projectiles: projectiles.size,
      blackHoles: blackHoles.size,
      domains: domainClashVfx.size,
      cameraMode,
      playerActorId,
      lastImpactKind,
      vectorMode,
      vectorEngine: vectorRenderer.getStats(),
      modelIO: {
        vrmLoader: "@pixiv/three-vrm@3.6.1",
        externalLoaded: Boolean(externalModel),
        isVRM: Boolean(externalVRM),
        humanoidRig: Object.keys(
          actors.get("gojo_satoru")?.humanoidBones ?? {},
        ).length > 0,
      },
      drawingBuffer: [renderer.domElement.width, renderer.domElement.height],
      pixelRatio: renderer.getPixelRatio(),
      webgl: !!renderer.getContext(),
    };
  },
  triggerImpact,
  send,
  setCameraMode,
  cycleCameraMode,
  captureDataURL() {
    composer.render();
    return renderer.domElement.toDataURL("image/png");
  },
  benchmarkRender(frames = 240) {
    const count = Math.max(30, Math.min(1200, Math.floor(frames)));
    const gl = renderer.getContext();
    composer.render();
    gl.finish();
    const costs = [];
    const started = performance.now();
    for (let index = 0; index < count; index += 1) {
      const frameStarted = performance.now();
      composer.render();
      costs.push(performance.now() - frameStarted);
    }
    const gpuWaitStarted = performance.now();
    gl.finish();
    const gpuWaitMs = performance.now() - gpuWaitStarted;
    const elapsed = performance.now() - started;
    costs.sort((a, b) => a - b);
    return {
      frames: count,
      elapsedMs: elapsed,
      fps: (count * 1000) / elapsed,
      medianMs: costs[Math.floor(costs.length * 0.5)],
      p95Ms: costs[Math.floor(costs.length * 0.95)],
      p99Ms: costs[Math.floor(costs.length * 0.99)],
      gpuWaitMs,
      qualityDowngrades: 0,
      pixelRatio: renderer.getPixelRatio(),
      drawingBuffer: [gl.drawingBufferWidth, gl.drawingBufferHeight],
    };
  },
};

try {
  setupLighting();
  buildGround();
  bindUi();
  setCameraMode("cinematic");
  connectWebSocket();
  animate();
} catch (error) {
  showFatal(error);
}
