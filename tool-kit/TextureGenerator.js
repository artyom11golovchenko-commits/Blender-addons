/**
 * Procedural Asset & Texture Studio
 * TextureGenerator.js — tileable PBR material synthesis on hidden 2D canvases.
 *
 * Every pattern is evaluated in JavaScript, written into ImageData and then
 * uploaded as a Three.js CanvasTexture. All maps share the same UV space, wrap
 * seamlessly and survive GLTFExporter as embedded PNG images.
 *
 * Algorithms implemented here:
 *  - periodic classic Perlin gradient noise
 *  - 4D simplex noise mapped onto a UV torus (true seamless simplex)
 *  - wrapped Voronoi F1/F2 cells
 *  - domain warping, fBm, ridged multifractal and anisotropic fields
 *  - height-to-tangent-space-normal conversion
 *  - style-specific PBR re-synthesis (not a post-process shader)
 *
 * The 4D simplex routine is adapted from Stefan Gustavson's reference
 * implementation via Jonas Wagner's MIT-licensed simplex-noise package.
 */

import * as THREE from 'three';
import { Mulberry32, hashSeed } from './CoreEngine.js';

/* -------------------------------------------------------------------------- */
/*  Constants and small math helpers                                           */
/* -------------------------------------------------------------------------- */

const TAU = Math.PI * 2;
const SQRT5 = Math.sqrt(5);
const F4 = (SQRT5 - 1) / 4;
const G4 = (5 - SQRT5) / 20;

const clamp = (value, min, max) => (value < min ? min : value > max ? max : value);
const saturate = (value) => clamp(value, 0, 1);
const lerp = (a, b, t) => a + (b - a) * t;
const fract = (value) => value - Math.floor(value);
const mod = (value, divisor) => ((value % divisor) + divisor) % divisor;

function smoothstep(edge0, edge1, value) {
  if (edge0 === edge1) return value < edge0 ? 0 : 1;
  const t = saturate((value - edge0) / (edge1 - edge0));
  return t * t * (3 - 2 * t);
}

function fade(value) {
  return value * value * value * (value * (value * 6 - 15) + 10);
}

function parseHexColor(input, fallback = '#808080') {
  let raw = String(input ?? '').trim().replace(/^#/, '');
  if (raw.length === 3) raw = raw.split('').map((char) => char + char).join('');
  if (!/^[0-9a-f]{6}$/i.test(raw)) {
    return parseHexColor(fallback, '#808080');
  }
  const value = Number.parseInt(raw, 16);
  return {
    r: (value >> 16) & 255,
    g: (value >> 8) & 255,
    b: value & 255,
    hex: `#${raw.toLowerCase()}`,
  };
}

function byte(value) {
  return Math.round(clamp(value, 0, 255));
}

function mixChannel(a, b, t) {
  return a + (b - a) * t;
}

function adjustContrast(channel, amount) {
  return 128 + (channel - 128) * amount;
}

function adjustSaturation(r, g, b, amount) {
  const luminance = r * 0.2126 + g * 0.7152 + b * 0.0722;
  return [
    luminance + (r - luminance) * amount,
    luminance + (g - luminance) * amount,
    luminance + (b - luminance) * amount,
  ];
}

function makeCanvas(width, height = width) {
  const canvas = document.createElement('canvas');
  canvas.width = width;
  canvas.height = height;
  return canvas;
}

function putImageData(canvas, data, width, height = width) {
  const context = canvas.getContext('2d', { willReadFrequently: true });
  context.putImageData(new ImageData(data, width, height), 0, 0);
  return canvas;
}

function makeBlackCanvas(size = 4) {
  const canvas = makeCanvas(size, size);
  const context = canvas.getContext('2d');
  context.fillStyle = '#000';
  context.fillRect(0, 0, size, size);
  return canvas;
}

function makeCancelledError() {
  const error = new Error('Генерация текстуры была отменена более новым запросом.');
  error.name = 'AbortError';
  error.code = 'TEXTURE_JOB_CANCELLED';
  return error;
}

async function yieldToBrowser() {
  if (typeof globalThis.scheduler?.yield === 'function') {
    await globalThis.scheduler.yield();
    return;
  }
  await new Promise((resolve) => window.setTimeout(resolve, 0));
}

/* -------------------------------------------------------------------------- */
/*  NoiseKit — deterministic periodic Perlin, seamless simplex, Voronoi       */
/* -------------------------------------------------------------------------- */

const GRAD2 = new Float32Array([
  1, 0,
  -1, 0,
  0, 1,
  0, -1,
  0.7071067811865476, 0.7071067811865476,
  -0.7071067811865476, 0.7071067811865476,
  0.7071067811865476, -0.7071067811865476,
  -0.7071067811865476, -0.7071067811865476,
]);

const GRAD4 = new Float32Array([
  0, 1, 1, 1, 0, 1, 1, -1, 0, 1, -1, 1, 0, 1, -1, -1,
  0, -1, 1, 1, 0, -1, 1, -1, 0, -1, -1, 1, 0, -1, -1, -1,
  1, 0, 1, 1, 1, 0, 1, -1, 1, 0, -1, 1, 1, 0, -1, -1,
  -1, 0, 1, 1, -1, 0, 1, -1, -1, 0, -1, 1, -1, 0, -1, -1,
  1, 1, 0, 1, 1, 1, 0, -1, 1, -1, 0, 1, 1, -1, 0, -1,
  -1, 1, 0, 1, -1, 1, 0, -1, -1, -1, 0, 1, -1, -1, 0, -1,
  1, 1, 1, 0, 1, 1, -1, 0, 1, -1, 1, 0, 1, -1, -1, 0,
  -1, 1, 1, 0, -1, 1, -1, 0, -1, -1, 1, 0, -1, -1, -1, 0,
]);

export class NoiseKit {
  constructor(seed = 1) {
    this.seed = seed >>> 0;
    this._rng = new Mulberry32((this.seed ^ 0x9e3779b9) >>> 0);

    const permutation = new Uint8Array(512);
    for (let i = 0; i < 256; i++) permutation[i] = i;
    for (let i = 255; i > 0; i--) {
      const swap = this._rng.int(0, i);
      const temporary = permutation[i];
      permutation[i] = permutation[swap];
      permutation[swap] = temporary;
    }
    for (let i = 0; i < 256; i++) permutation[i + 256] = permutation[i];
    this.perm = permutation;

    this.grad2x = new Float32Array(512);
    this.grad2y = new Float32Array(512);
    this.grad4x = new Float32Array(512);
    this.grad4y = new Float32Array(512);
    this.grad4z = new Float32Array(512);
    this.grad4w = new Float32Array(512);

    for (let i = 0; i < 512; i++) {
      const gradient2 = (this.perm[i] & 7) * 2;
      this.grad2x[i] = GRAD2[gradient2];
      this.grad2y[i] = GRAD2[gradient2 + 1];

      const gradient4 = (this.perm[i] & 31) * 4;
      this.grad4x[i] = GRAD4[gradient4];
      this.grad4y[i] = GRAD4[gradient4 + 1];
      this.grad4z[i] = GRAD4[gradient4 + 2];
      this.grad4w[i] = GRAD4[gradient4 + 3];
    }

    this._voronoiResult = {
      f1: 0,
      f2: 0,
      edge: 0,
      id: 0,
      cx: 0,
      cy: 0,
      x: 0,
      y: 0,
    };

    this._fieldCache = new Map();
  }

  /* ---- hashing ---------------------------------------------------------- */

  hash01(x, y = 0, z = 0) {
    let h = (this.seed ^ 0x9e3779b9) >>> 0;
    h = Math.imul(h ^ (x | 0), 0x27d4eb2d);
    h = Math.imul(h ^ (y | 0), 0x165667b1);
    h = Math.imul(h ^ (z | 0), 0x9e3779b1);
    h ^= h >>> 15;
    h = Math.imul(h, 0x85ebca6b);
    h ^= h >>> 13;
    h = Math.imul(h, 0xc2b2ae35);
    h ^= h >>> 16;
    return (h >>> 0) / 4294967296;
  }

  _octaveOffset(salt, axis) {
    return (this.hash01(this.seed, salt, axis + 17) - 0.5) * 97.31;
  }

  _gradientIndex(ix, iy) {
    return (ix & 255) + this.perm[iy & 255];
  }

  /* ---- periodic Perlin gradient noise ---------------------------------- */

  /**
   * Classic quintic Perlin noise. When periodX/periodY are integers the
   * function is exactly periodic in those periods, which makes the resulting
   * texture tileable without edge blending.
   */
  perlin(x, y, periodX = 0, periodY = 0) {
    const x0 = Math.floor(x);
    const y0 = Math.floor(y);
    const xf = x - x0;
    const yf = y - y0;

    const wx0 = periodX ? mod(x0, periodX) : x0;
    const wy0 = periodY ? mod(y0, periodY) : y0;
    const wx1 = periodX ? mod(x0 + 1, periodX) : x0 + 1;
    const wy1 = periodY ? mod(y0 + 1, periodY) : y0 + 1;

    const g00 = this._gradientIndex(wx0, wy0);
    const g10 = this._gradientIndex(wx1, wy0);
    const g01 = this._gradientIndex(wx0, wy1);
    const g11 = this._gradientIndex(wx1, wy1);

    const n00 = this.grad2x[g00] * xf + this.grad2y[g00] * yf;
    const n10 = this.grad2x[g10] * (xf - 1) + this.grad2y[g10] * yf;
    const n01 = this.grad2x[g01] * xf + this.grad2y[g01] * (yf - 1);
    const n11 = this.grad2x[g11] * (xf - 1) + this.grad2y[g11] * (yf - 1);

    const u = fade(xf);
    const v = fade(yf);
    const nx0 = lerp(n00, n10, u);
    const nx1 = lerp(n01, n11, u);
    return lerp(nx0, nx1, v) * 1.42;
  }

  /**
   * Fractional Brownian motion built from the periodic Perlin field.
   * Octave frequencies are integers, therefore every octave stays tileable.
   */
  fbm2(x, y, frequencyX, frequencyY, octaves = 3, gain = 0.5, salt = 0) {
    const baseX = Math.max(1, Math.round(frequencyX));
    const baseY = Math.max(1, Math.round(frequencyY));
    let amplitude = 1;
    let total = 0;
    let normalization = 0;

    for (let octave = 0; octave < octaves; octave++) {
      const multiplier = 2 ** octave;
      const fx = Math.max(1, baseX * multiplier);
      const fy = Math.max(1, baseY * multiplier);
      const offsetX = this._octaveOffset(salt + octave * 13, 1);
      const offsetY = this._octaveOffset(salt + octave * 13, 2);
      const value = this.perlin(x * fx + offsetX, y * fy + offsetY, fx, fy);
      total += value * amplitude;
      normalization += amplitude;
      amplitude *= gain;
    }

    return normalization > 0 ? total / normalization : 0;
  }

  /**
   * Ridged multifractal in the 0..1 range. Excellent for cracks, veins,
   * scratches and worm-eaten edges.
   */
  ridged2(x, y, frequencyX, frequencyY, octaves = 3, salt = 0) {
    const baseX = Math.max(1, Math.round(frequencyX));
    const baseY = Math.max(1, Math.round(frequencyY));
    let amplitude = 1;
    let total = 0;
    let normalization = 0;

    for (let octave = 0; octave < octaves; octave++) {
      const multiplier = 2 ** octave;
      const fx = Math.max(1, baseX * multiplier);
      const fy = Math.max(1, baseY * multiplier);
      const offsetX = this._octaveOffset(salt + octave * 19, 3);
      const offsetY = this._octaveOffset(salt + octave * 19, 4);
      const value = this.perlin(x * fx + offsetX, y * fy + offsetY, fx, fy);
      const ridge = Math.max(0, 1 - Math.abs(value));
      total += ridge * ridge * amplitude;
      normalization += amplitude;
      amplitude *= 0.52;
    }

    return normalization > 0 ? total / normalization : 0;
  }

  /* ---- 4D simplex noise ------------------------------------------------ */

  simplex4D(x, y, z, w) {
    let n0 = 0;
    let n1 = 0;
    let n2 = 0;
    let n3 = 0;
    let n4 = 0;

    const s = (x + y + z + w) * F4;
    const i = Math.floor(x + s);
    const j = Math.floor(y + s);
    const k = Math.floor(z + s);
    const l = Math.floor(w + s);
    const t = (i + j + k + l) * G4;

    const X0 = i - t;
    const Y0 = j - t;
    const Z0 = k - t;
    const W0 = l - t;
    const x0 = x - X0;
    const y0 = y - Y0;
    const z0 = z - Z0;
    const w0 = w - W0;

    let rankx = 0;
    let ranky = 0;
    let rankz = 0;
    let rankw = 0;
    if (x0 > y0) rankx++; else ranky++;
    if (x0 > z0) rankx++; else rankz++;
    if (x0 > w0) rankx++; else rankw++;
    if (y0 > z0) ranky++; else rankz++;
    if (y0 > w0) ranky++; else rankw++;
    if (z0 > w0) rankz++; else rankw++;

    const i1 = rankx >= 3 ? 1 : 0;
    const j1 = ranky >= 3 ? 1 : 0;
    const k1 = rankz >= 3 ? 1 : 0;
    const l1 = rankw >= 3 ? 1 : 0;
    const i2 = rankx >= 2 ? 1 : 0;
    const j2 = ranky >= 2 ? 1 : 0;
    const k2 = rankz >= 2 ? 1 : 0;
    const l2 = rankw >= 2 ? 1 : 0;
    const i3 = rankx >= 1 ? 1 : 0;
    const j3 = ranky >= 1 ? 1 : 0;
    const k3 = rankz >= 1 ? 1 : 0;
    const l3 = rankw >= 1 ? 1 : 0;

    const x1 = x0 - i1 + G4;
    const y1 = y0 - j1 + G4;
    const z1 = z0 - k1 + G4;
    const w1 = w0 - l1 + G4;
    const x2 = x0 - i2 + 2 * G4;
    const y2 = y0 - j2 + 2 * G4;
    const z2 = z0 - k2 + 2 * G4;
    const w2 = w0 - l2 + 2 * G4;
    const x3 = x0 - i3 + 3 * G4;
    const y3 = y0 - j3 + 3 * G4;
    const z3 = z0 - k3 + 3 * G4;
    const w3 = w0 - l3 + 3 * G4;
    const x4 = x0 - 1 + 4 * G4;
    const y4 = y0 - 1 + 4 * G4;
    const z4 = z0 - 1 + 4 * G4;
    const w4 = w0 - 1 + 4 * G4;

    const ii = i & 255;
    const jj = j & 255;
    const kk = k & 255;
    const ll = l & 255;

    let t0 = 0.6 - x0 * x0 - y0 * y0 - z0 * z0 - w0 * w0;
    if (t0 >= 0) {
      const gi = ii + this.perm[jj + this.perm[kk + this.perm[ll]]];
      t0 *= t0;
      n0 = t0 * t0 * (
        this.grad4x[gi] * x0 +
        this.grad4y[gi] * y0 +
        this.grad4z[gi] * z0 +
        this.grad4w[gi] * w0
      );
    }

    let t1 = 0.6 - x1 * x1 - y1 * y1 - z1 * z1 - w1 * w1;
    if (t1 >= 0) {
      const gi = ii + i1 + this.perm[jj + j1 + this.perm[kk + k1 + this.perm[ll + l1]]];
      t1 *= t1;
      n1 = t1 * t1 * (
        this.grad4x[gi] * x1 +
        this.grad4y[gi] * y1 +
        this.grad4z[gi] * z1 +
        this.grad4w[gi] * w1
      );
    }

    let t2 = 0.6 - x2 * x2 - y2 * y2 - z2 * z2 - w2 * w2;
    if (t2 >= 0) {
      const gi = ii + i2 + this.perm[jj + j2 + this.perm[kk + k2 + this.perm[ll + l2]]];
      t2 *= t2;
      n2 = t2 * t2 * (
        this.grad4x[gi] * x2 +
        this.grad4y[gi] * y2 +
        this.grad4z[gi] * z2 +
        this.grad4w[gi] * w2
      );
    }

    let t3 = 0.6 - x3 * x3 - y3 * y3 - z3 * z3 - w3 * w3;
    if (t3 >= 0) {
      const gi = ii + i3 + this.perm[jj + j3 + this.perm[kk + k3 + this.perm[ll + l3]]];
      t3 *= t3;
      n3 = t3 * t3 * (
        this.grad4x[gi] * x3 +
        this.grad4y[gi] * y3 +
        this.grad4z[gi] * z3 +
        this.grad4w[gi] * w3
      );
    }

    let t4 = 0.6 - x4 * x4 - y4 * y4 - z4 * z4 - w4 * w4;
    if (t4 >= 0) {
      const gi = ii + 1 + this.perm[jj + 1 + this.perm[kk + 1 + this.perm[ll + 1]]];
      t4 *= t4;
      n4 = t4 * t4 * (
        this.grad4x[gi] * x4 +
        this.grad4y[gi] * y4 +
        this.grad4z[gi] * z4 +
        this.grad4w[gi] * w4
      );
    }

    return 27 * (n0 + n1 + n2 + n3 + n4);
  }

  /**
   * Maps a 2D UV square onto a 4D torus and samples 4D simplex noise.
   * The result is truly seamless on both axes.
   */
  simplexTorus(u, v, frequency = 3, offset = 0) {
    const radius = Math.max(0.2, frequency / TAU);
    const angleU = u * TAU;
    const angleV = v * TAU;
    return this.simplex4D(
      Math.cos(angleU) * radius + offset * 0.137 + 11.3,
      Math.sin(angleU) * radius - offset * 0.171 - 4.7,
      Math.cos(angleV) * radius + offset * 0.193 + 2.9,
      Math.sin(angleV) * radius + offset * 0.231 + 7.1,
    );
  }

  /** Precomputes a low-resolution seamless simplex field for fast warping. */
  makeSimplexField(size, frequency, offset = 0, octaves = 2) {
    const key = `${size}:${frequency.toFixed(4)}:${offset.toFixed(4)}:${octaves}`;
    if (this._fieldCache.has(key)) return this._fieldCache.get(key);

    const data = new Float32Array(size * size);
    let totalAmplitude = 0;

    for (let y = 0; y < size; y++) {
      const v = (y + 0.5) / size;
      for (let x = 0; x < size; x++) {
        const u = (x + 0.5) / size;
        let value = 0;
        let amplitude = 1;
        let amplitudeSum = 0;
        for (let octave = 0; octave < octaves; octave++) {
          value += this.simplexTorus(u, v, frequency * 2 ** octave, offset + octave * 7.73) * amplitude;
          amplitudeSum += amplitude;
          amplitude *= 0.5;
        }
        data[y * size + x] = value / Math.max(0.0001, amplitudeSum);
      }
    }

    totalAmplitude += 1;
    const field = { size, data, totalAmplitude };
    this._fieldCache.set(key, field);
    return field;
  }

  sampleField(field, u, v) {
    if (!field) return 0;
    const size = field.size;
    const x = u * size - 0.5;
    const y = v * size - 0.5;
    const x0 = Math.floor(x);
    const y0 = Math.floor(y);
    const tx = x - x0;
    const ty = y - y0;
    const ix0 = mod(x0, size);
    const iy0 = mod(y0, size);
    const ix1 = mod(x0 + 1, size);
    const iy1 = mod(y0 + 1, size);
    const d = field.data;

    const a = d[iy0 * size + ix0];
    const b = d[iy0 * size + ix1];
    const c = d[iy1 * size + ix0];
    const e = d[iy1 * size + ix1];
    return lerp(lerp(a, b, tx), lerp(c, e, tx), ty);
  }

  /* ---- Voronoi --------------------------------------------------------- */

  voronoi(u, v, frequency = 4, jitter = 0.82, salt = 0) {
    const freq = Math.max(1, Math.round(frequency));
    const x = u * freq;
    const y = v * freq;
    const baseX = Math.floor(x);
    const baseY = Math.floor(y);

    let first = Infinity;
    let second = Infinity;
    let nearestId = 0;
    let nearestX = 0;
    let nearestY = 0;

    for (let offsetY = -1; offsetY <= 1; offsetY++) {
      for (let offsetX = -1; offsetX <= 1; offsetX++) {
        const cellX = baseX + offsetX;
        const cellY = baseY + offsetY;
        const wrappedX = mod(cellX, freq);
        const wrappedY = mod(cellY, freq);
        const randomX = this.hash01(wrappedX, wrappedY, salt * 3 + 1);
        const randomY = this.hash01(wrappedX, wrappedY, salt * 3 + 2);
        const featureX = cellX + 0.5 + (randomX - 0.5) * jitter;
        const featureY = cellY + 0.5 + (randomY - 0.5) * jitter;
        const dx = featureX - x;
        const dy = featureY - y;
        const distanceSq = dx * dx + dy * dy;

        if (distanceSq < first) {
          second = first;
          first = distanceSq;
          nearestId = this.hash01(wrappedX, wrappedY, salt * 3 + 3);
          nearestX = featureX;
          nearestY = featureY;
        } else if (distanceSq < second) {
          second = distanceSq;
        }
      }
    }

    const result = this._voronoiResult;
    result.f1 = Math.sqrt(first);
    result.f2 = Math.sqrt(Math.max(second, first));
    result.edge = result.f2 - result.f1;
    result.id = nearestId;
    result.cx = nearestX;
    result.cy = nearestY;
    result.x = x;
    result.y = y;
    return result;
  }
}

/* -------------------------------------------------------------------------- */
/*  Public presets                                                             */
/* -------------------------------------------------------------------------- */

export const TEXTURE_RESOLUTIONS = [256, 512, 1024];

export const STYLE_LABELS = {
  realistic: 'Реализм',
  lowpoly: 'Low-Poly',
  stylized: 'Stylized / Cartoon',
  voxel: 'Voxel / Blocky',
  scifi: 'Sci-Fi / Cyber',
};

export const STYLE_DESCRIPTIONS = {
  realistic: 'Плотный микрорельеф, натуральный износ и сложная PBR-структура.',
  lowpoly: 'Крупные цветовые пятна, чистые градиенты и почти без мелкого шума.',
  stylized: 'Мазки кисти, AO снизу вверх, тёплые края и гипертрофированный контраст.',
  voxel: 'Квантование UV в сетку 32×32, ступенчатый цвет и блочный рельеф.',
  scifi: 'Металлические панели, тёмные швы, фаски и неоновые светящиеся вставки.',
};

export const SURFACE_PRESETS = {
  wood: {
    id: 'wood',
    label: 'Дерево / Кора',
    title: 'OAK BARK',
    subtitle: 'Волокна · годовые кольца · трещины',
    palette: {
      base: '#513721',
      secondary: '#9a7450',
      accent: '#3f6038',
      emissive: '#ff9a54',
    },
  },
  stone: {
    id: 'stone',
    label: 'Камень / Бетон',
    title: 'BASALT VEIN',
    subtitle: 'Ячейки Вороного · сколы · зернистость',
    palette: {
      base: '#59636a',
      secondary: '#a6a69b',
      accent: '#9a9d74',
      emissive: '#55ffe0',
    },
  },
  metal: {
    id: 'metal',
    label: 'Металл / Ржавчина',
    title: 'OXIDIZED IRON',
    subtitle: 'Шлифовка · царапины · окислы',
    palette: {
      base: '#687782',
      secondary: '#2f383e',
      accent: '#9b5d37',
      emissive: '#5df6ff',
    },
  },
  painted: {
    id: 'painted',
    label: 'Hand-painted',
    title: 'PAINTED RELIC',
    subtitle: 'Градиенты · мазки · потёртые края',
    palette: {
      base: '#a94a3d',
      secondary: '#d0a36a',
      accent: '#eadfc2',
      emissive: '#ffd36d',
    },
  },
};

const STYLE_RECIPES = {
  realistic: {
    raw: 1,
    colorLevels: 0,
    normalFactor: 1.15,
    verticalAo: 0.05,
    brush: 0,
    voxelBlocks: 0,
    saturation: 1.03,
    contrastBoost: 0.5,
    roughnessNoise: 1,
  },
  lowpoly: {
    raw: 0.28,
    colorLevels: 13,
    normalFactor: 0.42,
    verticalAo: 0.03,
    brush: 0,
    voxelBlocks: 0,
    saturation: 0.94,
    contrastBoost: 0.18,
    roughnessNoise: 0.4,
  },
  stylized: {
    raw: 0.72,
    colorLevels: 0,
    normalFactor: 0.9,
    verticalAo: 0.52,
    brush: 0.82,
    voxelBlocks: 0,
    saturation: 1.16,
    contrastBoost: 0.85,
    roughnessNoise: 0.8,
  },
  voxel: {
    raw: 0.4,
    colorLevels: 11,
    normalFactor: 0.82,
    verticalAo: 0.16,
    brush: 0,
    voxelBlocks: 32,
    saturation: 1.02,
    contrastBoost: 0.4,
    roughnessNoise: 0.45,
  },
  scifi: {
    raw: 0.58,
    colorLevels: 0,
    normalFactor: 1.05,
    verticalAo: 0.1,
    brush: 0,
    voxelBlocks: 0,
    saturation: 0.92,
    contrastBoost: 0.62,
    roughnessNoise: 0.7,
  },
};

export const DEFAULT_TEXTURE_OPTIONS = {
  seed: 814731,
  resolution: 512,
  surface: 'stone',
  style: 'stylized',
  patternScale: 3.4,
  detail: 0.68,
  dirt: 0.32,
  wear: 0.36,
  contrast: 0.45,
  bump: 0.72,
  palette: null,
};

const EMPTY_SAMPLE = {
  r: 0,
  g: 0,
  b: 0,
  height: 0.5,
  roughness: 0.7,
  metalness: 0,
  er: 0,
  eg: 0,
  eb: 0,
};

/* -------------------------------------------------------------------------- */
/*  TextureSet                                                                 */
/* -------------------------------------------------------------------------- */

export class TextureSet {
  constructor({
    seed,
    seedHash,
    surface,
    style,
    resolution,
    options,
    palette,
    textures,
    canvases,
    hasEmission,
    elapsedMs,
    bakedNormalScale,
  }) {
    this.seed = seed;
    this.seedHash = seedHash;
    this.surface = surface;
    this.style = style;
    this.resolution = resolution;
    this.options = options;
    this.palette = palette;
    this.textures = textures;
    this.canvases = canvases;
    this.hasEmission = hasEmission;
    this.elapsedMs = elapsedMs;
    this.bakedNormalScale = bakedNormalScale;
    this.disposed = false;

    this.textureCount = Object.values(textures).filter(Boolean).length;
    this.mapCount = this.textureCount;
    this.approxGpuBytes = resolution * resolution * 4 * this.textureCount;
    this.material = createMaterialFromTextureSet(this);
  }

  getMapEntries() {
    return [
      {
        key: 'albedo',
        label: 'ALBEDO',
        description: 'Base color / sRGB',
        canvas: this.canvases.albedo,
        texture: this.textures.albedo,
        active: true,
      },
      {
        key: 'normal',
        label: 'NORMAL',
        description: 'Tangent space / OpenGL',
        canvas: this.canvases.normal,
        texture: this.textures.normal,
        active: true,
      },
      {
        key: 'roughness',
        label: 'ROUGHNESS',
        description: 'G channel of glTF MR',
        canvas: this.canvases.roughness,
        texture: this.textures.roughness,
        active: true,
      },
      {
        key: 'metalness',
        label: 'METALNESS',
        description: 'B channel of glTF MR',
        canvas: this.canvases.metalness,
        texture: this.textures.metalness,
        active: true,
      },
      {
        key: 'emissive',
        label: 'EMISSIVE',
        description: this.hasEmission ? 'Neon inserts' : 'Not used by this style',
        canvas: this.canvases.emissive,
        texture: this.textures.emissive,
        active: this.hasEmission,
      },
    ];
  }

  dispose() {
    if (this.disposed) return;
    this.disposed = true;

    for (const texture of Object.values(this.textures)) {
      texture?.dispose?.();
    }

    this.material?.dispose?.();

    for (const canvas of Object.values(this.canvases)) {
      if (!canvas) continue;
      canvas.width = 1;
      canvas.height = 1;
    }
  }
}

/**
 * Builds a MeshStandardMaterial from a TextureSet.
 * The normal map already contains the requested bump strength, so normalScale
 * stays at 1.0. glTF will bake the same values into the exported material.
 */
export function createMaterialFromTextureSet(textureSet, overrides = {}) {
  const { textures, style, surface, resolution, seed, palette } = textureSet;
  const hasEmission = Boolean(textures.emissive);

  const material = new THREE.MeshStandardMaterial({
    name: `PAS_${surface}_${style}_${textureSet.seedHash.toString(16)}`,
    color: 0xffffff,
    map: textures.albedo,
    normalMap: textures.normal ?? null,
    roughnessMap: textures.roughness ?? null,
    metalnessMap: textures.metalness ?? null,
    roughness: 1,
    metalness: 1,
    normalScale: new THREE.Vector2(1, 1),
    emissive: new THREE.Color(hasEmission ? 0xffffff : 0x000000),
    emissiveMap: textures.emissive ?? null,
    emissiveIntensity: hasEmission ? 2.4 : 0,
    envMapIntensity:
      style === 'scifi' ? 1.28 : style === 'stylized' ? 0.96 : style === 'lowpoly' ? 0.76 : 1.06,
    side: THREE.FrontSide,
  });

  material.userData.procedural = {
    studio: 'Procedural Asset & Texture Studio',
    surface,
    style,
    seed,
    resolution,
    palette: {
      base: palette.base.hex,
      secondary: palette.secondary.hex,
      accent: palette.accent.hex,
      emissive: palette.emissive.hex,
    },
    maps: Object.keys(textures).filter((key) => Boolean(textures[key])),
  };

  if (overrides && typeof overrides === 'object') {
    Object.assign(material, overrides);
    if (overrides.normalScale !== undefined) {
      const value = overrides.normalScale;
      material.normalScale =
        value?.isVector2 ? value.clone() : new THREE.Vector2(Number(value) || 1, Number(value) || 1);
    }
  }

  material.needsUpdate = true;
  return material;
}

/* -------------------------------------------------------------------------- */
/*  TextureGenerator                                                           */
/* -------------------------------------------------------------------------- */

export class TextureGenerator {
  /**
   * @param {{
   *   renderer?: THREE.WebGLRenderer|null,
   *   seed?: number|string,
   *   resolution?: number,
   *   onProgress?: Function|null
   * }} options
   */
  constructor(options = {}) {
    this.renderer = options.renderer ?? null;
    this.defaultSeed = options.seed ?? DEFAULT_TEXTURE_OPTIONS.seed;
    this.defaultResolution = TEXTURE_RESOLUTIONS.includes(Number(options.resolution))
      ? Number(options.resolution)
      : DEFAULT_TEXTURE_OPTIONS.resolution;
    this.onProgress = options.onProgress ?? null;
    this.maxAnisotropy = Math.min(
      16,
      this.renderer?.capabilities?.getMaxAnisotropy?.() ?? 8,
    );
    this._jobId = 0;
    this._disposed = false;
    this.activeJobId = null;
    this.lastSet = null;
  }

  /**
   * Resolves arbitrary UI state into a complete, validated generation plan.
   * It is deliberately side-effect free and can be used to drive readouts.
   */
  resolveOptions(options = {}) {
    const surfaceId = SURFACE_PRESETS[options.surface] ? options.surface : DEFAULT_TEXTURE_OPTIONS.surface;
    const styleId = STYLE_RECIPES[options.style] ? options.style : DEFAULT_TEXTURE_OPTIONS.style;
    const surfacePreset = SURFACE_PRESETS[surfaceId];

    const rawPalette = {
      ...surfacePreset.palette,
      ...(options.palette ?? {}),
    };
    const palette = {
      base: parseHexColor(rawPalette.base, surfacePreset.palette.base),
      secondary: parseHexColor(rawPalette.secondary, surfacePreset.palette.secondary),
      accent: parseHexColor(rawPalette.accent, surfacePreset.palette.accent),
      emissive: parseHexColor(rawPalette.emissive, surfacePreset.palette.emissive),
    };

    const requestedResolution = Number(options.resolution ?? this.defaultResolution);
    const resolution = TEXTURE_RESOLUTIONS.includes(requestedResolution)
      ? requestedResolution
      : this.defaultResolution;

    const seed = options.seed ?? this.defaultSeed;
    const seedHash = hashSeed(seed);
    const numberOption = (key, fallback, min, max) => {
      const value = Number(options[key]);
      return clamp(Number.isFinite(value) ? value : fallback, min, max);
    };

    return {
      seed,
      seedHash,
      surface: surfaceId,
      style: styleId,
      resolution,
      patternScale: numberOption('patternScale', DEFAULT_TEXTURE_OPTIONS.patternScale, 0.7, 12),
      detail: numberOption('detail', DEFAULT_TEXTURE_OPTIONS.detail, 0, 1),
      dirt: numberOption('dirt', DEFAULT_TEXTURE_OPTIONS.dirt, 0, 1),
      wear: numberOption('wear', DEFAULT_TEXTURE_OPTIONS.wear, 0, 1),
      contrast: numberOption('contrast', DEFAULT_TEXTURE_OPTIONS.contrast, 0, 1),
      bump: numberOption('bump', DEFAULT_TEXTURE_OPTIONS.bump, 0, 1),
      palette,
      paletteHex: {
        base: palette.base.hex,
        secondary: palette.secondary.hex,
        accent: palette.accent.hex,
        emissive: palette.emissive.hex,
      },
      recipe: STYLE_RECIPES[styleId],
    };
  }

  _buildContext(options) {
    const noise = new NoiseKit(options.seedHash);
    const scale = options.patternScale;

    const frequencies = {
      // Wood: high X frequency, low Y frequency => long vertical fibres.
      woodFiberX: clamp(Math.round(2 + scale * 2.6), 3, 48),
      woodFiberY: clamp(Math.round(1 + scale * 0.55), 1, 12),
      woodPoreX: clamp(Math.round(10 + scale * 10), 12, 130),
      woodPoreY: clamp(Math.round(4 + scale * 2), 4, 40),
      woodRings: clamp(Math.round(2 + scale * 0.9), 2, 16),
      woodCrackX: clamp(Math.round(2 + scale * 1.1), 3, 20),
      woodCrackY: clamp(Math.round(1 + scale * 0.35), 1, 8),
      woodMacro: clamp(Math.round(1 + scale * 0.6), 2, 10),

      // Stone: frequency here is the number of Voronoi cells per tile.
      stoneCells: clamp(Math.round(2 + scale * 1.05), 3, 16),
      stoneMacro: clamp(Math.round(3 + scale * 1.1), 4, 18),
      stoneGrain: clamp(Math.round(28 + scale * 8), 24, 100),
      stoneChip: clamp(Math.round(5 + scale * 1.8), 6, 30),

      // Metal: strongly anisotropic brushed/scratch fields.
      metalBrushX: clamp(Math.round(1 + scale * 0.35), 1, 8),
      metalBrushY: clamp(Math.round(18 + scale * 10), 18, 120),
      metalRust: clamp(Math.round(2 + scale * 1.2), 3, 16),
      metalScratchX1: clamp(Math.round(6 + scale * 2), 6, 30),
      metalScratchY1: clamp(Math.round(1 + scale * 0.7), 1, 10),
      metalScratchX2: clamp(Math.round(3 + scale * 1.2), 3, 20),
      metalScratchY2: clamp(Math.round(7 + scale * 2), 7, 30),
      metalMicro: clamp(Math.round(60 + scale * 20), 50, 180),

      // Hand-painted: broad washes plus directional brush ridges.
      paintMacroX: clamp(Math.round(2 + scale * 1.1), 3, 14),
      paintMacroY: clamp(Math.round(2 + scale * 0.9), 2, 12),
      paintBrushX: clamp(Math.round(9 + scale * 2.5), 8, 40),
      paintBrushY: clamp(Math.round(3 + scale * 1.1), 2, 16),
      paintEdge: clamp(Math.round(7 + scale * 2), 8, 36),
      paintFine: clamp(Math.round(45 + scale * 18), 40, 160),
    };

    return {
      ...options,
      options,
      noise,
      style: options.style,
      surface: options.surface,
      recipe: options.recipe,
      frequencies,
      palette: options.palette,
      warpA: noise.makeSimplexField(96, 2.15, 9.3, 2),
      warpB: noise.makeSimplexField(96, 4.35, 31.7, 2),
      phase: noise.hash01(7, 13, 21) * TAU,
    };
  }

  async generate(rawOptions = {}, callbacks = {}) {
    if (this._disposed) throw new Error('TextureGenerator уже уничтожен.');
    const options = this.resolveOptions(rawOptions);
    const jobId = ++this._jobId;
    this.activeJobId = jobId;

    const startedAt = performance.now();
    const progressHandler = callbacks.onProgress ?? this.onProgress;
    const report = (phase, progress, label) => {
      if (jobId !== this._jobId) return;
      const payload = {
        jobId,
        phase,
        progress: clamp(progress, 0, 1),
        label,
        resolution: options.resolution,
      };
      try {
        progressHandler?.(payload);
      } catch (error) {
        console.warn('TextureGenerator progress callback failed:', error);
      }
    };
    const assertCurrent = () => {
      if (this._disposed || jobId !== this._jobId) throw makeCancelledError();
    };

    try {
      report('prepare', 0.01, 'Подготовка процедурных полей');
      await yieldToBrowser();
      assertCurrent();

      const context = this._buildContext(options);
      const resolution = options.resolution;
      const pixelCount = resolution * resolution;
      const isVoxel = options.style === 'voxel';
      const blockSize = isVoxel ? Math.max(4, Math.floor(resolution / 32)) : 1;

      const albedoData = new Uint8ClampedArray(pixelCount * 4);
      const heightData = new Float32Array(pixelCount);
      const roughnessData = new Uint8ClampedArray(pixelCount * 4);
      const metalnessData = new Uint8ClampedArray(pixelCount * 4);
      const emissiveData =
        options.style === 'scifi' ? new Uint8ClampedArray(pixelCount * 4) : null;

      const sample = { ...EMPTY_SAMPLE };
      const cacheSample = { ...EMPTY_SAMPLE };
      let cachedVoxelKey = -1;
      let hasEmission = false;
      let chunkStart = performance.now();

      report('surface', 0.07, 'Синтез поверхностного слоя');

      for (let y = 0; y < resolution; y++) {
        for (let x = 0; x < resolution; x++) {
          let sampleU;
          let sampleV;

          if (isVoxel) {
            const blockX = Math.floor(x / blockSize);
            const blockY = Math.floor(y / blockSize);
            const blockKey = blockY * 1024 + blockX;
            if (blockKey !== cachedVoxelKey) {
              const centerX = blockX * blockSize + blockSize * 0.5;
              const centerY = blockY * blockSize + blockSize * 0.5;
              sampleU = (centerX + 0.5) / resolution;
              sampleV = 1 - (centerY + 0.5) / resolution;

              this._sampleSurface(context, sampleU, sampleV, sample);
              this._applyStyle(context, sampleU, sampleV, sample);
              this._applyColorGrade(context, sample);

              Object.assign(cacheSample, sample);
              cachedVoxelKey = blockKey;
            }
            Object.assign(sample, cacheSample);
          } else {
            sampleU = (x + 0.5) / resolution;
            sampleV = 1 - (y + 0.5) / resolution;
            this._sampleSurface(context, sampleU, sampleV, sample);
            this._applyStyle(context, sampleU, sampleV, sample);
            this._applyColorGrade(context, sample);
          }

          const index = y * resolution + x;
          const offset = index * 4;
          const r = byte(sample.r);
          const g = byte(sample.g);
          const b = byte(sample.b);

          albedoData[offset] = r;
          albedoData[offset + 1] = g;
          albedoData[offset + 2] = b;
          albedoData[offset + 3] = 255;

          heightData[index] = saturate(sample.height);

          const roughness = byte(sample.roughness * 255);
          roughnessData[offset] = roughness;
          roughnessData[offset + 1] = roughness;
          roughnessData[offset + 2] = roughness;
          roughnessData[offset + 3] = 255;

          const metalness = byte(sample.metalness * 255);
          metalnessData[offset] = metalness;
          metalnessData[offset + 1] = metalness;
          metalnessData[offset + 2] = metalness;
          metalnessData[offset + 3] = 255;

          if (emissiveData) {
            const er = byte(sample.er);
            const eg = byte(sample.eg);
            const eb = byte(sample.eb);
            emissiveData[offset] = er;
            emissiveData[offset + 1] = eg;
            emissiveData[offset + 2] = eb;
            emissiveData[offset + 3] = 255;
            if (er + eg + eb > 3) hasEmission = true;
          }
        }

        if (performance.now() - chunkStart > 13) {
          report(
            'surface',
            0.08 + (y / Math.max(1, resolution - 1)) * 0.62,
            `Синтез PBR-слоёв · ${Math.round((y / resolution) * 100)}%`,
          );
          await yieldToBrowser();
          assertCurrent();
          chunkStart = performance.now();
        }
      }

      assertCurrent();
      report('maps', 0.72, 'Сборка albedo и служебных карт');

      const albedoCanvas = putImageData(makeCanvas(resolution), albedoData, resolution);
      const roughnessCanvas = putImageData(makeCanvas(resolution), roughnessData, resolution);
      const metalnessCanvas = putImageData(makeCanvas(resolution), metalnessData, resolution);

      await yieldToBrowser();
      assertCurrent();

      // Height -> tangent-space normal. The height map is sampled with wrapped
      // neighbours, so the normal map is seamless as well.
      const normalData = new Uint8ClampedArray(pixelCount * 4);
      const normalStrength =
        34 *
        options.bump *
        context.recipe.normalFactor *
        Math.max(0.5, resolution / 512) *
        (0.68 + options.detail * 0.64);
      let normalChunkStart = performance.now();

      for (let y = 0; y < resolution; y++) {
        const rowUp = ((y - 1 + resolution) % resolution) * resolution;
        const rowDown = ((y + 1) % resolution) * resolution;
        const row = y * resolution;

        for (let x = 0; x < resolution; x++) {
          const left = heightData[row + ((x - 1 + resolution) % resolution)];
          const right = heightData[row + ((x + 1) % resolution)];
          const up = heightData[rowUp + x];
          const down = heightData[rowDown + x];

          const slopeX = (right - left) * normalStrength;
          const slopeY = (down - up) * normalStrength;

          // CanvasTexture flips Y on upload. This combination produces the
          // OpenGL (+Y up) tangent-space orientation used by Three.js/glTF.
          const nx = -slopeX;
          const ny = slopeY;
          const nz = 1;
          const inverseLength = 1 / Math.sqrt(nx * nx + ny * ny + nz * nz);

          const offset = (row + x) * 4;
          normalData[offset] = byte((nx * inverseLength * 0.5 + 0.5) * 255);
          normalData[offset + 1] = byte((ny * inverseLength * 0.5 + 0.5) * 255);
          normalData[offset + 2] = byte((nz * inverseLength * 0.5 + 0.5) * 255);
          normalData[offset + 3] = 255;
        }

        if (performance.now() - normalChunkStart > 13) {
          report(
            'normal',
            0.73 + (y / Math.max(1, resolution - 1)) * 0.15,
            `Конвертация высоты в нормали · ${Math.round((y / resolution) * 100)}%`,
          );
          await yieldToBrowser();
          assertCurrent();
          normalChunkStart = performance.now();
        }
      }

      const normalCanvas = putImageData(makeCanvas(resolution), normalData, resolution);
      const emissiveCanvas = hasEmission
        ? putImageData(makeCanvas(resolution), emissiveData, resolution)
        : makeBlackCanvas(4);

      assertCurrent();
      report('upload', 0.9, 'Создание CanvasTexture');

      const texturePrefix = `${options.surface}-${options.style}-${options.seedHash.toString(16)}`;
      const nearest = options.style === 'voxel';
      const createTexture = (canvas, mapName, { srgb = false } = {}) => {
        const texture = new THREE.CanvasTexture(canvas);
        texture.name = `${texturePrefix}-${mapName}-${resolution}`;
        texture.wrapS = THREE.RepeatWrapping;
        texture.wrapT = THREE.RepeatWrapping;
        texture.colorSpace = srgb ? THREE.SRGBColorSpace : THREE.NoColorSpace;
        texture.anisotropy = this.maxAnisotropy;
        texture.generateMipmaps = true;
        texture.magFilter = nearest ? THREE.NearestFilter : THREE.LinearFilter;
        texture.minFilter = nearest
          ? THREE.NearestMipmapLinearFilter
          : THREE.LinearMipmapLinearFilter;
        texture.needsUpdate = true;
        texture.userData.proceduralMap = mapName;
        texture.userData.resolution = resolution;
        return texture;
      };

      const textures = {
        albedo: createTexture(albedoCanvas, 'albedo', { srgb: true }),
        normal: createTexture(normalCanvas, 'normal'),
        roughness: createTexture(roughnessCanvas, 'roughness'),
        metalness: createTexture(metalnessCanvas, 'metalness'),
        emissive: hasEmission ? createTexture(emissiveCanvas, 'emissive', { srgb: true }) : null,
      };

      assertCurrent();

      const canvasSet = {
        albedo: albedoCanvas,
        normal: normalCanvas,
        roughness: roughnessCanvas,
        metalness: metalnessCanvas,
        emissive: emissiveCanvas,
      };

      const elapsedMs = performance.now() - startedAt;
      const textureSet = new TextureSet({
        seed: options.seed,
        seedHash: options.seedHash,
        surface: options.surface,
        style: options.style,
        resolution,
        options,
        palette: options.palette,
        textures,
        canvases: canvasSet,
        hasEmission,
        elapsedMs,
        bakedNormalScale: normalStrength,
      });

      if (jobId !== this._jobId) {
        textureSet.dispose();
        throw makeCancelledError();
      }

      this.lastSet = textureSet;
      this.activeJobId = null;
      report('complete', 1, `Готово · ${Math.round(elapsedMs)} мс`);
      return textureSet;
    } catch (error) {
      if (this.activeJobId === jobId) this.activeJobId = null;
      if (error?.name !== 'AbortError') {
        console.error('TextureGenerator failed:', error);
      }
      throw error;
    }
  }

  _sampleSurface(context, u, v, out) {
    switch (context.surface) {
      case 'wood':
        this._sampleWood(context, u, v, out);
        break;
      case 'metal':
        this._sampleMetal(context, u, v, out);
        break;
      case 'painted':
        this._samplePainted(context, u, v, out);
        break;
      case 'stone':
      default:
        this._sampleStone(context, u, v, out);
        break;
    }
  }

  _sampleWood(context, u, v, out) {
    const { noise, palette, frequencies, recipe, style, options } = context;
    const warpA = noise.sampleField(context.warpA, u, v);
    const warpB = noise.sampleField(context.warpB, u, v);
    const raw = recipe.raw;
    const fiberMix = style === 'lowpoly' ? 0.34 : 1;
    const details = style === 'voxel' ? 0.4 : 1;

    const fiber = noise.fbm2(
      u + warpA * 0.028,
      v + warpB * 0.012,
      frequencies.woodFiberX,
      frequencies.woodFiberY,
      raw > 0.8 ? 3 : 2,
      0.55,
      11,
    );

    const macro = noise.fbm2(
      u,
      v,
      frequencies.woodMacro,
      frequencies.woodMacro,
      2,
      0.55,
      41,
    );

    const pores =
      raw > 0.34
        ? noise.fbm2(
            u - warpB * 0.015,
            v + warpA * 0.008,
            frequencies.woodPoreX,
            frequencies.woodPoreY,
            2,
            0.5,
            31,
          )
        : 0;

    const ridge = noise.ridged2(
      u + warpA * 0.022,
      v + warpB * 0.008,
      frequencies.woodFiberX,
      frequencies.woodFiberY,
      3,
      17,
    );

    let ring =
      0.5 +
      0.5 *
        Math.sin(
          TAU *
            (v * frequencies.woodRings +
              warpA * 0.13 +
              fiber * 0.18 +
              ridge * 0.08) +
            context.phase,
        );
    if (style === 'lowpoly') ring = smoothstep(0.18, 0.82, ring);

    const crackField = noise.ridged2(
      u + warpA * 0.024 + 0.173,
      v - warpB * 0.006,
      frequencies.woodCrackX,
      frequencies.woodCrackY,
      3,
      53,
    );

    let crack = 0;
    if (style !== 'lowpoly') {
      const threshold =
        (style === 'realistic' ? 0.82 : style === 'stylized' ? 0.86 : 0.9) -
        options.wear * 0.08;
      crack = smoothstep(threshold, Math.min(1, threshold + 0.08), crackField);
      if (style === 'voxel') crack *= 0.5;
      if (style === 'scifi') crack *= 0.24;
    }

    const grimeField = noise.fbm2(
      u + warpB * 0.025,
      v,
      4,
      3,
      2 + Math.round(raw * 1.5),
      0.55,
      67,
    );
    const grime =
      smoothstep(0.12, 0.72, grimeField) *
      options.dirt *
      (style === 'lowpoly' ? 0.35 : 1);

    const mossField = noise.fbm2(u - warpA * 0.018, v + 0.23, 5, 4, 3, 0.55, 79);
    const lowerBias = 1 - smoothstep(0.08, 0.6, v);
    const moss =
      smoothstep(0.45, 0.88, mossField * 0.55 + 0.32 + lowerBias * 0.25) *
      options.dirt *
      (style === 'lowpoly' ? 0.12 : 0.56);

    const tone = clamp(
      0.4 +
        fiber * 0.2 * fiberMix +
        ring * 0.18 +
        macro * 0.14 +
        ridge * 0.08 * details +
        pores * 0.04 * details -
        grime * 0.06,
      0,
      1,
    );

    let r = mixChannel(palette.base.r, palette.secondary.r, tone);
    let g = mixChannel(palette.base.g, palette.secondary.g, tone);
    let b = mixChannel(palette.base.b, palette.secondary.b, tone);

    const groove = smoothstep(0.52, 0.87, crackField);
    const crackShade = 1 - crack * 0.62 - groove * 0.1 - grime * 0.2;
    r *= crackShade;
    g *= crackShade;
    b *= crackShade;

    const mossMix = moss * (0.4 + 0.6 * (1 - ring));
    r = mixChannel(r, palette.accent.r, mossMix);
    g = mixChannel(g, palette.accent.g, mossMix);
    b = mixChannel(b, palette.accent.b, mossMix);

    const highlight =
      smoothstep(0.6, 0.9, ridge) *
      (1 - crack) *
      (style === 'lowpoly' ? 5 : 19) *
      (0.45 + options.detail * 0.7);
    r += highlight;
    g += highlight * 0.86;
    b += highlight * 0.62;

    if (style === 'stylized') {
      const warmRim = smoothstep(0.12, 0.02, Math.abs(v - 0.08)) * 0.1;
      r += warmRim * 25;
      g += warmRim * 18;
      b += warmRim * 9;
    }

    out.r = clamp(r, 0, 255);
    out.g = clamp(g, 0, 255);
    out.b = clamp(b, 0, 255);

    if (style === 'lowpoly') {
      out.height = clamp(
        0.49 +
          ring * 0.065 +
          macro * 0.045 +
          fiber * 0.035 * fiberMix -
          crack * 0.04,
        0,
        1,
      );
    } else {
      out.height = clamp(
        0.45 +
          ridge * 0.2 +
          fiber * 0.065 * fiberMix +
          ring * 0.035 +
          pores * 0.012 * options.detail * raw -
          crack * 0.17 -
          grime * 0.022,
        0,
        1,
      );
    }

    out.roughness = clamp(
      0.8 +
        ridge * 0.06 -
        fiber * 0.02 +
        crack * 0.08 +
        grime * 0.055 +
        (style === 'stylized' ? 0.02 : 0),
      0.48,
      0.99,
    );
    out.metalness = 0;
    out.er = 0;
    out.eg = 0;
    out.eb = 0;
  }

  _sampleStone(context, u, v, out) {
    const { noise, palette, frequencies, recipe, style, options } = context;
    const warpA = noise.sampleField(context.warpA, u, v);
    const warpB = noise.sampleField(context.warpB, u, v);
    const raw = recipe.raw;

    const cell = noise.voronoi(
      u + warpA * 0.004,
      v + warpB * 0.004,
      frequencies.stoneCells,
      style === 'stylized' ? 0.78 : 0.86,
      7,
    );
    const edgeDistance = Math.max(0.0001, cell.edge);
    const borderWidth = style === 'lowpoly' ? 0.078 : style === 'stylized' ? 0.13 : 0.095;
    const border = 1 - smoothstep(0.012, borderWidth, edgeDistance);

    const macro = noise.fbm2(
      u + warpA * 0.018,
      v + warpB * 0.014,
      frequencies.stoneMacro,
      Math.max(2, Math.round(frequencies.stoneMacro * 0.8)),
      raw > 0.6 ? 3 : 2,
      0.55,
      71,
    );

    const grain =
      raw > 0.25
        ? noise.fbm2(
            u - warpB * 0.012,
            v + warpA * 0.01,
            frequencies.stoneGrain,
            Math.max(2, Math.round(frequencies.stoneGrain * 0.55)),
            2,
            0.5,
            83,
          )
        : 0;

    const chipField = noise.ridged2(
      u + warpA * 0.026,
      v - warpB * 0.018,
      frequencies.stoneChip,
      Math.max(2, Math.round(frequencies.stoneChip * 0.8)),
      2,
      97,
    );
    const chipThreshold = 0.8 - options.wear * 0.07;
    const chips =
      smoothstep(chipThreshold, Math.min(1, chipThreshold + 0.1), chipField) *
      options.wear *
      (style === 'lowpoly' ? 0.22 : 1);

    const veinField = noise.ridged2(
      u - warpA * 0.01,
      v + warpB * 0.01,
      Math.max(3, frequencies.stoneMacro * 2 + 1),
      Math.max(3, frequencies.stoneMacro * 2),
      2,
      103,
    );
    const vein =
      smoothstep(0.84, 0.97, veinField) *
      (style === 'lowpoly' ? 0 : 0.32 + raw * 0.42);

    const grimeField = noise.fbm2(
      u + warpB * 0.02,
      v - warpA * 0.01,
      4,
      3,
      2 + Math.round(raw),
      0.55,
      107,
    );
    const grime = smoothstep(0.18, 0.76, grimeField) * options.dirt;

    const lichenField = noise.fbm2(u - warpA * 0.01, v + 0.3, 5, 4, 2, 0.55, 109);
    const lichen =
      smoothstep(0.5, 0.86, lichenField * 0.6 + 0.35 + (1 - smoothstep(0.15, 0.7, v)) * 0.15) *
      options.dirt *
      (style === 'lowpoly' ? 0.14 : 0.31);

    const cellTone = style === 'lowpoly' ? Math.round(cell.id * 5) / 5 : cell.id;
    const tone = clamp(
      0.34 +
        cellTone * 0.32 +
        macro * 0.16 +
        grain * 0.06 * raw -
        grime * 0.08,
      0,
      1,
    );

    let r = mixChannel(palette.base.r, palette.secondary.r, tone);
    let g = mixChannel(palette.base.g, palette.secondary.g, tone);
    let b = mixChannel(palette.base.b, palette.secondary.b, tone);

    const borderShade = 1 - border * (style === 'lowpoly' ? 0.58 : 0.35);
    r *= borderShade;
    g *= borderShade;
    b *= borderShade;

    if (chips > 0.001) {
      r = mixChannel(r, palette.secondary.r * 1.06 + 8, chips * 0.28);
      g = mixChannel(g, palette.secondary.g * 1.06 + 8, chips * 0.28);
      b = mixChannel(b, palette.secondary.b * 1.06 + 8, chips * 0.28);
    }

    if (vein > 0.001) {
      r = mixChannel(r, palette.accent.r, vein * 0.17);
      g = mixChannel(g, palette.accent.g, vein * 0.17);
      b = mixChannel(b, palette.accent.b, vein * 0.17);
    }

    if (lichen > 0.001) {
      r = mixChannel(r, palette.accent.r, lichen * 0.38);
      g = mixChannel(g, palette.accent.g, lichen * 0.38);
      b = mixChannel(b, palette.accent.b, lichen * 0.38);
    }

    const speck = smoothstep(0.82, 0.96, Math.abs(grain)) * 0.18 * options.detail;
    r = mixChannel(r, palette.accent.r, speck);
    g = mixChannel(g, palette.accent.g, speck);
    b = mixChannel(b, palette.accent.b, speck);

    const grimeShade = 1 - grime * 0.18;
    r *= grimeShade;
    g *= grimeShade;
    b *= grimeShade;

    out.r = clamp(r, 0, 255);
    out.g = clamp(g, 0, 255);
    out.b = clamp(b, 0, 255);

    if (style === 'lowpoly') {
      out.height = clamp(
        0.5 +
          macro * 0.055 +
          (cellTone - 0.5) * 0.1 -
          border * 0.085 -
          chips * 0.035,
        0,
        1,
      );
    } else {
      out.height = clamp(
        0.45 +
          macro * 0.09 +
          grain * 0.03 * options.detail * raw +
          (cellTone - 0.5) * 0.07 -
          border * 0.11 -
          chips * 0.06 -
          grime * 0.012,
        0,
        1,
      );
    }

    out.roughness = clamp(
      0.82 +
        border * 0.04 +
        chips * 0.06 +
        grain * 0.035 * raw +
        grime * 0.04,
      0.55,
      0.99,
    );
    out.metalness = 0;
    out.er = 0;
    out.eg = 0;
    out.eb = 0;
  }

  _sampleMetal(context, u, v, out) {
    const { noise, palette, frequencies, recipe, style, options } = context;
    const warpA = noise.sampleField(context.warpA, u, v);
    const warpB = noise.sampleField(context.warpB, u, v);
    const raw = recipe.raw;

    const brush = noise.fbm2(
      u + warpA * 0.006,
      v + warpB * 0.004,
      frequencies.metalBrushX,
      frequencies.metalBrushY,
      raw > 0.8 ? 3 : 2,
      0.52,
      7,
    );

    const sheen =
      raw > 0.3
        ? noise.fbm2(
            u,
            v,
            Math.max(2, frequencies.metalBrushX * 3),
            Math.max(8, Math.round(frequencies.metalBrushY * 1.6)),
            2,
            0.5,
            13,
          )
        : 0;

    const rustField = noise.fbm2(
      u + warpB * 0.03,
      v + warpA * 0.02,
      frequencies.metalRust,
      Math.max(2, Math.round(frequencies.metalRust * 0.8)),
      3,
      0.56,
      27,
    );

    const scratchMaskField = noise.fbm2(
      u,
      v,
      Math.max(2, frequencies.metalRust * 2),
      Math.max(2, frequencies.metalRust * 3),
      2,
      0.5,
      33,
    );
    const scratchMask =
      smoothstep(0.18, 0.7, scratchMaskField) * (0.2 + options.wear * 1.15);

    const scratchWave1 =
      1 -
      Math.abs(
        Math.sin(
          TAU *
            (u * frequencies.metalScratchX1 +
              v * frequencies.metalScratchY1) +
            warpA * 1.6 +
            context.phase,
        ),
      );
    const scratchWave2 =
      1 -
      Math.abs(
        Math.sin(
          TAU *
            (u * frequencies.metalScratchX2 +
              v * frequencies.metalScratchY2) +
            warpB * 2.2 +
            2.1,
        ),
      );

    const s1 = Math.pow(Math.max(0, scratchWave1), 52) * scratchMask;
    const s2 = Math.pow(Math.max(0, scratchWave2), 68) * scratchMask * 0.78;

    const micro =
      raw > 0.28
        ? noise.ridged2(
            u - warpB * 0.01,
            v + warpA * 0.005,
            frequencies.metalMicro,
            Math.max(10, Math.round(frequencies.metalMicro * 0.42)),
            2,
            37,
          )
        : 0;

    const pitField = noise.ridged2(
      u + warpA * 0.01,
      v - warpB * 0.01,
      Math.max(10, Math.round(frequencies.metalMicro * 0.7)),
      Math.max(10, Math.round(frequencies.metalMicro * 0.55)),
      2,
      43,
    );
    const pits =
      smoothstep(0.82, 0.96, pitField) * options.wear * (style === 'lowpoly' ? 0.18 : 1);

    const rustThreshold =
      0.5 -
      options.wear * 0.18 -
      options.dirt * 0.08 +
      (style === 'lowpoly' ? 0.22 : style === 'scifi' ? 0.18 : 0);
    let rust = smoothstep(
      rustThreshold,
      Math.min(1, rustThreshold + 0.18),
      rustField + warpA * 0.06,
    );
    if (style === 'lowpoly') rust *= 0.26;
    else if (style === 'scifi') rust *= 0.36;
    else if (style === 'stylized') rust *= 0.82;

    const grimeField = noise.fbm2(
      u + warpB * 0.02,
      v - warpA * 0.02,
      4,
      3,
      2,
      0.55,
      57,
    );
    const grime = smoothstep(0.16, 0.78, grimeField) * options.dirt;

    const brushedTone = clamp(
      0.37 + brush * 0.24 + sheen * 0.1 - grime * 0.06,
      0,
      1,
    );
    let r = mixChannel(palette.base.r, palette.secondary.r, brushedTone);
    let g = mixChannel(palette.base.g, palette.secondary.g, brushedTone);
    let b = mixChannel(palette.base.b, palette.secondary.b, brushedTone);

    // Cool anisotropic reflection pockets and warm brushed ridges.
    r += sheen * 5 + brush * 5;
    g += sheen * 8 + brush * 5;
    b += sheen * 10 + brush * 4;

    const rustTone = clamp(0.46 + brush * 0.3 + grime * 0.15, 0, 1);
    const rustR = mixChannel(palette.accent.r * 0.76, palette.accent.r, rustTone);
    const rustG = mixChannel(palette.accent.g * 0.64, palette.accent.g, rustTone);
    const rustB = mixChannel(palette.accent.b * 0.52, palette.accent.b, rustTone);
    r = mixChannel(r, rustR, rust * 0.83);
    g = mixChannel(g, rustG, rust * 0.83);
    b = mixChannel(b, rustB, rust * 0.83);

    if (style === 'stylized') {
      r = mixChannel(r, palette.accent.r, 0.07);
      g = mixChannel(g, palette.accent.g, 0.05);
      b = mixChannel(b, palette.accent.b, 0.035);
    }

    const scratchLight = Math.min(1, s1 * 0.8 + s2 * 0.62);
    r += scratchLight * 72;
    g += scratchLight * 77;
    b += scratchLight * 82;

    const dirtShade = 1 - grime * 0.22 - pits * 0.14;
    r *= dirtShade;
    g *= dirtShade;
    b *= dirtShade;

    out.r = clamp(r, 0, 255);
    out.g = clamp(g, 0, 255);
    out.b = clamp(b, 0, 255);

    out.height = clamp(
      0.5 +
        brush * 0.022 * (0.4 + raw * 0.6) +
        sheen * 0.012 +
        micro * 0.012 * options.detail +
        scratchLight * 0.012 -
        rust * 0.035 -
        pits * 0.045,
      0,
      1,
    );

    out.roughness = clamp(
      0.28 +
        Math.abs(brush) * 0.075 +
        rust * 0.48 +
        pits * 0.11 +
        grime * 0.09 +
        options.wear * 0.025 -
        scratchLight * 0.035,
      0.16,
      0.98,
    );

    out.metalness = clamp(0.94 - rust * 0.73 - grime * 0.05 - pits * 0.08, 0.04, 1);
    out.er = 0;
    out.eg = 0;
    out.eb = 0;
  }

  _samplePainted(context, u, v, out) {
    const { noise, palette, frequencies, recipe, style, options } = context;
    const warpA = noise.sampleField(context.warpA, u, v);
    const warpB = noise.sampleField(context.warpB, u, v);
    const raw = recipe.raw;
    const lowpoly = style === 'lowpoly';

    const macro = noise.fbm2(
      u + warpA * 0.025,
      v + warpB * 0.018,
      frequencies.paintMacroX,
      frequencies.paintMacroY,
      raw > 0.55 ? 3 : 2,
      0.55,
      3,
    );

    const wash = noise.fbm2(
      u - warpB * 0.03,
      v + warpA * 0.012,
      Math.max(2, frequencies.paintMacroX - 1),
      Math.max(2, frequencies.paintMacroY - 1),
      2,
      0.6,
      19,
    );

    const stroke = noise.fbm2(
      u + warpA * 0.018,
      v - warpB * 0.016,
      frequencies.paintBrushX,
      frequencies.paintBrushY,
      lowpoly ? 1 : 2,
      0.52,
      33,
    );

    const fineStroke =
      raw > 0.5 && !lowpoly
        ? noise.ridged2(
            u - warpA * 0.012,
            v + warpB * 0.014,
            frequencies.paintFine,
            Math.max(4, Math.round(frequencies.paintFine * 0.35)),
            2,
            37,
          )
        : 0;

    const weave =
      style === 'realistic' && options.detail > 0.35
        ? Math.sin(TAU * (u * 64 + v * 2)) * Math.sin(TAU * (v * 64 - u * 3))
        : 0;

    const edgeField = noise.ridged2(
      u - warpA * 0.02,
      v + warpB * 0.02,
      frequencies.paintEdge,
      Math.max(3, Math.round(frequencies.paintEdge * 0.8)),
      2,
      47,
    );

    const wearMask =
      smoothstep(0.78 - options.wear * 0.06, 0.93, edgeField) *
      options.wear *
      (lowpoly ? 0.18 : 1);

    const grimeField = noise.fbm2(
      u + warpB * 0.02,
      v - warpA * 0.01,
      4,
      3,
      2,
      0.55,
      53,
    );
    const grime = smoothstep(0.2, 0.8, grimeField) * options.dirt;

    const patch = smoothstep(
      0.25,
      0.82,
      wash * 0.6 + macro * 0.4 + warpA * 0.05,
    );

    const tone = clamp(
      0.45 + macro * 0.26 + wash * 0.16 + stroke * 0.07,
      0,
      1,
    );
    let r = mixChannel(palette.base.r, palette.secondary.r, tone);
    let g = mixChannel(palette.base.g, palette.secondary.g, tone);
    let b = mixChannel(palette.base.b, palette.secondary.b, tone);

    const patchMix = patch * (lowpoly ? 0.25 : 0.42);
    r = mixChannel(r, palette.accent.r, patchMix);
    g = mixChannel(g, palette.accent.g, patchMix);
    b = mixChannel(b, palette.accent.b, patchMix);

    const strokeShade =
      stroke * 0.05 * (lowpoly ? 0.45 : 1) +
      (fineStroke - 0.5) * 0.035 * raw +
      weave * 0.012;
    r *= 1 + strokeShade;
    g *= 1 + strokeShade;
    b *= 1 + strokeShade;

    const wearR = palette.accent.r * 0.58 + 236 * 0.42;
    const wearG = palette.accent.g * 0.58 + 226 * 0.42;
    const wearB = palette.accent.b * 0.58 + 198 * 0.42;
    r = mixChannel(r, wearR, wearMask * 0.54);
    g = mixChannel(g, wearG, wearMask * 0.54);
    b = mixChannel(b, wearB, wearMask * 0.54);

    const edgeDark =
      smoothstep(0.62, 0.9, edgeField) *
      (1 - wearMask) *
      (style === 'stylized' ? 0.13 : 0.06);
    const grimeShade = 1 - grime * 0.22 - edgeDark;
    r *= grimeShade;
    g *= grimeShade;
    b *= grimeShade;

    // AO from the lower edge towards the top: a defining hand-painted cue.
    if (style !== 'stylized') {
      const verticalAo = 0.78 + 0.22 * smoothstep(0, 1, v);
      r *= verticalAo;
      g *= verticalAo;
      b *= verticalAo;
    }

    out.r = clamp(r, 0, 255);
    out.g = clamp(g, 0, 255);
    out.b = clamp(b, 0, 255);

    out.height = clamp(
      0.48 +
        stroke * 0.055 * (lowpoly ? 0.5 : 1) +
        fineStroke * 0.025 * options.detail * raw +
        weave * 0.012 +
        edgeField * 0.012 -
        wearMask * 0.022,
      0,
      1,
    );

    out.roughness = clamp(
      0.59 +
        Math.abs(stroke) * 0.055 +
        wearMask * 0.09 +
        grime * 0.08 +
        (style === 'stylized' ? 0.02 : 0),
      0.36,
      0.95,
    );
    out.metalness = 0;
    out.er = 0;
    out.eg = 0;
    out.eb = 0;
  }

  _applyStyle(context, u, v, out) {
    if (context.style === 'stylized') {
      this._applyStylizedStyle(context, u, v, out);
    } else if (context.style === 'scifi') {
      this._applyScifiStyle(context, u, v, out);
    }
  }

  _applyStylizedStyle(context, u, v, out) {
    const { noise, recipe, options } = context;
    const warpA = noise.sampleField(context.warpA, u, v);
    const warpB = noise.sampleField(context.warpB, u, v);

    // Directional, hand-painted brush ridges.
    const brush = noise.fbm2(
      u + warpA * 0.022,
      v - warpB * 0.016,
      Math.max(6, Math.round(options.patternScale * 3.2 + 7)),
      Math.max(2, Math.round(options.patternScale * 1.3 + 2)),
      2,
      0.5,
      71,
    );

    const ridge = noise.ridged2(
      u - warpA * 0.012,
      v + warpB * 0.014,
      Math.max(8, Math.round(options.patternScale * 3.4 + 8)),
      Math.max(4, Math.round(options.patternScale * 1.7 + 4)),
      2,
      73,
    );

    // AO gradient from the lower edge to the upper edge, as requested for
    // hand-painted textures. It is baked into albedo so it survives glTF.
    const verticalAo = 0.76 + 0.24 * smoothstep(0, 1, v) + recipe.verticalAo * 0.05;
    out.r *= verticalAo;
    out.g *= verticalAo;
    out.b *= verticalAo;

    const colorModulation = brush * 0.07 + (ridge - 0.5) * 0.09;
    out.r *= 1 + colorModulation;
    out.g *= 1 + colorModulation * 0.94;
    out.b *= 1 + colorModulation * 0.82;

    // Dark painted edges plus a restrained ridge highlight. This is the
    // "edge wear" direction of the style: edges become ink-dark, not chrome.
    const darkEdge =
      smoothstep(0.64, 0.86, ridge) *
      (0.11 + options.wear * 0.055) *
      (0.65 + recipe.raw * 0.35);
    out.r *= 1 - darkEdge;
    out.g *= 1 - darkEdge;
    out.b *= 1 - darkEdge;

    const ridgeLight =
      smoothstep(0.55, 0.72, ridge) *
      (1 - smoothstep(0.72, 0.88, ridge)) *
      19 *
      (0.4 + options.detail * 0.7);
    out.r += ridgeLight;
    out.g += ridgeLight * 0.86;
    out.b += ridgeLight * 0.62;

    out.height = clamp(out.height + brush * 0.026 + ridge * 0.012, 0, 1);
    out.roughness = clamp(out.roughness + brush * 0.035 + 0.008, 0, 1);
    out.r = clamp(out.r, 0, 255);
    out.g = clamp(out.g, 0, 255);
    out.b = clamp(out.b, 0, 255);
  }

  _applyScifiStyle(context, u, v, out) {
    const { noise, palette, options } = context;
    const scale = options.patternScale;

    const columns = clamp(Math.round(2 + scale * 0.75), 3, 8);
    const rows = clamp(Math.round(1 + scale * 0.48), 2, 6);
    const gridX = u * columns;
    const gridY = v * rows;
    const cellX = Math.floor(gridX);
    const cellY = Math.floor(gridY);
    const localX = gridX - cellX;
    const localY = gridY - cellY;

    const seamX = Math.min(localX, 1 - localX);
    const seamY = Math.min(localY, 1 - localY);
    const seamDistance = Math.min(seamX, seamY);
    const seamWidth = 0.011 + (1 - options.wear) * 0.009;
    const seam = 1 - smoothstep(seamWidth, seamWidth * 2.5, seamDistance);
    const innerBevel =
      smoothstep(seamWidth * 1.15, seamWidth * 2.2, seamDistance) *
      (1 - smoothstep(seamWidth * 2.2, seamWidth * 4.2, seamDistance));

    const panelRandom = noise.hash01(cellX, cellY, 17);
    const panelRandomB = noise.hash01(cellX, cellY, 29);
    const panelRandomC = noise.hash01(cellX, cellY, 43);

    const panelTone = 0.3 + panelRandom * 0.4;
    let r = lerp(palette.base.r * 0.48, palette.secondary.r * 0.76, panelTone);
    let g = lerp(palette.base.g * 0.48, palette.secondary.g * 0.76, panelTone);
    let b = lerp(palette.base.b * 0.48, palette.secondary.b * 0.76, panelTone);

    // Retain a trace of the underlying material so wood, stone, metal and
    // hand-painted sci-fi variants still read as different alloys/composites.
    r += (out.r - 128) * 0.13;
    g += (out.g - 128) * 0.13;
    b += (out.b - 128) * 0.13;

    const verticalLight = 0.9 + (1 - localY) * 0.15;
    r *= verticalLight;
    g *= verticalLight;
    b *= verticalLight;

    const bevelLight = innerBevel * (1 - seam) * (22 + panelRandomB * 14);
    r += bevelLight;
    g += bevelLight;
    b += bevelLight;

    const seamCore = seam * 0.86;
    r = mixChannel(r, 9, seamCore);
    g = mixChannel(g, 12, seamCore);
    b = mixChannel(b, 15, seamCore);

    // Recessed inset pocket on a subset of panels.
    const inset = smoothstep(0.19, 0.22, localX) *
      (1 - smoothstep(0.7, 0.73, localX)) *
      smoothstep(0.22, 0.25, localY) *
      (1 - smoothstep(0.5, 0.53, localY));
    const insetPanel = panelRandomB > 0.58 ? inset : 0;
    r = mixChannel(r, r * 0.64, insetPanel);
    g = mixChannel(g, g * 0.67, insetPanel);
    b = mixChannel(b, b * 0.72, insetPanel);

    // Tiny panel fasteners. Squared distances are enough and stay cheap.
    const boltRadius = 0.026;
    const boltDistances = [
      (localX - 0.13) ** 2 + (localY - 0.13) ** 2,
      (localX - 0.87) ** 2 + (localY - 0.13) ** 2,
      (localX - 0.13) ** 2 + (localY - 0.87) ** 2,
      (localX - 0.87) ** 2 + (localY - 0.87) ** 2,
    ];
    const bolt = Math.min(...boltDistances) < boltRadius * boltRadius ? 1 : 0;
    r = mixChannel(r, 118, bolt * 0.45);
    g = mixChannel(g, 128, bolt * 0.45);
    b = mixChannel(b, 132, bolt * 0.45);

    // Glowing neon inserts. A subset of cells gets a horizontal or vertical
    // gasket; all of it lands in a proper emissive texture.
    let glow = 0;
    if (panelRandomC < 0.34) {
      const stripY = 0.34 + panelRandomB * 0.28;
      const horizontalCore = 1 - smoothstep(0, 0.018, Math.abs(localY - stripY));
      const horizontalRange =
        smoothstep(0.16, 0.24, localX) * (1 - smoothstep(0.76, 0.84, localX));
      glow = Math.max(glow, horizontalCore * horizontalRange);
    }

    if (panelRandomB > 0.79) {
      const stripX = 0.46 + panelRandom * 0.1;
      const verticalCore = 1 - smoothstep(0, 0.016, Math.abs(localX - stripX));
      const verticalRange =
        smoothstep(0.2, 0.28, localY) * (1 - smoothstep(0.8, 0.88, localY));
      glow = Math.max(glow, verticalCore * verticalRange * 0.92);
    }

    if (panelRandomC > 0.86) {
      glow = Math.max(glow, seam * 0.72);
    }

    glow *= 0.75 + 0.25 * Math.sin(context.phase + cellX * 1.7 + cellY * 2.3);

    if (glow > 0.001) {
      const glowStrength = clamp(glow, 0, 1);
      out.er = palette.emissive.r * glowStrength;
      out.eg = palette.emissive.g * glowStrength;
      out.eb = palette.emissive.b * glowStrength;

      r = mixChannel(r, palette.emissive.r, glowStrength * 0.82);
      g = mixChannel(g, palette.emissive.g, glowStrength * 0.82);
      b = mixChannel(b, palette.emissive.b, glowStrength * 0.82);
    } else {
      out.er = 0;
      out.eg = 0;
      out.eb = 0;
    }

    out.r = clamp(r, 0, 255);
    out.g = clamp(g, 0, 255);
    out.b = clamp(b, 0, 255);

    const surfaceDetail = out.height;
    out.height = clamp(
      0.53 +
        (surfaceDetail - 0.5) * 0.16 -
        seam * 0.12 +
        innerBevel * 0.025 +
        (panelRandom - 0.5) * 0.018 -
        insetPanel * 0.015,
      0,
      1,
    );

    out.roughness = clamp(
      0.22 +
        panelRandom * 0.18 +
        seam * 0.22 +
        insetPanel * 0.08 +
        (1 - options.wear) * 0.045 -
        glow * 0.08,
      0.12,
      0.72,
    );
    out.metalness = clamp(0.94 + panelRandomB * 0.05 - seam * 0.12 - bolt * 0.08, 0.45, 1);
  }

  _applyColorGrade(context, out) {
    const { style, recipe, options } = context;
    const contrast = 1 + options.contrast * recipe.contrastBoost;
    let r = adjustContrast(out.r, contrast);
    let g = adjustContrast(out.g, contrast);
    let b = adjustContrast(out.b, contrast);

    [r, g, b] = adjustSaturation(r, g, b, recipe.saturation);
    out.r = clamp(r, 0, 255);
    out.g = clamp(g, 0, 255);
    out.b = clamp(b, 0, 255);

    if (style === 'lowpoly' || style === 'voxel') {
      const levels = Math.max(4, recipe.colorLevels);
      const step = 255 / (levels - 1);
      out.r = Math.round(out.r / step) * step;
      out.g = Math.round(out.g / step) * step;
      out.b = Math.round(out.b / step) * step;
      out.roughness = Math.round(clamp(out.roughness, 0, 1) * 9) / 9;
      out.metalness = Math.round(clamp(out.metalness, 0, 1) * 9) / 9;
    }

    if (style === 'voxel') {
      out.height = Math.round(clamp(out.height, 0, 1) * 12) / 12;
    }
  }

  cancel() {
    this._jobId++;
    this.activeJobId = null;
  }

  dispose() {
    if (this._disposed) return;
    this._disposed = true;
    this.cancel();
    this.onProgress = null;
    this.lastSet = null;
  }
}


