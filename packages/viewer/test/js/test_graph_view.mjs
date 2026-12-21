import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

import {
  GraphDetailKey,
  GraphEdgeKey,
  GraphEdgeKind,
  GraphLayout,
  GraphNodeKey,
  GraphViewKey,
  GraphViewName,
  LegendEntryKey,
} from '../../src/cramera/web/protocol.js';
import { labelWidth, placeNodes } from '../../src/cramera/web/panels/graph-layout.js';
import { GraphView, PALETTE_SIZE, shownLabels } from '../../src/cramera/web/panels/graph-view.js';
import { FakeDocument } from './support/fake-document.mjs';

function node(identifier, group) {
  return { [GraphNodeKey.IDENTIFIER]: identifier, [GraphNodeKey.LABEL]: identifier, [GraphNodeKey.GROUP]: group };
}

function edge(source, destination, kind = GraphEdgeKind.PROPERTY) {
  return { [GraphEdgeKey.SOURCE]: source, [GraphEdgeKey.DESTINATION]: destination, [GraphEdgeKey.KIND]: kind };
}

function treeView(layout) {
  return {
    [GraphViewKey.VIEW]: GraphViewName.KINEMATICS,
    [GraphViewKey.LAYOUT]: layout,
    [GraphViewKey.NODES]: [node('base', 'link'), node('left', 'link'), node('right', 'joint')],
    [GraphViewKey.EDGES]: [edge('base', 'left'), edge('base', 'right', GraphEdgeKind.TYPE)],
    [GraphViewKey.LEGEND]: [
      { [LegendEntryKey.GROUP]: 'link', [LegendEntryKey.LABEL]: 'Link' },
      { [LegendEntryKey.GROUP]: 'joint', [LegendEntryKey.LABEL]: 'Joint' },
    ],
    [GraphViewKey.DETAILS]: { base: { [GraphDetailKey.LABEL]: 'base', [GraphDetailKey.GROUP]: 'link', [GraphDetailKey.LINES]: ['mass: 1'] } },
  };
}

// %% layout

test('a hierarchy puts children one layer below their parent, centred under it', () => {
  const places = placeNodes(treeView(GraphLayout.HIERARCHY));
  const [base, left, right] = ['base', 'left', 'right'].map((name) => places.get(name));
  assert.ok(left.y > base.y);
  assert.equal(left.y, right.y);
  assert.notEqual(left.x, right.x);
  assert.equal(base.x, (left.x + right.x) / 2);
});

test('a left-to-right hierarchy swaps the axes', () => {
  const down = placeNodes(treeView(GraphLayout.HIERARCHY));
  const across = placeNodes(treeView(GraphLayout.HIERARCHY_LEFT_RIGHT));
  for (const [name, place] of down) assert.deepEqual({ ...across.get(name) }, { x: place.y, y: place.x });
});

test('a free layout places every node, deterministically and apart', () => {
  const view = treeView(GraphLayout.FREE);
  const first = placeNodes(view);
  assert.deepEqual(placeNodes(view), first);
  const places = [...first.values()];
  assert.equal(places.length, 3);
  assert.ok(places.every((place) => Number.isFinite(place.x) && Number.isFinite(place.y)));
  assert.equal(new Set(places.map((place) => `${place.x},${place.y}`)).size, 3);
});

test('a view without nodes places nothing', () => {
  assert.equal(placeNodes({}).size, 0);
});

// %% view

test('the view draws edges, nodes coloured by legend order, and the legend', () => {
  const document = new FakeDocument();
  const graph = new GraphView(document, () => {});
  graph.show(treeView(GraphLayout.HIERARCHY));
  const lines = graph.element.findAll((element) => element.tagName === 'line');
  assert.equal(lines.length, 2);
  assert.ok(lines[1].getAttribute('class').includes(GraphEdgeKind.TYPE));
  const marks = graph.element.findAll((element) => element.getAttribute('class')?.startsWith('graph-node'));
  assert.deepEqual(marks.map((mark) => mark.getAttribute('class')), ['graph-node series-0', 'graph-node series-0', 'graph-node series-1']);
  const legend = graph.element.findAll((element) => element.tagName === 'LI');
  assert.deepEqual(legend.map((item) => item.textContent), ['Link', 'Joint']);
  assert.ok(PALETTE_SIZE >= legend.length);
});

test('clicking a node shows its details and reports its identity', () => {
  const document = new FakeDocument();
  const chosen = [];
  const graph = new GraphView(document, (identity) => chosen.push(identity));
  graph.show(treeView(GraphLayout.HIERARCHY));
  const [base] = graph.element.findAll((element) => element.getAttribute('class')?.startsWith('graph-node'));
  base.dispatch('click');
  assert.deepEqual(chosen, ['base']);
  assert.match(graph.element.innerText, /mass: 1/);
});

// %% labels

/**
 * @param {number} count How many links hang below the root.
 * @returns {Object} A kinematic tree of a robot with many links, all in the robot's
 *   namespace, as a humanoid's.
 */
function crowdedView(count) {
  const links = Array.from({ length: count }, (_, position) => `robot_1/left_finger_${position}_distal_link`);
  return {
    [GraphViewKey.VIEW]: GraphViewName.KINEMATICS,
    [GraphViewKey.LAYOUT]: GraphLayout.HIERARCHY,
    [GraphViewKey.NODES]: [node('world_root', 'link'), node('robot_1/base_link', 'link'), ...links.map((link) => node(link, 'link'))],
    [GraphViewKey.EDGES]: [edge('world_root', 'robot_1/base_link'), ...links.map((link) => edge('robot_1/base_link', link))],
    [GraphViewKey.LEGEND]: [{ [LegendEntryKey.GROUP]: 'link', [LegendEntryKey.LABEL]: 'Link' }],
  };
}

/**
 * @param {GraphView} graph A drawn graph.
 * @returns {Array<Object>} The texts of its nodes.
 */
function labelsOf(graph) {
  return graph.element.findAll((element) => element.tagName === 'text');
}

test('labels leave out the namespace every namespaced node shares, and keep others whole', () => {
  assert.deepEqual(shownLabels(['world_root', 'robot_1/base_link', 'robot_1/head_link']), ['world_root', 'base_link', 'head_link']);
  assert.deepEqual(shownLabels(['robot_1/base_link', 'table_1/top']), ['robot_1/base_link', 'table_1/top']);
  assert.deepEqual(shownLabels(['robot_1/base_link']), ['robot_1/base_link']);
  assert.deepEqual(shownLabels(['robot_1/', 'robot_1/arm']), ['robot_1/', 'arm']);
});

test('a drawn node shows its short label and keeps its full name for hovering', () => {
  const graph = new GraphView(new FakeDocument(), () => {});
  graph.show(crowdedView(2));
  const texts = labelsOf(graph).map((label) => label.textContent);
  assert.deepEqual(texts, ['world_root', 'base_link', 'left_finger_0_distal_link', 'left_finger_1_distal_link']);
  const titles = graph.element.findAll((element) => element.tagName === 'title').map((title) => title.textContent);
  assert.equal(titles[1], 'robot_1/base_link');
});

test('siblings of a hierarchy are spaced so their labels fit side by side', () => {
  const view = crowdedView(3);
  const labels = new Map(view[GraphViewKey.NODES].map((each, position) => [each[GraphNodeKey.IDENTIFIER], shownLabels(view[GraphViewKey.NODES].map((one) => one[GraphNodeKey.LABEL]))[position]]));
  const places = placeNodes(view, labels);
  const xs = view[GraphViewKey.NODES].slice(2).map((each) => places.get(each[GraphNodeKey.IDENTIFIER]).x);
  for (let position = 1; position < xs.length; position++) assert.ok(xs[position] - xs[position - 1] >= labelWidth('left_finger_0_distal_link'));
});

test('labels that would overlap are left out until zoomed in, hovered or chosen', () => {
  const graph = new GraphView(new FakeDocument(), () => {});
  graph.show(crowdedView(40));
  const crowded = () => labelsOf(graph).filter((label) => label.getAttribute('class') === 'crowded');
  const fitted = crowded().length;
  assert.ok(fitted > 0, 'a crowded graph leaves labels out');
  assert.ok(fitted < labelsOf(graph).length, 'a crowded graph still labels some nodes');
  assert.notEqual(labelsOf(graph)[0].getAttribute('class'), 'crowded');
  const [, zoomIn] = graph.element.children[1].children;
  for (let press = 0; press < 12; press++) zoomIn.dispatch('click');
  assert.ok(crowded().length < fitted, 'zooming in shows more labels');
  const marks = graph.element.findAll((element) => element.getAttribute('class')?.startsWith('graph-node'));
  marks.at(-1).dispatch('click');
  assert.match(marks.at(-1).getAttribute('class'), /\bselected\b/);
  assert.doesNotMatch(marks[0].getAttribute('class'), /\bselected\b/);
});

test('a few well-spaced nodes keep all their labels', () => {
  const graph = new GraphView(new FakeDocument(), () => {});
  graph.show(treeView(GraphLayout.HIERARCHY));
  assert.ok(labelsOf(graph).every((label) => label.getAttribute('class') !== 'crowded'));
});

test('a crowded label moves to the next of the lines a view gives its labels', () => {
  const nodes = ['first_long_name', 'second_long_name'].map((name) => ({ [GraphNodeKey.IDENTIFIER]: name, [GraphNodeKey.LABEL]: name }));
  const drawnWith = (lines) => {
    const graph = new GraphView(new FakeDocument(), () => {}, lines);
    graph.show({ [GraphViewKey.LAYOUT]: GraphLayout.HIERARCHY, [GraphViewKey.NODES]: nodes });
    graph.zoom(4);
    return graph.element.findAll((element) => element.tagName === 'text');
  };
  assert.deepEqual(drawnWith(1).map((label) => label.getAttribute('class')), ['', 'crowded']);
  const labels = drawnWith(2);
  assert.deepEqual(labels.map((label) => label.getAttribute('class')), ['', '']);
  assert.ok(Number(labels[1].getAttribute('y')) > Number(labels[0].getAttribute('y')));
});

test('the legend sits beside the drawing in the flow of the view, not over the graph', () => {
  const css = readFileSync(new URL('../../src/cramera/web/styles/viewer.css', import.meta.url), 'utf8');
  const rule = css.match(/\.graph \.legend \{([^}]*)\}/)[1];
  assert.doesNotMatch(rule, /position:\s*absolute/);
  const graph = new GraphView(new FakeDocument(), () => {});
  const order = graph.element.children.map((child) => child.className ?? child.tagName);
  assert.ok(order.indexOf('legend') > order.indexOf('graph-controls'));
});

test('only the perception pipeline fades, and a chosen node keeps its outline while it is lit', () => {
  const css = readFileSync(new URL('../../src/cramera/web/styles/viewer.css', import.meta.url), 'utf8');
  const rules = [...css.matchAll(/^([^{}\n]*\.graph-(?:node|edge)[^{}\n]*)\{([^}]*)\}/gm)].map(([, selector, body]) => ({ selector, body }));
  const fading = rules.filter(({ body }) => /transition: (?!none)/.test(body));
  assert.ok(fading.length);
  for (const { selector } of fading) assert.ok(selector.split(',').every((part) => part.trim().startsWith('.perception-view ')), selector);
  for (const { body } of fading.filter(({ selector }) => selector.includes('.graph-edge'))) assert.doesNotMatch(body, /stroke-width/);
  const outlines = rules.filter(({ body }) => /stroke:/.test(body)).map(({ selector }) => selector);
  assert.ok(outlines.findLastIndex((selector) => selector.includes('.selected circle')) > outlines.findLastIndex((selector) => selector.includes('.active circle')));
});

// %% controls

test('the buttons zoom around the middle, fit the graph again and fill the window', () => {
  const graph = new GraphView(new FakeDocument(), () => {});
  graph.show(treeView(GraphLayout.HIERARCHY));
  const drawing = graph.element.children[0];
  const fitted = drawing.getAttribute('viewBox').split(' ').map(Number);
  const [fullscreen, zoomIn, zoomOut, fit] = graph.element.children[1].children;
  zoomIn.dispatch('click');
  const zoomed = drawing.getAttribute('viewBox').split(' ').map(Number);
  assert.ok(zoomed[2] < fitted[2]);
  assert.ok(Math.abs(zoomed[0] + zoomed[2] / 2 - (fitted[0] + fitted[2] / 2)) < 1e-9);
  zoomOut.dispatch('click');
  zoomOut.dispatch('click');
  assert.ok(Number(drawing.getAttribute('viewBox').split(' ')[2]) > fitted[2]);
  fit.dispatch('click');
  assert.deepEqual(drawing.getAttribute('viewBox').split(' ').map(Number), fitted);
  fullscreen.dispatch('click');
  assert.equal(graph.element.classList.contains('graph-fullscreen'), true);
});
