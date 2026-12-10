import {
  ACESFilmicToneMapping,
  AmbientLight,
  AnimationClip,
  AnimationMixer,
  Box3,
  Color,
  DirectionalLight,
  Float32BufferAttribute,
  Group,
  LoopRepeat,
  Material,
  Mesh,
  MeshPhongMaterial,
  MeshStandardMaterial,
  Object3D,
  PCFSoftShadowMap,
  PerspectiveCamera,
  Scene,
  SRGBColorSpace,
  Texture,
  Vector2,
  Vector3,
  WebGLRenderer,
} from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { TessellateModifier } from 'three/addons/modifiers/TessellateModifier.js';
import { SVGRenderer } from 'three/addons/renderers/SVGRenderer.js';
import './style.css';

const required = <T extends Element>(selector: string): T => {
  const element = document.querySelector<T>(selector);
  if (!element) throw new Error(`[Lilith] Missing required element: ${selector}`);
  return element;
};

const sceneHost = required<HTMLDivElement>('#flower-scene');
const flowerStatus = required<HTMLElement>('#flower-status');
const fallback = required<HTMLElement>('#render-fallback');
const fallbackMessage = required<HTMLElement>('#fallback-message');
const reducedMotionQuery = window.matchMedia('(prefers-reduced-motion: reduce)');

let renderer: WebGLRenderer | SVGRenderer | null = null;
let scene: Scene | null = null;
let camera: PerspectiveCamera | null = null;
let controls: OrbitControls | null = null;
let mixer: AnimationMixer | null = null;
let plantPivot: Group | null = null;
let resizeObserver: ResizeObserver | null = null;
let animationFrame: number | null = null;
let lastFrameAt = 0;
let lastSvgRenderAt = 0;
let isSwaying = !reducedMotionQuery.matches;

type SpringState = { position: number; velocity: number };

const swayX: SpringState = { position: 0, velocity: 0 };
const swayZ: SpringState = { position: 0, velocity: 0 };

const log = {
  info(message: string, details: Record<string, unknown> = {}) {
    console.info(`[Lilith] ${message}`, details);
  },
  error(message: string, error: unknown) {
    console.error(`[Lilith] ${message}`, error);
  },
};

function srgbToLinear(channel: number): number {
  return channel <= 0.04045 ? channel / 12.92 : ((channel + 0.055) / 1.055) ** 2.4;
}

function bakeTextureToVertexColors(geometry: Mesh['geometry'], texture: Texture): boolean {
  const uv = geometry.getAttribute('uv');
  if (!uv) throw new Error('The lily texture has no UV coordinates for SVG rendering.');

  const image = texture.image as CanvasImageSource & {
    width: number;
    height: number;
    naturalWidth?: number;
    naturalHeight?: number;
  };
  const width = image.naturalWidth || image.width;
  const height = image.naturalHeight || image.height;
  if (width <= 0 || height <= 0) throw new Error('The lily texture image has invalid dimensions.');

  const canvas = document.createElement('canvas');
  canvas.width = width;
  canvas.height = height;
  const context = canvas.getContext('2d');
  if (!context) throw new Error('Canvas 2D support is required to render the lily texture.');
  context.drawImage(image, 0, 0, width, height);
  const { data } = context.getImageData(0, 0, width, height);
  const colors = new Float32Array(uv.count * 3);
  texture.updateMatrix();

  for (let index = 0; index < uv.count; index += 1) {
    const mappedUv = texture.transformUv(new Vector2(uv.getX(index), uv.getY(index)));
    const x = Math.min(width - 1, Math.max(0, Math.floor(mappedUv.x * width)));
    const y = Math.min(height - 1, Math.max(0, Math.floor(mappedUv.y * height)));
    const pixel = (y * width + x) * 4;
    colors[index * 3] = srgbToLinear(data[pixel] / 255);
    colors[index * 3 + 1] = srgbToLinear(data[pixel + 1] / 255);
    colors[index * 3 + 2] = srgbToLinear(data[pixel + 2] / 255);
  }

  geometry.setAttribute('color', new Float32BufferAttribute(colors, 3));
  return true;
}

function prepareSvgMaterials(root: Object3D) {
  const replacedMaterials = new Set<Material>();
  const tessellator = new TessellateModifier(0.035, 2);
  root.traverse((object) => {
    if (!(object instanceof Mesh)) return;
    object.castShadow = true;
    object.receiveShadow = true;

    const tessellatedGeometry = tessellator.modify(object.geometry);
    tessellatedGeometry.computeVertexNormals();
    object.geometry.dispose();
    object.geometry = tessellatedGeometry;
    const materials = Array.isArray(object.material) ? object.material : [object.material];
    const compatible = materials.map((material) => {
      replacedMaterials.add(material);
      const standard = material instanceof MeshStandardMaterial ? material : null;
      const hasTexture = Boolean(standard?.map);
      if (standard?.map) bakeTextureToVertexColors(object.geometry, standard.map);

      return new MeshPhongMaterial({
        color: standard?.color ?? 0xffffff,
        specular: standard?.metalness && standard.metalness > 0.35 ? 0x74616a : 0x3c2930,
        shininess: standard?.roughness ? Math.max(8, (1 - standard.roughness) * 72) : 18,
        vertexColors: hasTexture,
        side: material.side,
      });
    });

    object.material = Array.isArray(object.material) ? compatible : compatible[0];
  });
  replacedMaterials.forEach((material) => material.dispose());
}

function preparePlant(root: Object3D, animations: AnimationClip[]): Group {
  root.updateMatrixWorld(true);
  const initialBounds = new Box3().setFromObject(root);
  const initialHeight = initialBounds.getSize(new Vector3()).y;
  if (!Number.isFinite(initialHeight) || initialHeight <= 0) {
    throw new Error('The lily model has invalid dimensions.');
  }

  root.scale.multiplyScalar(6.4 / initialHeight);
  root.updateMatrixWorld(true);
  const bounds = new Box3().setFromObject(root);
  const size = bounds.getSize(new Vector3());
  root.position.x -= (bounds.min.x + bounds.max.x) / 2;
  root.position.y -= bounds.min.y;
  root.position.z -= (bounds.min.z + bounds.max.z) / 2;

  const pivot = new Group();
  pivot.add(root);
  pivot.position.y = -size.y / 2;

  root.traverse((object) => {
    if (object instanceof Mesh) {
      object.castShadow = true;
      object.receiveShadow = true;
    }
  });

  if (animations.length > 0) {
    mixer = new AnimationMixer(root);
    const action = mixer.clipAction(animations[0]);
    action.setLoop(LoopRepeat, Infinity);
    action.play();
    mixer.timeScale = isSwaying ? 1 : 0;
  }
  return pivot;
}

function updateSpring(state: SpringState, target: number, delta: number): number {
  const stiffness = 12.25;
  const damping = 7;
  const acceleration = (target - state.position) * stiffness - state.velocity * damping;
  state.velocity += acceleration * delta;
  state.position += state.velocity * delta;
  return state.position;
}

function resizeScene() {
  if (!renderer || !camera) return;
  const bounds = sceneHost.getBoundingClientRect();
  if (bounds.width === 0 || bounds.height === 0) return;

  const aspect = bounds.width / bounds.height;
  const mobile = aspect < 0.72;
  camera.fov = mobile ? 44 : 39;
  if (controls) {
    const distance = mobile ? 12.8 : 11.8;
    const offset = camera.position.clone().sub(controls.target).normalize().multiplyScalar(distance);
    camera.position.copy(controls.target).add(offset);
    controls.update();
  }
  camera.aspect = aspect;
  camera.updateProjectionMatrix();
  if (renderer instanceof WebGLRenderer) {
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  }
  renderer.setSize(bounds.width, bounds.height, false);
}

function animate(time: number) {
  animationFrame = null;
  if (!renderer || !scene || !camera || !controls || !plantPivot) return;

  const delta = lastFrameAt === 0 ? 0 : Math.min((time - lastFrameAt) / 1000, 0.05);
  lastFrameAt = time;
  mixer?.update(delta);
  controls.update();

  const elapsed = time / 1000;
  const targetX = isSwaying
    ? Math.sin(elapsed * 0.47 + 0.9) * 0.012 + Math.sin(elapsed * 0.91) * 0.004
    : 0;
  const targetZ = isSwaying
    ? Math.sin(elapsed * 0.38) * 0.024 + Math.sin(elapsed * 0.74 + 1.6) * 0.009
    : 0;
  plantPivot.rotation.x = updateSpring(swayX, targetX, delta);
  plantPivot.rotation.z = updateSpring(swayZ, targetZ, delta);
  if (renderer instanceof SVGRenderer && time - lastSvgRenderAt < 50) {
    animationFrame = requestAnimationFrame(animate);
    return;
  }
  if (renderer instanceof SVGRenderer) lastSvgRenderAt = time;
  renderer.render(scene, camera);
  animationFrame = requestAnimationFrame(animate);
}

function startAnimation() {
  if (animationFrame === null) animationFrame = requestAnimationFrame(animate);
}

async function initialize() {
  try {
    let activeRenderer: WebGLRenderer | SVGRenderer;
    try {
      activeRenderer = new WebGLRenderer({
        antialias: true,
        alpha: true,
        powerPreference: 'high-performance',
      });
      activeRenderer.setClearColor(0x000000, 0);
    } catch (error) {
      log.info('WebGL unavailable; using the SVG 3D renderer', {
        reason: error instanceof Error ? error.message : String(error),
      });
      activeRenderer = new SVGRenderer();
      activeRenderer.setPrecision(2);
      activeRenderer.setClearColor(new Color(0x07090a), 0);
    }

    renderer = activeRenderer;
    activeRenderer.outputColorSpace = SRGBColorSpace;
    if (activeRenderer instanceof WebGLRenderer) {
      activeRenderer.toneMapping = ACESFilmicToneMapping;
      activeRenderer.toneMappingExposure = 1.08;
      activeRenderer.shadowMap.enabled = true;
      activeRenderer.shadowMap.type = PCFSoftShadowMap;
    }
    activeRenderer.domElement.setAttribute('role', 'img');
    activeRenderer.domElement.setAttribute('aria-label', 'Interactive three-dimensional Stargazer lily');
    sceneHost.insertBefore(activeRenderer.domElement, sceneHost.firstChild);

    const activeScene = new Scene();
    scene = activeScene;
    const activeCamera = new PerspectiveCamera(39, 1, 0.1, 80);
    camera = activeCamera;
    activeCamera.position.set(0, 0, 11.8);

    activeScene.add(new AmbientLight(0xffe6ec, 1.2));

    const keyLight = new DirectionalLight(0xffe6dc, 2.5);
    keyLight.position.set(-3.4, 4.5, 6);
    keyLight.castShadow = true;
    keyLight.shadow.mapSize.set(2048, 2048);
    keyLight.shadow.camera.left = -6;
    keyLight.shadow.camera.right = 6;
    keyLight.shadow.camera.top = 6;
    keyLight.shadow.camera.bottom = -6;
    keyLight.shadow.bias = -0.00015;
    activeScene.add(keyLight);

    const fillLight = new DirectionalLight(0xffd5d3, 0.8);
    fillLight.position.set(3.5, 0.6, 5);
    activeScene.add(fillLight);

    const rimLight = new DirectionalLight(0xa6b9ed, 1.35);
    rimLight.position.set(3.8, 1.8, -3.2);
    activeScene.add(rimLight);

    const controlsElement = activeRenderer instanceof SVGRenderer ? sceneHost : activeRenderer.domElement;
    const activeControls = new OrbitControls(activeCamera, controlsElement);
    controls = activeControls;
    activeControls.target.set(0, 0, 0);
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
    if (activeRenderer instanceof SVGRenderer) prepareSvgMaterials(gltf.scene);
    plantPivot = preparePlant(gltf.scene, gltf.animations);
    activeScene.add(plantPivot);

    resizeObserver = new ResizeObserver(resizeScene);
    resizeObserver.observe(sceneHost);
    resizeScene();

    reducedMotionQuery.addEventListener('change', (event) => {
      isSwaying = !event.matches;
      if (mixer) mixer.timeScale = isSwaying ? 1 : 0;
      if (!isSwaying && plantPivot) {
        swayX.position = 0;
        swayX.velocity = 0;
        swayZ.position = 0;
        swayZ.velocity = 0;
        plantPivot.rotation.set(0, 0, 0);
      }
    });
    if (activeRenderer instanceof WebGLRenderer) {
      activeRenderer.domElement.addEventListener('webglcontextlost', (event) => {
        event.preventDefault();
        flowerStatus.textContent = 'The 3D lily paused because WebGL lost its context.';
        log.error('WebGL context lost', event);
      });
    }

    window.addEventListener('error', (event) => log.error('Browser error', event.error ?? event.message));
    window.addEventListener('unhandledrejection', (event) => log.error('Unhandled promise rejection', event.reason));
    flowerStatus.textContent = 'The 3D lily is ready. Drag to orbit and scroll to zoom.';
    log.info('Realistic CC0 lily model loaded', {
      renderer: activeRenderer instanceof SVGRenderer ? 'SVG' : 'WebGL',
      animations: gltf.animations.map((animation) => animation.name),
    });
    startAnimation();
  } catch (error) {
    log.error('Lily initialization failed', error);
    flowerStatus.textContent = 'The 3D lily could not load.';
    fallbackMessage.textContent = 'The lily could not be loaded.';
    fallback.hidden = false;
  }
}

void initialize();
