import { test } from 'node:test';
import assert from 'node:assert/strict';
import * as THREE from 'three';

import { EnvironmentLayoutKey, ErrorKey, LayoutMoveKey, LayoutResetKey, PlacedBodyKey, PlanBuilderCatalogKey, PlanBuilderName, PlanBuilderRoute, RobotProfileKey, ViewerEvent, ViewerRoute } from 'cramera-viewer/protocol.js';
import { EventBus } from 'cramera-viewer/core/event-bus.js';
import { FakeDocument } from 'cramera-testing/fake-document.mjs';
import { applyLayout, bodyLabel, linkOf, linkPose, MovableBodies, movableLinks, placeLink, turnedPose } from '../../src/cramera_plan_builder/web/builder/environment-layout.js';
import { PlanBuilderApi } from '../../src/cramera_plan_builder/web/builder/builder-api.js';
import { ArrangeText, FurnitureArranger, TURN_STEP } from '../../src/cramera_plan_builder/web/furniture-arranger.js';
import { offerArranging } from '../../src/cramera_plan_builder/web/index.js';
import { FakeFetch, FakeRefusal } from './support/fake-fetch.mjs';

const VIEWER = 'http://localhost:8711/';
const route = (path) => `${VIEWER}${ViewerRoute.PLUGIN_API.slice(1)}${PlanBuilderName.PLUGIN}/${path}`;
const SIZE = 1000;
const PATTERNS = ['Table__*', 'Seat__*'];

// %% a room

/**
 * @param {THREE.Object3D} parent The link the joint hangs from.
 * @param {string} name The link's name.
 * @param {Array<number>} at Where the joint holds the link, `[x, y]`.
 * @param {Array<number>} size The link's box, `[x, y, z]`, standing on its frame.
 * @returns {THREE.Object3D} A link held by a fixed joint, its box above its frame.
 */
function fixedLink(parent, name, at, size) {
  const joint = Object.assign(new THREE.Object3D(), { isURDFJoint: true, jointType: 'fixed', urdfName: `${name}__attachment` });
  joint.position.set(at[0], at[1], 0);
  const link = Object.assign(new THREE.Object3D(), { isURDFLink: true, urdfName: name, name });
  const box = new THREE.Mesh(new THREE.BoxGeometry(...size), new THREE.MeshBasicMaterial());
  box.position.set(0, 0, size[2] / 2);
  link.add(box);
  joint.add(link);
  parent.add(joint);
  return link;
}

/**
 * @returns {THREE.Object3D} A URDF model of a room: a floor, a table at (1, 0) and a
 *   chair at (3, 0), each held by a fixed joint below the model's root link.
 */
function room() {
  const model = Object.assign(new THREE.Object3D(), { isURDFRobot: true, name: 'room' });
  const root = Object.assign(new THREE.Object3D(), { isURDFLink: true, urdfName: 'root' });
  model.add(root);
  const links = {
    root,
    Floor__floor: fixedLink(root, 'Floor__floor', [2, 0], [10, 10, 0.01]),
    Table__table: fixedLink(root, 'Table__table', [1, 0], [1, 2, 0.8]),
    Seat__chair: fixedLink(root, 'Seat__chair', [3, 0], [0.4, 0.4, 0.5]),
  };
  model.links = links;
  model.updateMatrixWorld(true);
  return model;
}

/**
 * @returns {Object} A 3D view looking straight down on the room from 10 m.
 */
function view(document) {
  const stage = document.createElement('section');
  const canvas = document.createElement('canvas');
  canvas.getBoundingClientRect = () => ({ left: 0, top: 0, width: SIZE, height: SIZE });
  stage.append(canvas);
  const camera = new THREE.PerspectiveCamera(50, 1, 0.1, 100);
  camera.position.set(2, 0, 10);
  camera.up.set(0, 1, 0);
  camera.lookAt(2, 0, 0);
  camera.updateMatrixWorld(true);
  return { renderer: { domElement: canvas }, camera, controls: { enabled: true }, scene: new THREE.Scene(), requestRender() {} };
}

/**
 * @returns {{x: number, y: number}} Where a world point shows on the canvas.
 */
function pixelOf(camera, x, y, z) {
  const projected = new THREE.Vector3(x, y, z).project(camera);
  return { clientX: ((projected.x + 1) / 2) * SIZE, clientY: ((1 - projected.y) / 2) * SIZE };
}

const standing = (x, y, angle = 0) => [x, y, 0, 0, 0, Math.sin(angle / 2), Math.cos(angle / 2)];

const layout = (bodies = []) => ({ [EnvironmentLayoutKey.ENVIRONMENT]: 'lab', [EnvironmentLayoutKey.BODIES]: bodies });

const placed = (body, pose, original) => ({ [PlacedBodyKey.BODY]: body, [PlacedBodyKey.POSE]: pose, [PlacedBodyKey.ORIGINAL]: original });

/**
 * @param {Array<number>} pose A pose.
 * @param {Array<number>} expected The pose expected.
 */
function assertPoseClose(pose, expected) {
  pose.forEach((value, index) => assert.ok(Math.abs(value - expected[index]) < 1e-6, `${pose} is not ${expected}`));
}

/**
 * @param {Object<string, *>} answers The plan builder's answers.
 * @param {Object|null} kept The layout kept before.
 * @returns {Object} An active arranger over the room, with its view, model and fetch.
 */
function arranging(answers = {}, kept = null) {
  const document = new FakeDocument();
  const scene = view(document);
  const fetch = new FakeFetch(answers);
  const arranger = new FurnitureArranger(document, scene, new PlanBuilderApi(fetch.fetch, VIEWER), 'lab', new MovableBodies(PATTERNS), kept);
  const model = room();
  arranger.showModels([model]);
  arranger.setActive(true);
  return { document, scene, fetch, arranger, model, canvas: scene.renderer.domElement };
}

/**
 * Drag on the canvas from one floor point to another, at the given height.
 */
function drag(canvas, camera, from, to, height = 0.5) {
  canvas.dispatch('pointerdown', { button: 0, ...pixelOf(camera, ...from, height) });
  canvas.dispatch('pointermove', { button: 0, ...pixelOf(camera, (from[0] + to[0]) / 2, (from[1] + to[1]) / 2, height) });
  canvas.dispatch('pointermove', { button: 0, ...pixelOf(camera, ...to, height) });
  canvas.dispatch('pointerup', { button: 0, ...pixelOf(camera, ...to, height) });
}

const settled = () => new Promise((resolve) => setTimeout(resolve, 0));

// %% layouts in the 3D views

test('a link stands where it is placed, its fixed joint moved', () => {
  const model = room();
  const chair = linkOf([model], 'Seat__chair');
  placeLink(chair, standing(2, 1.5, Math.PI / 2));
  assertPoseClose(linkPose(chair), standing(2, 1.5, Math.PI / 2));
});

test('a layout stands each body it names where it moved, found whatever the prefix of its link', () => {
  const model = room();
  const missing = applyLayout([model], layout([placed('lab/Table__table', standing(1, 0.5), standing(1, 0)), placed('Seat__gone', standing(0, 0), standing(0, 0))]));
  assertPoseClose(linkPose(model.links.Table__table), standing(1, 0.5));
  assertPoseClose(linkPose(model.links.Seat__chair), standing(3, 0));
  assert.deepEqual(missing, ['Seat__gone']);
});

test('only the links a pattern names and a fixed joint holds may move', () => {
  const model = room();
  const names = movableLinks([model], new MovableBodies(PATTERNS)).map((link) => link.urdfName);
  assert.deepEqual(names, ['Table__table', 'Seat__chair']);
  assert.equal(new MovableBodies([]).any, false);
});

test('a body is told of by its kind', () => {
  assert.equal(bodyLabel('lab/Electrical_equipment__cabinet_2'), 'electrical equipment');
  assert.equal(bodyLabel('kitchen_table'), 'kitchen table');
});

test('a pose turned about a point keeps its distance from it', () => {
  assertPoseClose(turnedPose(standing(1, 0), [0, 0], Math.PI / 2), standing(0, 1, Math.PI / 2));
});

// %% dragging

test('dragging a chair keeps it where it was dropped once the twin admits it', async () => {
  const moved = layout([placed('Seat__chair', standing(2.5, 1), standing(3, 0))]);
  const { fetch, arranger, model, canvas, scene } = arranging({ [route(PlanBuilderRoute.LAYOUT_MOVE)]: moved });

  drag(canvas, scene.camera, [3, 0], [2.5, 1]);
  await settled();

  const [request] = fetch.sentTo(route(PlanBuilderRoute.LAYOUT_MOVE));
  assert.equal(request.method, 'POST');
  assert.equal(request.body[LayoutMoveKey.ENVIRONMENT], 'lab');
  assert.equal(request.body[LayoutMoveKey.BODY], 'Seat__chair');
  assertPoseClose(request.body[LayoutMoveKey.POSE], standing(2.5, 1));
  assertPoseClose(linkPose(model.links.Seat__chair), standing(2.5, 1));
  assert.deepEqual(arranger.layout, moved);
  assert.equal(arranger.message, ArrangeText.moved('seat'));
  assert.equal(scene.controls.enabled, true);
});

test('a move the twin refuses is put back and the page says why', async () => {
  const reason = 'The seat would run into Tracy there, so it stays where it was.';
  const { model, canvas, scene, arranger } = arranging({ [route(PlanBuilderRoute.LAYOUT_MOVE)]: new FakeRefusal(409, { [ErrorKey.ERROR]: reason }) });

  drag(canvas, scene.camera, [3, 0], [2.5, 1]);
  await settled();

  assertPoseClose(linkPose(model.links.Seat__chair), standing(3, 0));
  assert.equal(arranger.message, reason);
});

test('the floor is not grabbed: the camera keeps orbiting and nothing is asked', async () => {
  const { fetch, canvas, scene, model } = arranging();

  canvas.dispatch('pointerdown', { button: 0, ...pixelOf(scene.camera, 2, 3, 0.01) });
  assert.equal(scene.controls.enabled, true);
  drag(canvas, scene.camera, [2, 3], [2, 4], 0.01);
  await settled();

  assert.equal(fetch.requests.length, 0);
  assertPoseClose(linkPose(model.links.Floor__floor), standing(2, 0));
});

test('the pointer shows a grab hand over a movable body only', () => {
  const { canvas, scene } = arranging();

  canvas.dispatch('pointermove', pixelOf(scene.camera, 3, 0, 0.5));
  assert.equal(canvas.style.cursor, 'grab');
  canvas.dispatch('pointermove', pixelOf(scene.camera, 2, 3, 0.01));
  assert.equal(canvas.style.cursor, '');
});

test('nothing moves while moving furniture is off', async () => {
  const { fetch, canvas, scene, arranger, model } = arranging();
  arranger.setActive(false);

  drag(canvas, scene.camera, [3, 0], [2.5, 1]);
  await settled();

  assert.equal(fetch.requests.length, 0);
  assertPoseClose(linkPose(model.links.Seat__chair), standing(3, 0));
});

// %% turning

test('a clicked chair turns about its middle with the Q key', async () => {
  const { fetch, canvas, scene, document } = arranging({ [route(PlanBuilderRoute.LAYOUT_MOVE)]: layout() });
  const at = pixelOf(scene.camera, 3, 0, 0.5);
  canvas.dispatch('pointerdown', { button: 0, ...at });
  canvas.dispatch('pointerup', { button: 0, ...at });

  document.dispatch('keydown', { key: 'q' });
  await settled();

  const [request] = fetch.sentTo(route(PlanBuilderRoute.LAYOUT_MOVE));
  assertPoseClose(request.body[LayoutMoveKey.POSE], standing(3, 0, TURN_STEP));
});

// %% reset

test('a reset puts every moved body back where the site places it', async () => {
  const kept = layout([placed('Table__table', standing(1, 0.5), standing(1, 0))]);
  const { fetch, arranger, model } = arranging({ [route(PlanBuilderRoute.LAYOUT_RESET)]: layout() }, kept);
  assertPoseClose(linkPose(model.links.Table__table), standing(1, 0.5));

  await arranger.resetLayout(() => true);

  assert.equal(fetch.sentTo(route(PlanBuilderRoute.LAYOUT_RESET))[0].body[LayoutResetKey.ENVIRONMENT], 'lab');
  assertPoseClose(linkPose(model.links.Table__table), standing(1, 0));
  assert.equal(arranger.message, ArrangeText.RESET_DONE);
});

test('a reset the person declines asks nothing', async () => {
  const { fetch, arranger } = arranging();
  await arranger.resetLayout(() => false);
  assert.equal(fetch.requests.length, 0);
});

// %% the scene page

test('the scene page offers moving furniture where the profile names movable bodies, and lays out each shown scene', async () => {
  const document = new FakeDocument();
  const bus = new EventBus();
  const actions = document.createElement('div');
  const kept = layout([placed('Table__table', standing(1, 0.5), standing(1, 0))]);
  const fetch = new FakeFetch();
  const catalog = Promise.resolve({
    [PlanBuilderCatalogKey.PROFILE]: { [RobotProfileKey.ENVIRONMENT]: 'lab', [RobotProfileKey.MOVABLE_BODIES]: PATTERNS },
    [PlanBuilderCatalogKey.LAYOUTS]: [kept],
  });
  const arranger = await offerArranging({ bus, actions, view: view(document) }, document, new PlanBuilderApi(fetch.fetch, VIEWER), catalog);
  const model = room();

  bus.publish(ViewerEvent.SCENE_LOADED, { models: { environmentModels: () => [model] } });

  assert.ok(actions.children.includes(arranger.button));
  assert.equal(arranger.button.textContent, ArrangeText.BUTTON);
  assertPoseClose(linkPose(model.links.Table__table), standing(1, 0.5));
  assert.deepEqual(arranger.movableBodies(), ['Table__table', 'Seat__chair']);
});

test('a profile naming no movable bodies offers no moving of furniture', async () => {
  const document = new FakeDocument();
  const actions = document.createElement('div');
  const arranger = await offerArranging({ bus: new EventBus(), actions, view: view(document) }, document, new PlanBuilderApi(new FakeFetch().fetch, VIEWER), Promise.resolve({ [PlanBuilderCatalogKey.PROFILE]: { [RobotProfileKey.ENVIRONMENT]: 'lab' } }));
  assert.equal(arranger, null);
  assert.equal(actions.children.length, 0);
});
