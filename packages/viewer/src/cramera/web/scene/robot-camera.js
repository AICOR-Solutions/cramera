/**
 * The view through the robot's camera: the lens the robot's description names, placed
 * at the pose every live state gives the camera's optical frame, and drawn as an inset
 * in a corner of the 3D view after each of its frames.
 */

import * as THREE from 'three';

import { PageStorageKey, RobotCameraKey } from '../protocol.js';
import { applyPose } from './poses.js';

/**
 * Turns an optical frame, x right, y down and z into the scene, into a three.js
 * camera's, x right, y up and looking along -z: half a turn about x.
 */
const OPTICAL_TO_CAMERA = Object.freeze(new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(1, 0, 0), Math.PI));

/**
 * The world's up, which the inset's image keeps up.
 */
const WORLD_UP = Object.freeze(new THREE.Vector3(0, 0, 1));

/**
 * Where the inset is drawn unless a person placed it: in the bottom right corner, above
 * the Pop out button, a share of the view's width and height but no wider than its
 * widest; how narrow a person can make it and how near its edge a corner is grabbed; in
 * CSS pixels.
 */
export const INSET = Object.freeze({
  WIDTH_SHARE: 0.3,
  HEIGHT_SHARE: 0.45,
  WIDEST: 480,
  MARGIN: 12,
  BOTTOM: 48,
  BORDER: 2,
  NARROWEST: 120,
  GRIP: 14,
});

/**
 * What a press on the inset takes hold of: the inset, to move it, or one of its
 * corners, to scale it about the opposite one.
 */
export const InsetGrip = Object.freeze({
  MOVE: 'move',
  TOP_LEFT: 'top-left',
  TOP_RIGHT: 'top-right',
  BOTTOM_LEFT: 'bottom-left',
  BOTTOM_RIGHT: 'bottom-right',
});

/**
 * The pointer shown over each grip.
 */
const GRIP_CURSORS = Object.freeze({
  [InsetGrip.MOVE]: 'move',
  [InsetGrip.TOP_LEFT]: 'nwse-resize',
  [InsetGrip.BOTTOM_RIGHT]: 'nwse-resize',
  [InsetGrip.TOP_RIGHT]: 'nesw-resize',
  [InsetGrip.BOTTOM_LEFT]: 'nesw-resize',
});

/**
 * The tooltip of the inset, which says how to place it.
 */
export const INSET_HINT = 'Robot camera: drag to move, drag a corner to resize, double-click to reset';

/**
 * The sides an inset a person placed keeps its distance from.
 */
export const InsetSide = Object.freeze({ LEFT: 'left', RIGHT: 'right', TOP: 'top', BOTTOM: 'bottom' });

/**
 * @typedef {Object} InsetChoice Where a person placed the inset: its width and its
 *   distances from the side and from the top or bottom it is nearer to, so it keeps to
 *   its corner when the view changes size.
 * @property {number} width The inset's width, in CSS pixels.
 * @property {string} horizontal `InsetSide.LEFT` or `InsetSide.RIGHT`.
 * @property {number} x Its distance from that side.
 * @property {string} vertical `InsetSide.TOP` or `InsetSide.BOTTOM`.
 * @property {number} y Its distance from that edge.
 */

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

/**
 * @param {THREE.Quaternion} orientation A three.js camera's orientation in the world.
 * @returns {number} The quarter turns, 0 to 3 and counterclockwise as the camera looks,
 *   to roll the camera about its line of sight so that its image's top lies nearest
 *   the world's up: none for a camera mounted upright, one or three for one mounted on
 *   its side, such as the Stretch's, whose images come turned.
 */
export function uprightTurns(orientation) {
  const right = new THREE.Vector3(1, 0, 0).applyQuaternion(orientation).dot(WORLD_UP);
  const up = new THREE.Vector3(0, 1, 0).applyQuaternion(orientation).dot(WORLD_UP);
  // how far up the image's top lies after each quarter turn
  const tops = [up, -right, -up, right];
  return tops.indexOf(Math.max(...tops));
}

// %% inset

/**
 * @param {number} value A number.
 * @param {number} least The least it may be.
 * @param {number} most The most it may be; wins over the least.
 * @returns {number} The number kept between them.
 */
function clamp(value, least, most) {
  return Math.min(most, Math.max(least, value));
}

/**
 * @param {number} width The view's width, in CSS pixels.
 * @param {number} height The view's height, in CSS pixels.
 * @param {number} aspect How much wider than high the inset's camera sees.
 * @param {InsetChoice|null} chosen Where a person placed the inset, or null.
 * @returns {{x: number, y: number, width: number, height: number}} Where the inset is
 *   drawn, in CSS pixels from the view's bottom left: where it was placed, kept within
 *   the view, else in the bottom right corner.
 */
export function insetPlacement(width, height, aspect, chosen = null) {
  if (!chosen) {
    const insetWidth = Math.min(width * INSET.WIDTH_SHARE, height * INSET.HEIGHT_SHARE * aspect, INSET.WIDEST);
    return { x: width - insetWidth - INSET.MARGIN, y: INSET.BOTTOM, width: insetWidth, height: insetWidth / aspect };
  }
  const border = INSET.BORDER;
  const widest = Math.min(width, height * aspect) - 2 * border;
  const insetWidth = clamp(chosen.width, INSET.NARROWEST, widest);
  const insetHeight = insetWidth / aspect;
  const x = chosen.horizontal === InsetSide.LEFT ? chosen.x : width - insetWidth - chosen.x;
  const y = chosen.vertical === InsetSide.BOTTOM ? chosen.y : height - insetHeight - chosen.y;
  return {
    x: clamp(x, border, width - insetWidth - border),
    y: clamp(y, border, height - insetHeight - border),
    width: insetWidth,
    height: insetHeight,
  };
}

/**
 * @param {{x: number, y: number, width: number, height: number}} area Where a person put
 *   the inset, from the view's bottom left.
 * @param {number} width The view's width, in CSS pixels.
 * @param {number} height The view's height, in CSS pixels.
 * @returns {InsetChoice} The placement, kept from the side and the edge the inset's
 *   middle is nearer to.
 */
export function anchorInset(area, width, height) {
  const left = area.x + area.width / 2 < width / 2;
  const bottom = area.y + area.height / 2 < height / 2;
  return {
    width: area.width,
    horizontal: left ? InsetSide.LEFT : InsetSide.RIGHT,
    x: left ? area.x : width - area.x - area.width,
    vertical: bottom ? InsetSide.BOTTOM : InsetSide.TOP,
    y: bottom ? area.y : height - area.y - area.height,
  };
}

/**
 * @param {*} data A placement as it was remembered.
 * @returns {InsetChoice|null} The placement, or null when the data is none.
 */
export function insetChoiceOf(data) {
  if (!data || typeof data !== 'object') return null;
  const { width, horizontal, x, vertical, y } = data;
  if (![width, x, y].every(Number.isFinite)) return null;
  if (![InsetSide.LEFT, InsetSide.RIGHT].includes(horizontal) || ![InsetSide.TOP, InsetSide.BOTTOM].includes(vertical)) return null;
  return { width, horizontal, x, vertical, y };
}

/**
 * @param {{x: number, y: number, width: number, height: number}} area Where the inset
 *   is drawn, from the view's bottom left.
 * @param {number} x A point's distance from the view's left, in CSS pixels.
 * @param {number} y Its distance from the view's bottom.
 * @returns {string|null} The `InsetGrip` a press at the point takes: a corner within
 *   reach of the point, else the inset; null off the inset.
 */
export function insetGrip(area, x, y) {
  if (x < area.x || x > area.x + area.width || y < area.y || y > area.y + area.height) return null;
  const reach = Math.min(INSET.GRIP, area.width / 4, area.height / 4);
  const left = x - area.x <= reach;
  const right = area.x + area.width - x <= reach;
  const bottom = y - area.y <= reach;
  const top = area.y + area.height - y <= reach;
  if (top && left) return InsetGrip.TOP_LEFT;
  if (top && right) return InsetGrip.TOP_RIGHT;
  if (bottom && left) return InsetGrip.BOTTOM_LEFT;
  if (bottom && right) return InsetGrip.BOTTOM_RIGHT;
  return InsetGrip.MOVE;
}

/**
 * @param {{x: number, y: number, width: number, height: number}} area Where the inset
 *   was when its corner was grabbed, from the view's bottom left.
 * @param {string} grip The `InsetGrip` of the grabbed corner.
 * @param {number} x Where the pointer is now, from the view's left.
 * @param {number} y And from its bottom.
 * @param {number} aspect How much wider than high the inset's camera sees.
 * @returns {{x: number, y: number, width: number, height: number}} The inset scaled
 *   about the opposite corner, as far as the pointer reaches in either direction and no
 *   narrower than its narrowest, keeping its shape.
 */
export function resizeInset(area, grip, x, y, aspect) {
  const fromLeft = grip === InsetGrip.TOP_LEFT || grip === InsetGrip.BOTTOM_LEFT;
  const fromBottom = grip === InsetGrip.BOTTOM_LEFT || grip === InsetGrip.BOTTOM_RIGHT;
  const fixedX = fromLeft ? area.x + area.width : area.x;
  const fixedY = fromBottom ? area.y + area.height : area.y;
  const across = fromLeft ? fixedX - x : x - fixedX;
  const up = fromBottom ? fixedY - y : y - fixedY;
  const width = Math.max(INSET.NARROWEST, across, up * aspect);
  const height = width / aspect;
  return { x: fromLeft ? fixedX - width : fixedX, y: fromBottom ? fixedY - height : fixedY, width, height };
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
 * and picking, and hands them to the inset, which they move and scale: the inset shows
 * another camera's view, so what lies behind it is not what was pointed at. Its
 * listeners capture, so at the canvas they run before the controls' and picking's,
 * which do not, even though they are added later.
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
   * @param {function(Event): void} handle Called with each event held.
   */
  constructor(canvas, contains, handle = () => {}) {
    this.#canvas = canvas;
    this.#hold = (event) => {
      if (!contains(event.clientX, event.clientY)) return;
      event.stopImmediatePropagation();
      handle(event);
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
   * The quarter turns the camera is rolled about its line of sight, so that the image
   * stays upright however the lens is mounted: taken at its first pose and kept, so the
   * image does not flip while the robot looks down.
   * @type {number}
   */
  #turns = 0;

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
   * Where a person placed the inset, or null for its corner.
   * @type {InsetChoice|null}
   */
  #choice;

  /**
   * The browser's local storage, which keeps the placement, or null.
   * @type {Storage|null}
   */
  #storage;

  /**
   * Whether the inset set the canvas's pointer and tooltip, which it clears again.
   * @type {boolean}
   */
  #hinting = false;

  /**
   * Follows the pointer while a person moves or scales the inset, else null.
   * @type {function(PointerEvent): void|null}
   */
  #drag = null;

  /**
   * Ends moving or scaling the inset, else null.
   * @type {function(PointerEvent): void|null}
   */
  #drop = null;

  /**
   * The canvas's listeners for the pointer over it, to remove them again.
   * @type {Array<[string, function(PointerEvent): void, Object]>}
   */
  #pointerListeners;

  /**
   * @param {import('./scene-view.js').SceneView} view The 3D view to draw in.
   * @param {Array<THREE.Object3D>} lights The children of the view's scene that light
   *   it, which the robot's camera sees too.
   * @param {Storage|null} storage The browser's local storage, which keeps where a
   *   person placed the inset, or null.
   */
  constructor(view, lights = [], storage = null) {
    this.#view = view;
    this.#storage = storage;
    this.#choice = this.#stored();
    this.#seen = new Set([view.ground, view.content, ...lights]);
    this.#stopDrawing = view.onRender(() => this.#draw());
    const canvas = view.renderer.domElement;
    this.#guard = new InsetEventGuard(canvas, (clientX, clientY) => this.#contains(clientX, clientY), (event) => this.#handle(event));
    const capture = { capture: true };
    this.#pointerListeners = [
      ['pointermove', (event) => (this.#drag ? this.#drag(event) : this.#hint(event)), capture],
      ['pointerup', (event) => this.#drop?.(event), capture],
      ['pointercancel', (event) => this.#drop?.(event), capture],
      ['pointerleave', () => this.#hint(null), {}],
    ];
    for (const [type, listener, options] of this.#pointerListeners) canvas.addEventListener(type, listener, options);
  }

  /**
   * @returns {InsetChoice|null} Where a person placed the inset, or null for its corner.
   */
  get choice() {
    return this.#choice;
  }

  /**
   * Place the inset and remember where; null puts it back in its corner at its size.
   * @param {InsetChoice|null} choice Where to place it.
   */
  choose(choice) {
    this.#choice = choice;
    try {
      if (choice) this.#storage?.setItem(PageStorageKey.ROBOT_CAMERA, JSON.stringify(choice));
      else this.#storage?.removeItem(PageStorageKey.ROBOT_CAMERA);
    } catch {
      // Storage refused (private window, blocked site data): the placement lasts this page.
    }
    this.#view.requestRender();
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
    this.#turns = 0;
    this.#fitLens();
    this.#view.requestRender();
  }

  /**
   * @returns {number} The quarter turns the image is rolled to stay upright.
   */
  get turns() {
    return this.#turns;
  }

  /**
   * Give the camera the lens's angles and distances; turned a quarter, its image is as
   * high as the lens's is wide.
   */
  #fitLens() {
    if (!this.#lens) return;
    const sideways = this.#turns % 2 === 1;
    const high = sideways ? RobotCameraKey.HORIZONTAL_FIELD_OF_VIEW : RobotCameraKey.VERTICAL_FIELD_OF_VIEW;
    this.camera.fov = THREE.MathUtils.radToDeg(this.#lens[high]);
    this.camera.aspect = sideways ? 1 / lensAspect(this.#lens) : lensAspect(this.#lens);
    this.camera.near = this.#lens[RobotCameraKey.NEAR];
    this.camera.far = this.#lens[RobotCameraKey.FAR];
    this.camera.updateProjectionMatrix();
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
    if (!this.#placed) {
      this.#turns = uprightTurns(this.camera.quaternion);
      this.#fitLens();
    }
    this.camera.quaternion.multiply(new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 0, 1), (this.#turns * Math.PI) / 2));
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
    const canvas = this.#view.renderer.domElement;
    for (const [type, listener, options] of this.#pointerListeners) canvas.removeEventListener(type, listener, options);
  }

  /**
   * @returns {InsetChoice|null} The placement the browser kept, or null.
   */
  #stored() {
    try {
      return insetChoiceOf(JSON.parse(this.#storage?.getItem(PageStorageKey.ROBOT_CAMERA) ?? 'null'));
    } catch {
      return null;
    }
  }

  /**
   * @returns {THREE.Vector2} The view's size, in CSS pixels.
   */
  #size() {
    return this.#view.renderer.getSize(new THREE.Vector2());
  }

  /**
   * @param {{clientX: number, clientY: number}} event A pointer event.
   * @returns {{x: number, y: number}} Its point, from the view's bottom left.
   */
  #pointOf(event) {
    const canvas = this.#view.renderer.domElement.getBoundingClientRect();
    return { x: event.clientX - canvas.left, y: canvas.bottom - event.clientY };
  }

  /**
   * Move, scale or put back the inset, as an event held from the view asks; a wheel
   * turn on it does nothing.
   * @param {Event} event A press, wheel turn or double click on the inset.
   */
  #handle(event) {
    if (event.type === 'pointerdown' && event.button === 0) this.#grab(event);
    else if (event.type === 'dblclick') this.choose(null);
  }

  /**
   * Move the inset, or scale it by a corner, until the pointer goes up.
   * @param {PointerEvent} event The press on the inset.
   */
  #grab(event) {
    const area = this.#area();
    const start = this.#pointOf(event);
    const grip = insetGrip(area, start.x, start.y);
    if (!grip) return;
    event.preventDefault();
    this.#view.renderer.domElement.setPointerCapture?.(event.pointerId);
    const aspect = this.camera.aspect;
    this.#drag = (moving) => {
      const at = this.#pointOf(moving);
      const moved = grip === InsetGrip.MOVE
        ? { ...area, x: area.x + at.x - start.x, y: area.y + at.y - start.y }
        : resizeInset(area, grip, at.x, at.y, aspect);
      const size = this.#size();
      this.#place(anchorInset(moved, size.x, size.y), size);
    };
    this.#drop = (dropping) => {
      // the release belongs to the inset, not to a pick behind it
      dropping.stopImmediatePropagation();
      this.#drag = null;
      this.#drop = null;
      this.choose(this.#choice);
      this.#hint(dropping);
    };
  }

  /**
   * Show the inset at a placement, kept within the view, without remembering it.
   * @param {InsetChoice} choice Where to place it.
   * @param {THREE.Vector2} size The view's size.
   */
  #place(choice, size) {
    const area = insetPlacement(size.x, size.y, this.camera.aspect, choice);
    this.#choice = anchorInset(area, size.x, size.y);
    this.#view.requestRender();
  }

  /**
   * Show over the inset the pointer of what a press there takes hold of and how to
   * place it; clear them off it.
   * @param {PointerEvent|null} event The pointer moving over the canvas, or null when it
   *   left it.
   */
  #hint(event) {
    if (this.#drag) return;
    const area = event && this.#area();
    const point = area && this.#pointOf(event);
    const grip = point ? insetGrip(area, point.x, point.y) : null;
    if (!grip && !this.#hinting) return;
    const canvas = this.#view.renderer.domElement;
    canvas.style.cursor = grip ? GRIP_CURSORS[grip] : '';
    canvas.title = grip ? INSET_HINT : '';
    this.#hinting = Boolean(grip);
  }

  /**
   * @returns {{x: number, y: number, width: number, height: number}|null} Where the
   *   inset is drawn, in CSS pixels from the view's bottom left, or null while it is not.
   */
  #area() {
    if (!this.drawn) return null;
    const size = this.#size();
    return insetPlacement(size.x, size.y, this.camera.aspect, this.#choice);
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
