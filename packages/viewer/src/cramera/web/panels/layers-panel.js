/**
 * The Layers overlay in the corner of the 3D view: switches for what the view draws
 * and the list of the scene's free objects, which light up when picked. It folds down
 * to its title.
 */

// %% switches

/**
 * One switch of the overlay.
 */
export class ViewSwitch {
  /**
   * @param {string} label What the switch changes.
   * @param {function(): boolean} read Whether it is on now.
   * @param {function(boolean): void} write Turns it on or off.
   */
  constructor(label, read, write) {
    /**
     * What the switch changes.
     * @type {string}
     */
    this.label = label;
    /**
     * Whether it is on now.
     * @type {function(): boolean}
     */
    this.read = read;
    /**
     * Turns it on or off.
     * @type {function(boolean): void}
     */
    this.write = write;
  }
}

/**
 * One free object of the scene in the overlay's list.
 */
export class LayerObject {
  /**
   * @param {string} key The object's key, under which answers light it up.
   * @param {string} label The object's name as the list shows it.
   */
  constructor(key, label) {
    /**
     * The object's key.
     * @type {string}
     */
    this.key = key;
    /**
     * The object's name as the list shows it.
     * @type {string}
     */
    this.label = label;
  }
}

// %% overlay

export class LayersPanel {
  /**
   * The overlay's element.
   * @type {HTMLElement}
   */
  element;

  /**
   * The switches with their checkboxes and the list of the choices each offers while
   * it is on.
   * @type {Array<{viewSwitch: ViewSwitch, input: HTMLInputElement, choices: HTMLElement}>}
   */
  #switches = [];

  /**
   * The choices each switch offers while it is on, with their checkboxes.
   * @type {Map<ViewSwitch, Array<{viewSwitch: ViewSwitch, input: HTMLInputElement}>>}
   */
  #choices = new Map();

  /**
   * The list of free objects.
   * @type {HTMLElement}
   */
  #objects;

  /**
   * The fold button.
   * @type {HTMLButtonElement}
   */
  #fold;

  /**
   * Called with the key of an object picked from the list.
   * @type {function(string): void}
   */
  #onPick;

  /**
   * @param {HTMLElement} element The overlay's element.
   * @param {Array<ViewSwitch>} switches The switches to offer.
   * @param {function(string): void} onPick Called with the key of an object picked
   *   from the list.
   */
  constructor(element, switches, onPick) {
    const document = element.ownerDocument;
    this.element = element;
    this.#onPick = onPick;
    const title = document.createElement('p');
    title.className = 'layers-title';
    const caption = document.createElement('span');
    caption.textContent = 'Layers';
    const fold = document.createElement('button');
    fold.type = 'button';
    fold.addEventListener('click', () => this.setFolded(!element.classList.contains('folded')));
    title.append(caption, fold);
    const rows = switches.flatMap((viewSwitch) => {
      const { label, input } = this.#row(viewSwitch);
      const choices = document.createElement('div');
      choices.className = 'switch-choices';
      this.#switches.push({ viewSwitch, input, choices });
      return [label, choices];
    });
    this.#objects = document.createElement('ul');
    this.#objects.className = 'layer-objects';
    this.#objects.setAttribute('aria-label', 'Objects');
    element.replaceChildren(title, ...rows, this.#objects);
    this.#fold = fold;
    this.setFolded(false);
    this.refresh();
  }

  /**
   * Show each switch's current state, after a scene set its own.
   */
  refresh() {
    for (const { viewSwitch, input, choices } of this.#switches) {
      input.checked = viewSwitch.read();
      choices.hidden = !input.checked;
      for (const choice of this.#choices.get(viewSwitch) ?? []) choice.input.checked = choice.viewSwitch.read();
    }
  }

  /**
   * Offer, below a switch and while it is on, switches of its own, such as which of the
   * robot's cameras to look through; none when fewer than two are offered.
   * @param {ViewSwitch} viewSwitch One of the panel's switches.
   * @param {Array<ViewSwitch>} choices The switches it offers.
   */
  showChoices(viewSwitch, choices) {
    const entry = this.#switches.find((each) => each.viewSwitch === viewSwitch);
    if (!entry) return;
    const offered = choices.length > 1 ? choices.map((choice) => ({ viewSwitch: choice, ...this.#row(choice) })) : [];
    this.#choices.set(viewSwitch, offered);
    entry.choices.replaceChildren(...offered.map(({ label }) => label));
    this.refresh();
  }

  /**
   * @param {ViewSwitch} viewSwitch A switch.
   * @returns {{label: HTMLLabelElement, input: HTMLInputElement}} Its row, which turns it
   *   on and off.
   */
  #row(viewSwitch) {
    const document = this.element.ownerDocument;
    const label = document.createElement('label');
    label.className = 'switch';
    const input = document.createElement('input');
    input.type = 'checkbox';
    input.addEventListener('change', () => {
      viewSwitch.write(input.checked);
      this.refresh();
    });
    const text = document.createElement('span');
    text.textContent = viewSwitch.label;
    label.append(input, text);
    return { label, input };
  }

  /**
   * @param {boolean} folded Whether the overlay shows only its title.
   */
  setFolded(folded) {
    this.element.classList.toggle('folded', folded);
    this.#fold.textContent = folded ? '▸' : '▾';
    this.#fold.setAttribute('aria-label', folded ? 'Show the layers' : 'Fold the layers');
    this.#fold.setAttribute('aria-expanded', String(!folded));
  }

  /**
   * @param {Array<LayerObject>} objects The scene's free objects.
   */
  showObjects(objects) {
    const document = this.element.ownerDocument;
    this.#objects.replaceChildren(
      ...objects.map((object) => {
        const item = document.createElement('li');
        const button = document.createElement('button');
        button.type = 'button';
        button.textContent = object.label;
        button.title = `Light up ${object.label}`;
        button.addEventListener('click', () => this.#onPick(object.key));
        item.append(button);
        return item;
      }),
    );
  }
}
