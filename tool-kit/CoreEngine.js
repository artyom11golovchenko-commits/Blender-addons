/**
 * Procedural Asset & Texture Studio
 * CoreEngine.js — deterministic scene core, studio rig, asset lifecycle and GLB export.
 *
 * Three.js is supplied by the import map in index.html.
 */

import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { GLTFExporter } from 'three/addons/exporters/GLTFExporter.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';

/* -------------------------------------------------------------------------- */
/*  Deterministic randomness                                                   */
/* -------------------------------------------------------------------------- */

/**
 * Mulberry32 is a tiny, fast, deterministic PRNG. Producing the same sequence
 * for the same uint32 seed is the backbone of the studio's reproducibility.
 */
export class Mulberry32 {
  constructor(seed = 1) {
    this.seed = seed >>> 0;
    this._initialSeed = this.seed;
  }

  /** @returns {number} uint32 */
  nextUint32() {
    let t = (this.seed = (this.seed + 0x6d2b79f5) >>> 0);
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return (t ^ (t >>> 14)) >>> 0;
  }

  /** Float in [0, 1). */
  next() {
    return this.nextUint32() / 4294967296;
  }

  /** Float in [min, max). */
  range(min, max) {
    return min + (max - min) * this.next();
  }

  /** Integer in [min, max]. */
  int(min, max) {
    return Math.floor(this.range(min, max + 1));
  }

  /** True with the given probability. */
  chance(probability = 0.5) {
    return this.next() < probability;
  }

  pick(values) {
    if (!values.length) return undefined;
    return values[Math.floor(this.next() * values.length)];
  }

  /** Approximate gaussian distribution, mean 0, sigma 1. */
  gaussian() {
    let u = 0;
    let v = 0;
    while (u === 0) u = this.next();
    while (v === 0) v = this.next();
    return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * v);
  }

  /** A child stream. Deterministic, independent from this stream's future. */
  fork() {
    return new Mulberry32(this.nextUint32());
  }

  /** Drop-in Math.random replacement bounded to this instance. */
  random = () => this.next();

  reset(seed = this._initialSeed) {
    this.seed = seed >>> 0;
    this._initialSeed = this.seed;
    return this;
  }
}

/** Alias used by generators that prefer the domain-specific name. */
export class SeededRandom extends Mulberry32 {}

/**
 * Converts any seed-like value into a stable uint32.
 * Strings are hashed with FNV-1a; numbers are folded to uint32.
 */
export function hashSeed(value = 1) {
  if (typeof value === 'number' && Number.isFinite(value)) {
    let n = Math.trunc(value);
    n = (n ^ 0x9e3779b9) >>> 0;
    n = Math.imul(n ^ (n >>> 16), 0x21f0aaad);
    n = Math.imul(n ^ (n >>> 15), 0x735a2d97);
    return (n ^ (n >>> 15)) >>> 0;
  }

  const text = String(value ?? 'procedural');
  let hash = 0x811c9dc5;
  for (let i = 0; i < text.length; i++) {
    hash ^= text.charCodeAt(i);
    hash = Math.imul(hash, 0x01000193);
  }
  hash ^= hash >>> 16;
  hash = Math.imul(hash, 0x85ebca6b);
  hash ^= hash >>> 13;
  return hash >>> 0;
}

/* -------------------------------------------------------------------------- */
/*  Disposal helpers                                                           */
/* -------------------------------------------------------------------------- */

const MATERIAL_TEXTURE_KEYS = [
  'map',
  'lightMap',
  'aoMap',
  'emissiveMap',
  'bumpMap',
  'normalMap',
  'displacementMap',
  'roughnessMap',
  'metalnessMap',
  'alphaMap',
  'envMap',
  'clearcoatMap',
  'clearcoatNormalMap',
  'clearcoatRoughnessMap',
  'iridescenceMap',
  'iridescenceThicknessMap',
  'sheenColorMap',
  'sheenRoughnessMap',
  'specularMap',
  'specularColorMap',
  'transmissionMap',
  'thicknessMap',
  'anisotropyMap',
];

function disposeMaterial(material, seenTextures) {
  if (!material) return;

  for (const key of MATERIAL_TEXTURE_KEYS) {
    const texture = material[key];
    if (texture?.isTexture && !seenTextures.has(texture)) {
      seenTextures.add(texture);
      texture.dispose();
    }
  }

  // Materials with custom user texture keys still get their textures removed.
  for (const key of Object.keys(material)) {
    const value = material[key];
    if (value?.isTexture && key !== 'envMap' && !seenTextures.has(value)) {
      seenTextures.add(value);
      value.dispose();
    }
  }

  material.dispose();
}

/**
 * Recursively dispose geometries, materials and textures owned by a subtree.
 * Shared resources are only disposed once per call.
 */
export function disposeObject3D(root, { disposeTextures = true } = {}) {
  if (!root) return;

  const seenGeometries = new Set();
  const seenMaterials = new Set();
  const seenTextures = new Set();

  root.traverse((child) => {
    if (child.geometry && !seenGeometries.has(child.geometry)) {
      seenGeometries.add(child.geometry);
      child.geometry.dispose();
    }

    if (child.material) {
      const materials = Array.isArray(child.material) ? child.material : [child.material];
      for (const material of materials) {
        if (!material || seenMaterials.has(material)) continue;
        seenMaterials.add(material);
        if (disposeTextures) {
          disposeMaterial(material, seenTextures);
        } else {
          material.dispose();
        }
      }
    }

    if (typeof child.userData?.dispose === 'function') {
      try {
        child.userData.dispose();
      } catch (error) {
        console.warn('CoreEngine: userData.dispose failed', error);
      }
    }
  });

  root.removeFromParent();
  root.clear?.();
}

/* -------------------------------------------------------------------------- */
/*  Small GLB helpers                                                          */
/* -------------------------------------------------------------------------- */

function sanitizeFilename(input, fallback = 'procedural-asset') {
  const value = String(input || fallback)
    .trim()
    .replace(/[\\/:*?"<>|]+/g, '-')
    .replace(/\s+/g, '-')
    .replace(/-+/g, '-')
    .replace(/^-|-$/g, '');

  const base = value || fallback;
  return base.toLowerCase().endsWith('.glb') ? base : `${base}.glb`;
}

function downloadBlob(blob, filename) {
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement('a');
  anchor.href = url;
  anchor.download = sanitizeFilename(filename);
  anchor.rel = 'noopener';
  anchor.style.display = 'none';
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  // Safari needs the URL alive for a beat after click().
  window.setTimeout(() => URL.revokeObjectURL(url), 4000);
}

function readGlbJson(arrayBuffer) {
  try {
    const view = new DataView(arrayBuffer);
    if (view.byteLength < 20) return null;
    if (view.getUint32(0, true) !== 0x46546c67) return null; // glTF
    if (view.getUint32(4, true) !== 2) return null;
    const jsonLength = view.getUint32(12, true);
    if (jsonLength <= 0 || 20 + jsonLength > view.byteLength) return null;
    const bytes = new Uint8Array(arrayBuffer, 20, jsonLength);
    const text = new TextDecoder().decode(bytes).replace(/\u0000+$/g, '');
    return JSON.parse(text);
  } catch (error) {
    console.warn('CoreEngine: unable to inspect exported GLB JSON', error);
    return null;
  }
}

function collectExportStats(arrayBuffer, gltfJson) {
  const images = gltfJson?.images ?? [];
  const embeddedImages = images.filter((image) => image.bufferView !== undefined).length;
  const externalImages = images.length - embeddedImages;
  const textureCount = gltfJson?.textures?.length ?? 0;
  const meshCount = gltfJson?.meshes?.length ?? 0;
  const materialCount = gltfJson?.materials?.length ?? 0;
  const accessorCount = gltfJson?.accessors?.length ?? 0;

  return {
    bytes: arrayBuffer.byteLength,
    kilobytes: arrayBuffer.byteLength / 1024,
    megabytes: arrayBuffer.byteLength / (1024 * 1024),
    images: images.length,
    embeddedImages,
    externalImages,
    textures: textureCount,
    materials: materialCount,
    meshes: meshCount,
    accessors: accessorCount,
    allImagesEmbedded: externalImages === 0,
  };
}

/* -------------------------------------------------------------------------- */
/*  CoreEngine                                                                 */
/* -------------------------------------------------------------------------- */

export class CoreEngine extends EventTarget {
  /**
   * @param {HTMLElement} container Viewport element containing the canvas host.
   * @param {{seed?: number|string, exposure?: number, environmentIntensity?: number}} options
   */
  constructor(container, options = {}) {
    super();

    if (!(container instanceof HTMLElement)) {
      throw new TypeError('CoreEngine: a viewport HTMLElement is required.');
    }

    this.container = container;
    this.canvasHost =
      container.querySelector('[data-canvas-host]') ??
      container.querySelector('.canvas-host') ??
      container;

    this.seed = hashSeed(options.seed ?? 814731);
    this.random = new Mulberry32(this.seed);
    this.exposure = options.exposure ?? 1.08;
    this.environmentIntensity = options.environmentIntensity ?? 0.72;

    this.asset = null;
    this.assetRoot = new THREE.Group();
    this.assetRoot.name = 'ProceduralAsset';

    this._disposed = false;
    this._disposers = [];
    this._clock = new THREE.Clock();
    this._cameraGoal = null;
    this._cameraTargetGoal = null;
    this._cameraGoalEpsilon = 0.0015;
    this._dustDrift = [];
    this._lastFrameTime = 0;
    this._stats = this._emptyStats();

    this._initRenderer();
    this._initScene();
    this._initStudio();
    this._initControls();
    this._initResizeHandling();
    this._initAnimation();

    this.scene.add(this.assetRoot);

    this.dispatchEvent(
      new CustomEvent('ready', {
        detail: {
          seed: this.seed,
          revision: THREE.REVISION,
          renderer: this.renderer.getContext()?.getParameter?.(this.renderer.getContext().VERSION),
        },
      }),
    );
  }

  /* ---------------------------------------------------------------------- */
  /*  Initialisation                                                        */
  /* ---------------------------------------------------------------------- */

  _initRenderer() {
    try {
      this.renderer = new THREE.WebGLRenderer({
        antialias: true,
        alpha: false,
        powerPreference: 'high-performance',
        stencil: false,
      });
    } catch (error) {
      throw new Error(
        `WebGL инициализация не удалась. Проверьте аппаратное ускорение браузера. ${error?.message ?? ''}`,
      );
    }

    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    this.renderer.setClearColor(0x05070a, 1);
    this.renderer.outputColorSpace = THREE.SRGBColorSpace;
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
    this.renderer.toneMappingExposure = this.exposure;
    this.renderer.shadowMap.enabled = true;
    this.renderer.shadowMap.type = THREE.PCFSoftShadowMap;

    this.renderer.domElement.className = 'studio-canvas';
    this.renderer.domElement.setAttribute('aria-hidden', 'true');
    this.canvasHost.appendChild(this.renderer.domElement);
  }

  _initScene() {
    this.scene = new THREE.Scene();
    this.scene.background = new THREE.Color(0x05070a);
    this.scene.fog = new THREE.FogExp2(0x05070a, 0.018);

    this.camera = new THREE.PerspectiveCamera(35, 1, 0.08, 90);
    this.camera.position.set(4.4, 3.35, 6.2);

    // A soft studio environment built from Three's procedural room. It gives
    // metals something meaningful to reflect without fetching an HDR file.
    const pmrem = new THREE.PMREMGenerator(this.renderer);
    const room = new RoomEnvironment();
    this.envRenderTarget = pmrem.fromScene(room, 0.035);
    this.scene.environment = this.envRenderTarget.texture;
    this.scene.environmentIntensity = this.environmentIntensity;

    room.traverse((child) => {
      child.geometry?.dispose?.();
      if (child.material) {
        const materials = Array.isArray(child.material) ? child.material : [child.material];
        materials.forEach((material) => material.dispose?.());
      }
    });
    room.clear?.();
    pmrem.dispose();

    // A large, shader-driven cyclorama. It stays out of the exported asset and
    // gives the viewport a proper photographic falloff.
    const backdropGeometry = new THREE.SphereGeometry(32, 48, 24);
    const backdropMaterial = new THREE.ShaderMaterial({
      side: THREE.BackSide,
      depthWrite: false,
      fog: false,
      toneMapped: true,
      uniforms: {
        uTop: { value: new THREE.Color(0x0a121b) },
        uBottom: { value: new THREE.Color(0x040608) },
        uGlow: { value: new THREE.Color(0x18333a) },
      },
      vertexShader: /* glsl */ `
        varying vec3 vDirection;
        void main() {
          vDirection = normalize(position);
          gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
        }
      `,
      fragmentShader: /* glsl */ `
        varying vec3 vDirection;
        uniform vec3 uTop;
        uniform vec3 uBottom;
        uniform vec3 uGlow;

        void main() {
          float h = clamp(vDirection.y * 0.5 + 0.5, 0.0, 1.0);
          vec3 color = mix(uBottom, uTop, smoothstep(0.05, 0.9, h));
          float glow = pow(max(dot(normalize(vDirection), normalize(vec3(-0.55, 0.15, 0.62))), 0.0), 5.0);
          color += uGlow * glow * 0.72;
          float floorFade = smoothstep(-0.35, 0.1, vDirection.y);
          color = mix(uBottom, color, floorFade);
          gl_FragColor = vec4(color, 1.0);
          #include <tonemapping_fragment>
          #include <colorspace_fragment>
        }
      `,
    });
    this.backdrop = new THREE.Mesh(backdropGeometry, backdropMaterial);
    this.backdrop.name = 'StudioBackdrop';
    this.backdrop.renderOrder = -1000;
    this.scene.add(this.backdrop);
  }

  _initStudio() {
    this.studioGroup = new THREE.Group();
    this.studioGroup.name = 'StudioRig';
    this.scene.add(this.studioGroup);

    const floorMaterial = new THREE.MeshStandardMaterial({
      color: 0x080b10,
      roughness: 0.48,
      metalness: 0.22,
      envMapIntensity: 0.55,
    });
    const floor = new THREE.Mesh(new THREE.CircleGeometry(16, 160), floorMaterial);
    floor.name = 'StudioFloor';
    floor.rotation.x = -Math.PI / 2;
    floor.position.y = -0.18;
    floor.receiveShadow = true;
    this.studioGroup.add(floor);
    this.floor = floor;

    const plinthMaterial = new THREE.MeshStandardMaterial({
      color: 0x0b0f14,
      roughness: 0.3,
      metalness: 0.5,
      envMapIntensity: 0.72,
    });
    const plinth = new THREE.Mesh(new THREE.CylinderGeometry(2.26, 2.38, 0.16, 160, 1), plinthMaterial);
    plinth.name = 'StudioPlinth';
    plinth.position.y = -0.08;
    plinth.castShadow = true;
    plinth.receiveShadow = true;
    this.studioGroup.add(plinth);
    this.plinth = plinth;

    const trimMaterial = new THREE.MeshBasicMaterial({
      color: 0x54706f,
      transparent: true,
      opacity: 0.38,
      toneMapped: false,
    });
    const trim = new THREE.Mesh(new THREE.RingGeometry(2.225, 2.245, 160), trimMaterial);
    trim.rotation.x = -Math.PI / 2;
    trim.position.y = 0.004;
    this.studioGroup.add(trim);

    const polarGrid = new THREE.PolarGridHelper(10, 16, 8, 160, 0x26363d, 0x121b20);
    polarGrid.name = 'StudioPolarGrid';
    polarGrid.position.y = -0.171;
    polarGrid.material.transparent = true;
    polarGrid.material.opacity = 0.23;
    polarGrid.material.depthWrite = false;
    this.studioGroup.add(polarGrid);
    this.gridHelper = polarGrid;

    const outerRing = new THREE.Mesh(
      new THREE.RingGeometry(7.4, 7.405, 200),
      new THREE.MeshBasicMaterial({
        color: 0x83a6a1,
        transparent: true,
        opacity: 0.12,
        toneMapped: false,
      }),
    );
    outerRing.rotation.x = -Math.PI / 2;
    outerRing.position.y = -0.169;
    this.studioGroup.add(outerRing);

    // Ambient dust catches the rim light and adds depth without competing with
    // the generated asset.
    const dustCount = 120;
    const dustPositions = new Float32Array(dustCount * 3);
    const dustSeeds = new Float32Array(dustCount);
    for (let i = 0; i < dustCount; i++) {
      const angle = this.random.range(0, Math.PI * 2);
      const radius = this.random.range(1.4, 6.5);
      dustPositions[i * 3] = Math.cos(angle) * radius;
      dustPositions[i * 3 + 1] = this.random.range(0.18, 4.8);
      dustPositions[i * 3 + 2] = Math.sin(angle) * radius;
      dustSeeds[i] = this.random.next();
      this._dustDrift.push({
        speed: this.random.range(0.025, 0.09),
        phase: this.random.range(0, Math.PI * 2),
        amplitude: this.random.range(0.03, 0.17),
        baseX: dustPositions[i * 3],
        baseY: dustPositions[i * 3 + 1],
        baseZ: dustPositions[i * 3 + 2],
      });
    }
    const dustGeometry = new THREE.BufferGeometry();
    dustGeometry.setAttribute('position', new THREE.BufferAttribute(dustPositions, 3));
    const dustMaterial = new THREE.PointsMaterial({
      color: 0x8ec6bd,
      size: 0.018,
      sizeAttenuation: true,
      transparent: true,
      opacity: 0.35,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
      toneMapped: false,
    });
    this.dust = new THREE.Points(dustGeometry, dustMaterial);
    this.dust.name = 'StudioDust';
    this.studioGroup.add(this.dust);

    // Lighting rig — warm key, cool fill, two practical rims.
    const ambient = new THREE.AmbientLight(0xadc4d4, 0.12);
    this.scene.add(ambient);

    const key = new THREE.DirectionalLight(0xffe6c8, 3.1);
    key.name = 'KeyLight';
    key.position.set(4.8, 8.2, 6.4);
    key.castShadow = true;
    key.shadow.mapSize.set(2048, 2048);
    key.shadow.camera.left = -6;
    key.shadow.camera.right = 6;
    key.shadow.camera.top = 8;
    key.shadow.camera.bottom = -4;
    key.shadow.camera.near = 0.5;
    key.shadow.camera.far = 24;
    key.shadow.bias = -0.00035;
    key.shadow.normalBias = 0.035;
    key.target.position.set(0, 1, 0);
    this.scene.add(key);
    this.scene.add(key.target);
    this.keyLight = key;

    const fill = new THREE.DirectionalLight(0x7fa4ff, 1.18);
    fill.name = 'FillLight';
    fill.position.set(-6.2, 3.2, 4.2);
    this.scene.add(fill);
    this.fillLight = fill;

    const rimCyan = new THREE.DirectionalLight(0x66ffe0, 1.45);
    rimCyan.name = 'RimCyan';
    rimCyan.position.set(-3.4, 4.5, -6.4);
    this.scene.add(rimCyan);
    this.rimLight = rimCyan;

    const rimWarm = new THREE.DirectionalLight(0xffab68, 0.82);
    rimWarm.name = 'RimWarm';
    rimWarm.position.set(4.6, 2.1, -5.8);
    this.scene.add(rimWarm);
    this.rimWarm = rimWarm;

    const bounce = new THREE.PointLight(0x2eb5a6, 8.5, 7.5, 2);
    bounce.name = 'FloorBounce';
    bounce.position.set(-2.2, 0.55, 2.8);
    this.scene.add(bounce);
  }

  _initControls() {
    this.controls = new OrbitControls(this.camera, this.renderer.domElement);
    this.controls.target.set(0, 1.12, 0);
    this.controls.enableDamping = true;
    this.controls.dampingFactor = 0.065;
    this.controls.rotateSpeed = 0.72;
    this.controls.zoomSpeed = 0.85;
    this.controls.panSpeed = 0.72;
    this.controls.minDistance = 2.5;
    this.controls.maxDistance = 17;
    this.controls.minPolarAngle = 0.08;
    this.controls.maxPolarAngle = Math.PI * 0.492;
    this.controls.autoRotateSpeed = 0.55;
    this.controls.screenSpacePanning = true;

    this._onControlStart = () => {
      this._cameraGoal = null;
      this._cameraTargetGoal = null;
    };
    this.controls.addEventListener('start', this._onControlStart);
    this.controls.update();
  }

  _initResizeHandling() {
    this._resize = this._resize.bind(this);
    this.resizeObserver = new ResizeObserver(this._resize);
    this.resizeObserver.observe(this.canvasHost);
    window.addEventListener('orientationchange', this._resize, { passive: true });
    this._resize();
  }

  _initAnimation() {
    this._animateBound = this._animate.bind(this);
    this._animationFrame = requestAnimationFrame(this._animateBound);
  }

  _resize() {
    if (this._disposed) return;
    const width = Math.max(1, this.canvasHost.clientWidth);
    const height = Math.max(1, this.canvasHost.clientHeight);
    this.camera.aspect = width / height;
    this.camera.updateProjectionMatrix();
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    this.renderer.setSize(width, height, false);
    this._viewportSize = { width, height };
  }

  _animate() {
    if (this._disposed) return;
    this._animationFrame = requestAnimationFrame(this._animateBound);

    const delta = Math.min(this._clock.getDelta(), 0.05);
    this._lastFrameTime += delta;

    this._updateCameraTransition(delta);
    this._updateDust(delta);
    this.controls.update();
    this.renderer.render(this.scene, this.camera);
  }

  _updateCameraTransition(delta) {
    if (!this._cameraGoal || !this._cameraTargetGoal) return;

    const damping = 1 - Math.exp(-delta * 5.2);
    this.camera.position.lerp(this._cameraGoal, damping);
    this.controls.target.lerp(this._cameraTargetGoal, damping);

    const cameraClose = this.camera.position.distanceToSquared(this._cameraGoal) < 0.0008;
    const targetClose = this.controls.target.distanceToSquared(this._cameraTargetGoal) < 0.0008;
    if (cameraClose && targetClose) {
      this.camera.position.copy(this._cameraGoal);
      this.controls.target.copy(this._cameraTargetGoal);
      this._cameraGoal = null;
      this._cameraTargetGoal = null;
    }
  }

  _updateDust(delta) {
    if (!this.dust) return;
    const attribute = this.dust.geometry.getAttribute('position');
    const array = attribute.array;
    for (let i = 0; i < this._dustDrift.length; i++) {
      const drift = this._dustDrift[i];
      const time = this._lastFrameTime * drift.speed + drift.phase;
      const index = i * 3;
      array[index] = drift.baseX + Math.sin(time * 1.4) * drift.amplitude;
      array[index + 1] = drift.baseY + Math.sin(time * 1.1 + 1.7) * drift.amplitude * 0.6;
      array[index + 2] = drift.baseZ + Math.cos(time * 1.2) * drift.amplitude;
    }
    attribute.needsUpdate = true;
  }

  /* ---------------------------------------------------------------------- */
  /*  Asset lifecycle                                                       */
  /* ---------------------------------------------------------------------- */

  _emptyStats() {
    return {
      meshes: 0,
      vertices: 0,
      triangles: 0,
      materials: 0,
      textures: 0,
      bounds: { x: 0, y: 0, z: 0 },
      height: 0,
    };
  }

  _computeStats() {
    const stats = this._emptyStats();
    const materials = new Set();
    const textures = new Set();
    const box = new THREE.Box3();
    let hasGeometry = false;

    this.assetRoot.updateMatrixWorld(true);
    this.assetRoot.traverse((child) => {
      if (!child.isMesh) return;
      stats.meshes++;

      const geometry = child.geometry;
      if (geometry) {
        hasGeometry = true;
        const position = geometry.getAttribute('position');
        if (position) stats.vertices += position.count;
        stats.triangles += geometry.index
          ? Math.floor(geometry.index.count / 3)
          : Math.floor((position?.count ?? 0) / 3);
        box.expandByObject(child);
      }

      const childMaterials = Array.isArray(child.material) ? child.material : [child.material];
      for (const material of childMaterials) {
        if (!material) continue;
        materials.add(material);
        for (const key of MATERIAL_TEXTURE_KEYS) {
          if (material[key]?.isTexture) textures.add(material[key]);
        }
      }
    });

    stats.materials = materials.size;
    stats.textures = textures.size;

    if (hasGeometry && !box.isEmpty()) {
      const size = box.getSize(new THREE.Vector3());
      stats.bounds = {
        x: Number(size.x.toFixed(3)),
        y: Number(size.y.toFixed(3)),
        z: Number(size.z.toFixed(3)),
      };
      stats.height = Number(size.y.toFixed(3));
    }

    return stats;
  }

  /**
   * Replaces the currently displayed asset. The engine owns and disposes it.
   * @param {THREE.Object3D|null} object
   * @param {{name?: string, frame?: boolean, disposePrevious?: boolean}} options
   */
  setAsset(object, options = {}) {
    const { name = null, frame = true, disposePrevious = true } = options;
    if (this._disposed) return null;

    if (disposePrevious && this.assetRoot.children.length) {
      for (const child of [...this.assetRoot.children]) {
        disposeObject3D(child);
      }
    } else {
      this.assetRoot.clear();
    }

    this.asset = null;
    if (object) {
      if (name) object.name = name;
      object.traverse((child) => {
        if (child.isMesh) {
          child.castShadow = true;
          child.receiveShadow = true;
        }
      });
      this.asset = object;
      this.assetRoot.add(object);
    }

    this.assetRoot.updateMatrixWorld(true);
    this._stats = this._computeStats();
    if (frame) this.frameAsset(this.assetRoot, { immediate: false });

    this.dispatchEvent(
      new CustomEvent('assetchange', {
        detail: { stats: { ...this._stats }, name: object?.name ?? null },
      }),
    );

    return { ...this._stats };
  }

  getAssetStats() {
    return { ...this._stats, bounds: { ...this._stats.bounds } };
  }

  /**
   * Leaves selected asset nodes visible and disposes the rest. Useful when a
   * generator produces helper meshes that must never reach the exporter.
   */
  stripNonExportable(root = this.assetRoot) {
    const trash = [];
    root.traverse((child) => {
      if (child.userData?.exportable === false) trash.push(child);
    });
    for (const node of trash) disposeObject3D(node);
  }

  /* ---------------------------------------------------------------------- */
  /*  View                                                                  */
  /* ---------------------------------------------------------------------- */

  frameAsset(object = this.assetRoot, { immediate = false, padding = 1.55 } = {}) {
    const box = new THREE.Box3().setFromObject(object);
    if (box.isEmpty()) return;

    const center = box.getCenter(new THREE.Vector3());
    const size = box.getSize(new THREE.Vector3());
    const maxDimension = Math.max(size.x, size.y, size.z, 0.8);

    const verticalFov = THREE.MathUtils.degToRad(this.camera.fov);
    const horizontalFov = 2 * Math.atan(Math.tan(verticalFov / 2) * Math.max(this.camera.aspect, 0.5));
    const limitingFov = Math.min(verticalFov, horizontalFov);
    const distance = Math.max(2.7, (maxDimension * padding) / (2 * Math.tan(limitingFov / 2)));

    const viewDirection = new THREE.Vector3(0.92, 0.48, 1.35).normalize();
    const goal = center.clone().add(viewDirection.multiplyScalar(distance));
    goal.y = Math.max(goal.y, center.y + maxDimension * 0.08);

    const targetCenter = center.clone();
    targetCenter.y = Math.max(targetCenter.y, size.y * 0.42);

    if (immediate) {
      this.camera.position.copy(goal);
      this.controls.target.copy(targetCenter);
      this.controls.update();
      this._cameraGoal = null;
      this._cameraTargetGoal = null;
    } else {
      this._cameraGoal = goal;
      this._cameraTargetGoal = targetCenter;
    }
  }

  resetView() {
    this.controls.autoRotate = false;
    this.frameAsset(this.assetRoot, { immediate: false, padding: 1.55 });
  }

  setAutoRotate(enabled) {
    this.controls.autoRotate = Boolean(enabled);
  }

  setExposure(value) {
    this.exposure = THREE.MathUtils.clamp(Number(value) || 1, 0.2, 3);
    this.renderer.toneMappingExposure = this.exposure;
  }

  setEnvironmentIntensity(value) {
    this.environmentIntensity = THREE.MathUtils.clamp(Number(value) || 0, 0, 4);
    this.scene.environmentIntensity = this.environmentIntensity;
  }

  setGridVisible(visible) {
    if (this.gridHelper) this.gridHelper.visible = Boolean(visible);
  }

  setPlinthVisible(visible) {
    if (this.plinth) this.plinth.visible = Boolean(visible);
  }

  /** Legacy alias kept so older call sites do not break. */
  setPlithVisible(visible) {
    this.setPlinthVisible(visible);
  }

  setDustVisible(visible) {
    if (this.dust) this.dust.visible = Boolean(visible);
  }

  /* ---------------------------------------------------------------------- */
  /*  Export                                                                */
  /* ---------------------------------------------------------------------- */

  /**
   * Exports the clean asset subtree to binary glTF with embedded PNG textures.
   * The studio floor, lights, helpers and dust are intentionally excluded.
   *
   * @param {{
   *   filename?: string,
   *   maxTextureSize?: number,
   *   download?: boolean,
   *   onlyVisible?: boolean
   * }} options
   */
  async exportGLB(options = {}) {
    if (this._disposed) throw new Error('CoreEngine уже уничтожен.');
    if (!this.assetRoot.children.length) throw new Error('Сначала сгенерируйте объект.');

    const {
      filename = 'procedural-asset',
      maxTextureSize = 2048,
      download = true,
      onlyVisible = true,
    } = options;

    this.dispatchEvent(new CustomEvent('exportstart', { detail: { filename, maxTextureSize } }));

    try {
      const exportScene = new THREE.Scene();
      exportScene.name = 'ProceduralAssetStudio';

      const assetClone = this.assetRoot.clone(true);
      assetClone.name = this.assetRoot.name || 'ProceduralAsset';
      exportScene.add(assetClone);

      const exporter = new GLTFExporter();
      const arrayBuffer = await exporter.parseAsync(exportScene, {
        binary: true,
        onlyVisible,
        trs: false,
        maxTextureSize,
        includeCustomExtensions: true,
      });

      if (!(arrayBuffer instanceof ArrayBuffer)) {
        throw new Error('GLTFExporter вернул неожиданный формат данных.');
      }

      const json = readGlbJson(arrayBuffer);
      const stats = collectExportStats(arrayBuffer, json);
      const finalName = sanitizeFilename(filename);
      const blob = new Blob([arrayBuffer], { type: 'model/gltf-binary' });

      if (download) downloadBlob(blob, finalName);

      const result = {
        buffer: arrayBuffer,
        blob,
        filename: finalName,
        stats,
        json,
      };

      this.dispatchEvent(
        new CustomEvent('exportcomplete', {
          detail: { filename: finalName, ...stats },
        }),
      );

      return result;
    } catch (error) {
      this.dispatchEvent(
        new CustomEvent('exporterror', {
          detail: { error, message: error?.message ?? String(error) },
        }),
      );
      throw error;
    }
  }

  /* ---------------------------------------------------------------------- */
  /*  Teardown                                                              */
  /* ---------------------------------------------------------------------- */

  dispose() {
    if (this._disposed) return;
    this._disposed = true;

    cancelAnimationFrame(this._animationFrame);
    this._clock?.stop?.();

    this.resizeObserver?.disconnect();
    window.removeEventListener('orientationchange', this._resize);
    this.controls?.removeEventListener('start', this._onControlStart);
    this.controls?.dispose();

    disposeObject3D(this.assetRoot);

    const seenTextures = new Set();
    const seenGeometries = new Set();
    const seenMaterials = new Set();

    this.scene?.traverse((child) => {
      if (child.geometry && !seenGeometries.has(child.geometry)) {
        seenGeometries.add(child.geometry);
        child.geometry.dispose();
      }

      const materials = child.material
        ? Array.isArray(child.material)
          ? child.material
          : [child.material]
        : [];
      for (const material of materials) {
        if (!seenMaterials.has(material)) {
          seenMaterials.add(material);
          disposeMaterial(material, seenTextures);
        }
      }

      if (typeof child.userData?.dispose === 'function') {
        try {
          child.userData.dispose();
        } catch (error) {
          console.warn('CoreEngine: disposal hook failed', error);
        }
      }
    });

    this.envRenderTarget?.dispose();
    this.scene?.clear();
    this.renderer?.dispose();
    this.renderer?.domElement?.remove();
    this.assetRoot.clear();
    this.scene = null;
    this.asset = null;
  }
}
