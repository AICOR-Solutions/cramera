import { test } from 'node:test';
import assert from 'node:assert/strict';

import * as THREE from 'three';

import { FrameAxes } from '../../src/cramera/web/scene/frame-axes.js';
import {
  INSET,
  INSET_HELD_EVENTS,
  InsetEventGuard,
  RobotCameraView,
  chooseLens,
  hiddenFromInset,
  insetHolds,
  insetPlacement,
  lensAspect,
} from '../../src/cramera/web/scene/robot-camera.js';
import { OVERLAY_LAYER } from '../../src/cramera/web/scene/scene-view.js';
import { RobotCameraKey } from '../../src/cramera/web/protocol.js';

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
