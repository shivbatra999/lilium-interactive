import {
  ACESFilmicToneMapping,
  AmbientLight,
  AnimationClip,
  AnimationMixer,
  DirectionalLight,
  DoubleSide,
  HemisphereLight,
  LoopRepeat,
  Material,
  Mesh,
  MeshPhysicalMaterial,
  Object3D,
  PCFSoftShadowMap,
  PerspectiveCamera,
  Scene,
  SRGBColorSpace,
  WebGLRenderer,
} from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import './style.css';
import { createPhotoPetalTextures } from './photo-textures';

const required = <T extends Element>(selector: string): T => {
  const element = document.querySelector<T>(selector);
  if (!element) throw new Error(`[Floré] Missing required element: ${selector}`);
  return element;
};

const sceneHost = required<HTMLDivElement>('#flower-scene');
const breezeButton = required<HTMLButtonElement>('#breeze-button');
const motionButton = required<HTMLButtonElement>('#motion-button');
const resetViewButton = required<HTMLButtonElement>('#reset-view-button');
const photoButton = required<HTMLButtonElement>('#photo-button');
const motionLabel = required<HTMLElement>('#motion-label');
const flowerStatus = required<HTMLElement>('#flower-status');
const referenceImages = Array.from(document.querySelectorAll<HTMLImageElement>('.reference-rail img'));
const referenceButtons = Array.from(document.querySelectorAll<HTMLButtonElement>('.reference-rail button'));
const photoView = required<HTMLElement>('#photo-reference');
const photoImage = required<HTMLImageElement>('#photo-reference-image');
const photoCredit = required<HTMLAnchorElement>('#photo-credit');
const photoLabel = required<HTMLElement>('.photo-label');
if (referenceImages.length !== 3) throw new Error('[Floré] Expected three lily reference photographs.');
if (referenceButtons.length !== referenceImages.length) {
  throw new Error('[Floré] Every lily reference photograph needs a selection button.');
}

const reducedMotionQuery = window.matchMedia('(prefers-reduced-motion: reduce)');
let renderer: WebGLRenderer | null = null;
let scene: Scene | null = null;
let camera: PerspectiveCamera | null = null;
let controls: OrbitControls | null = null;
let mixer: AnimationMixer | null = null;
let resizeObserver: ResizeObserver | null = null;
let bloomGroups: Object3D[] = [];
let stemGroups: Object3D[] = [];
let isSwaying = !reducedMotionQuery.matches;
let motionOverride = false;
let breezeStartedAt = -Infinity;
let lastFrameAt = 0;
let animationFrame: number | null = null;
let selectedPhotoIndex = 0;
let isPhotoVisible = false;
let isModelReady = false;

const baseStemRotations = new Map<Object3D, number>();

const log = {
  info(message: string, details: Record<string, unknown> = {}) {
    console.info(`%c[Floré] ${message}`, 'color: #f27b93; font-weight: 600', details);
  },
  error(message: string, error: unknown) {
    console.error(`[Floré] ${message}`, error);
  },
};

async function loadImage(image: HTMLImageElement): Promise<HTMLImageElement> {
  if (!image.complete) await image.decode();
  if (!image.naturalWidth || !image.naturalHeight) {
    throw new Error(`Lily reference image failed to load: ${image.currentSrc || image.src}`);
  }
  return image;
}

function resizeScene() {
  if (!renderer || !camera) return;
  const bounds = sceneHost.getBoundingClientRect();
  if (bounds.width === 0 || bounds.height === 0) return;

  const aspect = bounds.width / bounds.height;
  const mobile = aspect < 0.72;
  camera.fov = mobile ? 43 : 37;
  if (controls) {
    const distance = mobile ? 16.8 : 11.6;
    const offset = camera.position.clone().sub(controls.target).normalize().multiplyScalar(distance);
    camera.position.copy(controls.target).add(offset);
    controls.update();
  }
  camera.aspect = aspect;
  camera.updateProjectionMatrix();
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.setSize(bounds.width, bounds.height, false);
}

function resetView() {
  if (!camera || !controls) return;
  const bounds = sceneHost.getBoundingClientRect();
  const mobile = bounds.height > 0 && bounds.width / bounds.height < 0.72;
  camera.up.set(0, 1, 0);
  camera.position.set(0, 0, mobile ? 16.8 : 11.6);
  controls.target.set(0, 0.18, 0);
  controls.update();
}

function setMotionState(shouldSway: boolean, source: string) {
  isSwaying = shouldSway;
  motionButton.setAttribute('aria-pressed', String(isSwaying));
  motionLabel.textContent = isSwaying ? 'Pause' : 'Resume';
  const icon = motionButton.querySelector<HTMLElement>('.motion-icon');
  if (icon) icon.textContent = isSwaying ? 'Ⅱ' : '▶';
  if (mixer) mixer.timeScale = isSwaying ? 1 : 0;
  flowerStatus.textContent = isSwaying ? 'The lily is swaying gently.' : 'The lily is still.';
  log.info('Motion preference changed', { swaying: isSwaying, source });
}

function applyPhotoMaterials(root: Object3D, textures: ReturnType<typeof createPhotoPetalTextures>) {
  const replacedMaterials = new Set<Material>();
  let assignedTextures = 0;

  root.traverse((object) => {
    if (!(object instanceof Mesh)) return;
    object.castShadow = true;
    object.receiveShadow = true;

    const match = /^PetalSurface_(\d{2})_(\d{2})$/.exec(object.name);
    if (!match) return;

    const bloomIndex = Number(match[1]) - 1;
    const petalIndex = Number(match[2]) - 1;
    const texture = textures[bloomIndex]?.[petalIndex];
    if (!texture) throw new Error(`No photo texture for ${object.name}.`);

    if (Array.isArray(object.material)) {
      object.material.forEach((material) => replacedMaterials.add(material));
    } else {
      replacedMaterials.add(object.material);
    }
    object.material = new MeshPhysicalMaterial({
      map: texture,
      roughness: 0.74,
      metalness: 0,
      clearcoat: 0.08,
      clearcoatRoughness: 0.82,
      sheen: 0.22,
      sheenColor: 0xffd3dc,
      sheenRoughness: 0.78,
      side: DoubleSide,
    });
    assignedTextures += 1;
  });

  if (assignedTextures !== 18) {
    throw new Error(`Expected photo textures on 18 petal meshes, found ${assignedTextures}.`);
  }
  replacedMaterials.forEach((material) => material.dispose());
}

function prepareMotion(root: Object3D, animations: AnimationClip[]) {
  const blooms: Object3D[] = [];
  const stems: Object3D[] = [];
  root.traverse((object) => {
    if (/^Bloom_\d{2}$/.test(object.name)) blooms.push(object);
    if (/^Stem_\d{2}$/.test(object.name)) stems.push(object);
  });

  if (blooms.length !== 3 || stems.length !== 1) {
    throw new Error(`Expected three bloom groups and one main stem; found ${blooms.length} and ${stems.length}.`);
  }

  bloomGroups = blooms;
  stemGroups = stems;
  baseStemRotations.clear();
  stemGroups.forEach((stem) => baseStemRotations.set(stem, stem.rotation.z));

  if (animations.length === 0) throw new Error('The flower model has no sway animation.');
  mixer = new AnimationMixer(root);
  const action = mixer.clipAction(animations[0]);
  action.setLoop(LoopRepeat, Infinity);
  action.play();
  mixer.timeScale = isSwaying ? 1 : 0;
}

function triggerBreeze() {
  breezeStartedAt = performance.now();
  flowerStatus.textContent = 'A gentle breeze moves the lily.';
}

function updateSceneControlState() {
  const disabled = !isModelReady || isPhotoVisible;
  breezeButton.disabled = disabled;
  motionButton.disabled = disabled;
  resetViewButton.disabled = disabled;
}

function startAnimation() {
  if (!isPhotoVisible && animationFrame === null) {
    animationFrame = requestAnimationFrame(animate);
  }
}

function stopAnimation() {
  if (animationFrame !== null) {
    cancelAnimationFrame(animationFrame);
    animationFrame = null;
  }
  lastFrameAt = 0;
}

function showPhotoReference(index: number) {
  const button = referenceButtons[index];
  const image = referenceImages[index];
  if (!button || !image) throw new Error(`Unknown lily reference photograph: ${index}.`);
  const source = button.dataset.source;
  const credit = button.dataset.credit;
  if (!source || !credit) throw new Error(`Lily reference photograph ${index + 1} is missing attribution.`);

  selectedPhotoIndex = index;
  photoImage.src = image.currentSrc || image.src;
  photoImage.alt = image.alt;
  photoCredit.href = source;
  photoCredit.textContent = credit;
  photoView.classList.add('is-visible');
  photoView.setAttribute('aria-hidden', 'false');
  referenceButtons.forEach((referenceButton, buttonIndex) => {
    referenceButton.setAttribute('aria-pressed', String(buttonIndex === index));
  });
  photoButton.setAttribute('aria-pressed', 'true');
  photoButton.setAttribute('aria-label', 'Return to the 3D lily model');
  photoLabel.textContent = '3D view';
  isPhotoVisible = true;
  stopAnimation();
  updateSceneControlState();
  flowerStatus.textContent = `Showing photographic reference ${index + 1} of ${referenceImages.length}.`;
}

function hidePhotoReference() {
  photoView.classList.remove('is-visible');
  photoView.setAttribute('aria-hidden', 'true');
  photoButton.setAttribute('aria-pressed', 'false');
  photoButton.setAttribute('aria-label', 'View a photographic lily reference');
  photoLabel.textContent = 'Photo';
  isPhotoVisible = false;
  startAnimation();
  updateSceneControlState();
  flowerStatus.textContent = isModelReady
    ? 'The Stargazer lily is ready.'
    : 'The 3D model is unavailable in this browser.';
}

function animate(time: number) {
  animationFrame = null;
  if (isPhotoVisible || !renderer || !scene || !camera || !controls || !mixer) return;

  const delta = lastFrameAt === 0 ? 0 : Math.min((time - lastFrameAt) / 1000, 0.05);
  lastFrameAt = time;
  mixer.update(delta);
  controls.update();

  const elapsed = time / 1000;
  const breezeAge = (time - breezeStartedAt) / 1000;
  const breeze = breezeAge >= 0 && breezeAge < 2.8
    ? Math.sin(breezeAge * Math.PI / 2.8) * 0.012
    : 0;

  for (const stem of stemGroups) {
    const baseRotation = baseStemRotations.get(stem) ?? 0;
    const sway = isSwaying ? Math.sin(elapsed * 0.31) * 0.009 : 0;
    stem.rotation.z = baseRotation + sway + breeze;
  }

  renderer.render(scene, camera);
  animationFrame = requestAnimationFrame(animate);
}

async function initialize() {
  photoButton.addEventListener('click', () => {
    if (isPhotoVisible) hidePhotoReference();
    else showPhotoReference(selectedPhotoIndex);
  });
  referenceButtons.forEach((button, index) => {
    button.addEventListener('click', () => showPhotoReference(index));
  });

  try {
    const images = await Promise.all(referenceImages.map(loadImage));
    const activeRenderer = new WebGLRenderer({
      antialias: true,
      alpha: true,
      powerPreference: 'high-performance',
    });
    renderer = activeRenderer;
    activeRenderer.outputColorSpace = SRGBColorSpace;
    activeRenderer.toneMapping = ACESFilmicToneMapping;
    activeRenderer.toneMappingExposure = 1.08;
    activeRenderer.shadowMap.enabled = true;
    activeRenderer.shadowMap.type = PCFSoftShadowMap;
    activeRenderer.domElement.setAttribute('role', 'img');
    activeRenderer.domElement.setAttribute('aria-label', 'Interactive three-dimensional Stargazer lily plant');
    sceneHost.insertBefore(activeRenderer.domElement, sceneHost.firstChild);

    const activeScene = new Scene();
    scene = activeScene;
    const activeCamera = new PerspectiveCamera(37, 1, 0.1, 80);
    camera = activeCamera;
    activeCamera.position.set(0, 0, 11.6);

    activeScene.add(new HemisphereLight(0xffe6ec, 0x18202b, 1.1));
    activeScene.add(new AmbientLight(0x8c7188, 0.24));

    const keyLight = new DirectionalLight(0xffe6dc, 2.7);
    keyLight.position.set(-3.4, 4.5, 6);
    keyLight.castShadow = true;
    keyLight.shadow.mapSize.set(2048, 2048);
    keyLight.shadow.camera.left = -6;
    keyLight.shadow.camera.right = 6;
    keyLight.shadow.camera.top = 6;
    keyLight.shadow.camera.bottom = -6;
    keyLight.shadow.bias = -0.00015;
    activeScene.add(keyLight);

    const fillLight = new DirectionalLight(0xffd5d3, 0.75);
    fillLight.position.set(3.5, 0.6, 5);
    activeScene.add(fillLight);

    const rimLight = new DirectionalLight(0xa6b9ed, 1.35);
    rimLight.position.set(3.8, 1.8, -3.2);
    activeScene.add(rimLight);

    const activeControls = new OrbitControls(activeCamera, activeRenderer.domElement);
    controls = activeControls;
    activeControls.target.set(0, 0.18, 0);
    activeControls.enableDamping = true;
    activeControls.dampingFactor = 0.06;
    activeControls.enablePan = false;
    activeControls.minDistance = 7.5;
    activeControls.maxDistance = 20;
    activeControls.minPolarAngle = Math.PI * 0.12;
    activeControls.maxPolarAngle = Math.PI * 0.88;
    activeControls.update();

    const modelUrl = new URL('models/lilium.glb', document.baseURI).href;
    const gltf = await new GLTFLoader().loadAsync(modelUrl);
    const petalTextures = createPhotoPetalTextures(
      images,
      6,
      activeRenderer.capabilities.getMaxAnisotropy(),
    );
    applyPhotoMaterials(gltf.scene, petalTextures);
    prepareMotion(gltf.scene, gltf.animations);
    activeScene.add(gltf.scene);

    activeControls.target.set(0, 0.18, 0);
    activeControls.update();
    resizeObserver = new ResizeObserver(resizeScene);
    resizeObserver.observe(sceneHost);
    resizeScene();
    resetView();

    breezeButton.addEventListener('click', triggerBreeze);
    resetViewButton.addEventListener('click', resetView);
    motionButton.addEventListener('click', () => {
      motionOverride = true;
      setMotionState(!isSwaying, 'motion control');
    });
    reducedMotionQuery.addEventListener('change', (event) => {
      if (!motionOverride) setMotionState(!event.matches, 'system preference');
    });
    activeRenderer.domElement.addEventListener('webglcontextlost', (event) => {
      event.preventDefault();
      flowerStatus.textContent = 'The 3D view paused because WebGL lost its context.';
      log.error('WebGL context lost', event);
    });
    window.addEventListener('error', (event) => log.error('Browser error', event.error ?? event.message));
    window.addEventListener('unhandledrejection', (event) => log.error('Unhandled promise rejection', event.reason));

    motionButton.setAttribute('aria-pressed', String(isSwaying));
    motionLabel.textContent = isSwaying ? 'Pause' : 'Resume';
    const icon = motionButton.querySelector<HTMLElement>('.motion-icon');
    if (icon) icon.textContent = isSwaying ? 'Ⅱ' : '▶';
    isModelReady = true;
    updateSceneControlState();
    if (!isPhotoVisible) flowerStatus.textContent = 'The Stargazer lily is ready.';
    log.info('Python-generated glTF flower loaded', {
      blooms: bloomGroups.length,
      tepals: bloomGroups.length * 6,
      referencePhotographs: images.length,
      texturePhotographs: 2,
      animations: gltf.animations.map((animation) => animation.name),
    });
    startAnimation();
  } catch (error) {
    log.error('Flower initialization failed', error);
    flowerStatus.textContent = 'The 3D flower could not load. Check the browser console for details.';
    updateSceneControlState();
    const fallback = document.querySelector<HTMLElement>('#render-fallback');
    if (fallback) fallback.hidden = false;
    showPhotoReference(0);
  }
}

void initialize();
