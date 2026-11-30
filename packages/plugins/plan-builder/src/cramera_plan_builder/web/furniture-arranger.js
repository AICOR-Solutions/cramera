/**
 * Moving the furniture of the twin's environment on the viewer's scene page: with
 * *Move furniture* on, the bodies the robot profile lets a person move are highlighted
 * under the pointer, dragged across the floor and turned about the vertical; each move
 * is kept once the twin shows the body runs into nothing new, and put back otherwise.
 * *Reset layout* puts every body back where the site places it.
 */

import * as THREE from 'three';

import { PlacedBodyKey, RobotProfileKey } from '../../protocol.js';
import { ownBounds } from '../../scene/scene-picking.js';
import { applyLayout, bareName, bodyLabel, linkPose, movableLinks, MovableBodies, placeLink, turnedPose } from './builder/environment-layout.js';

/**
 * What the page says and labels, in the person's words.
 */
export const ArrangeText = Object.freeze({
  BUTTON: 'Move furniture',
  DONE: 'Done',
  TURN_LEFT: '⟲ Turn',
  TURN_RIGHT: '⟳ Turn',
  RESET: 'Reset layout',
  HINT: 'Drag a highlighted chair or table across the floor. Click one, then Turn or the Q and E keys, to turn it.',
  NONE: 'Nothing in this room can be moved.',
  /** @param {string} label @returns {string} */
  checking: (label) => `Checking where the ${label} would stand…`,
  /** @param {string} label @returns {string} */
  moved: (label) => `The ${label} stands at its new place. The Plan Builder, its checks and simulations use it.`,
  /** @param {string} label @returns {string} */
  selected: (label) => `The ${label} is chosen: Turn or Q and E turn it.`,
  RESET_DONE: 'Every piece of furniture is back where the site places it.',
  RESET_CONFIRM: 'Put every piece of furniture back where the site places it?',
});

/**
 * How far one turn turns a body, in radians: 15°.
 */
export const TURN_STEP = Math.PI / 12;

/**
 * The keys that turn the chosen body, counter-clockwise and clockwise.
 */
export const TurnKey = Object.freeze({ LEFT: 'q', RIGHT: 'e' });

/**
 * How far, in pixels, the pointer may move between press and release for a click.
 */
const CLICK_DISTANCE = 4;

/**
 * The primary pointer button.
 */
const PRIMARY_BUTTON = 0;

/**
 * The colour of the box around the body under the pointer.
 */
const HOVER_COLOR = 0xf59e0b;

/**
 * The pointer's look over a body that can be moved, and while one is dragged.
 */
const Cursor = Object.freeze({ GRAB: 'grab', GRABBING: 'grabbing', NONE: '' });

/**
 * The class of the scene page's part while furniture is moved.
 */
const ACTIVE_CLASS = 'arranging';

// %% arranger

export class FurnitureArranger {
  /** @type {import('../../scene/scene-view.js').SceneView} */
  #view;

  /** @type {import('./builder/builder-api.js').PlanBuilderApi} */
  #api;

  /** The environment bundle's name. @type {string} */
  #environment;

  /** @type {MovableBodies} */
  #movable;

  /** The environment's layout as kept now, or null. @type {Object|null} */
  #layout;

  /** The environment's URDF models shown now. @type {Array<THREE.Object3D>} */
  #models = [];

  /** The links a person may move. @type {Array<THREE.Object3D>} */
  #links = [];

  /** Whether furniture is being moved. @type {boolean} */
  #active = false;

  /** The link under the pointer, or null. @type {THREE.Object3D|null} */
  #hovered = null;

  /** The link clicked or moved last, which a turn turns, or null. @type {THREE.Object3D|null} */
  #chosen = null;

  /** The box around the hovered or chosen link. @type {THREE.Box3Helper|null} */
  #highlight = null;

  /**
   * The link pressed now, where it stood, the height it was gripped at, the offset from
   * the grip and where the pointer was pressed; null while none is pressed.
   * @type {{link: THREE.Object3D, start: Array<number>, height: number, offset: Array<number>, press: {x: number, y: number}, moved: boolean}|null}
   */
  #press = null;

  /** Whether a move or reset waits for its answer. @type {boolean} */
  #busy = false;

  /** The canvas and document listeners, to remove them again. @type {Array<[Object, string, function(Event): void]>} */
  #listeners = [];

  /** The toggle among the scene page's actions. @type {HTMLButtonElement} */
  button;

  /** The bar over the 3D view while furniture is moved. @type {HTMLElement} */
  bar;

  /** What the bar says. @type {HTMLElement} */
  #message;

  /**
   * @param {Document} document The scene page's document.
   * @param {import('../../scene/scene-view.js').SceneView} view The scene page's 3D view.
   * @param {import('./builder/builder-api.js').PlanBuilderApi} api The plan builder's routes.
   * @param {string} environment The twin's environment bundle.
   * @param {MovableBodies} movable The bodies a person may move.
   * @param {Object|null} layout The environment's kept `EnvironmentLayout`, or null.
   */
  constructor(document, view, api, environment, movable, layout) {
    this.#view = view;
    this.#api = api;
    this.#environment = environment;
    this.#movable = movable;
    this.#layout = layout;
    this.button = document.createElement('button');
    this.button.type = 'button';
    this.button.className = 'secondary arrange-toggle';
    this.button.textContent = ArrangeText.BUTTON;
    this.button.setAttribute('aria-pressed', 'false');
    this.button.addEventListener('click', () => this.setActive(!this.#active));
    this.bar = document.createElement('div');
    this.bar.className = 'arrange-bar';
    this.bar.hidden = true;
    this.#message = document.createElement('p');
    this.#message.className = 'arrange-message';
    this.#message.setAttribute('role', 'status');
    const buttons = document.createElement('div');
    buttons.className = 'arrange-buttons';
    buttons.append(
      this.#barButton(document, ArrangeText.TURN_LEFT, () => this.turnChosen(TURN_STEP)),
      this.#barButton(document, ArrangeText.TURN_RIGHT, () => this.turnChosen(-TURN_STEP)),
      this.#barButton(document, ArrangeText.RESET, () => this.resetLayout(globalThis.confirm ?? (() => true))),
      this.#barButton(document, ArrangeText.DONE, () => this.setActive(false)),
    );
    this.bar.append(this.#message, buttons);
    view.renderer.domElement.parentElement?.append(this.bar);
    const canvas = view.renderer.domElement;
    this.#listen(canvas, 'pointerdown', (event) => this.#pressed(event));
    this.#listen(canvas, 'pointermove', (event) => this.#pointerMoved(event));
    this.#listen(canvas, 'pointerup', (event) => this.#released(event));
    this.#listen(canvas, 'pointercancel', () => this.#cancelPress());
    this.#listen(canvas, 'pointerleave', () => this.#hover(null));
    this.#listen(document, 'keydown', (event) => this.#keyPressed(event));
  }

  /**
   * @returns {boolean} Whether furniture is being moved.
   */
  get active() {
    return this.#active;
  }

  /**
   * @returns {Object|null} The environment's layout as kept now.
   */
  get layout() {
    return this.#layout;
  }

  /**
   * @returns {string} What the bar says now.
   */
  get message() {
    return this.#message.textContent;
  }

  /**
   * Take the environment's models of a newly shown scene: each moved body stands where
   * the layout keeps it.
   * @param {Array<THREE.Object3D>} models The scene's environment models.
   */
  showModels(models) {
    this.#cancelPress();
    this.#hover(null);
    this.#chosen = null;
    this.#models = models;
    applyLayout(models, this.#layout);
    this.#links = movableLinks(models, this.#movable);
    this.#view.requestRender();
  }

  /**
   * @returns {Array<string>} The names of the bodies a person may move in the shown scene.
   */
  movableBodies() {
    return this.#links.map((link) => bareName(link.urdfName ?? link.name));
  }

  /**
   * Turn moving furniture on or off.
   * @param {boolean} active Whether furniture is to be moved.
   */
  setActive(active) {
    this.#active = active;
    this.#cancelPress();
    this.#hover(null);
    this.#chosen = null;
    this.#showHighlight();
    this.bar.hidden = !active;
    this.button.setAttribute('aria-pressed', String(active));
    this.button.classList.toggle(ACTIVE_CLASS, active);
    if (active) this.#say(this.#links.length ? ArrangeText.HINT : ArrangeText.NONE);
  }

  /**
   * Turn the chosen body about the vertical through its middle and keep it there once
   * the twin admits it.
   * @param {number} angle How far, in radians, counter-clockwise.
   * @returns {Promise<void>} Settles once the turn was kept or put back.
   */
  turnChosen(angle) {
    const link = this.#chosen;
    if (!this.#active || this.#busy || !link) return Promise.resolve();
    const start = linkPose(link);
    const centre = ownBounds(link).getCenter(new THREE.Vector3());
    placeLink(link, turnedPose(start, [centre.x, centre.y], angle));
    this.#showHighlight();
    return this.#keep(link, start);
  }

  /**
   * Put every body back where the site places it, once the person agrees.
   * @param {function(string): boolean} confirm Asks the person.
   * @returns {Promise<void>} Settles once the layout was reset or the reset refused.
   */
  resetLayout(confirm) {
    if (this.#busy || !confirm(ArrangeText.RESET_CONFIRM)) return Promise.resolve();
    this.#busy = true;
    const kept = this.#layout;
    // the page stays usable and says why, when the plan builder refuses the reset
    return this.#api.resetEnvironmentLayout(this.#environment).then(
      (layout) => {
        applyLayout(this.#models, kept, PlacedBodyKey.ORIGINAL);
        this.#layout = layout;
        this.#busy = false;
        this.#showHighlight();
        this.#view.requestRender();
        this.#say(ArrangeText.RESET_DONE);
      },
      (error) => {
        this.#busy = false;
        console.warn('The layout could not be reset:', error);
        this.#say(error.message);
      },
    );
  }

  /**
   * Remove the listeners, the bar and the highlight.
   */
  dispose() {
    for (const [target, type, listener] of this.#listeners) target.removeEventListener(type, listener);
    this.#listeners = [];
    this.#highlight?.removeFromParent();
    this.bar.remove();
  }

  // %% pointer

  /**
   * @param {PointerEvent} event A press on the canvas.
   */
  #pressed(event) {
    if (!this.#active || this.#busy || event.button !== PRIMARY_BUTTON) return;
    const hit = this.#hitAt(event);
    if (!hit) return;
    const { link, point } = hit;
    const start = linkPose(link);
    this.#press = { link, start, height: point.z, offset: [start[0] - point.x, start[1] - point.y], press: { x: event.clientX, y: event.clientY }, moved: false };
    this.#view.controls.enabled = false;
    this.#setCursor(Cursor.GRABBING);
  }

  /**
   * @param {PointerEvent} event A move over the canvas.
   */
  #pointerMoved(event) {
    if (!this.#active) return;
    const press = this.#press;
    if (!press) {
      this.#hover(this.#busy ? null : (this.#hitAt(event)?.link ?? null));
      return;
    }
    press.moved ||= Math.hypot(event.clientX - press.press.x, event.clientY - press.press.y) > CLICK_DISTANCE;
    if (!press.moved) return;
    const point = this.#planePoint(event, press.height);
    if (!point) return;
    placeLink(press.link, [point[0] + press.offset[0], point[1] + press.offset[1], ...press.start.slice(2)]);
    this.#showHighlight();
    this.#view.requestRender();
  }

  /**
   * @param {PointerEvent} event The release.
   */
  #released(event) {
    const press = this.#press;
    if (!press) return;
    this.#press = null;
    this.#view.controls.enabled = true;
    this.#setCursor(this.#hovered ? Cursor.GRAB : Cursor.NONE);
    this.#chosen = press.link;
    this.#showHighlight();
    if (!press.moved) {
      this.#say(ArrangeText.selected(bodyLabel(press.link.urdfName ?? press.link.name)));
      return;
    }
    this.#keep(press.link, press.start);
  }

  /**
   * End a press without moving anything.
   */
  #cancelPress() {
    const press = this.#press;
    this.#press = null;
    if (!press) return;
    this.#view.controls.enabled = true;
    if (press.moved) placeLink(press.link, press.start);
    this.#setCursor(Cursor.NONE);
  }

  /**
   * @param {KeyboardEvent} event A key pressed on the page.
   */
  #keyPressed(event) {
    if (!this.#active || event.target?.closest?.('input, textarea, select')) return;
    const key = event.key?.toLowerCase();
    if (key === TurnKey.LEFT) this.turnChosen(TURN_STEP);
    else if (key === TurnKey.RIGHT) this.turnChosen(-TURN_STEP);
  }

  // %% keeping a move

  /**
   * Ask the plan builder to keep a link where it stands now; put it back when refused.
   * @param {THREE.Object3D} link The moved link.
   * @param {Array<number>} start Where it stood before.
   * @returns {Promise<void>} Settles once the move was kept or put back.
   */
  #keep(link, start) {
    const name = bareName(link.urdfName ?? link.name);
    const label = bodyLabel(name);
    this.#busy = true;
    this.#say(ArrangeText.checking(label));
    // a refused move is put back and the page says why, so it stays usable
    return this.#api.moveEnvironmentBody(this.#environment, name, linkPose(link)).then(
      (layout) => {
        this.#layout = layout;
        this.#busy = false;
        this.#say(ArrangeText.moved(label));
      },
      (error) => {
        placeLink(link, start);
        this.#busy = false;
        this.#showHighlight();
        this.#view.requestRender();
        console.warn(`The ${label} was not moved:`, error);
        this.#say(error.message);
      },
    );
  }

  // %% looking

  /**
   * @param {PointerEvent} event A pointer event over the canvas.
   * @returns {THREE.Raycaster} The ray from the camera through the pointer.
   */
  #ray(event) {
    const canvas = this.#view.renderer.domElement.getBoundingClientRect();
    const pointer = new THREE.Vector2(((event.clientX - canvas.left) / canvas.width) * 2 - 1, 1 - ((event.clientY - canvas.top) / canvas.height) * 2);
    const ray = new THREE.Raycaster();
    ray.setFromCamera(pointer, this.#view.camera);
    return ray;
  }

  /**
   * @param {PointerEvent} event A pointer event over the canvas.
   * @returns {{link: THREE.Object3D, point: THREE.Vector3}|null} The nearest movable
   *   link under the pointer and where the pointer meets it, or null.
   */
  #hitAt(event) {
    const ray = this.#ray(event);
    const candidates = this.#links.filter((link) => ray.ray.intersectsBox(ownBounds(link)));
    let nearest = null;
    for (const link of candidates) {
      const hit = ray.intersectObject(link, true).find((candidate) => candidate.object.isMesh && candidate.object.visible && this.#ownerOf(candidate.object) === link);
      if (hit && (!nearest || hit.distance < nearest.distance)) nearest = { link, point: hit.point, distance: hit.distance };
    }
    return nearest ? { link: nearest.link, point: nearest.point } : null;
  }

  /**
   * @param {THREE.Object3D} object A mesh.
   * @returns {THREE.Object3D|null} The link it belongs to.
   */
  #ownerOf(object) {
    for (let current = object; current; current = current.parent) if (current.isURDFLink) return current;
    return null;
  }

  /**
   * @param {PointerEvent} event A pointer event over the canvas.
   * @param {number} height The height of a horizontal plane, in metres.
   * @returns {Array<number>|null} Where the pointer meets the plane, `[x, y]`, or null.
   */
  #planePoint(event, height) {
    const point = this.#ray(event).ray.intersectPlane(new THREE.Plane(new THREE.Vector3(0, 0, 1), -height), new THREE.Vector3());
    return point ? [point.x, point.y] : null;
  }

  /**
   * @param {THREE.Object3D|null} link The link under the pointer, or null.
   */
  #hover(link) {
    if (link === this.#hovered) return;
    this.#hovered = link;
    if (!this.#press) this.#setCursor(link ? Cursor.GRAB : Cursor.NONE);
    this.#showHighlight();
  }

  /**
   * Draw the box around the link pressed, hovered or chosen.
   */
  #showHighlight() {
    this.#highlight?.removeFromParent();
    this.#highlight = null;
    const link = this.#active ? (this.#press?.link ?? this.#hovered ?? this.#chosen) : null;
    if (link) {
      this.#highlight = new THREE.Box3Helper(ownBounds(link), HOVER_COLOR);
      this.#view.scene.add(this.#highlight);
    }
    this.#view.requestRender();
  }

  // %% elements

  /**
   * @param {string} cursor The pointer's look over the canvas.
   */
  #setCursor(cursor) {
    this.#view.renderer.domElement.style.cursor = cursor;
  }

  /**
   * @param {string} text What the bar says.
   */
  #say(text) {
    this.#message.textContent = text;
  }

  /**
   * @param {Document} document The page's document.
   * @param {string} text The button's text.
   * @param {function(): void} action What a click does.
   * @returns {HTMLButtonElement} A button of the bar.
   */
  #barButton(document, text, action) {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'secondary';
    button.textContent = text;
    button.addEventListener('click', action);
    return button;
  }

  /**
   * @param {Object} target The canvas or the document.
   * @param {string} type An event type.
   * @param {function(Event): void} listener Its listener.
   */
  #listen(target, type, listener) {
    target.addEventListener(type, listener);
    this.#listeners.push([target, type, listener]);
  }
}

/**
 * @param {Object|null} profile The catalog's robot profile, or null.
 * @returns {MovableBodies} The bodies of its environment a person may move.
 */
export function movableBodiesOf(profile) {
  return new MovableBodies(profile?.[RobotProfileKey.MOVABLE_BODIES] ?? []);
}
