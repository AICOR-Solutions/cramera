/**
 * The Perception panel's view of the RoboKudo pipeline that runs: its behaviour tree as
 * the last tick left it.
 */

import {
  GraphDetailKey,
  GraphEdgeKey,
  GraphLayout,
  GraphNodeKey,
  GraphViewKey,
  LegendEntryKey,
  PerceptionPipelineKey,
  PipelineNodeKey,
  PipelineNodeKind,
} from '../protocol.js';
import { element } from './elements.js';
import { GraphView, LiveMarkKey } from './graph-view.js';

/**
 * What the tree says while no pipeline runs.
 */
export const NO_PIPELINE = 'No RoboKudo pipeline is running beside a live run.';

/**
 * The class of each of the Perception panel's views.
 */
export const VIEW_CLASS = 'perception-view';

/**
 * @param {Object} pipeline The live pipeline.
 * @returns {Array<Object>} Its nodes.
 */
const nodesOf = (pipeline) => pipeline[PerceptionPipelineKey.NODES] ?? [];

/**
 * How a node that runs others is drawn, in the shapes of RoboKudo's own tree with the
 * signs behaviour trees usually carry.
 */
const KIND_SYMBOLS = Object.freeze({
  [PipelineNodeKind.SEQUENCE]: { [LiveMarkKey.PATH]: 'M-13-9H13V9H-13Z', [LiveMarkKey.SIGN]: '→' },
  [PipelineNodeKind.SELECTOR]: { [LiveMarkKey.PATH]: 'M-5-11H5L11-5V5L5 11H-5L-11 5V-5Z', [LiveMarkKey.SIGN]: '?' },
  [PipelineNodeKind.PARALLEL]: { [LiveMarkKey.PATH]: 'M-9-9H16L9 9H-16Z', [LiveMarkKey.SIGN]: '⇉' },
  [PipelineNodeKind.DECORATOR]: { [LiveMarkKey.PATH]: 'M-14 0A14 9 0 1 0 14 0A14 9 0 1 0-14 0Z', [LiveMarkKey.SIGN]: '◇' },
});

/**
 * What the signs mean.
 */
export const SIGNS_NOTE = '→ sequence · ? fallback · ⇉ parallel · ◇ decorator';

/**
 * How the legend names each status, in the order that picks the colours.
 */
const STATUS_TITLES = Object.freeze({ RUNNING: 'running', CREATED: 'waiting', SUCCEEDED: 'succeeded', FAILED: 'failed' });

/**
 * How many lines below its node a name may move to, as the many annotators of a sequence
 * stand close together.
 */
const NAME_LINES = 4;

/**
 * @param {Object} pipeline The live pipeline.
 * @param {Object} [before={}] The pipeline as it was read before.
 * @returns {Object} The graph view of its tree: each node in the colour of its status
 *   below the node that runs it, lit up when the last tick reached it or one since the
 *   pipeline was read before, as a tick may be shorter than that.
 */
export function pipelineView(pipeline, before = {}) {
  const ticks = new Map(nodesOf(before).map((node) => [node[PipelineNodeKey.IDENTIFIER], node[PipelineNodeKey.TICKS]]));
  const nodes = nodesOf(pipeline).map((node) => {
    const [identity, name, kind, status] = [PipelineNodeKey.IDENTIFIER, PipelineNodeKey.NAME, PipelineNodeKey.KIND, PipelineNodeKey.STATUS].map((key) => node[key]);
    const lines = [[kind, node[PipelineNodeKey.POLICY]], [STATUS_TITLES[status] ?? status, node[PipelineNodeKey.MESSAGE]]].map((line) => line.filter(Boolean).join(' · '));
    const ran = node[PipelineNodeKey.TICKS] > ticks.get(identity);
    return { identity, name, kind, status, lines, parent: node[PipelineNodeKey.PARENT], active: Boolean(node[PipelineNodeKey.TICKED]) || ran };
  });
  return {
    [GraphViewKey.LAYOUT]: GraphLayout.HIERARCHY,
    [GraphViewKey.NODES]: nodes.map(({ identity, name, kind, status, lines, active }) => ({
      [GraphNodeKey.IDENTIFIER]: identity,
      [GraphNodeKey.LABEL]: name,
      [GraphNodeKey.GROUP]: status,
      [GraphNodeKey.TITLE]: [name, ...lines].join('\n'),
      [LiveMarkKey.SYMBOL]: KIND_SYMBOLS[kind],
      [LiveMarkKey.ACTIVE]: active,
    })),
    [GraphViewKey.EDGES]: nodes.filter(({ parent }) => parent).map(({ identity, parent, active }) => ({ [GraphEdgeKey.SOURCE]: parent, [GraphEdgeKey.DESTINATION]: identity, [LiveMarkKey.ACTIVE]: active })),
    [GraphViewKey.DETAILS]: Object.fromEntries(nodes.map(({ identity, name, status, lines }) => [identity, { [GraphDetailKey.LABEL]: name, [GraphDetailKey.GROUP]: status, [GraphDetailKey.LINES]: lines }])),
    [GraphViewKey.LEGEND]: Object.entries(STATUS_TITLES).map(([group, label]) => ({ [LegendEntryKey.GROUP]: group, [LegendEntryKey.LABEL]: label })),
  };
}

export class PipelineView {
  /**
   * The view's element.
   * @type {HTMLElement}
   */
  element;

  /**
   * The drawn tree.
   * @type {GraphView}
   */
  #graph;

  /**
   * What the view says below the tree, or while no pipeline runs.
   * @type {HTMLElement}
   */
  #note;

  /**
   * The drawn pipeline.
   * @type {Object}
   */
  #drawn = {};

  /**
   * @param {Document} document The page.
   */
  constructor(document) {
    this.#graph = new GraphView(document, () => {}, NAME_LINES);
    this.#note = element(document, 'p', 'muted');
    this.element = element(document, 'div', VIEW_CLASS, null, [this.#graph.element, this.#note]);
    // zooming by one keeps the framing and sizes the nodes for the width the drawing has
    // now, as a tree drawn while its view was hidden did not know it
    const { ResizeObserver } = document.defaultView ?? {};
    if (ResizeObserver) new ResizeObserver(() => this.#graph.zoom(1)).observe(this.#graph.element);
    this.show({});
  }

  /**
   * @param {Object} pipeline The live pipeline, without nodes while none runs.
   */
  show(pipeline) {
    const tree = (shown) => nodesOf(shown).map((node) => node[PipelineNodeKey.IDENTIFIER]).join();
    const view = pipelineView(pipeline, this.#drawn);
    if (tree(pipeline) === tree(this.#drawn)) this.#graph.update(view);
    else this.#graph.show(view);
    this.#drawn = pipeline;
    this.#graph.element.hidden = !nodesOf(pipeline).length;
    this.#note.textContent = nodesOf(pipeline).length ? SIGNS_NOTE : NO_PIPELINE;
  }
}
