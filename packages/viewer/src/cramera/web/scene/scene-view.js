/**
 * The 3D view: renderer, camera, orbit controls, ground and render loop, owned
 * together and released together.
 */

import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { GTAOPass } from 'three/addons/postprocessing/GTAOPass.js';
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';

import { Bounds } from './bounds.js';
import { CameraFocusMarker } from './camera-focus-marker.js';

/**
 * The camera's lens and clipping planes unless a scene asks for others.
 */
export const DEFAULT_CAMERA = Object.freeze({ FIELD_OF_VIEW: 45, NEAR: 0.02, FAR: 400 });

/**
 * The exposure of scenes that set none.
 */
export const DEFAULT_EXPOSURE = 1;

/**
 * How much farther than needed to fit the content's bounding sphere the camera stands.
 */
const FRAMING_MARGIN = 1.0;

/**
 * The way the camera looks at content it frames: from the front left, above.
 */
const FRAMING_DIRECTION = Object.freeze([-0.8, -1.1, 1.2]);

/**
 * The size of the ground plane, in metres per side.
 */
const GROUND_SIZE = 200;

/**
 * How dark the ground's shadows are.
 */
const GROUND_SHADOW_OPACITY = 0.22;

/**
 * The longest frame time playback counts, in seconds, so a hidden tab does not jump.
 */
const LONGEST_STEP = 0.1;

/**
 * Where the inset view, such as the robot's camera, is drawn: in the bottom right
 * corner, above the Pop out button, a share of the view's width and height but no wider
 * than its widest, in CSS pixels.
 */
export const INSET = Object.freeze({ WIDTH_SHARE: 0.3, HEIGHT_SHARE: 0.45, WIDEST: 480, MARGIN: 12, BOTTOM: 48, BORDER: 2 });

/**
 * The layer of what the viewer draws inside the content to help people, such as axis
 * triads on links, which the view's camera sees and the inset's camera does not.
 */
export const OVERLAY_LAYER = 1;

/**
 * The colours of the inset's frame and of what its camera sees nothing at.
 */
const INSET_COLORS = Object.freeze({ BORDER: 0x1f2933, BACKGROUND: 0xd9dee3 });

/**
 * The events on the view that turn, zoom or pick, which the inset keeps for itself.
 */
export const INSET_HELD_EVENTS = Object.freeze(['pointerdown', 'wheel', 'dblclick']);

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
 * what was pointed at.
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

// %% errors

/**
 * A browser that cannot create a WebGL context.
 */
export class WebGlUnavailable extends Error {
  constructor() {
    super('This browser could not create a WebGL context for the 3D view.');
  }
}

// %% view

export class SceneView {
  /**
   * The element the canvas fills.
   * @type {HTMLElement}
   */
  #container;

  /**
   * Watches the container's size.
   * @type {ResizeObserver}
   */
  #resizeObserver;

  /**
   * The pending animation frame, or 0.
   * @type {number}
   */
  #animationFrame = 0;

  /**
   * The time of the previous animation frame, in milliseconds.
   * @type {number|null}
   */
  #previousTime = null;

  /**
   * Whether the next animation frame must render.
   * @type {boolean}
   */
  #needsRender = true;

  /**
   * The renderer.
   * @type {THREE.WebGLRenderer}
   */
  renderer;

  /**
   * The scene holding ground, lights and content.
   * @type {THREE.Scene}
   */
  scene = new THREE.Scene();

  /**
   * The group holding the shown bundle's models and objects.
   * @type {THREE.Group}
   */
  content = new THREE.Group();

  /**
   * The camera.
   * @type {THREE.PerspectiveCamera}
   */
  camera;

  /**
   * The orbit controls.
   * @type {OrbitControls}
   */
  controls;

  /**
   * The marker at the camera's focus, drawn while the camera is moved by hand.
   * @type {CameraFocusMarker}
   */
  focusMarker;

  /**
   * The ground plane, which only shows shadows.
   * @type {THREE.Mesh}
   */
  ground;

  /**
   * The passes drawing ambient occlusion, or null while it is off.
   * @type {EffectComposer|null}
   */
  #composer = null;

  /**
   * Called after each rendered frame, such as labels that follow the camera.
   * @type {Set<function(): void>}
   */
  #renderListeners = new Set();

  /**
   * The scene's background image, or null.
   * @type {THREE.Texture|null}
   */
  #background = null;

  /**
   * The camera drawn in the inset after each frame, or null for no inset.
   * @type {THREE.Camera|null}
   */
  #insetCamera = null;

  /**
   * The children of the scene the inset shows: the ground, the content and the lights;
   * the others, such as markers, collision checks and highlight boxes, help people and
   * stay out of what a robot's camera sees.
   * @type {Set<THREE.Object3D>}
   */
  #insetChildren;

  /**
   * Keeps the events on the inset from the controls and picking.
   * @type {InsetEventGuard}
   */
  #insetGuard;

  /**
   * @param {HTMLElement} container The element the canvas fills.
   * @throws {WebGlUnavailable} When the browser has no WebGL.
   */
  constructor(container) {
    this.#container = container;
    const canvas = container.ownerDocument.createElement('canvas');
    if (!canvas.getContext('webgl2')) throw new WebGlUnavailable();
    this.renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true });
    this.renderer.setPixelRatio(container.ownerDocument.defaultView.devicePixelRatio);
    this.renderer.shadowMap.enabled = true;
    this.renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    this.renderer.toneMapping = THREE.NeutralToneMapping;
    this.renderer.toneMappingExposure = DEFAULT_EXPOSURE;
    container.prepend(canvas);
    THREE.Object3D.DEFAULT_UP.set(0, 0, 1);
    this.camera = new THREE.PerspectiveCamera(DEFAULT_CAMERA.FIELD_OF_VIEW, 1, DEFAULT_CAMERA.NEAR, DEFAULT_CAMERA.FAR);
    this.camera.up.set(0, 0, 1);
    this.camera.layers.enable(OVERLAY_LAYER);
    this.#insetGuard = new InsetEventGuard(canvas, (clientX, clientY) => this.insetContains(clientX, clientY));
    this.controls = new OrbitControls(this.camera, canvas);
    this.controls.enableDamping = true;
    this.controls.zoomToCursor = true;
    this.controls.addEventListener('change', () => this.requestRender());
    this.focusMarker = new CameraFocusMarker(this);
    this.ground = new THREE.Mesh(
      new THREE.PlaneGeometry(GROUND_SIZE, GROUND_SIZE),
      new THREE.ShadowMaterial({ opacity: GROUND_SHADOW_OPACITY }),
    );
    this.ground.receiveShadow = true;
    this.scene.add(this.ground, this.content);
    this.#insetChildren = new Set([this.ground, this.content]);
    this.#resizeObserver = new ResizeObserver(() => this.#resize());
    this.#resizeObserver.observe(container);
    this.#resize();
  }

  /**
   * Render on every animation frame that needs it, and let time pass.
   * @param {function(number): boolean} onTick Called with the seconds since the
   *   previous frame; returns whether the scene changed.
   */
  start(onTick) {
    const loop = (time) => {
      const seconds = this.#previousTime === null ? 0 : Math.min((time - this.#previousTime) / 1000, LONGEST_STEP);
      this.#previousTime = time;
      if (onTick(seconds)) this.#needsRender = true;
      if (this.controls.update()) this.#needsRender = true;
      if (this.#needsRender) {
        this.#needsRender = false;
        if (this.#composer) this.#composer.render();
        else this.renderer.render(this.scene, this.camera);
        this.#renderInset();
        for (const listener of this.#renderListeners) listener();
      }
      this.#animationFrame = requestAnimationFrame(loop);
    };
    this.#animationFrame = requestAnimationFrame(loop);
  }

  /**
   * @param {function(): void} listener Called after each rendered frame.
   * @returns {function(): void} Stops calling the listener.
   */
  onRender(listener) {
    this.#renderListeners.add(listener);
    return () => this.#renderListeners.delete(listener);
  }

  /**
   * @returns {{width: number, height: number}} The size of the drawing, in CSS pixels.
   */
  get size() {
    return { width: this.#container.clientWidth, height: this.#container.clientHeight };
  }

  /**
   * Render on the next animation frame.
   */
  requestRender() {
    this.#needsRender = true;
  }

  /**
   * @param {THREE.PerspectiveCamera|null} camera A second camera to draw in a corner of
   *   the view, such as the robot's, or null for none.
   */
  setInset(camera) {
    this.#insetCamera = camera;
    this.requestRender();
  }

  /**
   * @param {THREE.Object3D} child A child of the scene the inset shows too, such as
   *   the group of its lights.
   */
  showInInset(child) {
    this.#insetChildren.add(child);
  }

  /**
   * @returns {{x: number, y: number, width: number, height: number}|null} Where the
   *   inset is drawn, in CSS pixels from the bottom left, or null without an inset.
   */
  insetArea() {
    if (!this.#insetCamera) return null;
    const size = this.renderer.getSize(new THREE.Vector2());
    return insetPlacement(size.x, size.y, this.#insetCamera.aspect);
  }

  /**
   * @param {number} clientX A point's distance from the page's left, in CSS pixels.
   * @param {number} clientY Its distance from the page's top.
   * @returns {boolean} Whether the inset is drawn at that point.
   */
  insetContains(clientX, clientY) {
    const area = this.insetArea();
    return area !== null && insetHolds(area, this.renderer.domElement.getBoundingClientRect(), clientX, clientY);
  }

  /**
   * Draw the inset camera's view, framed, over the frame drawn last.
   */
  #renderInset() {
    const area = this.insetArea();
    if (!area) return;
    const renderer = this.renderer;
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
    const hidden = hiddenFromInset(this.scene.children, this.#insetChildren);
    for (const child of hidden) child.visible = false;
    // the shadows were cast for the frame just drawn and stay the same
    renderer.shadowMap.autoUpdate = false;
    renderer.render(this.scene, this.#insetCamera);
    renderer.shadowMap.autoUpdate = updatesShadows;
    for (const child of hidden) child.visible = true;
    const size = renderer.getSize(new THREE.Vector2());
    renderer.setViewport(0, 0, size.x, size.y);
    renderer.setScissorTest(false);
    renderer.setClearColor(clearColor, clearAlpha);
  }

  /**
   * Clear every frame to a solid colour instead of leaving the page behind the canvas
   * showing through, as a video of the canvas needs, or back to see-through.
   * @param {string|null} color A CSS colour, or null for see-through.
   */
  setSolidBackground(color) {
    if (color) this.renderer.setClearColor(new THREE.Color(color), 1);
    else this.renderer.setClearColor(0x000000, 0);
    this.requestRender();
  }

  /**
   * @returns {Bounds|null} The box around the shown content, or null when it is empty.
   */
  contentBounds() {
    const box = new THREE.Box3().setFromObject(this.content);
    if (box.isEmpty()) return null;
    return new Bounds(box.min.toArray(), box.max.toArray());
  }

  /**
   * Look at a box from the front left, above, from far enough to see all of it.
   * @param {Bounds} bounds The box to frame.
   */
  frame(bounds) {
    const center = new THREE.Vector3(...bounds.center());
    const radius = Math.max(Math.hypot(...bounds.size()) / 2, DEFAULT_CAMERA.NEAR * 10);
    const distance = (radius * FRAMING_MARGIN) / Math.sin(THREE.MathUtils.degToRad(this.camera.fov) / 2);
    const direction = new THREE.Vector3(...FRAMING_DIRECTION).normalize();
    this.lookFrom(center.clone().addScaledVector(direction, distance), center);
  }

  /**
   * @param {THREE.Vector3} position Where the camera stands.
   * @param {THREE.Vector3} target What it looks at.
   */
  lookFrom(position, target) {
    this.camera.position.copy(position);
    this.controls.target.copy(target);
    this.controls.update();
    this.requestRender();
  }

  /**
   * Use the lens and clipping a scene asks for; fields it leaves out keep the defaults.
   * @param {number|null} fieldOfView The vertical field of view in degrees.
   * @param {number|null} far The far clipping distance in metres.
   */
  setLens(fieldOfView, far) {
    this.camera.fov = fieldOfView ?? DEFAULT_CAMERA.FIELD_OF_VIEW;
    this.camera.far = far ?? DEFAULT_CAMERA.FAR;
    this.controls.maxDistance = this.camera.far / 2;
    this.camera.updateProjectionMatrix();
    this.requestRender();
  }

  /**
   * @param {number|null} exposure The tone-mapping exposure, or null for the default.
   */
  setExposure(exposure) {
    this.renderer.toneMappingExposure = exposure ?? DEFAULT_EXPOSURE;
    this.requestRender();
  }

  /**
   * @param {boolean} shown Whether the ground plane catches shadows.
   */
  showGround(shown) {
    this.ground.visible = shown;
    this.requestRender();
  }

  /**
   * @returns {boolean} Whether ambient occlusion is drawn.
   */
  get ambientOcclusion() {
    return this.#composer !== null;
  }

  /**
   * @param {boolean} enabled Whether to darken creases and contacts by ambient occlusion.
   */
  setAmbientOcclusion(enabled) {
    if (enabled === this.ambientOcclusion) return;
    if (enabled) {
      const size = this.renderer.getSize(new THREE.Vector2());
      this.#composer = new EffectComposer(this.renderer);
      this.#composer.addPass(new RenderPass(this.scene, this.camera));
      this.#composer.addPass(new GTAOPass(this.scene, this.camera, size.x, size.y));
      this.#composer.addPass(new OutputPass());
      this.#composer.setSize(size.x, size.y);
    } else {
      this.#composer.dispose();
      this.#composer = null;
    }
    this.requestRender();
  }

  /**
   * @param {string|null} url The scene's background image, or null for none.
   */
  setBackground(url) {
    this.#background?.dispose();
    this.#background = null;
    this.scene.background = null;
    if (url) {
      new THREE.TextureLoader().loadAsync(url).then((texture) => {
        texture.colorSpace = THREE.SRGBColorSpace;
        this.#background = texture;
        this.scene.background = texture;
        this.requestRender();
      });
    }
    this.requestRender();
  }

  /**
   * Fit the renderer and camera to the container.
   */
  #resize() {
    const width = Math.max(this.#container.clientWidth, 1);
    const height = Math.max(this.#container.clientHeight, 1);
    this.renderer.setSize(width, height, false);
    this.#composer?.setSize(width, height);
    this.camera.aspect = width / height;
    this.camera.updateProjectionMatrix();
    this.requestRender();
  }

  /**
   * Stop rendering and release the renderer, controls and observer.
   */
  dispose() {
    cancelAnimationFrame(this.#animationFrame);
    this.setAmbientOcclusion(false);
    this.#background?.dispose();
    this.#resizeObserver.disconnect();
    this.#insetGuard.dispose();
    this.controls.dispose();
    this.renderer.dispose();
    this.renderer.domElement.remove();
  }
}
