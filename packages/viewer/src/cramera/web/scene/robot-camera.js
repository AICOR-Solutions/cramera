/**
 * The view through the robot's camera: the lens the robot's description names, placed
 * at the pose every live state gives the camera's optical frame, and drawn as an inset
 * in a corner of the 3D view after each of its frames.
 */

import * as THREE from 'three';

import { RobotCameraKey } from '../protocol.js';
import { applyPose } from './poses.js';

/**
 * Turns an optical frame, x right, y down and z into the scene, into a three.js
 * camera's, x right, y up and looking along -z: half a turn about x.
 */
const OPTICAL_TO_CAMERA = Object.freeze(new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(1, 0, 0), Math.PI));

/**
 * Where the inset is drawn: in the bottom right corner, above the Pop out button, a
 * share of the view's width and height but no wider than its widest, in CSS pixels.
 */
export const INSET = Object.freeze({ WIDTH_SHARE: 0.3, HEIGHT_SHARE: 0.45, WIDEST: 480, MARGIN: 12, BOTTOM: 48, BORDER: 2 });

/**
 * The colours of the inset's frame and of what its camera sees nothing at.
 */
const INSET_COLORS = Object.freeze({ BORDER: 0x1f2933, BACKGROUND: 0xd9dee3 });

/**
 * The events on the view that turn, zoom or pick, which the inset keeps for itself.
 */
export const INSET_HELD_EVENTS = Object.freeze(['pointerdown', 'wheel', 'dblclick']);

// %% lenses

/**
 * @param {Array<Object>} lenses The robot's cameras.
 * @returns {Object|null} The camera the robot looks through unless asked otherwise, else
 *   its first, or null for a robot without cameras.
 */
export function chooseLens(lenses) {
  return lenses.find((lens) => lens[RobotCameraKey.DEFAULT]) ?? lenses[0] ?? null;
}

/**
 * @param {Object} lens A robot's camera.
 * @returns {number} How much wider than high its images are, from its angles of view.
 */
export function lensAspect(lens) {
  return Math.tan(lens[RobotCameraKey.HORIZONTAL_FIELD_OF_VIEW] / 2) / Math.tan(lens[RobotCameraKey.VERTICAL_FIELD_OF_VIEW] / 2);
}

// %% inset

/**
 * @param {number} width The view's width, in CSS pixels.
 * @param {number} height The view's height, in CSS pixels.
 * @param {number} aspect How much wider than high the inset's camera sees.
 * @returns {{x: number, y: number, width: number, height: number}} Where the inset is
 *   drawn, in CSS pixels from the view's bottom left.
 */
export function insetPlacement(width, height, aspect) {
  const insetWidth = Math.min(width * INSET.WIDTH_SHARE, height * INSET.HEIGHT_SHARE * aspect, INSET.WIDEST);
  return { x: width - insetWidth - INSET.MARGIN, y: INSET.BOTTOM, width: insetWidth, height: insetWidth / aspect };
}

/**
 * @param {{x: number, y: number, width: number, height: number}} area Where the inset
 *   is drawn, from the view's bottom left.
 * @param {{left: number, bottom: number}} canvas Where the view's canvas is on the page.
 * @param {number} clientX A point's distance from the page's left, in CSS pixels.
 * @param {number} clientY Its distance from the page's top.
 * @returns {boolean} Whether the inset is drawn at that point.
 */
export function insetHolds(area, canvas, clientX, clientY) {
  const x = clientX - canvas.left;
  const y = canvas.bottom - clientY;
  return x >= area.x && x <= area.x + area.width && y >= area.y && y <= area.y + area.height;
}

/**
 * @param {Array<THREE.Object3D>} children The children of a scene.
 * @param {Set<THREE.Object3D>} shown The children the inset shows.
 * @returns {Array<THREE.Object3D>} The visible children the inset hides while it is drawn.
 */
export function hiddenFromInset(children, shown) {
  return children.filter((child) => child.visible && !shown.has(child));
}

/**
 * Keeps the presses, wheel turns and double clicks on the inset from the view's controls
 * and picking: the inset shows another camera's view, so what lies behind it is not
 * what was pointed at. Its listeners capture, so at the canvas they run before the
 * controls' and picking's, which do not, even though they are added later.
 */
export class InsetEventGuard {
  /**
   * The canvas whose events are held.
   * @type {EventTarget}
   */
  #canvas;

  /**
   * Stops an event on the inset before any other listener of the canvas.
   * @type {function(Event): void}
   */
  #hold;

  /**
   * @param {EventTarget} canvas The view's canvas.
   * @param {function(number, number): boolean} contains Whether the inset is drawn at a
   *   point of the page, given its distances from the page's left and top.
   */
  constructor(canvas, contains) {
    this.#canvas = canvas;
    this.#hold = (event) => {
      if (contains(event.clientX, event.clientY)) event.stopImmediatePropagation();
    };
    for (const type of INSET_HELD_EVENTS) canvas.addEventListener(type, this.#hold, { capture: true });
  }

  /**
   * Let every event reach the view again.
   */
  dispose() {
    for (const type of INSET_HELD_EVENTS) this.#canvas.removeEventListener(type, this.#hold, { capture: true });
  }
}

// %% view

export class RobotCameraView {
  /**
   * The camera that looks through the robot's lens.
   * @type {THREE.PerspectiveCamera}
   */
  camera = new THREE.PerspectiveCamera();

  /**
   * The lens looked through, or null for a robot without cameras.
   * @type {Object|null}
   */
  #lens = null;

  /**
   * Whether the view is shown.
   * @type {boolean}
   */
  #shown = false;

  /**
   * Whether the camera stands at a pose of the lens's frame.
   * @type {boolean}
   */
  #placed = false;

  /**
   * The 3D view the robot's view is drawn in.
   * @type {import('./scene-view.js').SceneView}
   */
  #view;

  /**
   * The children of the view's scene the robot's camera sees: the ground, the content
   * and the lights; the others, such as markers, collision checks and highlight boxes,
   * help people and stay out of what a robot's camera sees.
   * @type {Set<THREE.Object3D>}
   */
  #seen;

  /**
   * Stops drawing the inset after each of the view's frames.
   * @type {function(): void}
   */
  #stopDrawing;

  /**
   * Keeps the events on the inset from the view's controls and picking.
   * @type {InsetEventGuard}
   */
  #guard;

  /**
   * @param {import('./scene-view.js').SceneView} view The 3D view to draw in.
   * @param {Array<THREE.Object3D>} lights The children of the view's scene that light
   *   it, which the robot's camera sees too.
   */
  constructor(view, lights = []) {
    this.#view = view;
    this.#seen = new Set([view.ground, view.content, ...lights]);
    this.#stopDrawing = view.onRender(() => this.#draw());
    this.#guard = new InsetEventGuard(view.renderer.domElement, (clientX, clientY) => this.#contains(clientX, clientY));
  }

  /**
   * @returns {boolean} Whether the view is shown when it can be.
   */
  get shown() {
    return this.#shown;
  }

  /**
   * @returns {boolean} Whether the view is drawn: shown, with a lens, placed at a pose.
   */
  get drawn() {
    return this.#shown && this.#placed && this.#lens !== null;
  }

  /**
   * Look through a scene's robot's camera, until it is placed at a pose.
   * @param {Array<Object>} lenses The robot's cameras.
   */
  setLenses(lenses) {
    this.#lens = chooseLens(lenses);
    this.#placed = false;
    if (this.#lens) {
      this.camera.fov = THREE.MathUtils.radToDeg(this.#lens[RobotCameraKey.VERTICAL_FIELD_OF_VIEW]);
      this.camera.aspect = lensAspect(this.#lens);
      this.camera.near = this.#lens[RobotCameraKey.NEAR];
      this.camera.far = this.#lens[RobotCameraKey.FAR];
      this.camera.updateProjectionMatrix();
    }
    this.#view.requestRender();
  }

  /**
   * @param {Object<string, Array<number>>} poses The world pose of each camera's
   *   optical frame by the camera's name; the lens keeps its pose when it has none.
   */
  place(poses) {
    const pose = this.#lens && poses[this.#lens[RobotCameraKey.NAME]];
    if (!pose) return;
    applyPose(this.camera, pose);
    this.camera.quaternion.multiply(OPTICAL_TO_CAMERA);
    this.camera.updateMatrixWorld();
    this.#placed = true;
    this.#view.requestRender();
  }

  /**
   * @param {boolean} shown Whether to draw the robot's view.
   */
  setShown(shown) {
    this.#shown = shown;
    this.#view.requestRender();
  }

  /**
   * Stop drawing the inset and let every event reach the view again.
   */
  dispose() {
    this.#stopDrawing();
    this.#guard.dispose();
  }

  /**
   * @returns {{x: number, y: number, width: number, height: number}|null} Where the
   *   inset is drawn, in CSS pixels from the view's bottom left, or null while it is not.
   */
  #area() {
    if (!this.drawn) return null;
    const size = this.#view.renderer.getSize(new THREE.Vector2());
    return insetPlacement(size.x, size.y, this.camera.aspect);
  }

  /**
   * @param {number} clientX A point's distance from the page's left, in CSS pixels.
   * @param {number} clientY Its distance from the page's top.
   * @returns {boolean} Whether the inset is drawn at that point.
   */
  #contains(clientX, clientY) {
    const area = this.#area();
    return area !== null && insetHolds(area, this.#view.renderer.domElement.getBoundingClientRect(), clientX, clientY);
  }

  /**
   * Draw the robot camera's view, framed, over the frame the view drew last.
   */
  #draw() {
    const area = this.#area();
    if (!area) return;
    const { renderer, scene } = this.#view;
    const clearColor = renderer.getClearColor(new THREE.Color());
    const clearAlpha = renderer.getClearAlpha();
    const updatesShadows = renderer.shadowMap.autoUpdate;
    const { x, y, width, height } = area;
    const border = INSET.BORDER;
    renderer.setScissorTest(true);
    renderer.setScissor(x - border, y - border, width + 2 * border, height + 2 * border);
    renderer.setClearColor(INSET_COLORS.BORDER, 1);
    renderer.clear();
    renderer.setScissor(x, y, width, height);
    renderer.setViewport(x, y, width, height);
    renderer.setClearColor(INSET_COLORS.BACKGROUND, 1);
    const hidden = hiddenFromInset(scene.children, this.#seen);
    for (const child of hidden) child.visible = false;
    // the shadows were cast for the frame just drawn and stay the same
    renderer.shadowMap.autoUpdate = false;
    renderer.render(scene, this.camera);
    renderer.shadowMap.autoUpdate = updatesShadows;
    for (const child of hidden) child.visible = true;
    const size = renderer.getSize(new THREE.Vector2());
    renderer.setViewport(0, 0, size.x, size.y);
    renderer.setScissorTest(false);
    renderer.setClearColor(clearColor, clearAlpha);
  }
}
