import { test } from 'node:test';
import assert from 'node:assert/strict';

import * as THREE from 'three';

import { FrameAxes } from '../../src/cramera/web/scene/frame-axes.js';
import {
  INSET,
  INSET_HINT,
  InsetGrip,
  InsetSide,
  RobotCameraView,
  RobotCameras,
  anchorInset,
  cameraChoices,
  defaultFirst,
  hiddenFromInset,
  insetChoiceOf,
  insetGrip,
  insetPlacement,
  insetRow,
  insetStorageKey,
  lensAspect,
  lensLabel,
  resizeInset,
  sceneRobots,
  uprightTurns,
} from '../../src/cramera/web/scene/robot-camera.js';
import { OVERLAY_LAYER } from '../../src/cramera/web/scene/scene-view.js';
import { ModelKey, RobotCameraKey, RobotKey, SceneKey } from '../../src/cramera/web/protocol.js';

/**
 * @param {Object} fields The fields that differ from the PR2's kinect.
 * @returns {Object} A robot's camera.
 */
function lens(fields = {}) {
  return {
    [RobotCameraKey.NAME]: 'PR2KinectV1',
    [RobotCameraKey.HORIZONTAL_FIELD_OF_VIEW]: 0.99483,
    [RobotCameraKey.VERTICAL_FIELD_OF_VIEW]: 0.75049,
    [RobotCameraKey.NEAR]: 0.2,
    [RobotCameraKey.FAR]: 10,
    [RobotCameraKey.DEFAULT]: true,
    ...fields,
  };
}

/**
 * @returns {Object} A 3D view with a ground, content and a canvas, that notes how often
 *   it is asked to render and which listeners draw after its frames.
 */
function fakeView() {
  return {
    ground: new THREE.Object3D(),
    content: new THREE.Group(),
    renderer: { domElement: new EventTarget() },
    scene: new THREE.Scene(),
    renderListeners: new Set(),
    renderRequests: 0,
    requestRender() {
      this.renderRequests += 1;
    },
    onRender(listener) {
      this.renderListeners.add(listener);
      return () => this.renderListeners.delete(listener);
    },
  };
}

function closeTo(actual, expected) {
  actual.toArray().forEach((value, index) => assert.ok(Math.abs(value - expected[index]) < 1e-9, `${actual.toArray()} is not ${expected}`));
}

// %% lenses

test('the default camera comes first, else the first, the others keep their order', () => {
  const [left, right] = ['left', 'right'].map((name) => lens({ [RobotCameraKey.NAME]: name, [RobotCameraKey.DEFAULT]: false }));
  const names = (lenses) => defaultFirst(lenses).map((each) => each[RobotCameraKey.NAME]);
  assert.deepEqual(names([left, lens(), right]), ['PR2KinectV1', 'left', 'right']);
  assert.deepEqual(names([left, right]), ['left', 'right']);
  assert.deepEqual(defaultFirst([]), []);
});

test('the image is as much wider than high as the angles of view say', () => {
  assert.ok(Math.abs(lensAspect(lens()) - Math.tan(0.99483 / 2) / Math.tan(0.75049 / 2)) < 1e-12);
});

test('the camera takes the lens angle from top to bottom and its distances', () => {
  const view = new RobotCameraView(fakeView(), lens());
  assert.ok(Math.abs(view.camera.fov - THREE.MathUtils.radToDeg(0.75049)) < 1e-9);
  assert.equal(view.camera.near, 0.2);
  assert.equal(view.camera.far, 10);
});

// %% placing

test('the camera looks along its optical frame z axis, with the image top along -y', () => {
  const view = new RobotCameraView(fakeView(), lens());
  view.place({ PR2KinectV1: [1, 2, 1.5, 0, 0, 0, 1] });
  closeTo(view.camera.position, [1, 2, 1.5]);
  closeTo(view.camera.getWorldDirection(new THREE.Vector3()), [0, 0, 1]);
  closeTo(new THREE.Vector3(0, 1, 0).applyQuaternion(view.camera.quaternion), [0, -1, 0]);
});

test('a camera whose optical frame looks along x sees along x with z up', () => {
  // the optical frame of a camera looking ahead: z along x, x along -y, y along -z
  const optical = new THREE.Quaternion().setFromRotationMatrix(new THREE.Matrix4().makeBasis(
    new THREE.Vector3(0, -1, 0), new THREE.Vector3(0, 0, -1), new THREE.Vector3(1, 0, 0),
  ));
  const view = new RobotCameraView(fakeView(), lens());
  view.place({ PR2KinectV1: [0, 0, 0, optical.x, optical.y, optical.z, optical.w] });
  closeTo(view.camera.getWorldDirection(new THREE.Vector3()), [1, 0, 0]);
  closeTo(new THREE.Vector3(0, 1, 0).applyQuaternion(view.camera.quaternion), [0, 0, 1]);
});

/**
 * @returns {Array<number>} The pose of the Stretch's head camera at its start: its
 *   optical frame turned a quarter about y, so the image's right is the world's down.
 */
function stretchPose() {
  return [1.0454, 0.99706, 1.32219, 0, Math.SQRT1_2, 0, Math.SQRT1_2];
}

test('a camera mounted on its side shows its image upright and as high as it is wide', () => {
  const view = new RobotCameraView(fakeView(), lens());
  view.place({ PR2KinectV1: stretchPose() });
  assert.equal(view.turns, 1);
  closeTo(view.camera.getWorldDirection(new THREE.Vector3()), [1, 0, 0]);
  closeTo(new THREE.Vector3(0, 1, 0).applyQuaternion(view.camera.quaternion), [0, 0, 1]);
  assert.ok(Math.abs(view.camera.aspect - 1 / lensAspect(lens())) < 1e-12);
  assert.ok(Math.abs(view.camera.fov - THREE.MathUtils.radToDeg(0.99483)) < 1e-9);
});

test('the image keeps its turn while the camera tilts', () => {
  const view = new RobotCameraView(fakeView(), lens());
  view.place({ PR2KinectV1: stretchPose() });
  // looking straight down, where no turn is nearer upright than another
  const down = new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 1, 0), Math.PI);
  view.place({ PR2KinectV1: [0, 0, 1, down.x, down.y, down.z, down.w] });
  assert.equal(view.turns, 1);
});

test('an upright camera is not turned and one upside down is turned half', () => {
  const ahead = new THREE.Quaternion().setFromRotationMatrix(new THREE.Matrix4().makeBasis(
    new THREE.Vector3(0, -1, 0), new THREE.Vector3(0, 0, -1), new THREE.Vector3(1, 0, 0),
  )).multiply(new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(1, 0, 0), Math.PI));
  assert.equal(uprightTurns(ahead), 0);
  const upsideDown = ahead.clone().multiply(new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 0, 1), Math.PI));
  assert.equal(uprightTurns(upsideDown), 2);
});

test('a camera that first looks straight down is turned once it clearly looks ahead', () => {
  // nearly straight down, the image's right edge tipped 0.3° up: no turn is upright
  const down = new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(1, 0, 0), THREE.MathUtils.degToRad(-0.3)).multiply(
    new THREE.Quaternion().setFromRotationMatrix(new THREE.Matrix4().makeBasis(
      new THREE.Vector3(0, -1, 0), new THREE.Vector3(-1, 0, 0), new THREE.Vector3(0, 0, -1),
    )),
  );
  const looking = down.clone().multiply(new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(1, 0, 0), Math.PI));
  assert.equal(uprightTurns(looking), null);
  const view = new RobotCameraView(fakeView(), lens());
  view.place({ PR2KinectV1: [0, 0, 1, down.x, down.y, down.z, down.w] });
  assert.equal(view.turns, 0);
  view.place({ PR2KinectV1: stretchPose() });
  assert.equal(view.turns, 1);
  assert.ok(Math.abs(view.camera.aspect - 1 / lensAspect(lens())) < 1e-12);
});

// %% showing

test('the view is drawn only once it is shown and placed', () => {
  const sceneView = fakeView();
  const view = new RobotCameraView(sceneView, lens());
  view.setShown(true);
  assert.equal(view.drawn, false);
  const requests = sceneView.renderRequests;
  view.place({ PR2KinectV1: [0, 0, 0, 0, 0, 0, 1] });
  assert.equal(view.drawn, true);
  assert.ok(sceneView.renderRequests > requests);
  view.setShown(false);
  assert.equal(view.drawn, false);
});

test('the view draws after each frame of the 3D view until it is disposed', () => {
  const sceneView = fakeView();
  const view = new RobotCameraView(sceneView, lens());
  assert.equal(sceneView.renderListeners.size, 1);
  view.dispose();
  assert.equal(sceneView.renderListeners.size, 0);
});

test('a state without the lens pose leaves the camera where it was', () => {
  const view = new RobotCameraView(fakeView(), lens());
  view.place({ PR2KinectV1: [1, 0, 0, 0, 0, 0, 1] });
  view.place({});
  closeTo(view.camera.position, [1, 0, 0]);
});

// %% what the robot sees

test('the robot camera does not see the axis triads the view camera sees', () => {
  const link = new THREE.Object3D();
  const axes = new FrameAxes({ requestRender() {} });
  axes.show([link]);
  const [triad] = link.children;
  const viewCamera = new THREE.PerspectiveCamera();
  viewCamera.layers.enable(OVERLAY_LAYER);
  assert.ok(triad.layers.test(viewCamera.layers));
  assert.ok(!triad.layers.test(new RobotCameraView(fakeView(), lens()).camera.layers));
});

// %% the inset

test('the inset stands in the bottom right corner above the Pop out button', () => {
  const area = insetPlacement(1600, 800, 4 / 3);
  assert.equal(area.width, INSET.WIDEST);
  assert.equal(area.height, INSET.WIDEST * 3 / 4);
  assert.equal(area.x + area.width + INSET.MARGIN, 1600);
  assert.equal(area.y, INSET.BOTTOM);
});

test('the inset narrows with a narrow view and stays low in a flat one', () => {
  assert.equal(insetPlacement(1000, 800, 4 / 3).width, 1000 * INSET.WIDTH_SHARE);
  const flat = insetPlacement(1600, 300, 4 / 3);
  assert.ok(Math.abs(flat.height - 300 * INSET.HEIGHT_SHARE) < 1e-9);
});

test('insets no person placed stand side by side from the bottom right corner', () => {
  const [first, second] = insetRow(1600, 800, [4 / 3, 3 / 4]);
  assert.deepEqual(first, insetPlacement(1600, 800, 4 / 3));
  assert.equal(second.x + second.width + INSET.MARGIN, first.x);
  assert.equal(second.y, INSET.BOTTOM);
  assert.ok(Math.abs(second.width / second.height - 3 / 4) < 1e-9);
});

test('a row too wide for the view narrows its insets alike', () => {
  const row = insetRow(1000, 800, [4 / 3, 4 / 3, 4 / 3, 4 / 3, 4 / 3]);
  assert.ok(Math.abs(row.at(-1).x - INSET.MARGIN) < 1e-9);
  row.forEach((area) => assert.ok(Math.abs(area.width - row[0].width) < 1e-9));
});

test('the inset hides the visible children it does not show', () => {
  const [content, markers, hiddenAlready] = [new THREE.Group(), new THREE.Group(), new THREE.Group()];
  hiddenAlready.visible = false;
  assert.deepEqual(hiddenFromInset([content, markers, hiddenAlready], new Set([content])), [markers]);
});

// %% placing the inset

/**
 * @param {Object} fields The fields that differ from an inset 400 wide, 20 from the
 *   right and 30 from the bottom.
 * @returns {Object} Where a person placed the inset.
 */
function choice(fields = {}) {
  return { width: 400, horizontal: InsetSide.RIGHT, x: 20, vertical: InsetSide.BOTTOM, y: 30, ...fields };
}

test('a placed inset keeps its distance from its side and edge', () => {
  assert.deepEqual(insetPlacement(1600, 800, 2, choice()), { x: 1180, y: 30, width: 400, height: 200 });
  const topLeft = insetPlacement(1600, 800, 2, choice({ horizontal: InsetSide.LEFT, vertical: InsetSide.TOP }));
  assert.deepEqual(topLeft, { x: 20, y: 570, width: 400, height: 200 });
});

test('a placed inset stays within the view and no narrower than its narrowest', () => {
  const far = insetPlacement(1600, 800, 2, choice({ x: -500, y: 5000 }));
  assert.equal(far.x + far.width + INSET.BORDER, 1600);
  assert.equal(far.y + far.height + INSET.BORDER, 800);
  assert.equal(insetPlacement(1600, 800, 2, choice({ width: 10 })).width, INSET.NARROWEST);
  // as high as a flat view, but for the frame
  assert.equal(insetPlacement(1600, 300, 2, choice({ width: 5000 })).width, 300 * 2 - 2 * INSET.BORDER);
});

test('a moved inset keeps to the corner its middle is nearest', () => {
  const area = { x: 1180, y: 30, width: 400, height: 200 };
  assert.deepEqual(anchorInset(area, 1600, 800), choice());
  assert.deepEqual(anchorInset({ ...area, x: 20, y: 570 }, 1600, 800), choice({ horizontal: InsetSide.LEFT, vertical: InsetSide.TOP }));
  const placed = { x: 300, y: 100, width: 400, height: 200 };
  assert.deepEqual(insetPlacement(1600, 800, 2, anchorInset(placed, 1600, 800)), placed);
});

test('a remembered placement is taken only when it is whole', () => {
  assert.deepEqual(insetChoiceOf(choice()), choice());
  assert.equal(insetChoiceOf(null), null);
  assert.equal(insetChoiceOf(choice({ width: 'wide' })), null);
  assert.equal(insetChoiceOf(choice({ horizontal: 'middle' })), null);
  assert.equal(insetChoiceOf(choice({ vertical: InsetSide.LEFT })), null);
});

test('a press near a corner takes the corner, elsewhere on the inset the inset', () => {
  const area = { x: 100, y: 100, width: 400, height: 200 };
  assert.equal(insetGrip(area, 102, 298), InsetGrip.TOP_LEFT);
  assert.equal(insetGrip(area, 498, 298), InsetGrip.TOP_RIGHT);
  assert.equal(insetGrip(area, 102, 102), InsetGrip.BOTTOM_LEFT);
  assert.equal(insetGrip(area, 498, 102), InsetGrip.BOTTOM_RIGHT);
  assert.equal(insetGrip(area, 300, 200), InsetGrip.MOVE);
  assert.equal(insetGrip(area, 102, 200), InsetGrip.MOVE);
  assert.equal(insetGrip(area, 50, 200), null);
});

test('a dragged corner scales the inset about the opposite one and keeps its shape', () => {
  const area = { x: 1000, y: 50, width: 400, height: 200 };
  // the top left corner, dragged up and left, about the bottom right one
  const grown = resizeInset(area, InsetGrip.TOP_LEFT, 800, 260, 2);
  assert.deepEqual(grown, { x: 800, y: 50, width: 600, height: 300 });
  // the bottom right corner, dragged in, about the top left one
  const shrunk = resizeInset(area, InsetGrip.BOTTOM_RIGHT, 1200, 200, 2);
  assert.deepEqual(shrunk, { x: 1000, y: 150, width: 200, height: 100 });
  const tiny = resizeInset(area, InsetGrip.BOTTOM_RIGHT, 900, 300, 2);
  assert.equal(tiny.width, INSET.NARROWEST);
  assert.equal(tiny.y + tiny.height, 250);
});

/**
 * @returns {Storage} A storage in memory.
 */
function memoryStorage() {
  const items = new Map();
  return {
    getItem: (key) => items.get(key) ?? null,
    setItem: (key, value) => items.set(key, String(value)),
    removeItem: (key) => items.delete(key),
  };
}

/**
 * @returns {Object} A 3D view 1600 by 800 CSS pixels at the page's top left, whose
 *   canvas has a pointer and tooltip and notes which pointers it captured.
 */
function sizedView() {
  const view = fakeView();
  const canvas = Object.assign(new EventTarget(), {
    style: {},
    title: '',
    getBoundingClientRect: () => ({ left: 0, top: 0, bottom: 800 }),
    captured: new Set(),
    setPointerCapture(pointerId) {
      this.captured.add(pointerId);
    },
    hasPointerCapture(pointerId) {
      return this.captured.has(pointerId);
    },
    releasePointerCapture(pointerId) {
      this.captured.delete(pointerId);
    },
  });
  view.renderer = { domElement: canvas, getSize: (target) => target.set(1600, 800) };
  return view;
}

/**
 * @param {string} type The kind of event.
 * @param {number} x Its distance from the view's left.
 * @param {number} y Its distance from the view's bottom.
 * @returns {Event} A press of the main button at that point of the view.
 */
function pointerAt(type, x, y) {
  return Object.assign(new Event(type), { clientX: x, clientY: 800 - y, button: 0, pointerId: 1 });
}

/**
 * @param {Object} sceneView The 3D view.
 * @param {Storage} storage The storage the placement is kept in.
 * @returns {RobotCameraView} A robot camera view shown and placed, so drawn.
 */
function drawnView(sceneView, storage = memoryStorage()) {
  const view = new RobotCameraView(sceneView, lens(), { storage });
  view.place({ PR2KinectV1: [0, 0, 0, 0, 0, 0, 1] });
  view.setShown(true);
  return view;
}

test('dragging the inset moves it and the browser remembers where', () => {
  const sceneView = sizedView();
  const storage = memoryStorage();
  const view = drawnView(sceneView, storage);
  const canvas = sceneView.renderer.domElement;
  const start = insetPlacement(1600, 800, view.camera.aspect);
  const middle = { x: start.x + start.width / 2, y: start.y + start.height / 2 };
  canvas.dispatchEvent(pointerAt('pointerdown', middle.x, middle.y));
  canvas.dispatchEvent(pointerAt('pointermove', middle.x - 900, middle.y + 300));
  canvas.dispatchEvent(pointerAt('pointerup', middle.x - 900, middle.y + 300));
  const moved = insetPlacement(1600, 800, view.camera.aspect, view.choice);
  assert.ok(Math.abs(moved.x - (start.x - 900)) < 1e-9);
  assert.ok(Math.abs(moved.y - (start.y + 300)) < 1e-9);
  assert.equal(view.choice.horizontal, InsetSide.LEFT);
  assert.deepEqual(JSON.parse(storage.getItem(insetStorageKey('PR2KinectV1'))), view.choice);
  assert.deepEqual(new RobotCameraView(sizedView(), lens(), { storage }).choice, view.choice);
});

test('the release of a drag picks nothing behind the inset', () => {
  const sceneView = sizedView();
  const view = drawnView(sceneView);
  const canvas = sceneView.renderer.domElement;
  const released = [];
  canvas.addEventListener('pointerup', () => released.push('picking'));
  const area = insetPlacement(1600, 800, view.camera.aspect);
  canvas.dispatchEvent(pointerAt('pointerdown', area.x + 50, area.y + 50));
  canvas.dispatchEvent(pointerAt('pointerup', 10, 10));
  assert.deepEqual(released, []);
  canvas.dispatchEvent(pointerAt('pointerup', 10, 10));
  assert.deepEqual(released, ['picking']);
});

test('dragging a corner scales the inset, a double click puts it back', () => {
  const sceneView = sizedView();
  const storage = memoryStorage();
  const view = drawnView(sceneView, storage);
  const canvas = sceneView.renderer.domElement;
  const start = insetPlacement(1600, 800, view.camera.aspect);
  const corner = { x: start.x + 2, y: start.y + start.height - 2 };
  canvas.dispatchEvent(pointerAt('pointerdown', corner.x, corner.y));
  canvas.dispatchEvent(pointerAt('pointermove', corner.x - 100, corner.y + 100));
  canvas.dispatchEvent(pointerAt('pointerup', corner.x - 100, corner.y + 100));
  const grown = insetPlacement(1600, 800, view.camera.aspect, view.choice);
  assert.ok(grown.width > start.width);
  assert.ok(Math.abs(grown.x + grown.width - (start.x + start.width)) < 1e-9);
  assert.ok(Math.abs(grown.y - start.y) < 1e-9);
  canvas.dispatchEvent(pointerAt('dblclick', grown.x + 50, grown.y + 50));
  assert.equal(view.choice, null);
  assert.equal(storage.getItem(insetStorageKey('PR2KinectV1')), null);
});

/**
 * The events on the view that turn, zoom or pick.
 */
const VIEW_EVENTS = ['pointerdown', 'wheel', 'dblclick'];

/**
 * @param {Object} sceneView A 3D view.
 * @returns {Array<string>} The events that reach a later listener of its canvas, such as
 *   the view's controls, as they come.
 */
function reachingTheView(sceneView) {
  const reached = [];
  for (const type of VIEW_EVENTS) sceneView.renderer.domElement.addEventListener(type, (event) => reached.push(event.type));
  return reached;
}

test('a press, wheel turn or double click on the inset neither turns the view nor picks', () => {
  const sceneView = sizedView();
  const view = drawnView(sceneView);
  const reached = reachingTheView(sceneView);
  const area = insetPlacement(1600, 800, view.camera.aspect);
  for (const type of VIEW_EVENTS) sceneView.renderer.domElement.dispatchEvent(pointerAt(type, area.x + 50, area.y + 50));
  assert.deepEqual(reached, []);
});

test('a press, wheel turn or double click beside the inset reaches the view', () => {
  const sceneView = sizedView();
  drawnView(sceneView);
  const reached = reachingTheView(sceneView);
  for (const type of VIEW_EVENTS) sceneView.renderer.domElement.dispatchEvent(pointerAt(type, 10, 10));
  assert.deepEqual(reached, VIEW_EVENTS);
});

test('a hidden or disposed inset holds back no event', () => {
  const sceneView = sizedView();
  const view = drawnView(sceneView);
  const reached = reachingTheView(sceneView);
  const area = insetPlacement(1600, 800, view.camera.aspect);
  view.setShown(false);
  sceneView.renderer.domElement.dispatchEvent(pointerAt('pointerdown', area.x + 50, area.y + 50));
  view.setShown(true);
  view.dispose();
  sceneView.renderer.domElement.dispatchEvent(pointerAt('pointerdown', area.x + 50, area.y + 50));
  assert.deepEqual(reached, ['pointerdown', 'pointerdown']);
});

test('a wheel turn on the inset leaves it as it is', () => {
  const sceneView = sizedView();
  const view = drawnView(sceneView);
  const start = insetPlacement(1600, 800, view.camera.aspect);
  const wheel = Object.assign(pointerAt('wheel', start.x + 50, start.y + 50), { deltaY: -200, deltaMode: 0 });
  sceneView.renderer.domElement.dispatchEvent(wheel);
  assert.equal(view.choice, null);
});

test('the pointer over the inset shows what a press takes and how to place it', () => {
  const sceneView = sizedView();
  const view = drawnView(sceneView);
  const canvas = sceneView.renderer.domElement;
  const area = insetPlacement(1600, 800, view.camera.aspect);
  canvas.dispatchEvent(pointerAt('pointermove', area.x + 50, area.y + 50));
  assert.equal(canvas.style.cursor, 'move');
  assert.equal(canvas.title, INSET_HINT);
  canvas.dispatchEvent(pointerAt('pointermove', area.x + 2, area.y + area.height - 2));
  assert.equal(canvas.style.cursor, 'nwse-resize');
  canvas.dispatchEvent(pointerAt('pointermove', 10, 10));
  assert.equal(canvas.style.cursor, '');
  assert.equal(canvas.title, '');
});

test('an inset disposed while it is dragged lets go of the pointer and clears its hint', () => {
  const sceneView = sizedView();
  const view = drawnView(sceneView);
  const canvas = sceneView.renderer.domElement;
  const area = insetPlacement(1600, 800, view.camera.aspect);
  canvas.dispatchEvent(pointerAt('pointermove', area.x + 50, area.y + 50));
  canvas.dispatchEvent(pointerAt('pointerdown', area.x + 50, area.y + 50));
  assert.ok(canvas.hasPointerCapture(1));
  view.dispose();
  assert.equal(canvas.style.cursor, '');
  assert.equal(canvas.title, '');
  assert.ok(!canvas.hasPointerCapture(1));
});

/**
 * @param {number} x Its distance from the view's left.
 * @param {number} y Its distance from the view's bottom.
 * @returns {Event} A wheel turn at that point of the view that the page would scroll by.
 */
function wheelAt(x, y) {
  return Object.assign(new Event('wheel', { cancelable: true }), { clientX: x, clientY: 800 - y, deltaY: -200, deltaMode: 0 });
}

test('a wheel turn on the inset does not scroll the page, one beside it is left alone', () => {
  const sceneView = sizedView();
  const view = drawnView(sceneView);
  const area = insetPlacement(1600, 800, view.camera.aspect);
  const onInset = wheelAt(area.x + 50, area.y + 50);
  sceneView.renderer.domElement.dispatchEvent(onInset);
  assert.ok(onInset.defaultPrevented);
  const beside = wheelAt(10, 10);
  sceneView.renderer.domElement.dispatchEvent(beside);
  assert.ok(!beside.defaultPrevented);
});

test('a second pointer neither moves the inset another one drags nor grabs it', () => {
  const sceneView = sizedView();
  const view = drawnView(sceneView);
  const canvas = sceneView.renderer.domElement;
  const start = insetPlacement(1600, 800, view.camera.aspect);
  const middle = { x: start.x + start.width / 2, y: start.y + start.height / 2 };
  const second = (type, x, y) => Object.assign(pointerAt(type, x, y), { pointerId: 2 });
  canvas.dispatchEvent(pointerAt('pointerdown', middle.x, middle.y));
  // a second finger on a corner, then moved and lifted elsewhere
  canvas.dispatchEvent(second('pointerdown', start.x + 2, start.y + start.height - 2));
  canvas.dispatchEvent(second('pointermove', 10, 10));
  canvas.dispatchEvent(second('pointerup', 10, 10));
  assert.equal(view.choice, null);
  canvas.dispatchEvent(pointerAt('pointermove', middle.x - 100, middle.y));
  canvas.dispatchEvent(pointerAt('pointerup', middle.x - 100, middle.y));
  const moved = insetPlacement(1600, 800, view.camera.aspect, view.choice);
  assert.ok(Math.abs(moved.x - (start.x - 100)) < 1e-9);
  assert.ok(Math.abs(moved.width - start.width) < 1e-9);
});

// %% drawing the inset

/**
 * @param {number} width The view's width, in CSS pixels.
 * @param {number} height Its height.
 * @returns {Object} A 3D view of that size whose renderer keeps the state a WebGL
 *   renderer keeps and notes each scene it is asked to render, and whose page draws text.
 */
function drawingView(width = 1600, height = 800) {
  const view = sizedView();
  const context = { measureText: (text) => ({ width: 6 * text.length }), fillRect() {}, fillText() {} };
  const canvas = view.renderer.domElement;
  canvas.ownerDocument = { createElement: () => ({ width: 0, height: 0, getContext: () => context }) };
  view.scene.add(view.ground, view.content);
  view.renderer = Object.assign(view.renderer, {
    renders: [],
    autoClear: true,
    shadowMap: { autoUpdate: true },
    clearColor: new THREE.Color(0x123456),
    clearAlpha: 0.5,
    scissorTest: false,
    viewport: [0, 0, width, height],
    getSize: (target) => target.set(width, height),
    getPixelRatio: () => 1,
    getClearColor(target) {
      return target.copy(this.clearColor);
    },
    getClearAlpha() {
      return this.clearAlpha;
    },
    setClearColor(color, alpha) {
      this.clearColor = new THREE.Color(color);
      this.clearAlpha = alpha;
    },
    setScissorTest(test) {
      this.scissorTest = test;
    },
    setScissor() {},
    setViewport(...area) {
      this.viewport = area;
    },
    clear() {},
    render(scene, camera) {
      this.renders.push({
        scene,
        camera,
        viewport: [...this.viewport],
        visible: scene.children.map((child) => child.visible),
        updatesShadows: this.shadowMap.autoUpdate,
        autoClear: this.autoClear,
      });
    },
  });
  return view;
}

/**
 * @param {Object} sceneView A 3D view.
 */
function drawFrame(sceneView) {
  for (const listener of sceneView.renderListeners) listener();
}

test('the inset draws what the camera sees in its area, without helpers, and restores the renderer', () => {
  const sceneView = drawingView();
  const [markers, hiddenAlready] = [new THREE.Group(), new THREE.Group()];
  hiddenAlready.visible = false;
  sceneView.scene.add(markers, hiddenAlready);
  const view = drawnView(sceneView);
  drawFrame(sceneView);
  const area = insetPlacement(1600, 800, view.camera.aspect);
  const [drawn] = sceneView.renderer.renders;
  assert.equal(sceneView.renderer.renders.length, 1);
  assert.equal(drawn.camera, view.camera);
  assert.deepEqual(drawn.viewport, [area.x, area.y, area.width, area.height]);
  assert.deepEqual(drawn.visible, [true, true, false, false]);
  assert.equal(drawn.updatesShadows, false);
  const renderer = sceneView.renderer;
  assert.deepEqual(sceneView.scene.children.map((child) => child.visible), [true, true, true, false]);
  assert.deepEqual(renderer.viewport, [0, 0, 1600, 800]);
  assert.equal(renderer.scissorTest, false);
  assert.equal(renderer.clearColor.getHex(), 0x123456);
  assert.equal(renderer.clearAlpha, 0.5);
  assert.equal(renderer.shadowMap.autoUpdate, true);
});

test('the name tag is drawn over the image\'s top left corner and freed with the inset', () => {
  const sceneView = drawingView();
  const view = new RobotCameraView(sceneView, lens(), { label: 'pr2 · PR2KinectV1 (main)' });
  view.place({ PR2KinectV1: [0, 0, 0, 0, 0, 0, 1] });
  view.setShown(true);
  drawFrame(sceneView);
  const area = insetPlacement(1600, 800, view.camera.aspect);
  const [, tag] = sceneView.renderer.renders;
  const [x, y, width, height] = tag.viewport;
  assert.equal(x, area.x);
  assert.ok(height > 0 && width > 0);
  assert.equal(y + height, area.y + area.height);
  assert.equal(tag.autoClear, false);
  assert.equal(sceneView.renderer.autoClear, true);
  const freed = [];
  const [plane] = tag.scene.children;
  for (const part of [plane.material.map, plane.material, plane.geometry]) part.addEventListener('dispose', () => freed.push(part));
  view.dispose();
  assert.equal(freed.length, 3);
});

test('a view without room for the inset draws none and holds back no press', () => {
  const sceneView = drawingView(0, 0);
  drawnView(sceneView);
  const reached = reachingTheView(sceneView);
  drawFrame(sceneView);
  sceneView.renderer.domElement.dispatchEvent(pointerAt('pointerdown', 0, 0));
  assert.deepEqual(sceneView.renderer.renders, []);
  assert.deepEqual(reached, ['pointerdown']);
  // placed by a person, in a view narrower than the inset's frame
  const tiny = drawingView(2, 1);
  const storage = memoryStorage();
  storage.setItem(insetStorageKey('PR2KinectV1'), JSON.stringify(choice()));
  drawnView(tiny, storage);
  drawFrame(tiny);
  assert.deepEqual(tiny.renderer.renders, []);
});

// %% several cameras

/**
 * @param {string} name A robot's name, label and identity.
 * @param {Array<Object>} cameras Its cameras.
 * @returns {Object} The robot's model in `scene.json`.
 */
function robotModel(name, cameras) {
  return { [ModelKey.NAME]: name, [ModelKey.LABEL]: name, [ModelKey.ROBOT]: true, [ModelKey.IDENTIFIER]: name, [ModelKey.CAMERAS]: cameras };
}

/**
 * @param {Array<Object>} cameras A robot's cameras.
 * @returns {Array<Object>} The robots of a scene with that robot only.
 */
function oneRobot(cameras) {
  return sceneRobots({ [SceneKey.MODELS]: [robotModel('hsr', cameras)] });
}

/**
 * @returns {Array<Object>} A robot's cameras: a hand camera and the default kinect.
 */
function twoLenses() {
  return [lens({ [RobotCameraKey.NAME]: 'hsrb/hand_camera', [RobotCameraKey.DEFAULT]: false }), lens()];
}

/**
 * The poses of both cameras.
 */
const TWO_POSES = Object.freeze({ PR2KinectV1: [0, 0, 1, 0, 0, 0, 1], 'hsrb/hand_camera': [1, 0, 1, 0, 0, 0, 1] });

test('the robot looks through its default camera until a person chooses others', () => {
  const sceneView = sizedView();
  const cameras = new RobotCameras(sceneView, [], memoryStorage());
  cameras.setRobots(oneRobot(twoLenses()));
  assert.deepEqual(cameras.lenses.map((each) => each[RobotCameraKey.NAME]), ['PR2KinectV1', 'hsrb/hand_camera']);
  assert.ok(cameras.isChosen('PR2KinectV1'));
  assert.ok(!cameras.isChosen('hsrb/hand_camera'));
  assert.equal(sceneView.renderListeners.size, 1);
});

test('a camera chosen later starts at its last pose and draws an inset of its own', () => {
  const sceneView = sizedView();
  const cameras = new RobotCameras(sceneView, [], memoryStorage());
  cameras.setRobots(oneRobot(twoLenses()));
  cameras.setShown(true);
  cameras.place(TWO_POSES);
  cameras.choose('hsrb/hand_camera', true);
  const hand = cameras.viewOf('hsrb/hand_camera');
  assert.ok(hand.drawn);
  closeTo(hand.camera.position, [1, 0, 1]);
  assert.equal(sceneView.renderListeners.size, 2);
  cameras.choose('PR2KinectV1', false);
  assert.equal(cameras.viewOf('PR2KinectV1'), null);
  assert.equal(sceneView.renderListeners.size, 1);
});

test('the insets of several cameras stand side by side, the default one in the corner', () => {
  const sceneView = sizedView();
  const cameras = new RobotCameras(sceneView, [], memoryStorage());
  cameras.setRobots(oneRobot(twoLenses()));
  cameras.choose('hsrb/hand_camera', true);
  cameras.setShown(true);
  cameras.place(TWO_POSES);
  const [main, hand] = insetRow(1600, 800, [lensAspect(lens()), lensAspect(lens())]);
  const reached = reachingTheView(sceneView);
  const canvas = sceneView.renderer.domElement;
  // a press on the hand camera's inset moves it, not the default one's
  canvas.dispatchEvent(pointerAt('pointerdown', hand.x + 50, hand.y + 50));
  canvas.dispatchEvent(pointerAt('pointermove', hand.x - 100, hand.y + 300));
  canvas.dispatchEvent(pointerAt('pointerup', hand.x - 100, hand.y + 300));
  assert.deepEqual(reached, []);
  assert.equal(cameras.viewOf('PR2KinectV1').choice, null);
  assert.notEqual(cameras.viewOf('hsrb/hand_camera').choice, null);
  canvas.dispatchEvent(pointerAt('pointerdown', main.x + 50, main.y + 50));
  assert.deepEqual(reached, []);
});

test('each camera\'s inset is remembered under a key of its own', () => {
  const storage = memoryStorage();
  const cameras = new RobotCameras(sizedView(), [], storage);
  cameras.setRobots(oneRobot(twoLenses()));
  cameras.choose('hsrb/hand_camera', true);
  cameras.viewOf('hsrb/hand_camera').choose(choice());
  assert.deepEqual(JSON.parse(storage.getItem(insetStorageKey('hsrb/hand_camera'))), choice());
  assert.equal(storage.getItem(insetStorageKey('PR2KinectV1')), null);
});

test('a new scene keeps the chosen cameras its robot has, else its default one', () => {
  const cameras = new RobotCameras(sizedView(), [], memoryStorage());
  cameras.setRobots(oneRobot(twoLenses()));
  cameras.choose('hsrb/hand_camera', true);
  cameras.choose('PR2KinectV1', false);
  cameras.setRobots(oneRobot(twoLenses()));
  assert.ok(cameras.isChosen('hsrb/hand_camera'));
  assert.ok(!cameras.isChosen('PR2KinectV1'));
  cameras.setRobots(oneRobot([lens()]));
  assert.ok(cameras.isChosen('PR2KinectV1'));
});

test('the insets of a new scene are drawn once its cameras are placed', () => {
  const cameras = new RobotCameras(sizedView(), [], memoryStorage());
  cameras.setShown(true);
  cameras.setRobots(oneRobot([lens()]));
  cameras.place(TWO_POSES);
  cameras.setRobots(oneRobot([lens()]));
  assert.equal(cameras.viewOf('PR2KinectV1').drawn, false);
  cameras.place(TWO_POSES);
  assert.equal(cameras.viewOf('PR2KinectV1').drawn, true);
});

test('an inset beside the pointer does not clear the pointer another one shows', () => {
  const sceneView = sizedView();
  const cameras = new RobotCameras(sceneView, [], memoryStorage());
  cameras.setRobots(oneRobot(twoLenses()));
  cameras.choose('hsrb/hand_camera', true);
  cameras.setShown(true);
  cameras.place(TWO_POSES);
  const canvas = sceneView.renderer.domElement;
  for (const area of insetRow(1600, 800, [lensAspect(lens()), lensAspect(lens())])) {
    canvas.dispatchEvent(pointerAt('pointermove', area.x + 50, area.y + 50));
    assert.equal(canvas.style.cursor, 'move');
  }
  canvas.dispatchEvent(pointerAt('pointermove', 10, 10));
  assert.equal(canvas.style.cursor, '');
});

/**
 * @returns {Object} A scene with the PR2, whose kinect is its only camera, and the
 *   Stretch, which is selected and has a gripper camera and a head camera.
 */
function twoRobotScene() {
  return {
    [SceneKey.MODELS]: [
      { [ModelKey.NAME]: 'environment', [ModelKey.ROBOT]: false, [ModelKey.CAMERAS]: [] },
      robotModel('pr2', [lens()]),
      robotModel('stretch', [
        lens({ [RobotCameraKey.NAME]: 'StretchGripperCamera', [RobotCameraKey.DEFAULT]: false }),
        lens({ [RobotCameraKey.NAME]: 'StretchCameraColor' }),
      ]),
    ],
    [SceneKey.ROBOT]: { [RobotKey.IDENTIFIER]: 'stretch' },
  };
}

test('a scene offers the cameras of each of its robots, the selected robot first', () => {
  const robots = sceneRobots(twoRobotScene());
  assert.deepEqual(robots.map((robot) => robot.label), ['stretch', 'pr2']);
  assert.deepEqual(
    robots.map((robot) => robot.lenses.map((each) => each[RobotCameraKey.NAME])),
    [['StretchCameraColor', 'StretchGripperCamera'], ['PR2KinectV1']],
  );
  assert.deepEqual(sceneRobots({}), []);
});

test('one robot offers its cameras, several robots each robot with its cameras below it', () => {
  assert.deepEqual(cameraChoices([]), []);
  const [hsr] = oneRobot(twoLenses());
  assert.deepEqual(cameraChoices([hsr]), [
    { label: 'PR2KinectV1 (main)', lens: 'PR2KinectV1' },
    { label: 'hand_camera', lens: 'hsrb/hand_camera' },
  ]);
  const [stretch, pr2] = sceneRobots(twoRobotScene());
  assert.deepEqual(cameraChoices([stretch, pr2]), [
    {
      label: 'stretch',
      robot: stretch,
      choices: [
        { label: 'StretchCameraColor (main)', lens: 'StretchCameraColor' },
        { label: 'StretchGripperCamera', lens: 'StretchGripperCamera' },
      ],
    },
    { label: 'pr2', robot: pr2, choices: [{ label: 'PR2KinectV1 (main)', lens: 'PR2KinectV1' }] },
  ]);
});

test('robots that share a label are told apart by the prefix of their cameras', () => {
  const model = (prefix, label, camera) => ({ ...robotModel(prefix, [lens({ [RobotCameraKey.NAME]: `${prefix}/${camera}` })]), [ModelKey.LABEL]: label });
  const robots = sceneRobots({
    [SceneKey.MODELS]: [model('pr2_a', 'PR2', 'PR2KinectV1'), model('pr2_b', 'PR2', 'PR2KinectV1'), model('stretch', 'Stretch', 'StretchCameraColor')],
  });
  assert.deepEqual(robots.map((robot) => robot.label), ['PR2 (pr2_a)', 'PR2 (pr2_b)', 'Stretch']);
  const cameras = new RobotCameras(sizedView(), [], memoryStorage());
  cameras.setRobots(robots);
  cameras.chooseRobot(cameras.robots[1], true);
  assert.equal(cameras.viewOf('pr2_b/PR2KinectV1').label, 'PR2 (pr2_b) · PR2KinectV1 (main)');
});

test('choosing a robot looks through its default camera, unchoosing it through none of its', () => {
  const cameras = new RobotCameras(sizedView(), [], memoryStorage());
  cameras.setRobots(sceneRobots(twoRobotScene()));
  const [stretch, pr2] = cameras.robots;
  assert.ok(cameras.isRobotChosen(stretch));
  assert.ok(!cameras.isRobotChosen(pr2));
  cameras.chooseRobot(pr2, true);
  assert.ok(cameras.isChosen('PR2KinectV1'));
  cameras.choose('StretchGripperCamera', true);
  cameras.chooseRobot(stretch, true);
  assert.deepEqual(
    cameras.lenses.map((each) => each[RobotCameraKey.NAME]).filter((name) => cameras.isChosen(name)),
    ['StretchCameraColor', 'StretchGripperCamera', 'PR2KinectV1'],
  );
  cameras.chooseRobot(stretch, false);
  assert.ok(!cameras.isRobotChosen(stretch));
  assert.ok(cameras.isChosen('PR2KinectV1'));
  assert.ok(cameras.viewOf('PR2KinectV1'));
  assert.equal(cameras.viewOf('StretchCameraColor'), null);
});

test('each inset is tagged with its robot and camera, the default camera marked main', () => {
  const [hsr] = oneRobot(twoLenses());
  assert.equal(lensLabel(hsr, hsr.lenses[0]), 'PR2KinectV1 (main)');
  assert.equal(lensLabel(hsr, hsr.lenses[1]), 'hand_camera');
  const cameras = new RobotCameras(sizedView(), [], memoryStorage());
  cameras.setRobots(sceneRobots(twoRobotScene()));
  cameras.choose('StretchGripperCamera', true);
  assert.equal(cameras.viewOf('StretchCameraColor').label, 'stretch · StretchCameraColor (main)');
  assert.equal(cameras.viewOf('StretchGripperCamera').label, 'stretch · StretchGripperCamera');
});

test('a press where two insets overlap takes the one drawn on top', () => {
  const sceneView = sizedView();
  const cameras = new RobotCameras(sceneView, [], memoryStorage());
  cameras.setRobots(oneRobot(twoLenses()));
  cameras.choose('hsrb/hand_camera', true);
  cameras.setShown(true);
  cameras.place(TWO_POSES);
  const [main, hand] = [cameras.viewOf('PR2KinectV1'), cameras.viewOf('hsrb/hand_camera')];
  // the hand camera's inset, opened last and so drawn last, put over the default one's
  const [corner] = insetRow(1600, 800, [lensAspect(lens())]);
  hand.choose(anchorInset(corner, 1600, 800));
  const placed = insetPlacement(1600, 800, hand.camera.aspect, hand.choice);
  const canvas = sceneView.renderer.domElement;
  const middle = { x: corner.x + corner.width / 2, y: corner.y + corner.height / 2 };
  canvas.dispatchEvent(pointerAt('pointermove', middle.x, middle.y));
  assert.equal(canvas.style.cursor, 'move');
  canvas.dispatchEvent(pointerAt('pointerdown', middle.x, middle.y));
  canvas.dispatchEvent(pointerAt('pointermove', middle.x - 300, middle.y));
  canvas.dispatchEvent(pointerAt('pointerup', middle.x - 300, middle.y));
  assert.equal(main.choice, null);
  const moved = insetPlacement(1600, 800, hand.camera.aspect, hand.choice);
  assert.ok(Math.abs(moved.x - (placed.x - 300)) < 1e-9);
});
