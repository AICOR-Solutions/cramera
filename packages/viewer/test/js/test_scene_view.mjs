import { afterEach, beforeEach, test } from 'node:test';
import assert from 'node:assert/strict';

import * as THREE from 'three';

import { SceneView } from '../../src/cramera/web/scene/scene-view.js';
import { FakeDocument } from './support/fake-document.mjs';

/**
 * What the drawing context answers when it is asked for more than an empty object.
 */
const CONTEXT_ANSWERS = {
  getSupportedExtensions: () => [],
  getContextAttributes: () => ({ alpha: true }),
  getShaderPrecisionFormat: () => ({ precision: 23 }),
  getParameter: (name) => ({ VERSION: 'WebGL 2.0', SCISSOR_BOX: [0, 0, 1, 1], VIEWPORT: [0, 0, 1, 1] })[name] ?? 16,
  getProgramParameter: (program, name) => (name.startsWith('ACTIVE') ? 0 : true),
  getShaderParameter: () => true,
  getProgramInfoLog: () => '',
  getShaderInfoLog: () => '',
};

/**
 * Turn an element into a canvas that is emptied by a new size, as a browser's is, and
 * counts what is drawn on it since.
 * @param {FakeElement} canvas The element.
 */
function makeCanvas(canvas) {
  let width = 0;
  Object.defineProperty(canvas, 'width', {
    get: () => width,
    set: (value) => {
      width = value;
      canvas.drawings = 0;
    },
  });
  const context = new Proxy(
    { ...CONTEXT_ANSWERS, drawElements: () => { canvas.drawings += 1; } },
    { get: (answers, name) => answers[name] ?? (/^[A-Z]/.test(name) ? name : () => ({})) },
  );
  canvas.getContext = () => context;
  canvas.getRootNode = () => canvas.ownerDocument;
}

const browser = {};

beforeEach(() => {
  for (const name of ['ResizeObserver', 'requestAnimationFrame']) browser[name] = globalThis[name];
});

afterEach(() => Object.assign(globalThis, browser));

/**
 * @returns {Object} A view looking at a cube, its canvas, `resize(width, height)` and
 *   `nextFrame()`, which do what the browser does.
 */
function newView() {
  const document = new FakeDocument();
  document.defaultView = { devicePixelRatio: 1 };
  const createElement = document.createElement.bind(document);
  document.createElement = (tagName) => {
    const element = createElement(tagName);
    if (tagName === 'canvas') makeCanvas(element);
    return element;
  };
  const container = Object.assign(document.createElement('div'), { clientWidth: 800, clientHeight: 600 });
  let notify;
  globalThis.ResizeObserver = class {
    constructor(callback) { notify = callback; }
    observe() {}
  };
  let frame;
  globalThis.requestAnimationFrame = (callback) => { frame = callback; return 1; };
  const view = new SceneView(container);
  view.content.add(new THREE.Mesh(new THREE.BoxGeometry(1, 1, 1), new THREE.MeshBasicMaterial()));
  view.lookFrom(new THREE.Vector3(3, 3, 3), new THREE.Vector3());
  view.start(() => false);
  return {
    view,
    canvas: view.renderer.domElement,
    nextFrame: () => frame(0),
    resize: (clientWidth, clientHeight) => {
      Object.assign(container, { clientWidth, clientHeight });
      notify();
    },
  };
}

test('a resized view is drawn before the browser shows it', () => {
  const { view, canvas, nextFrame, resize } = newView();
  nextFrame();
  let followed = 0;
  view.onRender(() => { followed += 1; });
  resize(1600, 900);
  assert.equal(canvas.width, 1600);
  assert.ok(canvas.drawings > 0);
  assert.equal(followed, 1);
});

test('a resized view is not drawn again on the next animation frame', () => {
  const { canvas, nextFrame, resize } = newView();
  resize(1600, 900);
  const { drawings } = canvas;
  nextFrame();
  assert.equal(canvas.drawings, drawings);
});
