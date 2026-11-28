/**
 * The plan's free objects: adding copies of object models through the object picker,
 * where each starts, and removing them.
 */

import { PlanBuilderCatalogKey, PlannedObjectKey } from '../../../protocol.js';
import { Elements, PlanAction, POSITION_AXES, PoseAxis } from './elements.js';
import { ObjectPicker } from './object-picker.js';
import { PlanPose } from './poses.js';

/**
 * Said in place of the Add object button when the catalog offers no object models.
 */
export const NO_OBJECT_MODELS = 'The CRAM workspace offers no object models here.';

// %% view

export class ObjectsView {
  /**
   * The view's element.
   * @type {HTMLElement}
   */
  element;

  /**
   * The page that applies the person's edits.
   * @type {Object}
   */
  #editor;

  /**
   * Owns the listeners of the shown controls, replaced on every render.
   * @type {Elements}
   */
  #shown;

  /**
   * The dialog the person picks an object model in.
   * @type {ObjectPicker}
   */
  #picker;

  /**
   * @param {Document} document The page's document.
   * @param {Object} editor The page: `state` (the `PlanState`), `edit(change)`,
   *   `placeObject(identifier, pose)` (moves an object in the plan and, while live, in
   *   the live world), `select(selection)`, `freePlace()` (the edited robot's
   *   `FreePlace`) and `objectExtent(model)` (answers a model's `bottom` and
   *   `radius`, as `PlanScene.modelExtent`).
   * @param {import('./object-pictures.js').ObjectPictures} pictures The object models'
   *   pictures.
   */
  constructor(document, editor, pictures) {
    this.#editor = editor;
    this.#shown = new Elements(document);
    this.element = this.#shown.create('div', 'objects');
    this.#picker = new ObjectPicker(document, pictures, (model) => this.#add(model));
  }

  /**
   * Show the objects.
   * @param {string|null} selected The identity of the selected object, or null.
   */
  render(selected = null) {
    const document = this.#shown.document;
    this.#shown.dispose();
    const elements = (this.#shown = new Elements(document));
    const state = this.#editor.state;
    const models = state.catalog[PlanBuilderCatalogKey.OBJECTS];
    if (models.length === 0) {
      this.element.replaceChildren(elements.create('p', 'empty', NO_OBJECT_MODELS));
      return;
    }
    const adding = elements.create('div', 'button-row');
    const add = elements.button('Add object', PlanAction.ADD_OBJECT, () => this.#picker.open(models));
    add.setAttribute('aria-haspopup', 'dialog');
    adding.append(add);
    const list = elements.create('ul', 'object-list');
    list.append(...state.objects().map((item) => this.#entry(item, selected)));
    this.element.replaceChildren(adding, list);
  }

  /**
   * @param {Object} item An object of the plan.
   * @param {string|null} selected The identity of the selected object, or null.
   * @returns {HTMLElement} The object's entry: its name, start position and heading.
   */
  #entry(item, selected) {
    const elements = this.#shown;
    const state = this.#editor.state;
    const identifier = item[PlannedObjectKey.IDENTIFIER];
    const pose = item[PlannedObjectKey.POSE];
    const position = PlanPose.position(pose);
    const entry = elements.create('li', identifier === selected ? 'object selected' : 'object');
    entry.dataset.object = identifier;
    const head = elements.create('div', 'object-head');
    head.append(
      elements.button(identifier, PlanAction.SELECT_OBJECT, () => this.#editor.select({ object: identifier })),
      elements.button('×', PlanAction.REMOVE_OBJECT, () => this.#editor.edit(() => state.removeObject(identifier))),
    );
    const row = elements.create('div', 'pose-row');
    row.append(
      ...POSITION_AXES.map((axis, index) =>
        elements.number(axis, position[index], PlanAction.POSE, (value) => {
          const moved = [...position];
          moved[index] = value;
          this.#editor.placeObject(identifier, PlanPose.moved(pose, moved));
        }),
      ),
      elements.number(PoseAxis.YAW, PlanPose.degrees(PlanPose.yaw(pose)), PlanAction.POSE, (value) => this.#editor.placeObject(identifier, PlanPose.turned(pose, PlanPose.radians(value)))),
    );
    entry.append(head, row);
    return entry;
  }

  /**
   * Add a copy of a model resting on a free spot of the edited robot's table, or ahead
   * of the robot while the table is not known, and select it.
   * @param {string} model The picked model's identifier.
   * @returns {Promise<void>} Settles once the object is added.
   */
  async #add(model) {
    const state = this.#editor.state;
    const [extent, ...extents] = await Promise.all([model, ...state.objects().map((item) => item[PlannedObjectKey.MODEL])].map((each) => this.#editor.objectExtent(each)));
    const taken = state.objects().map((item, index) => ({ position: PlanPose.position(item[PlannedObjectKey.POSE]), radius: extents[index]?.radius ?? 0 }));
    const free = this.#editor.freePlace().freeSpot(taken, extent.radius);
    const spot = free === null ? null : PlanPose.moved(free, PlanPose.position(free).map((value, axis) => (axis === 2 ? value + extent.bottom : value)));
    let added = null;
    this.#editor.edit(() => {
      added = state.addObject(model, spot);
    });
    if (added !== null) this.#editor.select({ object: added });
  }

  /**
   * Remove every listener and the picker's dialog.
   */
  dispose() {
    this.#shown.dispose();
    this.#picker.dispose();
  }
}
