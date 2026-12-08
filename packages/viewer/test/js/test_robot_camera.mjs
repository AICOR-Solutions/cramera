import { test } from 'node:test';
import assert from 'node:assert/strict';

import * as THREE from 'three';

import { FrameAxes } from '../../src/cramera/web/scene/frame-axes.js';
import {
  INSET,
  INSET_HELD_EVENTS,
  INSET_HINT,
  InsetEventGuard,
  InsetGrip,
  InsetSide,
  RobotCameraView,
  anchorInset,
  chooseLens,
  hiddenFromInset,
  insetChoiceOf,
  insetGrip,
  insetHolds,
  insetPlacement,
  lensAspect,
  resizeInset,
  uprightTurns,
} from '../../src/cramera/web/scene/robot-camera.js';
import { OVERLAY_LAYER } from '../../src/cramera/web/scene/scene-view.js';
import { PageStorageKey, RobotCameraKey } from '../../src/cramera/web/protocol.js';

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

test('the robot looks through its default camera, else its first', () => {
  const stereo = lens({ [RobotCameraKey.NAME]: 'stereo', [RobotCameraKey.DEFAULT]: false });
  assert.equal(chooseLens([stereo, lens()])[RobotCameraKey.NAME], 'PR2KinectV1');
  assert.equal(chooseLens([stereo]), stereo);
  assert.equal(chooseLens([]), null);
});

test('the image is as much wider than high as the angles of view say', () => {
  assert.ok(Math.abs(lensAspect(lens()) - Math.tan(0.99483 / 2) / Math.tan(0.75049 / 2)) < 1e-12);
});

test('the camera takes the lens angle from top to bottom and its distances', () => {
  const view = new RobotCameraView(fakeView());
  view.setLenses([lens()]);
  assert.ok(Math.abs(view.camera.fov - THREE.MathUtils.radToDeg(0.75049)) < 1e-9);
  assert.equal(view.camera.near, 0.2);
  assert.equal(view.camera.far, 10);
});

// %% placing

test('the camera looks along its optical frame z axis, with the image top along -y', () => {
  const view = new RobotCameraView(fakeView());
  view.setLenses([lens()]);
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
  const view = new RobotCameraView(fakeView());
  view.setLenses([lens()]);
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
  const view = new RobotCameraView(fakeView());
  view.setLenses([lens()]);
  view.place({ PR2KinectV1: stretchPose() });
  assert.equal(view.turns, 1);
  closeTo(view.camera.getWorldDirection(new THREE.Vector3()), [1, 0, 0]);
  closeTo(new THREE.Vector3(0, 1, 0).applyQuaternion(view.camera.quaternion), [0, 0, 1]);
  assert.ok(Math.abs(view.camera.aspect - 1 / lensAspect(lens())) < 1e-12);
  assert.ok(Math.abs(view.camera.fov - THREE.MathUtils.radToDeg(0.99483)) < 1e-9);
});

test('the image keeps its turn while the camera tilts, until a new scene', () => {
  const view = new RobotCameraView(fakeView());
  view.setLenses([lens()]);
  view.place({ PR2KinectV1: stretchPose() });
  // looking straight down, where no turn is nearer upright than another
  const down = new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 1, 0), Math.PI);
  view.place({ PR2KinectV1: [0, 0, 1, down.x, down.y, down.z, down.w] });
  assert.equal(view.turns, 1);
  view.setLenses([lens()]);
  assert.equal(view.turns, 0);
  assert.ok(Math.abs(view.camera.aspect - lensAspect(lens())) < 1e-12);
});

test('an upright camera is not turned and one upside down is turned half', () => {
  const ahead = new THREE.Quaternion().setFromRotationMatrix(new THREE.Matrix4().makeBasis(
    new THREE.Vector3(0, -1, 0), new THREE.Vector3(0, 0, -1), new THREE.Vector3(1, 0, 0),
  )).multiply(new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(1, 0, 0), Math.PI));
  assert.equal(uprightTurns(ahead), 0);
  const upsideDown = ahead.clone().multiply(new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 0, 1), Math.PI));
  assert.equal(uprightTurns(upsideDown), 2);
});

// %% showing

test('the view is drawn only once it is shown and placed', () => {
  const sceneView = fakeView();
  const view = new RobotCameraView(sceneView);
  view.setLenses([lens()]);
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
  const view = new RobotCameraView(sceneView);
  assert.equal(sceneView.renderListeners.size, 1);
  view.dispose();
  assert.equal(sceneView.renderListeners.size, 0);
});

test('a state without the lens pose leaves the camera where it was', () => {
  const view = new RobotCameraView(fakeView());
  view.setLenses([lens()]);
  view.place({ PR2KinectV1: [1, 0, 0, 0, 0, 0, 1] });
  view.place({});
  closeTo(view.camera.position, [1, 0, 0]);
});

test('a new scene is not drawn until its robot camera is placed', () => {
  const sceneView = fakeView();
  const view = new RobotCameraView(sceneView);
  view.setShown(true);
  view.setLenses([lens()]);
  view.place({ PR2KinectV1: [0, 0, 0, 0, 0, 0, 1] });
  view.setLenses([lens()]);
  assert.equal(view.drawn, false);
  view.setLenses([]);
  view.place({ PR2KinectV1: [0, 0, 0, 0, 0, 0, 1] });
  assert.equal(view.drawn, false);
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
  assert.ok(!triad.layers.test(new RobotCameraView(fakeView()).camera.layers));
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

test('a point of the page is on the inset when it lies within its area', () => {
  const area = { x: 100, y: 50, width: 200, height: 150 };
  const canvas = { left: 10, bottom: 500 };
  assert.ok(insetHolds(area, canvas, 10 + 150, 500 - 100));
  assert.ok(!insetHolds(area, canvas, 10 + 50, 500 - 100));
  assert.ok(!insetHolds(area, canvas, 10 + 150, 500 - 10));
  assert.ok(!insetHolds(area, canvas, 10 + 150, 500 - 250));
});

test('the inset hides the visible children it does not show', () => {
  const [content, markers, hiddenAlready] = [new THREE.Group(), new THREE.Group(), new THREE.Group()];
  hiddenAlready.visible = false;
  assert.deepEqual(hiddenFromInset([content, markers, hiddenAlready], new Set([content])), [markers]);
});

/**
 * @param {string} type The kind of event.
 * @param {number} clientX Its distance from the page's left.
 * @returns {Event} An event at that distance from the page's left.
 */
function eventAt(type, clientX) {
  return Object.assign(new Event(type), { clientX, clientY: 0 });
}

/**
 * @returns {{canvas: EventTarget, guard: InsetEventGuard, reached: Array<string>}} A canvas
 *   with an inset right of x 100, whose later listener, such as the view's controls,
 *   notes every event that reaches it.
 */
function canvasBehindAGuard() {
  const canvas = new EventTarget();
  const guard = new InsetEventGuard(canvas, (clientX) => clientX > 100);
  const reached = [];
  for (const type of INSET_HELD_EVENTS) canvas.addEventListener(type, (event) => reached.push(event.type));
  return { canvas, guard, reached };
}

test('a press, wheel turn or double click on the inset neither turns the view nor picks', () => {
  const { canvas, reached } = canvasBehindAGuard();
  for (const type of INSET_HELD_EVENTS) canvas.dispatchEvent(eventAt(type, 150));
  assert.deepEqual(reached, []);
});

test('a press, wheel turn or double click beside the inset reaches the view', () => {
  const { canvas, reached } = canvasBehindAGuard();
  for (const type of INSET_HELD_EVENTS) canvas.dispatchEvent(eventAt(type, 50));
  assert.deepEqual(reached, [...INSET_HELD_EVENTS]);
});

test('once the view is disposed, the inset holds back no event', () => {
  const { canvas, guard, reached } = canvasBehindAGuard();
  guard.dispose();
  canvas.dispatchEvent(eventAt('pointerdown', 150));
  assert.deepEqual(reached, ['pointerdown']);
});

test('a held event is handed to the inset', () => {
  const canvas = new EventTarget();
  const handled = [];
  new InsetEventGuard(canvas, (clientX) => clientX > 100, (event) => handled.push(event.type));
  canvas.dispatchEvent(eventAt('wheel', 150));
  canvas.dispatchEvent(eventAt('wheel', 50));
  assert.deepEqual(handled, ['wheel']);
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
 *   canvas has a pointer and tooltip.
 */
function sizedView() {
  const view = fakeView();
  const canvas = Object.assign(new EventTarget(), {
    style: {},
    title: '',
    getBoundingClientRect: () => ({ left: 0, top: 0, bottom: 800 }),
    setPointerCapture() {},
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
  const view = new RobotCameraView(sceneView, [], storage);
  view.setLenses([lens()]);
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
  assert.deepEqual(JSON.parse(storage.getItem(PageStorageKey.ROBOT_CAMERA)), view.choice);
  assert.deepEqual(new RobotCameraView(sizedView(), [], storage).choice, view.choice);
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
  assert.equal(storage.getItem(PageStorageKey.ROBOT_CAMERA), null);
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
