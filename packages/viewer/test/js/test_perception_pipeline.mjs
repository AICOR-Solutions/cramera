import { test } from 'node:test';
import assert from 'node:assert/strict';

import { EventBus } from '../../src/cramera/web/core/event-bus.js';
import { PerceptionPanel } from '../../src/cramera/web/panels/perception-panel.js';
import { NO_PIPELINE, pipelineView, SIGNS_NOTE } from '../../src/cramera/web/panels/perception-pipeline.js';
import { GraphNodeKey, GraphViewKey, PerceptionPipelineKey, PipelineNodeKey, PipelineNodeKind, ViewerEvent } from '../../src/cramera/web/protocol.js';
import { FakeDocument } from './support/fake-document.mjs';

const PIPELINE = Object.freeze({
  [PerceptionPipelineKey.NODES]: [
    { [PipelineNodeKey.IDENTIFIER]: 'a', [PipelineNodeKey.NAME]: 'Pipeline', [PipelineNodeKey.KIND]: PipelineNodeKind.PARALLEL, [PipelineNodeKey.POLICY]: 'OnAll', [PipelineNodeKey.STATUS]: 'RUNNING', [PipelineNodeKey.TICKED]: true },
    { [PipelineNodeKey.IDENTIFIER]: 'b', [PipelineNodeKey.PARENT]: 'a', [PipelineNodeKey.NAME]: 'ImagePreprocessor', [PipelineNodeKey.KIND]: PipelineNodeKind.BEHAVIOUR, [PipelineNodeKey.STATUS]: 'SUCCEEDED', [PipelineNodeKey.MESSAGE]: 'Processing took 0.01s' },
    { [PipelineNodeKey.IDENTIFIER]: 'c', [PipelineNodeKey.PARENT]: 'a', [PipelineNodeKey.NAME]: 'PlaneAnnotator', [PipelineNodeKey.KIND]: PipelineNodeKind.BEHAVIOUR, [PipelineNodeKey.STATUS]: 'RUNNING', [PipelineNodeKey.TICKED]: true },
  ],
});

function openPanel() {
  const bus = new EventBus();
  const panel = new PerceptionPanel(new FakeDocument(), bus);
  return { bus, panel, root: panel.panel.element };
}

const texts = (root) => root.findAll(() => true).map((element) => element.textContent);

test('the steps and the pipeline are views behind one switch, the steps first', () => {
  const { root } = openPanel();
  const buttons = root.findAll((element) => element.getAttribute('aria-pressed') !== null);
  assert.deepEqual(buttons.map((button) => button.textContent), ['Steps', 'Pipeline']);
  assert.deepEqual(buttons.map((button) => button.getAttribute('aria-pressed')), ['true', 'false']);
});

const ticked = (statuses, ticks, reached) => ({ [PerceptionPipelineKey.NODES]: PIPELINE[PerceptionPipelineKey.NODES].map((node, position) => ({ ...node, [PipelineNodeKey.STATUS]: statuses[position], [PipelineNodeKey.TICKS]: ticks[position], [PipelineNodeKey.TICKED]: reached[position] })) });

test('the pipeline is drawn as a graph with the symbol of each kind of node', () => {
  const { bus, panel, root } = openPanel();
  const [graph] = root.findAll((element) => element.className === 'graph');
  assert.equal(graph.hidden, true);
  assert.ok(texts(root).includes(NO_PIPELINE));
  panel.showPipeline(PIPELINE);
  assert.equal(graph.hidden, false);
  assert.ok(texts(root).includes(SIGNS_NOTE));
  const drawn = graph.findAll((element) => element.tagName === 'text').map((text) => text.textContent);
  assert.deepEqual(drawn, ['⇉', 'Pipeline', 'ImagePreprocessor', 'PlaneAnnotator']);
  assert.equal(graph.findAll((element) => element.tagName === 'circle').length, 2);
  assert.deepEqual(pipelineView(PIPELINE)[GraphViewKey.NODES].map((node) => node[GraphNodeKey.TITLE]), ['Pipeline\nparallel · OnAll\nrunning', 'ImagePreprocessor\nbehaviour\nsucceeded · Processing took 0.01s', 'PlaneAnnotator\nbehaviour\nrunning']);
  bus.publish(ViewerEvent.LIVE_DISCONNECTED, null);
  assert.equal(graph.hidden, true);
});

test('what ticks reached since the last read lights up in the drawn tree, also when it finished as before', () => {
  const { panel, root } = openPanel();
  const statuses = ['RUNNING', 'SUCCEEDED', 'CREATED'];
  panel.showPipeline(ticked(statuses, [1, 1, 0], [true, false, false]));
  const marks = root.findAll((element) => element.tagName === 'g' && element.getAttribute('class')?.startsWith('graph-node'));
  const lines = root.findAll((element) => element.tagName === 'line');
  const looks = (elements) => elements.map((element) => element.getAttribute('class'));
  assert.deepEqual(looks(marks), ['graph-node series-0 active', 'graph-node series-2', 'graph-node series-1']);
  marks[1].dispatch('click');
  const [details] = root.findAll((element) => element.className === 'graph-details');
  panel.showPipeline(ticked(['RUNNING', 'SUCCEEDED', 'RUNNING'], [2, 2, 1], [true, false, true]));
  assert.deepEqual(looks(marks), ['graph-node series-0 active', 'graph-node series-2 active selected', 'graph-node series-0 active']);
  assert.deepEqual(looks(lines), ['graph-edge active', 'graph-edge active']);
  assert.equal(details.children.at(-1).textContent, 'succeeded · Processing took 0.01s');
  panel.showPipeline(ticked(['RUNNING', 'SUCCEEDED', 'FAILED'], [3, 2, 1], [true, false, false]));
  assert.deepEqual(looks(marks), ['graph-node series-0 active', 'graph-node series-2 selected', 'graph-node series-3']);
  assert.deepEqual(looks(lines), ['graph-edge', 'graph-edge']);
});

test('a tree drawn while its view was hidden is sized anew once the view has a width', () => {
  const document = new FakeDocument();
  const resized = [];
  document.defaultView = { ResizeObserver: class { constructor(callback) { this.callback = callback; } observe() { resized.push(this.callback); } } };
  const panel = new PerceptionPanel(document, new EventBus());
  panel.showPipeline(PIPELINE);
  const [drawing] = panel.panel.element.findAll((element) => element.tagName === 'svg');
  const width = Number(drawing.getAttribute('viewBox').split(' ')[2]);
  drawing.clientWidth = width / 2;
  for (const callback of resized) callback();
  const [mark] = drawing.findAll((element) => element.getAttribute('class')?.startsWith('graph-node'));
  assert.ok(mark.getAttribute('transform').endsWith('scale(2)'));
});
