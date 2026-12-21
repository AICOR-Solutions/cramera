/**
 * A panel's views, shown one at a time behind a switch.
 */

/**
 * The class of the switch.
 */
const SWITCH_CLASS = 'panel-views';

export class PanelViews {
  /**
   * The panel's element, which holds the switch and the views.
   * @type {HTMLElement}
   */
  #host;

  /**
   * The buttons choosing a view.
   * @type {HTMLElement}
   */
  #buttons;

  /**
   * The views by identity, in the order added.
   * @type {Map<string, {button: HTMLButtonElement, element: HTMLElement, firstShown: function(): void}>}
   */
  #views = new Map();

  /**
   * The identity of the shown view, or null.
   * @type {string|null}
   */
  #shown = null;

  /**
   * @param {HTMLElement} host The panel's element; the switch goes after what it holds.
   * @param {string} label What the switch chooses between, for screen readers.
   */
  constructor(host, label) {
    this.#host = host;
    this.#buttons = host.ownerDocument.createElement('div');
    this.#buttons.className = SWITCH_CLASS;
    this.#buttons.setAttribute('role', 'group');
    this.#buttons.setAttribute('aria-label', label);
    host.append(this.#buttons);
  }

  /**
   * Add a view; the first view added is shown.
   * @param {string} identity The view's identity.
   * @param {string} title The text of its switch.
   * @param {HTMLElement} element Its content.
   * @param {function(): void=} firstShown Called the first time it is shown, such as to
   *   load what it shows.
   */
  add(identity, title, element, firstShown = () => {}) {
    const button = this.#host.ownerDocument.createElement('button');
    button.type = 'button';
    button.textContent = title;
    button.addEventListener('click', () => this.show(identity));
    this.#buttons.append(button);
    this.#host.append(element);
    let pending = firstShown;
    this.#views.set(identity, { button, element, firstShown: () => { pending(); pending = () => {}; } });
    this.show(this.#shown ?? identity);
  }

  /**
   * @param {string} identity The identity of the view to show.
   */
  show(identity) {
    if (!this.#views.has(identity)) return;
    this.#shown = identity;
    for (const [name, view] of this.#views) {
      view.element.hidden = name !== identity;
      view.button.setAttribute('aria-pressed', String(name === identity));
    }
    this.#views.get(identity).firstShown();
  }

  /**
   * @returns {string|null} The identity of the shown view.
   */
  get shown() {
    return this.#shown;
  }
}
