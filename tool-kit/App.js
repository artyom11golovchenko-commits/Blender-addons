/**
 * Procedural Asset & Texture Studio
 * App.js — Part 01 bootstrap: Material Lab.
 *
 * Wires CoreEngine and TextureGenerator into a working studio interface:
 * procedural PBR material synthesis, style presets, a shape probe, map
 * inspection and GLB export with embedded textures.
 */

import * as THREE from 'three';
import { GUI } from 'lil-gui';
import { RoundedBoxGeometry } from 'three/addons/geometries/RoundedBoxGeometry.js';
import { CoreEngine } from './CoreEngine.js';
import {
  TextureGenerator,
  SURFACE_PRESETS,
  STYLE_LABELS,
  STYLE_DESCRIPTIONS,
} from './TextureGenerator.js';

window.__PAS_STUDIO_BOOTED = true;

/* -------------------------------------------------------------------------- */
/*  Constants                                                                  */
/* -------------------------------------------------------------------------- */

const SURFACE_ORDER = ['stone', 'wood', 'metal', 'painted'];

const STYLE_META = {
  realistic: {
    accent: '#b9d3c9',
    rail: 'Микрорельеф · натуральный износ',
  },
  lowpoly: {
    accent: '#f0c96a',
    rail: 'Плоские пятна · чистая геометрия',
  },
  stylized: {
    accent: '#ff9a6b',
    rail: 'Мазки · контурный AO · тёплые края',
  },
  voxel: {
    accent: '#8ae08a',
    rail: 'Сетка 32×32 · ступенчатый рельеф',
  },
  scifi: {
    accent: '#65e6f4',
    rail: 'Панели · швы · неоновые вставки',
  },
};

const SHAPE_OPTIONS = {
  'Сфера': 'sphere',
  'Скруглённый куб': 'cube',
  'Цилиндр': 'cylinder',
  'Тор-узел': 'knot',
};

const MAP_DETAILS = {
  albedo: {
    kicker: 'BASE COLOR / SRGB',
    description:
      'Основной цвет материала: волокна, минеральные включения, патина или краска. Используется как baseColorTexture в glTF.',
    space: 'sRGB',
    filter: 'Linear mipmap',
  },
  normal: {
    kicker: 'TANGENT SPACE / OPENGL +Y',
    description:
      'Нормали восстановлены из карты высот с учётом периодических границ. Наклон хранится в каналах X и Y, Z указывает наружу.',
    space: 'Linear',
    filter: 'Linear mipmap',
  },
  roughness: {
    kicker: 'METALLIC-ROUGHNESS / GREEN',
    description:
      'Шероховатость поверхности. Значение записывается в зелёный канал общей metallic-roughness карты при экспорте в glTF.',
    space: 'Linear',
    filter: 'Linear mipmap',
  },
  metalness: {
    kicker: 'METALLIC-ROUGHNESS / BLUE',
    description:
      'Металличность: 0 для диэлектриков, 1 для чистых металлов. Ржавчина, грязь и панельные швы локально понижают значение.',
    space: 'Linear',
    filter: 'Linear mipmap',
  },
  emissive: {
    kicker: 'EMISSIVE / SRGB',
    description:
      'Карта неоновых вставок и светящихся швов. Активна только для Sci-Fi / Cyber и усиливается emissiveIntensity материала.',
    space: 'sRGB',
    filter: 'Nearest / mipmap',
  },
};

const DEFAULTS = {
  filename: 'procedural-material',
  maxTextureSize: 2048,
};

/* -------------------------------------------------------------------------- */
/*  DOM references                                                             */
/* -------------------------------------------------------------------------- */

const dom = {
  viewport: document.getElementById('viewport'),
  loader: document.getElementById('loader'),
  loaderBar: document.getElementById('loader-bar'),
  loaderPercent: document.getElementById('loader-percent'),
  loaderPhase: document.getElementById('loader-phase'),
  loaderCopy: document.getElementById('loader-copy'),
  loaderProgress: document.getElementById('loader-progress'),
  loaderRetry: document.getElementById('loader-retry'),
  loaderTitle: document.querySelector('.loader-title'),
  loaderFoot: document.getElementById('loader-foot'),
  styleList: document.getElementById('style-list'),
  surfaceList: document.getElementById('surface-list'),
  railNote: document.getElementById('rail-note'),
  specimenCode: document.getElementById('specimen-code'),
  specimenTitle: document.getElementById('specimen-title'),
  specimenSubtitle: document.getElementById('specimen-subtitle'),
  specimenStyle: document.getElementById('specimen-style'),
  specimenSeed: document.getElementById('specimen-seed'),
  specimenRes: document.getElementById('specimen-res'),
  hudMapCount: document.getElementById('hud-map-count'),
  hudResolution: document.getElementById('hud-resolution'),
  hudGeneration: document.getElementById('hud-generation'),
  controlPanel: document.getElementById('control-panel'),
  controlDock: document.querySelector('.control-dock'),
  dockState: document.getElementById('dock-state'),
  dockRevision: document.getElementById('dock-revision'),
  mapStrip: document.getElementById('map-strip'),
  mapBayMeta: document.getElementById('map-bay-meta'),
  statusLabel: document.getElementById('status-label'),
  statusPercent: document.getElementById('status-percent'),
  statusBar: document.getElementById('status-bar'),
  statusProgress: document.getElementById('status-progress'),
  statusReady: document.getElementById('status-ready'),
  statusReadyLabel: document.getElementById('status-ready-label'),
  buttonReset: document.getElementById('button-reset-view'),
  buttonExport: document.getElementById('button-export'),
  toastStack: document.getElementById('toast-stack'),
  mapDialog: document.getElementById('map-dialog'),
  mapDialogTitle: document.getElementById('map-dialog-title'),
  mapDialogKicker: document.getElementById('map-dialog-kicker'),
  mapDialogImage: document.getElementById('map-dialog-image'),
  mapDialogDescription: document.getElementById('map-dialog-description'),
  mapDialogResolution: document.getElementById('map-dialog-resolution'),
  mapDialogColorspace: document.getElementById('map-dialog-colorspace'),
  mapDialogFilter: document.getElementById('map-dialog-filter'),
  exportDialog: document.getElementById('export-dialog'),
  exportDialogTitle: document.getElementById('export-dialog-title'),
  exportFilename: document.getElementById('export-filename'),
  exportSubline: document.getElementById('export-subline'),
  exportSize: document.getElementById('export-size'),
  exportMeshes: document.getElementById('export-meshes'),
  exportMaterials: document.getElementById('export-materials'),
  exportTextures: document.getElementById('export-textures'),
  exportEmbedded: document.getElementById('export-embedded'),
  exportTriangles: document.getElementById('export-triangles'),
  exportNote: document.getElementById('export-note'),
  downloadAgain: document.getElementById('button-download-again'),
  closeExport: document.getElementById('button-close-export'),
};

/* -------------------------------------------------------------------------- */
/*  Studio state                                                               */
/* -------------------------------------------------------------------------- */

const state = {
  surface: 'stone',
  style: 'scifi',
  seed: 814731,
  resolution: 512,
  geometry: 'sphere',

  patternScale: 3.4,
  detail: 0.68,
  dirt: 0.32,
  wear: 0.36,
  contrast: 0.45,
  bump: 0.72,
  palette: { ...SURFACE_PRESETS.stone.palette },

  shape: {
    sphereRadius: 1.18,
    sphereSegments: 96,
    cubeSize: 1.82,
    cubeRadius: 0.16,
    cubeSegments: 5,
    cylinderRadius: 0.84,
    cylinderHeight: 2.1,
    cylinderSegments: 72,
    knotRadius: 0.72,
    knotTube: 0.22,
    knotSegments: 200,
    knotRadialSegments: 28,
  },

  scene: {
    exposure: 1.08,
    environment: 0.72,
    autoRotate: false,
    grid: true,
    plinth: true,
    dust: true,
  },

  exportOptions: {
    filename: DEFAULTS.filename,
    maxTextureSize: DEFAULTS.maxTextureSize,
    download: true,
  },
};

let engine = null;
let textureGenerator = null;
let gui = null;
let currentSet = null;
let appReady = false;
let lastExportResult = null;
let lastFailure = false;
let isExporting = false;

const controllers = {
  style: null,
  surface: null,
  geometry: null,
  resolution: null,
  seed: null,
  palette: [],
  shapeRows: new Map(),
  exportButton: null,
};

const generation = {
  running: false,
  pending: false,
  timer: 0,
  version: 0,
  initialComplete: false,
};

const preview = {
  group: null,
  mesh: null,
  fallbackMaterial: null,
  rebuildQueued: false,
  frameQueued: false,
};

const deferredTextureSets = [];
let materialRevision = 0;

/* -------------------------------------------------------------------------- */
/*  Small utilities                                                            */
/* -------------------------------------------------------------------------- */

function clamp(value, min, max) {
  return value < min ? min : value > max ? max : value;
}

function formatBytes(bytes) {
  if (!Number.isFinite(bytes) || bytes < 0) return '—';
  if (bytes >= 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
  if (bytes >= 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${Math.round(bytes)} B`;
}

function formatNumber(value) {
  if (!Number.isFinite(value)) return '—';
  return new Intl.NumberFormat('ru-RU').format(Math.round(value));
}

function sanitizeSeed(value) {
  const number = Math.trunc(Number(value));
  if (!Number.isFinite(number)) return 1;
  return Math.abs(number) % 100000000 || 1;
}

function downloadBlob(blob, filename) {
  if (!(blob instanceof Blob)) return;
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = String(filename || DEFAULTS.filename).toLowerCase().endsWith('.glb')
    ? filename
    : `${filename || DEFAULTS.filename}.glb`;
  link.rel = 'noopener';
  link.style.display = 'none';
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 3000);
}

function showToast(message, type = 'info', lifespan = 4200) {
  if (!dom.toastStack) return;

  while (dom.toastStack.childElementCount >= 3) {
    dom.toastStack.firstElementChild?.remove();
  }

  const toast = document.createElement('div');
  toast.className = 'toast';
  if (type === 'error') toast.classList.add('toast--error');
  if (type === 'success') toast.classList.add('toast--success');
  toast.textContent = String(message ?? '');
  dom.toastStack.appendChild(toast);

  window.setTimeout(() => {
    toast.classList.add('is-leaving');
    window.setTimeout(() => toast.remove(), 220);
  }, lifespan);
}

function setProgressUi(percent, label) {
  const clamped = clamp(Number(percent) || 0, 0, 100);
  if (dom.statusBar) dom.statusBar.style.width = `${clamped}%`;
  if (dom.statusLabel) dom.statusLabel.textContent = label;
  if (dom.statusPercent) dom.statusPercent.textContent = `${Math.round(clamped)}%`;
  if (dom.statusProgress) dom.statusProgress.setAttribute('aria-valuenow', String(Math.round(clamped)));
}

function setLoaderProgress(percent, phase, copy = null) {
  const clamped = clamp(Number(percent) || 0, 0, 100);
  if (dom.loaderBar) dom.loaderBar.style.width = `${clamped}%`;
  if (dom.loaderPercent) dom.loaderPercent.textContent = `${Math.round(clamped)}%`;
  if (dom.loaderPhase) dom.loaderPhase.textContent = phase;
  if (copy && dom.loaderCopy) dom.loaderCopy.textContent = copy;
  if (dom.loaderProgress) dom.loaderProgress.setAttribute('aria-valuenow', String(Math.round(clamped)));
}

function phaseLabel(phase) {
  const labels = {
    prepare: 'PREPARE',
    surface: 'SURFACE',
    maps: 'MAPS',
    normal: 'NORMALS',
    upload: 'UPLOAD',
    complete: 'DONE',
  };
  return labels[phase] ?? String(phase ?? 'SYNTH').toUpperCase();
}

function createRandomSeed() {
  return Math.floor(Math.random() * 89999999) + 10000000;
}

function getTextureOptions() {
  return {
    seed: state.seed,
    resolution: state.resolution,
    surface: state.surface,
    style: state.style,
    patternScale: state.patternScale,
    detail: state.detail,
    dirt: state.dirt,
    wear: state.wear,
    contrast: state.contrast,
    bump: state.bump,
    palette: { ...state.palette },
  };
}

/* -------------------------------------------------------------------------- */
/*  Chrome: style rail, surface rail, specimen readout                         */
/* -------------------------------------------------------------------------- */

function surfaceCode(surfaceId) {
  const index = SURFACE_ORDER.indexOf(surfaceId);
  return `S${String(Math.max(0, index) + 1).padStart(2, '0')}`;
}

function buildQuickControls() {
  if (dom.styleList) {
    dom.styleList.innerHTML = '';
    Object.entries(STYLE_LABELS).forEach(([styleId, label], index) => {
      const meta = STYLE_META[styleId];
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'style-button';
      button.dataset.style = styleId;
      button.style.setProperty('--style-accent', meta.accent);
      button.title = STYLE_DESCRIPTIONS[styleId];

      const number = document.createElement('span');
      number.className = 'style-index';
      number.textContent = String(index + 1).padStart(2, '0');

      const copy = document.createElement('span');
      copy.className = 'style-copy';
      const name = document.createElement('span');
      name.className = 'style-name';
      name.textContent = label;
      const description = document.createElement('span');
      description.className = 'style-description';
      description.textContent = meta.rail;
      copy.append(name, description);

      const dot = document.createElement('span');
      dot.className = 'style-dot';
      dot.setAttribute('aria-hidden', 'true');

      button.append(number, copy, dot);
      button.addEventListener('click', () => selectStyle(styleId));
      dom.styleList.appendChild(button);
    });
  }

  if (dom.surfaceList) {
    dom.surfaceList.innerHTML = '';
    SURFACE_ORDER.forEach((surfaceId, index) => {
      const preset = SURFACE_PRESETS[surfaceId];
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'surface-button';
      button.dataset.surface = surfaceId;
      button.title = `Поверхность: ${preset.label}`;

      const code = document.createElement('span');
      code.className = 'surface-code';
      code.textContent = surfaceCode(surfaceId);

      const name = document.createElement('span');
      name.className = 'surface-name';
      name.textContent = preset.label;

      button.append(code, name);
      button.addEventListener('click', () => selectSurface(surfaceId));
      dom.surfaceList.appendChild(button);
    });
  }
}

function syncQuickControls() {
  document.querySelectorAll('.style-button').forEach((button) => {
    const active = button.dataset.style === state.style;
    button.classList.toggle('is-active', active);
    button.setAttribute('aria-pressed', String(active));
  });

  document.querySelectorAll('.surface-button').forEach((button) => {
    const active = button.dataset.surface === state.surface;
    button.classList.toggle('is-active', active);
    button.setAttribute('aria-pressed', String(active));
  });
}

function applyStyleAccent() {
  const meta = STYLE_META[state.style] ?? STYLE_META.realistic;
  document.documentElement.style.setProperty('--accent', meta.accent);
  document.documentElement.style.setProperty('--accent-contrast', '#07110f');
  if (dom.railNote) dom.railNote.textContent = STYLE_DESCRIPTIONS[state.style] ?? meta.rail;
}

function updateSpecimenReadout() {
  const preset = SURFACE_PRESETS[state.surface];
  if (!preset) return;

  const styleLabel = STYLE_LABELS[state.style] ?? state.style;

  if (dom.specimenCode) {
    dom.specimenCode.textContent = `${preset.id.toUpperCase()} · ${surfaceCode(state.surface)}`;
  }
  if (dom.specimenTitle) dom.specimenTitle.textContent = preset.title;
  if (dom.specimenSubtitle) dom.specimenSubtitle.textContent = preset.subtitle;
  if (dom.specimenStyle) dom.specimenStyle.textContent = styleLabel;
  if (dom.specimenSeed) dom.specimenSeed.textContent = `seed ${state.seed}`;
  if (dom.specimenRes) dom.specimenRes.textContent = `${state.resolution} × ${state.resolution}`;
  if (dom.hudResolution) dom.hudResolution.textContent = `${state.resolution}²`;

  document.title = `${preset.title} · ${styleLabel} — Material Lab`;
}

function updateChrome() {
  applyStyleAccent();
  syncQuickControls();
  updateSpecimenReadout();
}

/* -------------------------------------------------------------------------- */
/*  Busy state and progress presentation                                       */
/* -------------------------------------------------------------------------- */

function updateBusyChrome(explicitMode = null) {
  let mode = explicitMode;
  if (!mode) {
    if (isExporting) mode = 'export';
    else if (generation.running) mode = 'synthesis';
    else if (generation.pending) mode = 'queue';
    else if (lastFailure) mode = 'error';
    else mode = 'idle';
  }

  const dockLabels = {
    idle: 'LIVE',
    synthesis: 'SYNTH',
    queue: 'QUEUE',
    export: 'PACK',
    error: 'ERROR',
  };
  const readyLabels = {
    idle: 'READY',
    synthesis: 'SYNTHESIS',
    queue: 'QUEUED',
    export: 'EXPORT',
    error: 'ERROR',
  };

  if (dom.dockState) {
    const labelNode = dom.dockState.querySelector('span');
    if (labelNode) labelNode.textContent = dockLabels[mode] ?? 'LIVE';
    dom.dockState.classList.toggle('is-error', mode === 'error');
  }

  if (dom.statusReady) {
    dom.statusReady.classList.toggle('is-busy', mode === 'synthesis' || mode === 'queue' || mode === 'export');
    dom.statusReady.classList.toggle('is-error', mode === 'error');
  }
  if (dom.statusReadyLabel) dom.statusReadyLabel.textContent = readyLabels[mode] ?? 'READY';

  const busy = isExporting || generation.running || generation.pending;
  const canExport = Boolean(appReady && currentSet && !busy);
  if (dom.buttonExport) {
    dom.buttonExport.disabled = !canExport;
    dom.buttonExport.title = busy
      ? 'Дождитесь завершения текущего процесса'
      : 'Экспортировать материал в .GLB';
  }
  if (controllers.exportButton) {
    if (canExport) controllers.exportButton.enable();
    else controllers.exportButton.disable();
  }
}

function logStudioSummary(textureSet) {
  console.info(
    `[MaterialLab] ${textureSet.surface}/${textureSet.style} · ${textureSet.resolution}² · ` +
      `${textureSet.textureCount} карт · ${Math.round(textureSet.elapsedMs)} мс · seed ${textureSet.seed}`,
  );
}

/* -------------------------------------------------------------------------- */
/*  Preview probe                                                              */
/* -------------------------------------------------------------------------- */

function buildProbeGeometry() {
  const shape = state.shape;
  const facetedStyle = state.style === 'lowpoly' || state.style === 'voxel';
  const quality = state.style === 'lowpoly' ? 0.24 : state.style === 'voxel' ? 0.18 : state.style === 'stylized' ? 0.7 : 1;

  let geometry;

  switch (state.geometry) {
    case 'cube': {
      const segments = Math.max(1, Math.round(shape.cubeSegments * (facetedStyle ? 0.6 : 1)));
      geometry = new RoundedBoxGeometry(
        shape.cubeSize,
        shape.cubeSize,
        shape.cubeSize,
        segments,
        clamp(shape.cubeRadius, 0.01, shape.cubeSize * 0.49),
      );
      break;
    }
    case 'cylinder': {
      const radial = Math.max(8, Math.round(shape.cylinderSegments * quality));
      const heightSegments = facetedStyle ? 1 : 18;
      geometry = new THREE.CylinderGeometry(
        shape.cylinderRadius,
        shape.cylinderRadius * 1.03,
        shape.cylinderHeight,
        radial,
        heightSegments,
        false,
      );
      break;
    }
    case 'knot': {
      geometry = new THREE.TorusKnotGeometry(
        shape.knotRadius,
        shape.knotTube,
        Math.max(48, Math.round(shape.knotSegments * quality)),
        Math.max(6, Math.round(shape.knotRadialSegments * quality)),
        2,
        3,
      );
      break;
    }
    case 'sphere':
    default: {
      const widthSegments = Math.max(12, Math.round(shape.sphereSegments * quality));
      const heightSegments = Math.max(8, Math.round(widthSegments * 0.64));
      geometry = new THREE.SphereGeometry(shape.sphereRadius, widthSegments, heightSegments);
      break;
    }
  }

  if (facetedStyle) {
    const nonIndexed = geometry.toNonIndexed();
    if (nonIndexed !== geometry) geometry.dispose();
    geometry = nonIndexed;

    if (state.style === 'voxel') {
      const position = geometry.getAttribute('position');
      const quantum = 0.05;
      for (let i = 0; i < position.count; i++) {
        position.setXYZ(
          i,
          Math.round(position.getX(i) / quantum) * quantum,
          Math.round(position.getY(i) / quantum) * quantum,
          Math.round(position.getZ(i) / quantum) * quantum,
        );
      }
      position.needsUpdate = true;
    }

    geometry.computeVertexNormals();
  }

  geometry.computeBoundingBox();
  const bounds = geometry.boundingBox;
  const center = bounds.getCenter(new THREE.Vector3());
  geometry.translate(-center.x, -bounds.min.y + 0.025, -center.z);
  geometry.computeBoundingBox();
  geometry.computeBoundingSphere();

  return geometry;
}

function buildPreviewProbe() {
  if (!engine || preview.mesh) return;

  preview.fallbackMaterial = new THREE.MeshStandardMaterial({
    name: 'MaterialLabFallback',
    color: 0x273236,
    roughness: 0.46,
    metalness: 0.7,
    envMapIntensity: 1,
  });

  preview.group = new THREE.Group();
  preview.group.name = 'MaterialProbe';

  preview.mesh = new THREE.Mesh(buildProbeGeometry(), preview.fallbackMaterial);
  preview.mesh.name = 'MaterialProbeMesh';
  preview.mesh.castShadow = true;
  preview.mesh.receiveShadow = true;
  preview.group.add(preview.mesh);

  engine.setAsset(preview.group, { name: 'MaterialProbe', frame: false, disposePrevious: false });
  engine.frameAsset(engine.assetRoot, { immediate: false, padding: 2.15 });
}

function rebuildProbeGeometry({ frame = false } = {}) {
  if (!engine || !preview.mesh) return;

  const previous = preview.mesh.geometry;
  preview.mesh.geometry = buildProbeGeometry();
  previous?.dispose?.();
  preview.mesh.castShadow = true;
  preview.mesh.receiveShadow = true;

  engine.setAsset(preview.group, { name: 'MaterialProbe', frame: false, disposePrevious: false });
  if (frame) engine.frameAsset(engine.assetRoot, { immediate: false, padding: 2.15 });
}

function scheduleProbeRebuild({ frame = false } = {}) {
  if (frame) preview.frameQueued = true;
  if (preview.rebuildQueued) return;

  preview.rebuildQueued = true;
  window.requestAnimationFrame(() => {
    preview.rebuildQueued = false;
    const shouldFrame = preview.frameQueued;
    preview.frameQueued = false;
    rebuildProbeGeometry({ frame: shouldFrame });
  });
}

/* -------------------------------------------------------------------------- */
/*  Material application and disposal                                          */
/* -------------------------------------------------------------------------- */

function retireTextureSet(textureSet) {
  if (!textureSet) return;
  if (isExporting) {
    deferredTextureSets.push(textureSet);
    return;
  }
  textureSet.dispose();
}

function flushDeferredTextureSets() {
  while (deferredTextureSets.length) {
    deferredTextureSets.pop()?.dispose?.();
  }
}

function applyTextureSet(textureSet, { initial = false } = {}) {
  if (!preview.mesh) return;

  const previous = currentSet;
  currentSet = textureSet;
  materialRevision += 1;
  lastFailure = false;

  preview.mesh.material = textureSet.material;
  preview.mesh.castShadow = true;
  preview.mesh.receiveShadow = true;

  if (preview.fallbackMaterial) {
    preview.fallbackMaterial.dispose();
    preview.fallbackMaterial = null;
  }

  // Recompute engine stats with the new material, but never let the engine
  // dispose the material/textures: the studio owns their lifecycle.
  engine.setAsset(preview.group, { name: 'MaterialProbe', frame: false, disposePrevious: false });

  if (previous && previous !== textureSet) retireTextureSet(previous);

  updateMaterialReadouts(textureSet);
  if (initial) {
    engine.frameAsset(engine.assetRoot, { immediate: false, padding: 2.15 });
  }

  logStudioSummary(textureSet);
  updateBusyChrome();
}

function updateMaterialReadouts(textureSet) {
  if (!textureSet) return;

  const entries = textureSet.getMapEntries();
  updateMapInspector(entries, textureSet);

  if (dom.hudMapCount) dom.hudMapCount.textContent = `${textureSet.textureCount}/${entries.length}`;
  if (dom.hudResolution) dom.hudResolution.textContent = `${textureSet.resolution}²`;
  if (dom.hudGeneration) dom.hudGeneration.textContent = `${Math.round(textureSet.elapsedMs)} ms`;
  if (dom.mapBayMeta) {
    dom.mapBayMeta.textContent =
      `${textureSet.surface.toUpperCase()} / ${textureSet.style.toUpperCase()} · ` +
      `${textureSet.textureCount} MAPS · ${textureSet.resolution}² · SEED ${textureSet.seed}`;
  }
  if (dom.dockRevision) dom.dockRevision.textContent = `R${String(materialRevision).padStart(2, '0')}`;
  if (dom.specimenSeed) dom.specimenSeed.textContent = `seed ${textureSet.seed}`;
  if (dom.specimenRes) dom.specimenRes.textContent = `${textureSet.resolution} × ${textureSet.resolution}`;
}

/* -------------------------------------------------------------------------- */
/*  Texture generation scheduler                                               */
/* -------------------------------------------------------------------------- */

function handleRuntimeProgress(payload) {
  const percent = (payload?.progress ?? 0) * 100;
  setProgressUi(percent, payload?.label ?? 'Синтез PBR-карт');
}

async function runQueuedGeneration() {
  generation.timer = 0;
  if (!textureGenerator || !generation.pending || isExporting) return;

  if (generation.running) {
    // Abort the outdated job. Its finally block re-enters this function with
    // the freshest UI state.
    textureGenerator.cancel();
    return;
  }

  generation.pending = false;
  generation.running = true;
  lastFailure = false;
  const version = generation.version;

  updateBusyChrome();
  setProgressUi(0, 'Синтез PBR-карт');

  try {
    const textureSet = await textureGenerator.generate(getTextureOptions(), {
      onProgress: handleRuntimeProgress,
    });

    if (version !== generation.version) {
      textureSet.dispose();
      return;
    }

    applyTextureSet(textureSet);
    setProgressUi(
      100,
      `Готово · ${Math.round(textureSet.elapsedMs)} мс · ${textureSet.textureCount} карт`,
    );
  } catch (error) {
    if (error?.name === 'AbortError') {
      // A newer job superseded this one. The finally block starts it.
    } else {
      lastFailure = true;
      console.error('[MaterialLab] Texture generation failed:', error);
      showToast(`Синтез не удался: ${error?.message ?? error}`, 'error', 6000);
      if (dom.statusBar) dom.statusBar.style.width = '0%';
      if (dom.statusLabel) dom.statusLabel.textContent = 'Синтез прерван ошибкой';
      if (dom.statusPercent) dom.statusPercent.textContent = 'ERR';
    }
  } finally {
    generation.running = false;
    updateBusyChrome();

    if (generation.pending && !isExporting) {
      window.clearTimeout(generation.timer);
      generation.timer = window.setTimeout(() => {
        void runQueuedGeneration();
      }, 40);
    }
  }
}

function requestGeneration({ immediate = false } = {}) {
  if (!textureGenerator || !generation.initialComplete || isExporting) {
    if (isExporting && textureGenerator) generation.pending = true;
    return;
  }

  generation.pending = true;
  generation.version += 1;
  lastFailure = false;
  window.clearTimeout(generation.timer);

  if (!generation.running) {
    setProgressUi(0, 'Ожидание синтеза');
  }
  updateBusyChrome();

  const delay = immediate ? 20 : 240;
  generation.timer = window.setTimeout(() => {
    void runQueuedGeneration();
  }, delay);
}

/* -------------------------------------------------------------------------- */
/*  Initial generation and boot failure                                        */
/* -------------------------------------------------------------------------- */

function handleInitialProgress(payload) {
  const percent = (payload?.progress ?? 0) * 100;
  const label = payload?.label ?? 'Синтез материала';
  setLoaderProgress(percent, phaseLabel(payload?.phase), label);
  setProgressUi(percent, label);
}

async function runInitialGeneration() {
  generation.running = true;
  generation.version += 1;
  updateBusyChrome();

  try {
    setLoaderProgress(2, 'PREPARE', 'Инициализируем процедурные поля и проверяем WebGL…');
    const textureSet = await textureGenerator.generate(getTextureOptions(), {
      onProgress: handleInitialProgress,
    });

    applyTextureSet(textureSet, { initial: true });
    generation.initialComplete = true;
    appReady = true;
    lastFailure = false;

    setLoaderProgress(
      100,
      'READY',
      `Материал готов: ${textureSet.textureCount} карт за ${Math.round(textureSet.elapsedMs)} мс.`,
    );
    setProgressUi(
      100,
      `Материал готов · ${Math.round(textureSet.elapsedMs)} мс · ${textureSet.textureCount} карт`,
    );
    updateBusyChrome();

    window.setTimeout(() => {
      dom.loader.classList.add('is-hidden');
      dom.loader.setAttribute('aria-hidden', 'true');
    }, 420);

    if (dom.hudGeneration) dom.hudGeneration.textContent = `${Math.round(textureSet.elapsedMs)} ms`;
    showToast('Студия готова. Все карты материала доступны в инспекторе.', 'success', 5000);
  } catch (error) {
    showBootError(error);
    throw error;
  } finally {
    generation.running = false;
    updateBusyChrome();
  }
}

function showBootError(error) {
  console.error('[MaterialLab] Boot failed:', error);

  if (!dom.loader) return;
  dom.loader.classList.remove('is-hidden');
  dom.loader.classList.add('is-error');
  dom.loader.removeAttribute('aria-hidden');

  if (dom.loaderTitle) dom.loaderTitle.textContent = 'Студия не запущена';
  if (dom.loaderCopy) {
    dom.loaderCopy.textContent =
      error?.message ||
      'Не удалось инициализировать WebGL. Проверьте аппаратное ускорение браузера и подключение к CDN.';
  }
  if (dom.loaderPhase) dom.loaderPhase.textContent = 'ERROR';
  if (dom.loaderPercent) dom.loaderPercent.textContent = '—';
  if (dom.loaderBar) dom.loaderBar.style.width = '100%';
  if (dom.loaderProgress) dom.loaderProgress.setAttribute('aria-valuenow', '100');
  if (dom.loaderFoot) dom.loaderFoot.textContent = 'WEBGL 2 · HARDWARE ACCELERATION · JS MODULES';
  if (dom.loaderRetry) {
    dom.loaderRetry.hidden = false;
    dom.loaderRetry.onclick = () => window.location.reload();
  }

  setProgressUi(0, 'Ошибка инициализации');
  if (dom.statusPercent) dom.statusPercent.textContent = 'ERR';
  lastFailure = true;
  updateBusyChrome('error');
}

/* -------------------------------------------------------------------------- */
/*  Map inspector                                                              */
/* -------------------------------------------------------------------------- */

function setupMapInspector() {
  if (!dom.mapStrip) return;

  dom.mapStrip.querySelectorAll('.map-card').forEach((card) => {
    card.disabled = true;
    card.addEventListener('click', () => openMapDialog(card.dataset.map));
  });
}

function updateMapInspector(entries, textureSet) {
  if (!dom.mapStrip) return;

  for (const entry of entries) {
    const card = dom.mapStrip.querySelector(`.map-card[data-map="${entry.key}"]`);
    if (!card) continue;

    const thumb = card.querySelector('.map-thumb');
    const canvas = card.querySelector('canvas');
    const active = Boolean(entry.active && entry.canvas);

    if (canvas) {
      const context = canvas.getContext('2d');
      context.clearRect(0, 0, canvas.width, canvas.height);
      if (active) {
        context.imageSmoothingEnabled = true;
        context.imageSmoothingQuality = 'high';
        context.drawImage(entry.canvas, 0, 0, canvas.width, canvas.height);
      }
    }

    card.disabled = !active;
    card.title = active
      ? `${entry.label} · ${textureSet.resolution}² · открыть инспектор`
      : `${entry.label} не используется в стиле ${STYLE_LABELS[state.style] ?? state.style}`;
    thumb?.classList.toggle('has-image', active);
    card.classList.remove('is-active');
  }
}

function openMapDialog(mapKey) {
  if (!currentSet || !dom.mapDialog) return;
  const entry = currentSet.getMapEntries().find((item) => item.key === mapKey);
  if (!entry?.active || !entry.canvas) return;

  const details = MAP_DETAILS[mapKey] ?? {
    kicker: 'PROCEDURAL MAP',
    description: 'Карта процедурного материала.',
    space: 'Linear',
    filter: 'Linear mipmap',
  };
  const filter = entry.texture
    ? `${entry.texture.magFilter === THREE.NearestFilter ? 'Nearest' : 'Linear'}${
        entry.texture.generateMipmaps ? ' + mipmap' : ''
      }`
    : details.filter;
  const colorSpace = entry.texture?.colorSpace === THREE.SRGBColorSpace ? 'sRGB' : details.space;

  if (dom.mapDialogTitle) dom.mapDialogTitle.textContent = entry.label;
  if (dom.mapDialogKicker) dom.mapDialogKicker.textContent = details.kicker;
  if (dom.mapDialogDescription) dom.mapDialogDescription.textContent = details.description;
  if (dom.mapDialogResolution) {
    dom.mapDialogResolution.textContent = `${currentSet.resolution} × ${currentSet.resolution}`;
  }
  if (dom.mapDialogColorspace) dom.mapDialogColorspace.textContent = colorSpace;
  if (dom.mapDialogFilter) dom.mapDialogFilter.textContent = filter;
  if (dom.mapDialogImage) dom.mapDialogImage.src = entry.canvas.toDataURL('image/png');

  dom.mapStrip
    ?.querySelectorAll('.map-card')
    .forEach((card) => card.classList.toggle('is-active', card.dataset.map === mapKey));

  if (!dom.mapDialog.open) {
    try {
      dom.mapDialog.showModal();
    } catch {
      dom.mapDialog.setAttribute('open', '');
    }
  }
}

function setupDialogs() {
  document.querySelectorAll('[data-close-dialog]').forEach((button) => {
    button.addEventListener('click', () => {
      const dialog = document.getElementById(button.dataset.closeDialog);
      dialog?.close?.();
    });
  });

  [dom.mapDialog, dom.exportDialog].forEach((dialog) => {
    if (!dialog) return;
    dialog.addEventListener('click', (event) => {
      if (event.target === dialog) dialog.close();
    });
  });

  dom.mapDialog?.addEventListener('close', () => {
    dom.mapStrip?.querySelectorAll('.map-card').forEach((card) => card.classList.remove('is-active'));
  });

  dom.downloadAgain?.addEventListener('click', () => {
    if (!lastExportResult?.blob) return;
    downloadBlob(lastExportResult.blob, lastExportResult.filename);
  });

  dom.closeExport?.addEventListener('click', () => dom.exportDialog?.close());
}

/* -------------------------------------------------------------------------- */
/*  GLB export                                                                 */
/* -------------------------------------------------------------------------- */

function presentExportResult(result) {
  const stats = result.stats;
  const geometryStats = engine.getAssetStats();

  if (dom.exportFilename) dom.exportFilename.textContent = result.filename;
  if (dom.exportSize) dom.exportSize.textContent = formatBytes(stats.bytes);
  if (dom.exportMeshes) dom.exportMeshes.textContent = formatNumber(stats.meshes);
  if (dom.exportMaterials) dom.exportMaterials.textContent = formatNumber(stats.materials);
  if (dom.exportTextures) dom.exportTextures.textContent = formatNumber(stats.textures);
  if (dom.exportEmbedded) dom.exportEmbedded.textContent = `${stats.embeddedImages} / ${stats.images}`;
  if (dom.exportTriangles) dom.exportTriangles.textContent = formatNumber(geometryStats.triangles);

  if (dom.exportSubline) {
    dom.exportSubline.textContent = stats.allImagesEmbedded
      ? 'Текстуры встроены в бинарный glTF'
      : `Внимание: ${stats.externalImages} изображений не встроены`;
  }

  if (dom.exportNote) {
    dom.exportNote.textContent = stats.allImagesEmbedded
      ? 'Studio floor, lights и служебные помощники исключены из файла. Material использует glTF metallic-roughness, normal и emissive maps.'
      : 'Файл содержит внешние ссылки на изображения. Проверьте настройки экспортёра, чтобы получить самодостаточный GLB.';
  }

  if (dom.exportDialogTitle) {
    dom.exportDialogTitle.textContent = stats.allImagesEmbedded ? 'Материал упакован' : 'GLB без вложений';
  }

  if (!dom.exportDialog?.open) {
    if (dom.mapDialog?.open) dom.mapDialog.close();
    try {
      dom.exportDialog.showModal();
    } catch {
      dom.exportDialog.setAttribute('open', '');
    }
  }
}

/* -------------------------------------------------------------------------- */
/*  GLB export                                                                 */
/* -------------------------------------------------------------------------- */

async function exportAsset() {
  if (!engine || !appReady || !currentSet) {
    showToast('Материал ещё не готов к экспорту.', 'error');
    return;
  }
  if (isExporting) return;
  if (generation.running || generation.pending) {
    showToast('Дождитесь завершения синтеза материала.', 'error');
    return;
  }

  isExporting = true;
  lastFailure = false;
  window.clearTimeout(generation.timer);
  updateBusyChrome('export');

  if (dom.statusProgress) dom.statusProgress.classList.add('is-indeterminate');
  if (dom.statusBar) dom.statusBar.style.width = '100%';
  if (dom.statusLabel) dom.statusLabel.textContent = 'Упаковка GLB · встраиваем текстуры';
  if (dom.statusPercent) dom.statusPercent.textContent = '···';

  try {
    const result = await engine.exportGLB({
      filename: state.exportOptions.filename || DEFAULTS.filename,
      maxTextureSize: Number(state.exportOptions.maxTextureSize) || DEFAULTS.maxTextureSize,
      download: Boolean(state.exportOptions.download),
      onlyVisible: true,
    });

    lastExportResult = result;
    setProgressUi(100, `GLB готов · ${formatBytes(result.stats.bytes)} · изображения встроены`);
    presentExportResult(result);
    showToast(`GLB готов · ${formatBytes(result.stats.bytes)}`, 'success', 5000);
  } catch (error) {
    lastFailure = true;
    console.error('[MaterialLab] GLB export failed:', error);
    setProgressUi(0, 'Экспорт не удался');
    if (dom.statusPercent) dom.statusPercent.textContent = 'ERR';
    showToast(`Экспорт не удался: ${error?.message ?? error}`, 'error', 6500);
  } finally {
    isExporting = false;
    dom.statusProgress?.classList.remove('is-indeterminate');
    flushDeferredTextureSets();
    updateBusyChrome();

    if (generation.pending) {
      requestGeneration({ immediate: true });
    }
  }
}

/* -------------------------------------------------------------------------- */
/*  Selection actions                                                          */
/* -------------------------------------------------------------------------- */

function selectStyle(styleId, { force = false } = {}) {
  if (!STYLE_LABELS[styleId]) return;
  if (!force && state.style === styleId) return;

  state.style = styleId;
  updateChrome();
  controllers.style?.updateDisplay();
  scheduleProbeRebuild({ frame: false });
  requestGeneration({ immediate: true });
}

function selectSurface(surfaceId, { force = false } = {}) {
  const preset = SURFACE_PRESETS[surfaceId];
  if (!preset) return;
  if (!force && state.surface === surfaceId) return;

  state.surface = surfaceId;
  Object.assign(state.palette, preset.palette);
  controllers.surface?.updateDisplay();
  controllers.palette.forEach((controller) => controller.updateDisplay());
  updateChrome();
  requestGeneration({ immediate: true });
}

function onShapeChanged() {
  scheduleProbeRebuild({ frame: false });
}

function syncShapeControllers() {
  controllers.shapeRows.forEach((rows, shapeId) => {
    const visible = shapeId === state.geometry;
    rows.forEach((controller) => {
      if (typeof controller?.show === 'function') controller.show(visible);
      else if (controller?.domElement) controller.domElement.style.display = visible ? '' : 'none';
    });
  });
}

/* -------------------------------------------------------------------------- */
/*  GUI                                                                        */
/* -------------------------------------------------------------------------- */

function setupGui() {
  if (!dom.controlPanel) return;

  const styleOptions = {};
  Object.entries(STYLE_LABELS).forEach(([styleId, label], index) => {
    styleOptions[`${String(index + 1).padStart(2, '0')} · ${label}`] = styleId;
  });

  const surfaceOptions = {};
  SURFACE_ORDER.forEach((surfaceId) => {
    surfaceOptions[`${surfaceCode(surfaceId)} · ${SURFACE_PRESETS[surfaceId].label}`] = surfaceId;
  });

  gui = new GUI({
    container: dom.controlPanel,
    width: 300,
    title: 'MATERIAL CONTROLS',
  });
  gui.domElement.classList.add('studio-gui');

  /* ---- object and style ------------------------------------------------ */

  const objectFolder = gui.addFolder('Объект и стиль');

  controllers.geometry = objectFolder
    .add(state, 'geometry', SHAPE_OPTIONS)
    .name('Тест-форма')
    .onChange(() => {
      syncShapeControllers();
      scheduleProbeRebuild({ frame: true });
    });

  controllers.surface = objectFolder
    .add(state, 'surface', surfaceOptions)
    .name('Поверхность')
    .onChange((value) => selectSurface(value, { force: true }));

  controllers.style = objectFolder
    .add(state, 'style', styleOptions)
    .name('Стиль')
    .onChange((value) => selectStyle(value, { force: true }));

  /* ---- shape parameters ------------------------------------------------ */

  const shapeFolder = gui.addFolder('Параметры формы');
  const shape = state.shape;
  const sphereRows = [
    shapeFolder.add(shape, 'sphereRadius', 0.55, 2, 0.01).name('Радиус').onChange(onShapeChanged),
    shapeFolder.add(shape, 'sphereSegments', 16, 160, 2).name('Детализация').onChange(onShapeChanged),
  ];
  const cubeRows = [
    shapeFolder.add(shape, 'cubeSize', 0.8, 2.7, 0.01).name('Размер').onChange(onShapeChanged),
    shapeFolder.add(shape, 'cubeRadius', 0.01, 0.55, 0.01).name('Скругление').onChange(onShapeChanged),
    shapeFolder.add(shape, 'cubeSegments', 1, 8, 1).name('Сегменты фаски').onChange(onShapeChanged),
  ];
  const cylinderRows = [
    shapeFolder.add(shape, 'cylinderRadius', 0.35, 1.5, 0.01).name('Радиус').onChange(onShapeChanged),
    shapeFolder.add(shape, 'cylinderHeight', 0.7, 3.4, 0.01).name('Высота').onChange(onShapeChanged),
    shapeFolder.add(shape, 'cylinderSegments', 12, 144, 2).name('Сегменты').onChange(onShapeChanged),
  ];
  const knotRows = [
    shapeFolder.add(shape, 'knotRadius', 0.4, 1.15, 0.01).name('Радиус кольца').onChange(onShapeChanged),
    shapeFolder.add(shape, 'knotTube', 0.06, 0.42, 0.005).name('Труба').onChange(onShapeChanged),
    shapeFolder.add(shape, 'knotSegments', 64, 420, 4).name('Сегменты').onChange(onShapeChanged),
    shapeFolder.add(shape, 'knotRadialSegments', 6, 48, 1).name('Радиальные').onChange(onShapeChanged),
  ];

  controllers.shapeRows.set('sphere', sphereRows);
  controllers.shapeRows.set('cube', cubeRows);
  controllers.shapeRows.set('cylinder', cylinderRows);
  controllers.shapeRows.set('knot', knotRows);
  syncShapeControllers();

  /* ---- textures -------------------------------------------------------- */

  const texturesFolder = gui.addFolder('Текстуры');

  controllers.resolution = texturesFolder
    .add(state, 'resolution', {
      '256 × 256': 256,
      '512 × 512': 512,
      '1024 × 1024': 1024,
    })
    .name('Разрешение')
    .onChange(() => {
      updateSpecimenReadout();
      requestGeneration({ immediate: true });
    });

  controllers.seed = texturesFolder
    .add(state, 'seed', 1, 99999999, 1)
    .name('Seed')
    .onChange(() => {
      state.seed = sanitizeSeed(state.seed);
      updateSpecimenReadout();
      requestGeneration();
    });

  const textureChanged = () => requestGeneration();

  texturesFolder.add(state, 'patternScale', 0.7, 12, 0.05).name('Масштаб узора').onFinishChange(textureChanged);
  texturesFolder.add(state, 'detail', 0, 1, 0.01).name('Детализация').onFinishChange(textureChanged);
  texturesFolder.add(state, 'dirt', 0, 1, 0.01).name('Загрязнение').onFinishChange(textureChanged);
  texturesFolder.add(state, 'wear', 0, 1, 0.01).name('Износ').onFinishChange(textureChanged);
  texturesFolder.add(state, 'contrast', 0, 1, 0.01).name('Контраст').onFinishChange(textureChanged);
  texturesFolder.add(state, 'bump', 0, 1, 0.01).name('Рельеф / bump').onFinishChange(textureChanged);

  const paletteFolder = texturesFolder.addFolder('Палитра');
  controllers.palette = [
    ['base', 'База'],
    ['secondary', 'Светлый тон'],
    ['accent', 'Акцент'],
    ['emissive', 'Свечение'],
  ].map(([property, label]) =>
    paletteFolder.addColor(state.palette, property).name(label).onFinishChange(textureChanged),
  );
  paletteFolder.close();

  const textureActions = {
    randomizeSeed() {
      state.seed = createRandomSeed();
      controllers.seed?.updateDisplay();
      updateSpecimenReadout();
      requestGeneration({ immediate: true });
    },
    regenerate() {
      requestGeneration({ immediate: true });
    },
  };

  texturesFolder.add(textureActions, 'randomizeSeed').name('Случайный seed');
  texturesFolder.add(textureActions, 'regenerate').name('Перегенерировать');

  /* ---- export ---------------------------------------------------------- */

  const exportFolder = gui.addFolder('Экспорт');

  exportFolder
    .add(state.exportOptions, 'filename')
    .name('Имя файла')
    .onFinishChange((value) => {
      const next = String(value ?? '').trim();
      if (!next) {
        state.exportOptions.filename = DEFAULTS.filename;
        exportFolder.controllers?.[0]?.updateDisplay?.();
      }
    });

  exportFolder
    .add(state.exportOptions, 'maxTextureSize', {
      '1024 px': 1024,
      '2048 px': 2048,
      '4096 px': 4096,
    })
    .name('Макс. текстура');

  exportFolder.add(state.exportOptions, 'download').name('Скачать сразу');

  const exportActions = {
    exportGLB() {
      void exportAsset();
    },
  };
  controllers.exportButton = exportFolder.add(exportActions, 'exportGLB').name('Экспортировать .GLB');
  controllers.exportButton.domElement.classList.add('export-action');

  /* ---- scene ----------------------------------------------------------- */

  const sceneFolder = gui.addFolder('Сцена');

  sceneFolder
    .add(state.scene, 'exposure', 0.4, 2, 0.01)
    .name('Экспозиция')
    .onChange((value) => engine?.setExposure(value));

  sceneFolder
    .add(state.scene, 'environment', 0, 3, 0.02)
    .name('Окружение')
    .onChange((value) => engine?.setEnvironmentIntensity(value));

  sceneFolder
    .add(state.scene, 'autoRotate')
    .name('Автовращение')
    .onChange((value) => engine?.setAutoRotate(value));

  sceneFolder
    .add(state.scene, 'grid')
    .name('Сетка')
    .onChange((value) => engine?.setGridVisible(value));

  sceneFolder
    .add(state.scene, 'plinth')
    .name('Подиум')
    .onChange((value) => engine?.setPlinthVisible(value));

  sceneFolder
    .add(state.scene, 'dust')
    .name('Пыль')
    .onChange((value) => engine?.setDustVisible(value));

  const sceneActions = {
    resetView() {
      engine?.resetView();
      engine?.setAutoRotate(state.scene.autoRotate);
    },
  };
  sceneFolder.add(sceneActions, 'resetView').name('Сбросить камеру');

  objectFolder.open();
  shapeFolder.close();
  texturesFolder.open();
  exportFolder.close();
  sceneFolder.close();

  updateBusyChrome();
}

/* -------------------------------------------------------------------------- */
/*  Global events                                                              */
/* -------------------------------------------------------------------------- */

function setupGlobalEvents() {
  dom.buttonReset?.addEventListener('click', () => {
    engine?.resetView();
    engine?.setAutoRotate(state.scene.autoRotate);
  });

  dom.buttonExport?.addEventListener('click', () => {
    void exportAsset();
  });

  dom.loaderRetry?.addEventListener('click', () => window.location.reload());

  const dockHeader = dom.controlDock?.querySelector('.dock-header');
  dockHeader?.addEventListener('click', () => {
    if (window.innerWidth <= 920) dom.controlDock.classList.toggle('is-collapsed');
  });

  window.addEventListener('resize', () => {
    if (window.innerWidth > 920) dom.controlDock?.classList.remove('is-collapsed');
  });

  document.addEventListener('keydown', (event) => {
    const target = event.target;
    const typing =
      target instanceof HTMLElement &&
      (target.tagName === 'INPUT' || target.tagName === 'TEXTAREA' || target.tagName === 'SELECT');

    if (event.key === 'Escape' && dom.mapDialog?.open) {
      dom.mapDialog.close();
      return;
    }

    if (!typing && (event.key === 'r' || event.key === 'R' || event.key === 'к' || event.key === 'К')) {
      engine?.resetView();
      engine?.setAutoRotate(state.scene.autoRotate);
    }
  });
}

/* -------------------------------------------------------------------------- */
/*  Bootstrap                                                                  */
/* -------------------------------------------------------------------------- */

async function bootstrap() {
  buildQuickControls();
  setupMapInspector();
  setupDialogs();
  setupGlobalEvents();
  updateChrome();
  updateBusyChrome();

  setLoaderProgress(1, 'BOOT', 'Инициализируем WebGL и студийное освещение…');
  setProgressUi(0, 'Инициализация студии');

  try {
    engine = new CoreEngine(dom.viewport, {
      seed: state.seed,
      exposure: state.scene.exposure,
      environmentIntensity: state.scene.environment,
    });

    engine.setGridVisible(state.scene.grid);
    engine.setPlinthVisible(state.scene.plinth);
    engine.setDustVisible(state.scene.dust);
    engine.setAutoRotate(state.scene.autoRotate);

    textureGenerator = new TextureGenerator({
      renderer: engine.renderer,
      seed: state.seed,
      resolution: state.resolution,
    });

    setupGui();
    buildPreviewProbe();

    await runInitialGeneration();
  } catch (error) {
    if (!dom.loader?.classList.contains('is-error')) showBootError(error);
  }
}

/* -------------------------------------------------------------------------- */
/*  Debug bridge                                                               */
/* -------------------------------------------------------------------------- */

// Exposed intentionally for local exploration from the browser console.
window.__MATERIAL_LAB__ = {
  get engine() {
    return engine;
  },
  get generator() {
    return textureGenerator;
  },
  get textureSet() {
    return currentSet;
  },
  get lastExport() {
    return lastExportResult;
  },
  get ready() {
    return appReady;
  },
  state,
  studios: { CoreEngine, TextureGenerator },
  requestGeneration,
  exportAsset,
  redraw() {
    if (!engine) return null;
    engine.renderer.render(engine.scene, engine.camera);
    return engine.renderer.domElement.toDataURL('image/png');
  },
};

bootstrap();



