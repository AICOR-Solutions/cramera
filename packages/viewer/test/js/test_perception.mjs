import { test } from 'node:test';
import assert from 'node:assert/strict';

import { EventBus } from '../../src/cramera/web/core/event-bus.js';
import { flattened, IMAGE_SOURCES, NO_IMAGES, NO_PERCEPTION, NOTHING_REPORTED, PerceptionPanel, perceptionSteps } from '../../src/cramera/web/panels/perception-panel.js';
import { LivePlanKey, LivePlanNodeKey, PerceptionImageKey, PerceptionImageSource, PlanNodeKey, ViewerEvent } from '../../src/cramera/web/protocol.js';
import { FakeDocument } from './support/fake-document.mjs';

/**
 * A recorded plan: parking the arms, then a detect action whose motion saw the milk.
 */
const TREES = Object.freeze([
  {
    [PlanNodeKey.IDENTIFIER]: 'n0',
    [PlanNodeKey.KIND]: 'SequentialNode',
    [PlanNodeKey.LABEL]: 'SequentialNode',
    [PlanNodeKey.STATUS]: 'SUCCEEDED',
    [PlanNodeKey.ROBOT]: 'PR2 1',
    [PlanNodeKey.CHILDREN]: [
      { [PlanNodeKey.IDENTIFIER]: 'n1', [PlanNodeKey.LABEL]: 'ParkArmsAction', [PlanNodeKey.STATUS]: 'SUCCEEDED', [PlanNodeKey.CHILDREN]: [] },
      {
        [PlanNodeKey.IDENTIFIER]: 'n2',
        [PlanNodeKey.LABEL]: 'DetectAction',
        [PlanNodeKey.STATUS]: 'SUCCEEDED',
        [PlanNodeKey.START]: 40,
        [PlanNodeKey.PARAMETERS]: { technique: 'TYPES', object_sem_annotation: 'Milk' },
        [PlanNodeKey.CHILDREN]: [
          {
            [PlanNodeKey.IDENTIFIER]: 'n3',
            [PlanNodeKey.LABEL]: 'DetectingMotion',
            [PlanNodeKey.STATUS]: 'SUCCEEDED',
            [PlanNodeKey.PARAMETERS]: { query: 'semantic_annotation Milk' },
            [PlanNodeKey.PERCEIVED]: ['k-milk'],
            [PlanNodeKey.IMAGES]: [{ [PerceptionImageKey.TITLE]: 'Camera', [PerceptionImageKey.SOURCE]: PerceptionImageSource.CAMERA, [PerceptionImageKey.FILE]: 'perception/n3_0.png' }],
            [PlanNodeKey.CHILDREN]: [],
          },
        ],
      },
    ],
  },
]);

function openPanel() {
  const bus = new EventBus();
  const published = [];
  bus.subscribe(ViewerEvent.ENTITY_HIGHLIGHTED, (keys) => published.push(['highlight', keys]));
  bus.subscribe(ViewerEvent.FRAME_REQUESTED, (frame) => published.push(['frame', frame]));
  const panel = new PerceptionPanel(new FakeDocument(), bus);
  return { bus, panel, published, root: panel.panel.element };
}

const scene = (trees) => ({ description: { planTrees: trees }, objects: { named: () => [{ key: 'k-milk', name: 'milk' }] } });

test('a recorded plan yields its perception steps with the action they belong to', () => {
  const [step] = perceptionSteps(flattened(TREES));
  assert.equal(step.identifier, 'n3');
  assert.equal(step.action, 'DetectAction');
  assert.deepEqual(step.parameters, { technique: 'TYPES', object_sem_annotation: 'Milk' });
  assert.deepEqual(step.perceived, ['k-milk']);
  assert.equal(step.start, 40);
  assert.equal(step.robot, 'PR2 1');
  assert.equal(perceptionSteps(flattened([TREES[0][PlanNodeKey.CHILDREN][0]])).length, 0);
});

test('nodes recorded without identities are named by their place in the plan', () => {
  const strip = (node) => {
    const { [PlanNodeKey.IDENTIFIER]: _, ...rest } = node;
    return { ...rest, [PlanNodeKey.CHILDREN]: (node[PlanNodeKey.CHILDREN] ?? []).map(strip) };
  };
  const [step] = perceptionSteps(flattened(TREES.map(strip)));
  assert.equal(step.identifier, '0.1.0');
  assert.equal(step.action, 'DetectAction');
});

test('a reported object lights up and a step with frames replays its moment', () => {
  const { panel, published, root } = openPanel();
  panel.show(scene(TREES), 'planTrees');
  const buttons = root.findAll((element) => element.tagName === 'BUTTON');
  const seen = buttons.find((button) => button.dataset.key === 'k-milk');
  assert.equal(seen.textContent, 'milk');
  seen.dispatch('click');
  buttons.find((button) => button.textContent.includes('Replay')).dispatch('click');
  assert.deepEqual(published, [['highlight', ['k-milk']], ['frame', 40]]);
});

test('a failed step of the live plan says why it saw nothing', () => {
  const { panel, root } = openPanel();
  panel.showLive({
    [LivePlanKey.NODES]: [
      { [LivePlanNodeKey.IDENTIFIER]: 'a', [LivePlanNodeKey.LABEL]: 'DetectAction', [LivePlanNodeKey.STATUS]: 'FAILED', [LivePlanNodeKey.PARAMETERS]: { technique: 'TYPES' } },
      { [LivePlanNodeKey.IDENTIFIER]: 'b', [LivePlanNodeKey.PARENT]: 'a', [LivePlanNodeKey.LABEL]: 'DetectingMotion', [LivePlanNodeKey.STATUS]: 'FAILED', [LivePlanNodeKey.PERCEIVED]: [], [LivePlanNodeKey.REASON]: 'The perception source reported no Milk.' },
    ],
  });
  assert.equal(panel.steps.length, 1);
  const entry = root.findAll((element) => element.className === 'perception-step')[0];
  assert.equal(entry.dataset.status, 'FAILED');
  assert.ok(entry.findAll((element) => element.textContent === 'The perception source reported no Milk.').length);
});

test('without perception steps the panel says where they would come from', () => {
  const { panel, root } = openPanel();
  panel.show(scene([TREES[0][PlanNodeKey.CHILDREN][0]]), 'planTrees');
  assert.ok(root.findAll((element) => element.textContent === NO_PERCEPTION).length);
  panel.showLive({ [LivePlanKey.NODES]: [{ [LivePlanNodeKey.IDENTIFIER]: 'b', [LivePlanNodeKey.LABEL]: 'DetectingMotion', [LivePlanNodeKey.STATUS]: 'RUNNING', [LivePlanNodeKey.PERCEIVED]: [] }] });
  assert.ok(root.findAll((element) => element.textContent === NOTHING_REPORTED).length);
});

test('a recorded step shows its images from the bundle, each opening full size', () => {
  const { panel, root } = openPanel();
  panel.show(scene(TREES), 'planTrees', (file) => `/scenes/run/${file}`);
  const [figure] = root.findAll((element) => element.tagName === 'FIGURE');
  const [link] = figure.findAll((element) => element.tagName === 'A');
  const [picture] = figure.findAll((element) => element.tagName === 'IMG');
  assert.equal(picture.src, '/scenes/run/perception/n3_0.png');
  assert.equal(link.href, picture.src);
  assert.equal(figure.dataset.source, PerceptionImageSource.CAMERA);
  assert.ok(figure.findAll((element) => element.textContent === IMAGE_SOURCES[PerceptionImageSource.CAMERA]).length);
  assert.equal(picture.alt, 'Camera of DetectAction');
});

test('a live step shows the images the publisher serves once it ended', () => {
  const { panel, root } = openPanel();
  const motion = (status, images) => ({
    [LivePlanKey.NODES]: [{ [LivePlanNodeKey.IDENTIFIER]: 'b', [LivePlanNodeKey.LABEL]: 'DetectingMotion', [LivePlanNodeKey.STATUS]: status, [LivePlanNodeKey.PERCEIVED]: [], [LivePlanNodeKey.IMAGES]: images }],
  });
  const url = (key) => `http://robot:8765/perception_image?key=${key}`;
  panel.showLive(motion('RUNNING', []), url);
  assert.equal(root.findAll((element) => element.textContent === 'Saw').length, 0);
  panel.showLive(motion('FAILED', []), url);
  assert.ok(root.findAll((element) => element.textContent === NO_IMAGES).length);
  panel.showLive(motion('FAILED', [{ [PerceptionImageKey.TITLE]: 'ClusterColorAnnotator', [PerceptionImageKey.SOURCE]: PerceptionImageSource.ROBOKUDO, [PerceptionImageKey.FILE]: 'b_0' }]), url);
  const [picture] = root.findAll((element) => element.tagName === 'IMG');
  assert.equal(picture.src, 'http://robot:8765/perception_image?key=b_0');
  assert.equal(panel.steps[0].images[0].title, 'ClusterColorAnnotator');
});

// %% lighting up what a step reported

/**
 * @param {string} identifier The step's identity.
 * @param {number|null} start The frame it started at.
 * @param {Array<string>} perceived The keys of the objects it reported.
 * @param {string} status How it ended.
 * @returns {Object} A recorded perception step.
 */
const recorded = (identifier, start, perceived, status = 'SUCCEEDED') => ({ [PlanNodeKey.STATUS]: status, [PlanNodeKey.IDENTIFIER]: identifier, [PlanNodeKey.LABEL]: 'DetectAction', [PlanNodeKey.START]: start, [PlanNodeKey.PERCEIVED]: perceived });

/**
 * @param {string} identifier The step's identity.
 * @param {string} status How far it is.
 * @param {Array<string>} perceived The keys of the objects it reported.
 * @returns {Object} A perception step of a live plan.
 */
const step = (identifier, status, perceived = []) => ({ [LivePlanNodeKey.IDENTIFIER]: identifier, [LivePlanNodeKey.LABEL]: 'DetectAction', [LivePlanNodeKey.STATUS]: status, [LivePlanNodeKey.PERCEIVED]: perceived });

test('playback lights up what the step it passed last reported, in place of the step before', () => {
  const { bus, panel, published } = openPanel();
  panel.show(scene([recorded('b', 50, ['k-cup']), recorded('a', 40, ['k-milk']), recorded('c', 60, []), recorded('d', null, ['k-bowl'])]), 'planTrees');
  for (const frame of [39, 40, 41, 50, 60, 45, 0]) bus.publish(ViewerEvent.FRAME_CHANGED, frame);
  assert.deepEqual(published, [['highlight', ['k-milk']], ['highlight', ['k-cup']], ['highlight', []], ['highlight', ['k-milk']], ['highlight', []]]);
});

test('a live step puts out what the step before lit up and lights up what it reports', () => {
  const { bus, panel, published } = openPanel();
  const show = (...nodes) => panel.showLive({ [LivePlanKey.NODES]: nodes });
  show(step('a', 'RUNNING'), step('b', 'CREATED'));
  assert.deepEqual(published, []);
  show(step('a', 'SUCCEEDED', ['k-milk']), step('b', 'CREATED'));
  show(step('a', 'SUCCEEDED', ['k-milk']), step('b', 'CREATED'));
  bus.publish(ViewerEvent.FRAME_CHANGED, 0);
  assert.deepEqual(published, [['highlight', ['k-milk']]]);
  show(step('a', 'SUCCEEDED', ['k-milk']), step('b', 'RUNNING'));
  show(step('a', 'SUCCEEDED', ['k-milk']), step('b', 'SUCCEEDED', ['k-milk']));
  assert.deepEqual(published.slice(1), [['highlight', []], ['highlight', ['k-milk']]]);
});

test('a live step started again lights up nothing until it succeeds again', () => {
  const { panel, published } = openPanel();
  for (const status of ['SUCCEEDED', 'RUNNING', 'FAILED']) {
    panel.showLive({ [LivePlanKey.NODES]: [step('a', status, ['k-milk'])] });
  }
  assert.deepEqual(published, [['highlight', ['k-milk']], ['highlight', []]]);
});

test('a recorded step that failed lights up nothing, whatever it reported before', () => {
  const { bus, panel, published } = openPanel();
  panel.show(scene([recorded('a', 40, ['k-milk'], 'FAILED')]), 'planTrees');
  bus.publish(ViewerEvent.FRAME_CHANGED, 40);
  assert.deepEqual(published, []);
});

test('replaying a step lights up its objects again after people lit up others', () => {
  const { bus, panel, published, root } = openPanel();
  panel.show(scene([recorded('a', 40, ['k-milk'])]), 'planTrees');
  bus.subscribe(ViewerEvent.FRAME_REQUESTED, (frame) => bus.publish(ViewerEvent.FRAME_CHANGED, frame));
  bus.publish(ViewerEvent.FRAME_CHANGED, 40);
  bus.publish(ViewerEvent.ENTITY_HIGHLIGHTED, ['k-cup']);
  root.findAll((element) => element.tagName === 'BUTTON' && element.textContent.includes('Replay'))[0].dispatch('click');
  assert.deepEqual(published, [['highlight', ['k-milk']], ['highlight', ['k-cup']], ['frame', 40], ['highlight', ['k-milk']]]);
});

test('a recorded step that never ran leaves the highlight of the step before', () => {
  const { bus, panel, published } = openPanel();
  panel.show(scene([recorded('a', 40, ['k-milk']), recorded('b', 40, [], 'CREATED')]), 'planTrees');
  bus.publish(ViewerEvent.FRAME_CHANGED, 40);
  assert.deepEqual(published, [['highlight', ['k-milk']]]);
});

test('replaying a step that failed takes the highlight of the step before away', () => {
  const { bus, panel, published, root } = openPanel();
  panel.show(scene([recorded('a', 10, ['k-milk']), recorded('b', 20, [], 'FAILED')]), 'planTrees');
  bus.subscribe(ViewerEvent.FRAME_REQUESTED, (frame) => bus.publish(ViewerEvent.FRAME_CHANGED, frame));
  bus.publish(ViewerEvent.FRAME_CHANGED, 15);
  root.findAll((element) => element.tagName === 'BUTTON' && element.textContent.includes('Replay'))[1].dispatch('click');
  assert.deepEqual(published, [['highlight', ['k-milk']], ['frame', 20], ['highlight', []]]);
});

test('a scene shown again lights up its step again', () => {
  const { bus, panel, published } = openPanel();
  for (let shown = 0; shown < 2; shown += 1) {
    panel.show(scene([recorded('a', 40, ['k-milk'])]), 'planTrees');
    bus.publish(ViewerEvent.FRAME_CHANGED, 40);
  }
  assert.deepEqual(published, [['highlight', ['k-milk']], ['highlight', ['k-milk']]]);
});
