/**
 * The robot camera insets: the scene seen through the chosen cameras of the scene's
 * robots, placed at the pose of each camera's optical frame and drawn into a corner of
 * the 3D view after each of its frames.
 */

import * as THREE from 'three';

import { ModelKey, PageStorageKey, RobotCameraKey, RobotKey, SceneKey } from '../protocol.js';
import { applyPose } from './poses.js';

/**
 * Turns an optical frame (x right, y down, z forward) into a three.js camera frame
 * (x right, y up, looking along -z): half a turn about x.
 */
const OPTICAL_TO_CAMERA = Object.freeze(new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(1, 0, 0), Math.PI));

/**
 * The world's up, which the inset's image keeps up.
 */
const WORLD_UP = Object.freeze(new THREE.Vector3(0, 0, 1));

/**
 * The inset's layout, in CSS pixels: its default size as a share of the view's width and
 * height, at most `WIDEST` wide; its gap to the view's side and to the next inset; its
 * height above the bottom, clear of the Pop out button; its frame; its smallest width;
 * and how near a corner a press grabs the corner.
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
 * What a press on the inset takes hold of: the inset, to move it, or a corner, to scale
 * it about the opposite one.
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
 * The inset's tooltip.
 */
export const INSET_HINT = 'Robot camera: drag to move, drag a corner to resize, double-click to reset';

/**
 * The sides a placed inset keeps its distance from.
 */
export const InsetSide = Object.freeze({ LEFT: 'left', RIGHT: 'right', TOP: 'top', BOTTOM: 'bottom' });

/**
 * @typedef {Object} InsetChoice Where a person placed an inset: its width and its
 *   distance from the nearer side and the nearer of top and bottom, so it keeps to its
 *   corner when the view changes size.
 * @property {number} width The inset's width, in CSS pixels.
 * @property {string} horizontal `InsetSide.LEFT` or `InsetSide.RIGHT`.
 * @property {number} x Its distance from that side.
 * @property {string} vertical `InsetSide.TOP` or `InsetSide.BOTTOM`.
 * @property {number} y Its distance from that edge.
 */

/**
 * @typedef {{x: number, y: number, width: number, height: number}} InsetArea Where an
 *   inset is drawn, in CSS pixels from the view's bottom left.
 */

/**
 * @typedef {{label: string, lenses: Array<Object>}} SceneRobot A robot of the scene with
 *   its cameras, the default one first.
 */

/**
 * @typedef {Object} CameraChoice What the Layers panel offers below the Robot camera
 *   switch: a robot, with its cameras below it, or one of its cameras.
 * @property {string} label The switch's text.
 * @property {SceneRobot} [robot] The robot a robot's switch chooses.
 * @property {Array<CameraChoice>} [choices] A robot's cameras.
 * @property {string} [lens] The name of the camera a camera's switch chooses.
 */

/**
 * The name tag in the inset's top left corner, in CSS pixels: its height, the space
 * beside its text and the text's size.
 */
const INSET_LABEL = Object.freeze({ HEIGHT: 18, PADDING: 6, FONT_SIZE: 11 });

/**
 * The colours of the inset's frame, of what its camera sees nothing at, and of its name
 * tag.
 */
const INSET_COLORS = Object.freeze({ BORDER: 0x1f2933, BACKGROUND: 0xd9dee3, LABEL: 'rgba(31, 41, 51, 0.8)', LABEL_TEXT: '#ffffff' });

/**
 * Looks at a plane that fills the viewport, on which the name tag is drawn.
 */
const LABEL_CAMERA = new THREE.OrthographicCamera(-1, 1, 1, -1, -1, 1);

/**
 * The inset that last set each canvas's pointer and tooltip, so that insets on one
 * canvas do not clear each other's.
 * @type {WeakMap<EventTarget, RobotCameraView>}
 */
const HINTING = new WeakMap();

/**
 * The insets on each canvas in the order they are drawn, so the last one is on top.
 * @type {WeakMap<EventTarget, Array<RobotCameraView>>}
 */
const DRAWING_ORDER = new WeakMap();

/**
 * How far up the image's top must point, as the cosine of its angle to the world's up,
 * for a quarter turn to count as upright; a camera looking nearly straight up or down
 * has none.
 */
const CLEARLY_UP = 0.5;

// %% lenses

/**
 * @param {Array<Object>} lenses A robot's cameras.
 * @returns {Array<Object>} The same cameras, its default one (else its first) first.
 */
export function defaultFirst(lenses) {
  const main = lenses.find((lens) => lens[RobotCameraKey.DEFAULT]) ?? lenses[0];
  return main ? [main, ...lenses.filter((lens) => lens !== main)] : [];
}

/**
 * @param {Object} description A scene's `scene.json`.
 * @returns {Array<SceneRobot>} The scene's robots that have cameras, the selected one
 *   first. Robots that share a label, such as two PR2s, are labelled with the prefix
 *   their cameras' names start with too, such as "PR2 (pr2_a)".
 */
export function sceneRobots(description) {
  const selected = description[SceneKey.ROBOT]?.[RobotKey.IDENTIFIER] ?? null;
  const isSelected = (model) => selected !== null && model[ModelKey.IDENTIFIER] === selected;
  const robots = (description[SceneKey.MODELS] ?? [])
    .filter((model) => model[ModelKey.ROBOT] && model[ModelKey.CAMERAS]?.length)
    .sort((first, second) => isSelected(second) - isSelected(first))
    .map((model) => ({ label: model[ModelKey.LABEL] ?? model[ModelKey.NAME], lenses: defaultFirst(model[ModelKey.CAMERAS]) }));
  const shared = (robot) => robots.filter((other) => other.label === robot.label).length > 1;
  return robots.map((robot) => {
    const prefix = robot.lenses[0][RobotCameraKey.NAME].split('/').slice(0, -1).join('/');
    return prefix && shared(robot) ? { ...robot, label: `${robot.label} (${prefix})` } : robot;
  });
}

/**
 * @param {string} name A camera's name.
 * @returns {string} The key the browser keeps the placement of its inset under.
 */
export function insetStorageKey(name) {
  return `${PageStorageKey.ROBOT_CAMERA}.${name}`;
}

/**
 * @param {SceneRobot} robot One of the scene's robots.
 * @param {Object} lens One of its cameras.
 * @returns {string} The camera's name without its path, the robot's default camera
 *   marked main.
 */
export function lensLabel(robot, lens) {
  return lens[RobotCameraKey.NAME].split('/').at(-1) + (lens === robot.lenses[0] ? ' (main)' : '');
}

/**
 * @param {Array<SceneRobot>} robots The scene's robots with cameras.
 * @returns {Array<CameraChoice>} What to offer below the Robot camera switch: one
 *   robot's cameras right below it; several robots each, with its cameras below it.
 */
export function cameraChoices(robots) {
  const lensChoices = (robot) => robot.lenses.map((lens) => ({ label: lensLabel(robot, lens), lens: lens[RobotCameraKey.NAME] }));
  if (robots.length === 1) return lensChoices(robots[0]);
  return robots.map((robot) => ({ label: robot.label, robot, choices: lensChoices(robot) }));
}

/**
 * @param {Object} lens A robot's camera.
 * @returns {number} Its image's width over its height.
 */
export function lensAspect(lens) {
  return Math.tan(lens[RobotCameraKey.HORIZONTAL_FIELD_OF_VIEW] / 2) / Math.tan(lens[RobotCameraKey.VERTICAL_FIELD_OF_VIEW] / 2);
}

/**
 * @param {THREE.Quaternion} orientation A three.js camera's orientation in the world.
 * @returns {number|null} The quarter turns (0 to 3, counterclockwise as the camera looks)
 *   to roll the camera about its line of sight so that the image's top is nearest the
 *   world's up: 0 for an upright camera, 1 or 3 for one mounted on its side, such as the
 *   Stretch's; null while it looks so far up or down that no turn is clearly upright.
 */
export function uprightTurns(orientation) {
  const right = new THREE.Vector3(1, 0, 0).applyQuaternion(orientation).dot(WORLD_UP);
  const up = new THREE.Vector3(0, 1, 0).applyQuaternion(orientation).dot(WORLD_UP);
  // how far up the image's top points after each quarter turn
  const tops = [up, -right, -up, right];
  const highest = Math.max(...tops);
  return highest > CLEARLY_UP ? tops.indexOf(highest) : null;
}

// %% inset layout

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
 * @param {number} aspect The inset's width over its height.
 * @param {InsetChoice|null} chosen Where a person placed the inset, or null.
 * @returns {InsetArea} Where the inset is drawn: where it was placed, kept within the
 *   view, else in the bottom right corner.
 */
export function insetPlacement(width, height, aspect, chosen = null) {
  if (!chosen) return insetRow(width, height, [aspect])[0];
  const border = INSET.BORDER;
  const insetWidth = clamp(chosen.width, INSET.NARROWEST, Math.min(width, height * aspect) - 2 * border);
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
 * @param {number} width The view's width, in CSS pixels.
 * @param {number} height The view's height, in CSS pixels.
 * @param {Array<number>} aspects The width over the height of each inset.
 * @returns {Array<InsetArea>} Where insets nobody placed are drawn: side by side from the
 *   bottom right corner leftwards, each at its default size, all narrowed alike where
 *   the row does not fit.
 */
export function insetRow(width, height, aspects) {
  const widths = aspects.map((aspect) => Math.min(width * INSET.WIDTH_SHARE, height * INSET.HEIGHT_SHARE * aspect, INSET.WIDEST));
  const room = width - INSET.MARGIN * (aspects.length + 1);
  const scale = Math.min(1, room / widths.reduce((sum, each) => sum + each, 0));
  let right = width - INSET.MARGIN;
  return widths.map((each, index) => {
    const insetWidth = each * scale;
    right -= insetWidth;
    const area = { x: right, y: INSET.BOTTOM, width: insetWidth, height: insetWidth / aspects[index] };
    right -= INSET.MARGIN;
    return area;
  });
}

/**
 * @param {InsetArea} area Where a person put the inset.
 * @param {number} width The view's width, in CSS pixels.
 * @param {number} height The view's height, in CSS pixels.
 * @returns {InsetChoice} The placement, measured from the side and the edge nearest the
 *   inset's middle.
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
 * @param {*} data A placement as it was stored.
 * @returns {InsetChoice|null} The placement, or null unless the data is one.
 */
export function insetChoiceOf(data) {
  if (!data || typeof data !== 'object') return null;
  const { width, horizontal, x, vertical, y } = data;
  if (![width, x, y].every(Number.isFinite)) return null;
  if (![InsetSide.LEFT, InsetSide.RIGHT].includes(horizontal) || ![InsetSide.TOP, InsetSide.BOTTOM].includes(vertical)) return null;
  return { width, horizontal, x, vertical, y };
}

/**
 * @param {InsetArea} area Where the inset is drawn.
 * @param {number} x A point's distance from the view's left, in CSS pixels.
 * @param {number} y Its distance from the view's bottom.
 * @returns {string|null} The `InsetGrip` a press at the point takes: a corner within reach,
 *   else the inset; null off the inset.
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
 * @param {InsetArea} area Where the inset was when its corner was grabbed.
 * @param {string} grip The `InsetGrip` of the grabbed corner.
 * @param {number} x Where the pointer is now, from the view's left.
 * @param {number} y And from its bottom.
 * @param {number} aspect The inset's width over its height.
 * @returns {InsetArea} The inset scaled about the opposite corner, as far as the pointer
 *   reaches in either direction, keeping its shape and no narrower than its narrowest.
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
 * @param {THREE.WebGLRenderer} renderer The renderer of the 3D view.
 * @param {string} text The text of an inset's name tag.
 * @returns {{scene: THREE.Scene, width: number}|null} The tag on a plane that fills the
 *   viewport, drawn at the screen's pixel ratio, and its width in CSS pixels; null
 *   without a text or where the page cannot draw text.
 */
function labelScene(renderer, text) {
  const canvas = text ? renderer.domElement.ownerDocument?.createElement('canvas') : null;
  const context = canvas?.getContext?.('2d');
  if (!context) return null;
  const ratio = renderer.getPixelRatio?.() ?? 1;
  const font = `600 ${INSET_LABEL.FONT_SIZE * ratio}px system-ui, sans-serif`;
  context.font = font;
  const width = Math.ceil(context.measureText(text).width / ratio) + 2 * INSET_LABEL.PADDING;
  canvas.width = width * ratio;
  canvas.height = INSET_LABEL.HEIGHT * ratio;
  // a canvas forgets its font when it is resized
  context.font = font;
  context.fillStyle = INSET_COLORS.LABEL;
  context.fillRect(0, 0, canvas.width, canvas.height);
  context.fillStyle = INSET_COLORS.LABEL_TEXT;
  context.textBaseline = 'middle';
  context.fillText(text, INSET_LABEL.PADDING * ratio, canvas.height / 2);
  const map = new THREE.CanvasTexture(canvas);
  map.colorSpace = THREE.SRGBColorSpace;
  const material = new THREE.MeshBasicMaterial({ map, transparent: true, depthTest: false, depthWrite: false, toneMapped: false });
  return { scene: new THREE.Scene().add(new THREE.Mesh(new THREE.PlaneGeometry(2, 2), material)), width };
}

/**
 * @param {Array<THREE.Object3D>} children The children of a scene.
 * @param {Set<THREE.Object3D>} shown The children the inset shows.
 * @returns {Array<THREE.Object3D>} The visible children the inset hides while it is drawn.
 */
export function hiddenFromInset(children, shown) {
  return children.filter((child) => child.visible && !shown.has(child));
}

// %% view

export class RobotCameraView {
  /**
   * The camera that looks through the lens.
   * @type {THREE.PerspectiveCamera}
   */
  camera = new THREE.PerspectiveCamera();

  /**
   * The robot's camera looked through, as `scene.json` describes it.
   * @type {Object}
   */
  #lens;

  /**
   * Whether the inset is shown.
   * @type {boolean}
   */
  #shown = false;

  /**
   * Whether the camera stands at a pose of the lens yet.
   * @type {boolean}
   */
  #placed = false;

  /**
   * The quarter turns the camera is rolled about its line of sight to keep the image
   * upright; fixed at the first pose that is clearly upright, so the image does not flip
   * when the robot looks down.
   * @type {number}
   */
  #turns = 0;

  /**
   * Whether the quarter turns are fixed yet.
   * @type {boolean}
   */
  #turned = false;

  /**
   * The 3D view the inset is drawn in.
   * @type {import('./scene-view.js').SceneView}
   */
  #view;

  /**
   * The children of the view's scene the robot camera sees: the ground, the content and
   * the lights, but not the markers, collision checks and highlight boxes.
   * @type {Set<THREE.Object3D>}
   */
  #seen;

  /**
   * Stops drawing the inset after the view's frames.
   * @type {function(): void}
   */
  #stopDrawing;

  /**
   * Where a person placed the inset, or null.
   * @type {InsetChoice|null}
   */
  #choice;

  /**
   * The browser's local storage, which keeps the placement, or null.
   * @type {Storage|null}
   */
  #storage;

  /**
   * Where the inset stands while nobody placed it, among the other insets; null to stand
   * alone in the corner.
   * @type {function(RobotCameraView): InsetArea|null}
   */
  #row;

  /**
   * While a person moves or scales the inset: what follows the pointer, what ends it and
   * what lets go of the pointer when the inset goes first; else null.
   * @type {{move: function(PointerEvent): void, drop: function(PointerEvent): void, release: function(): void}|null}
   */
  #dragging = null;

  /**
   * The canvas's listeners, to remove them again.
   * @type {Array<[string, function(Event): void, Object]>}
   */
  #listeners;

  /**
   * The text of the inset's name tag.
   * @type {string}
   */
  #label;

  /**
   * The name tag to draw over the image, or null.
   * @type {{scene: THREE.Scene, width: number}|null}
   */
  #labelScene;

  /**
   * @param {import('./scene-view.js').SceneView} view The 3D view to draw in.
   * @param {Object} lens The robot's camera to look through.
   * @param {Object} [options]
   * @param {Array<THREE.Object3D>} [options.lights] The children of the view's scene that
   *   light it, which the robot camera sees too.
   * @param {Storage|null} [options.storage] The browser's local storage, which keeps where
   *   a person placed the inset.
   * @param {function(RobotCameraView): InsetArea|null} [options.row] Where the inset
   *   stands while nobody placed it.
   * @param {string} [options.label] The text of the inset's name tag; none when empty.
   */
  constructor(view, lens, { lights = [], storage = null, row = null, label = '' } = {}) {
    this.#view = view;
    this.#lens = lens;
    this.#label = label;
    this.#labelScene = labelScene(view.renderer, label);
    this.#storage = storage;
    this.#row = row;
    this.#choice = this.#stored();
    this.#seen = new Set([view.ground, view.content, ...lights]);
    this.#fitLens();
    this.#stopDrawing = view.onRender(() => this.#draw());
    const canvas = view.renderer.domElement;
    DRAWING_ORDER.set(canvas, [...(DRAWING_ORDER.get(canvas) ?? []), this]);
    // capturing listeners run before those of the controls and of picking, which are not
    const capture = { capture: true };
    this.#listeners = [
      ['pointerdown', (event) => this.#press(event), capture],
      ['wheel', (event) => this.#hold(event) && event.preventDefault(), capture],
      ['dblclick', (event) => this.#hold(event) && this.choose(null), capture],
      ['pointermove', (event) => (this.#dragging ? this.#dragging.move(event) : this.#hint(event)), capture],
      ['pointerup', (event) => this.#dragging?.drop(event), capture],
      ['pointercancel', (event) => this.#dragging?.drop(event), capture],
      ['pointerleave', () => this.#hint(null), {}],
    ];
    for (const [type, listener, options] of this.#listeners) view.renderer.domElement.addEventListener(type, listener, options);
  }

  /**
   * @returns {InsetChoice|null} Where a person placed the inset, or null.
   */
  get choice() {
    return this.#choice;
  }

  /**
   * Place the inset and store where; null puts it back in its corner at its size.
   * @param {InsetChoice|null} choice Where to place it.
   */
  choose(choice) {
    this.#choice = choice;
    const key = insetStorageKey(this.#lens[RobotCameraKey.NAME]);
    try {
      if (choice) this.#storage?.setItem(key, JSON.stringify(choice));
      else this.#storage?.removeItem(key);
    } catch {
      // storage refused (private window, blocked site data): the placement lasts this page
    }
    this.#view.requestRender();
  }

  /**
   * @returns {boolean} Whether the inset is drawn: shown and placed at a pose.
   */
  get drawn() {
    return this.#shown && this.#placed;
  }

  /**
   * @returns {number} The quarter turns the image is rolled to stay upright.
   */
  get turns() {
    return this.#turns;
  }

  /**
   * @returns {string} The text of the inset's name tag.
   */
  get label() {
    return this.#label;
  }

  /**
   * @param {Object<string, Array<number>>} poses The world pose of each camera's optical
   *   frame by camera name; the camera stays where it is when its own is missing.
   */
  place(poses) {
    const pose = poses[this.#lens[RobotCameraKey.NAME]];
    if (!pose) return;
    applyPose(this.camera, pose);
    this.camera.quaternion.multiply(OPTICAL_TO_CAMERA);
    const turns = this.#turned ? null : uprightTurns(this.camera.quaternion);
    if (turns !== null) {
      this.#turns = turns;
      this.#turned = true;
      this.#fitLens();
    }
    this.camera.quaternion.multiply(new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 0, 1), (this.#turns * Math.PI) / 2));
    this.camera.updateMatrixWorld();
    this.#placed = true;
    this.#view.requestRender();
  }

  /**
   * @param {boolean} shown Whether to draw the inset.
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
    const canvas = this.#view.renderer.domElement;
    DRAWING_ORDER.set(canvas, (DRAWING_ORDER.get(canvas) ?? []).filter((each) => each !== this));
    for (const [type, listener, options] of this.#listeners) canvas.removeEventListener(type, listener, options);
    this.#dragging?.release();
    this.#dragging = null;
    if (HINTING.get(canvas) === this) this.#hint(null);
    const tag = this.#labelScene?.scene.children[0];
    tag?.material.map.dispose();
    tag?.material.dispose();
    tag?.geometry.dispose();
  }

  /**
   * Give the camera the lens's angles and distances; turned a quarter, the image is as
   * high as the lens's is wide.
   */
  #fitLens() {
    const sideways = this.#turns % 2 === 1;
    const high = sideways ? RobotCameraKey.HORIZONTAL_FIELD_OF_VIEW : RobotCameraKey.VERTICAL_FIELD_OF_VIEW;
    this.camera.fov = THREE.MathUtils.radToDeg(this.#lens[high]);
    this.camera.aspect = sideways ? 1 / lensAspect(this.#lens) : lensAspect(this.#lens);
    this.camera.near = this.#lens[RobotCameraKey.NEAR];
    this.camera.far = this.#lens[RobotCameraKey.FAR];
    this.camera.updateProjectionMatrix();
  }

  /**
   * @returns {InsetChoice|null} The placement the browser stored, or null.
   */
  #stored() {
    try {
      return insetChoiceOf(JSON.parse(this.#storage?.getItem(insetStorageKey(this.#lens[RobotCameraKey.NAME])) ?? 'null'));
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
   * @param {{clientX: number, clientY: number}} event A pointer event.
   * @returns {string|null} The `InsetGrip` a press there takes, or null off the inset.
   */
  #gripAt(event) {
    const area = this.#area();
    const point = area && this.#pointOf(event);
    const grip = point ? insetGrip(area, point.x, point.y) : null;
    return grip && !this.#coveredAt(point) ? grip : null;
  }

  /**
   * @param {{x: number, y: number}} point A point from the view's bottom left.
   * @returns {boolean} Whether an inset drawn over this one covers the point.
   */
  #coveredAt(point) {
    const order = DRAWING_ORDER.get(this.#view.renderer.domElement) ?? [];
    return order.slice(order.indexOf(this) + 1).some((above) => {
      const area = above.#area();
      return area !== null && insetGrip(area, point.x, point.y) !== null;
    });
  }

  /**
   * Keep a press, wheel turn or double click on the inset from the view's controls and
   * picking, since what lies behind the inset is not what was pointed at.
   * @param {Event} event The event on the canvas.
   * @returns {string|null} The `InsetGrip` it is on, or null off the inset.
   */
  #hold(event) {
    const grip = this.#gripAt(event);
    if (grip) event.stopImmediatePropagation();
    return grip;
  }

  /**
   * Move the inset, or scale it by a corner, until the pointer goes up.
   * @param {PointerEvent} event A press on the canvas.
   */
  #press(event) {
    const grip = this.#hold(event);
    // a second pointer while one drags is held from the view but moves nothing
    if (!grip || event.button !== 0 || this.#dragging) return;
    event.preventDefault();
    const area = this.#area();
    const start = this.#pointOf(event);
    const canvas = this.#view.renderer.domElement;
    const { pointerId } = event;
    canvas.setPointerCapture?.(pointerId);
    const aspect = this.camera.aspect;
    this.#dragging = {
      move: (moving) => {
        if (moving.pointerId !== pointerId) return;
        const at = this.#pointOf(moving);
        const moved = grip === InsetGrip.MOVE
          ? { ...area, x: area.x + at.x - start.x, y: area.y + at.y - start.y }
          : resizeInset(area, grip, at.x, at.y, aspect);
        const size = this.#size();
        // kept within the view, then measured from its nearest corner again
        const kept = insetPlacement(size.x, size.y, aspect, anchorInset(moved, size.x, size.y));
        this.#choice = anchorInset(kept, size.x, size.y);
        this.#view.requestRender();
      },
      drop: (dropping) => {
        if (dropping.pointerId !== pointerId) return;
        // the release belongs to the inset, not to a pick behind it
        dropping.stopImmediatePropagation();
        this.#dragging = null;
        this.choose(this.#choice);
        this.#hint(dropping);
      },
      release: () => {
        if (canvas.hasPointerCapture?.(pointerId)) canvas.releasePointerCapture(pointerId);
      },
    };
  }

  /**
   * Over the inset, show the pointer of what a press takes and the tooltip; off it, clear
   * them.
   * @param {PointerEvent|null} event The pointer moving over the canvas, or null when it
   *   left it.
   */
  #hint(event) {
    const canvas = this.#view.renderer.domElement;
    const hinting = HINTING.get(canvas);
    if (this.#dragging || hinting?.#dragging) return;
    const grip = event && this.#gripAt(event);
    if (!grip && hinting !== this) return;
    canvas.style.cursor = grip ? GRIP_CURSORS[grip] : '';
    canvas.title = grip ? INSET_HINT : '';
    if (grip) HINTING.set(canvas, this);
    else HINTING.delete(canvas);
  }

  /**
   * @returns {InsetArea|null} Where the inset is drawn, or null while it is not, as in a
   *   view with no room for it.
   */
  #area() {
    if (!this.drawn) return null;
    const size = this.#size();
    const area = !this.#choice && this.#row ? this.#row(this) : insetPlacement(size.x, size.y, this.camera.aspect, this.#choice);
    return area?.width >= 1 && area.height >= 1 ? area : null;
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
    if (this.#labelScene) {
      // the name tag over the image's top left corner, which it is not to clear
      const clears = renderer.autoClear;
      renderer.setViewport(x, y + height - INSET_LABEL.HEIGHT, this.#labelScene.width, INSET_LABEL.HEIGHT);
      renderer.autoClear = false;
      renderer.render(this.#labelScene.scene, LABEL_CAMERA);
      renderer.autoClear = clears;
    }
    renderer.shadowMap.autoUpdate = updatesShadows;
    for (const child of hidden) child.visible = true;
    const size = renderer.getSize(new THREE.Vector2());
    renderer.setViewport(0, 0, size.x, size.y);
    renderer.setScissorTest(false);
    renderer.setClearColor(clearColor, clearAlpha);
  }
}

// %% cameras

export class RobotCameras {
  /**
   * The 3D view the insets are drawn in.
   * @type {import('./scene-view.js').SceneView}
   */
  #view;

  /**
   * The lights and the storage every inset gets.
   * @type {{lights: Array<THREE.Object3D>, storage: Storage|null}}
   */
  #insetOptions;

  /**
   * The scene's robots with cameras, the selected one first.
   * @type {Array<SceneRobot>}
   */
  #robots = [];

  /**
   * The names of the cameras looked through.
   * @type {Set<string>}
   */
  #chosen = new Set();

  /**
   * The inset of each chosen camera, by camera name.
   * @type {Map<string, RobotCameraView>}
   */
  #insets = new Map();

  /**
   * Whether the insets are shown.
   * @type {boolean}
   */
  #shown = false;

  /**
   * The poses placed last, where a camera chosen later starts.
   * @type {Object<string, Array<number>>}
   */
  #poses = {};

  /**
   * @param {import('./scene-view.js').SceneView} view The 3D view to draw in.
   * @param {Array<THREE.Object3D>} lights The children of the view's scene that light it.
   * @param {Storage|null} storage The browser's local storage, which keeps where a person
   *   placed each inset.
   */
  constructor(view, lights = [], storage = null) {
    this.#view = view;
    this.#insetOptions = { lights, storage };
  }

  /**
   * @returns {boolean} Whether the insets are shown.
   */
  get shown() {
    return this.#shown;
  }

  /**
   * @returns {Array<SceneRobot>} The scene's robots with cameras, the selected one first.
   */
  get robots() {
    return this.#robots;
  }

  /**
   * @returns {Array<Object>} The cameras of all of the scene's robots, in order.
   */
  get lenses() {
    return this.#robots.flatMap((robot) => robot.lenses);
  }

  /**
   * Look through the cameras of a new scene's robots: those chosen before that it has
   * too, else the selected robot's default camera.
   * @param {Array<SceneRobot>} robots The scene's robots, as `sceneRobots` gives them.
   */
  setRobots(robots) {
    this.#robots = robots;
    this.#poses = {};
    const names = this.lenses.map((lens) => lens[RobotCameraKey.NAME]);
    const kept = names.filter((name) => this.#chosen.has(name));
    this.#chosen = new Set(kept.length ? kept : names.slice(0, 1));
    for (const inset of this.#insets.values()) inset.dispose();
    this.#insets.clear();
    for (const name of this.#chosen) this.#open(name);
  }

  /**
   * @param {boolean} shown Whether to draw the chosen cameras' insets.
   */
  setShown(shown) {
    this.#shown = shown;
    for (const inset of this.#insets.values()) inset.setShown(shown);
  }

  /**
   * @param {string} name A camera's name.
   * @returns {boolean} Whether it is looked through.
   */
  isChosen(name) {
    return this.#chosen.has(name);
  }

  /**
   * Look through a camera too, or no longer.
   * @param {string} name The camera's name.
   * @param {boolean} chosen Whether to look through it.
   */
  choose(name, chosen) {
    if (chosen === this.#chosen.has(name)) return;
    if (chosen) {
      this.#chosen.add(name);
      this.#open(name);
    } else {
      this.#chosen.delete(name);
      this.#insets.get(name)?.dispose();
      this.#insets.delete(name);
    }
    this.#view.requestRender();
  }

  /**
   * @param {SceneRobot} robot One of the scene's robots.
   * @returns {boolean} Whether any of its cameras is looked through.
   */
  isRobotChosen(robot) {
    return robot.lenses.some((lens) => this.#chosen.has(lens[RobotCameraKey.NAME]));
  }

  /**
   * Look through a robot's default camera, unless one of its cameras is looked through
   * already; or through none of its cameras any longer.
   * @param {SceneRobot} robot One of the scene's robots.
   * @param {boolean} chosen Whether to look through it.
   */
  chooseRobot(robot, chosen) {
    if (chosen && this.isRobotChosen(robot)) return;
    const names = robot.lenses.map((lens) => lens[RobotCameraKey.NAME]);
    for (const name of chosen ? names.slice(0, 1) : names) this.choose(name, chosen);
  }

  /**
   * @param {string} name A camera's name.
   * @returns {RobotCameraView|null} Its inset while it is chosen, else null.
   */
  viewOf(name) {
    return this.#insets.get(name) ?? null;
  }

  /**
   * @param {Object<string, Array<number>>} poses The world pose of each camera's optical
   *   frame by camera name.
   */
  place(poses) {
    this.#poses = poses;
    for (const inset of this.#insets.values()) inset.place(poses);
  }

  /**
   * Draw the inset of a chosen camera, at the pose placed last.
   * @param {string} name The camera's name.
   */
  #open(name) {
    const named = (each) => each[RobotCameraKey.NAME] === name;
    const robot = this.#robots.find((each) => each.lenses.some(named));
    const lens = robot?.lenses.find(named);
    if (!lens) return;
    const label = `${robot.label} · ${lensLabel(robot, lens)}`;
    const inset = new RobotCameraView(this.#view, lens, { ...this.#insetOptions, label, row: (view) => this.#rowArea(view) });
    inset.place(this.#poses);
    inset.setShown(this.#shown);
    this.#insets.set(name, inset);
  }

  /**
   * @param {RobotCameraView} inset A drawn inset nobody placed.
   * @returns {InsetArea} Its place in the row of the drawn insets nobody placed, in the
   *   order of the cameras.
   */
  #rowArea(inset) {
    const row = this.lenses
      .map((lens) => this.#insets.get(lens[RobotCameraKey.NAME]))
      .filter((each) => each?.drawn && !each.choice);
    const size = this.#view.renderer.getSize(new THREE.Vector2());
    return insetRow(size.x, size.y, row.map((each) => each.camera.aspect))[row.indexOf(inset)];
  }
}
