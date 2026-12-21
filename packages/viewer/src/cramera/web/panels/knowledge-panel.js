/**
 * The Knowledge panel of the scene page: what the twin knows about the shown world, as
 * views one at a time behind a switch. Plugins add their views, such as the questions
 * plugin's graphs of the world's bodies, the plan and its statechart; the viewer adds
 * the classes of the CRAM workspace, browsed in the embedded ontology browser once the
 * view is first shown. A product may dock the query slot at the panel's top, so the
 * questions and the graphs are one panel.
 */

import { SidePanel } from './panel-host.js';
import { PanelViews } from './panel-views.js';
import { OntologyPage } from '../app/ontology-page.js';

/**
 * The panel's identity and tab text.
 */
export const KnowledgePanelName = Object.freeze({ IDENTITY: 'knowledge', TITLE: 'Knowledge' });

/**
 * The view of the workspace's classes.
 */
export const ClassesView = Object.freeze({ IDENTITY: 'classes', TITLE: 'Classes' });

/**
 * The classes the panel's elements carry.
 */
const PanelClass = Object.freeze({
  PANEL: 'knowledge-panel',
  DOCK: 'knowledge-dock',
  VIEW: 'knowledge-view',
  NOTE: 'knowledge-note',
});

/**
 * A window as the embedded ontology browser sees it inside the panel: it starts at the
 * browser's start page and follows no fragment of the scene page.
 */
const EMBEDDED_WINDOW = Object.freeze({ location: Object.freeze({ hash: '' }), addEventListener: () => {} });

// %% panel

export class KnowledgePanel {
  /**
   * The side panel.
   * @type {SidePanel}
   */
  panel;

  /**
   * The views behind their switch.
   * @type {PanelViews}
   */
  #views;

  /**
   * The document.
   * @type {Document}
   */
  #document;

  /**
   * Where a docked query slot goes.
   * @type {HTMLElement}
   */
  #dock;

  /**
   * @param {Document} document The page.
   */
  constructor(document) {
    this.#document = document;
    const element = document.createElement('section');
    element.classList.add(PanelClass.PANEL);
    this.#dock = document.createElement('div');
    this.#dock.className = PanelClass.DOCK;
    this.#dock.hidden = true;
    element.append(this.#dock);
    this.#views = new PanelViews(element, 'Knowledge views');
    this.panel = new SidePanel(KnowledgePanelName.IDENTITY, KnowledgePanelName.TITLE, element);
  }

  /**
   * Add a view; the first view added is shown.
   * @param {string} identity The view's identity.
   * @param {string} title The text of its switch.
   * @param {HTMLElement} element Its content.
   * @param {function(): void=} firstShown Called the first time it is shown, such as to
   *   load what it shows.
   */
  addView(identity, title, element, firstShown) {
    element.classList.add(PanelClass.VIEW);
    this.#views.add(identity, title, element, firstShown);
  }

  /**
   * Add the view of the CRAM workspace's classes, embedding the ontology browser the
   * first time the view is shown.
   */
  addClasses() {
    const element = this.#document.createElement('div');
    const note = this.#document.createElement('p');
    note.className = PanelClass.NOTE;
    note.textContent = 'The kinds of things the twin knows, such as tables, arms and grippers, and how they relate.';
    const browser = this.#document.createElement('div');
    element.append(note, browser);
    this.addView(ClassesView.IDENTITY, ClassesView.TITLE, element, () => new OntologyPage(browser, EMBEDDED_WINDOW));
  }

  /**
   * @param {string} identity The identity of the view to show.
   */
  show(identity) {
    this.#views.show(identity);
  }

  /**
   * @returns {string|null} The identity of the shown view.
   */
  get shown() {
    return this.#views.shown;
  }

  /**
   * Show a card at the panel's top, above the views, such as the query slot.
   * @param {HTMLElement} card The card.
   */
  dock(card) {
    this.#dock.append(card);
    this.#dock.hidden = false;
  }
}
