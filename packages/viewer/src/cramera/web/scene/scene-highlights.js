/**
 * Lighting up links and free objects by their keys: an outline surrounds their meshes.
 */

import { PartKey, RobotKey, SceneKey } from '../protocol.js';
import { HIGHLIGHT_LAYER, HighlightOutline } from './highlight-outline.js';

// %% matching

/**
 * @param {THREE.Object3D} content The shown scene's models and objects.
 * @param {Array<string>} keys Link names and free-object keys.
 * @returns {Array<THREE.Object3D>} The links and object holders those keys name.
 */
export function highlightedParts(content, keys) {
  const wanted = new Set(keys);
  const parts = [];
  content.traverse((object) => {
    const key = object.userData?.objectKey ?? (object.isURDFLink ? object.urdfName : undefined);
    if (key !== undefined && wanted.has(key)) parts.push(object);
  });
  return parts;
}

/**
 * @param {Object|null} description The shown scene's description, or null.
 * @param {Array<string>} keys Link names, free-object keys and the names of the robot's
 *   annotated parts, such as an arm an answer names.
 * @returns {Array<string>} The keys with each part's name replaced by the links it alone
 *   names.
 */
export function partLinks(description, keys) {
  const annotations = description?.[SceneKey.ROBOT]?.[RobotKey.PART_ANNOTATIONS] ?? [];
  const owners = new Map();
  for (const part of annotations) for (const link of part[PartKey.LINKS] ?? []) owners.set(link, (owners.get(link) ?? 0) + 1);
  // a link several parts name, such as the table both of a robot's arms are mounted on,
  // belongs to the robot's body rather than to one of them
  const own = (part) => (part[PartKey.LINKS] ?? []).filter((link) => owners.get(link) === 1);
  const parts = new Map(annotations.map((part) => [part[PartKey.NAME], own(part)]));
  return [...new Set(keys.flatMap((key) => parts.get(key) ?? [key]))];
}

/**
 * @param {THREE.Object3D} owner A link or a free object.
 * @returns {Array<THREE.Mesh>} Its own meshes; the links below a link are left out.
 */
export function ownMeshes(owner) {
  const meshes = [];
  const visit = (object) => {
    if (object !== owner && (object.isURDFLink || object.isURDFJoint)) return;
    if (object.isMesh) meshes.push(object);
    object.children.forEach(visit);
  };
  visit(owner);
  return meshes;
}

// %% highlights

export class SceneHighlights {
  /**
   * The view whose content is highlighted.
   * @type {import('./scene-view.js').SceneView}
   */
  #view;

  /**
   * The outline around the highlighted meshes, in the scene while there are any.
   * @type {HighlightOutline}
   */
  #outline = new HighlightOutline();

  /**
   * The highlighted meshes.
   * @type {Array<THREE.Mesh>}
   */
  #meshes = [];

  /**
   * @param {import('./scene-view.js').SceneView} view The view whose content is highlighted.
   */
  constructor(view) {
    this.#view = view;
  }

  /**
   * Highlight what the keys name, replacing earlier highlights.
   * @param {Array<string>} keys Link names and free-object keys; empty clears.
   * @returns {number} How many parts are highlighted.
   */
  show(keys) {
    this.clear();
    const parts = highlightedParts(this.#view.content, keys);
    this.#meshes = parts.flatMap(ownMeshes);
    for (const mesh of this.#meshes) mesh.layers.enable(HIGHLIGHT_LAYER);
    if (this.#meshes.length) this.#view.scene.add(this.#outline);
    return parts.length;
  }

  /**
   * Remove every highlight.
   */
  clear() {
    for (const mesh of this.#meshes) mesh.layers.disable(HIGHLIGHT_LAYER);
    this.#meshes = [];
    this.#outline.removeFromParent();
    this.#view.requestRender();
  }
}
