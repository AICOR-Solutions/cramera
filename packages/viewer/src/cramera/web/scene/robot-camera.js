/**
 * The view through the robot's camera: the lens the robot's description names, placed
 * at the pose every live state gives the camera's optical frame, and drawn in a corner
 * of the 3D view.
 */

import * as THREE from 'three';

import { RobotCameraKey } from '../protocol.js';
import { applyPose } from './poses.js';

/**
 * Turns an optical frame, x right, y down and z into the scene, into a three.js
 * camera's, x right, y up and looking along -z: half a turn about x.
 */
const OPTICAL_TO_CAMERA = Object.freeze(new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(1, 0, 0), Math.PI));

// %% lenses

/**
 * @param {Array<Object>} lenses The robot's cameras.
 * @returns {Object|null} The camera the robot looks through unless asked otherwise, else
 *   its first, or null for a robot without cameras.
 */
export function chooseLens(lenses) {
  return lenses.find((lens) => lens[RobotCameraKey.DEFAULT]) ?? lenses[0] ?? null;
}

/**
 * @param {Object} lens A robot's camera.
 * @returns {number} How much wider than high its images are, from its angles of view.
 */
export function lensAspect(lens) {
  return Math.tan(lens[RobotCameraKey.HORIZONTAL_FIELD_OF_VIEW] / 2) / Math.tan(lens[RobotCameraKey.VERTICAL_FIELD_OF_VIEW] / 2);
}

// %% view

export class RobotCameraView {
  /**
   * The camera that looks through the robot's lens.
   * @type {THREE.PerspectiveCamera}
   */
  camera = new THREE.PerspectiveCamera();

  /**
   * The lens looked through, or null for a robot without cameras.
   * @type {Object|null}
   */
  #lens = null;

  /**
   * Whether the view is shown.
   * @type {boolean}
   */
  #shown = false;

  /**
   * Whether the camera stands at a pose of the lens's frame.
   * @type {boolean}
   */
  #placed = false;

  /**
   * The 3D view the robot's view is drawn in.
   * @type {import('./scene-view.js').SceneView}
   */
  #view;

  /**
   * @param {import('./scene-view.js').SceneView} view The 3D view to draw in.
   */
  constructor(view) {
    this.#view = view;
  }

  /**
   * @returns {boolean} Whether the view is shown when it can be.
   */
  get shown() {
    return this.#shown;
  }

  /**
   * Look through a scene's robot's camera, until it is placed at a pose.
   * @param {Array<Object>} lenses The robot's cameras.
   */
  setLenses(lenses) {
    this.#lens = chooseLens(lenses);
    this.#placed = false;
    if (this.#lens) {
      this.camera.fov = THREE.MathUtils.radToDeg(this.#lens[RobotCameraKey.VERTICAL_FIELD_OF_VIEW]);
      this.camera.aspect = lensAspect(this.#lens);
      this.camera.near = this.#lens[RobotCameraKey.NEAR];
      this.camera.far = this.#lens[RobotCameraKey.FAR];
      this.camera.updateProjectionMatrix();
    }
    this.#update();
  }

  /**
   * @param {Object<string, Array<number>>} poses The world pose of each camera's
   *   optical frame by the camera's name; the lens keeps its pose when it has none.
   */
  place(poses) {
    const pose = this.#lens && poses[this.#lens[RobotCameraKey.NAME]];
    if (!pose) return;
    applyPose(this.camera, pose);
    this.camera.quaternion.multiply(OPTICAL_TO_CAMERA);
    this.camera.updateMatrixWorld();
    this.#placed = true;
    this.#update();
  }

  /**
   * @param {boolean} shown Whether to draw the robot's view.
   */
  setShown(shown) {
    this.#shown = shown;
    this.#update();
  }

  /**
   * Draw the robot's view in the 3D view while it is shown and placed.
   */
  #update() {
    this.#view.setInset(this.#shown && this.#placed ? this.camera : null);
  }
}
