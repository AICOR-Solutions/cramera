/**
 * The outline around highlighted meshes: a fine line along their common silhouette,
 * drawn over the rendered scene and leaving the meshes themselves as they are. What
 * stands in front of a mesh hides its outline as well.
 */

import * as THREE from 'three';

/**
 * The colour of the outline: a clear yellow, apart from the teal box of the part clicked
 * in the 3D view.
 */
const OUTLINE_COLOR = 0xffd426;

/**
 * The layer the highlighted meshes are drawn alone by, besides the one they are in.
 */
export const HIGHLIGHT_LAYER = 31;

// %% shaders

/**
 * Covers the picture with one triangle, placed by the numbers of its corners: a pass
 * drawing the scene with a material of its own sees three equal corners and draws
 * nothing.
 */
const VERTEX_SHADER = `
void main() {
  gl_Position = vec4(gl_VertexID == 1 ? 3.0 : -1.0, gl_VertexID == 2 ? 3.0 : -1.0, 0.0, 1.0);
}`;

/**
 * Looks around each pixel for the highlighted meshes: next to them lies the line, as
 * deep in the scene as the nearest of them.
 */
const FRAGMENT_SHADER = `
uniform sampler2D silhouette;
uniform sampler2D silhouetteDepth;
uniform vec3 color;
uniform float pixelRatio;

const float LINE_WIDTH = 2.0;
const int SAMPLES = 16;
const float FULL_TURN = 6.28319;
const float DEPTH_TOLERANCE = 0.00002;

void main() {
  vec2 pixel = 1.0 / vec2(textureSize(silhouette, 0));
  vec2 here = gl_FragCoord.xy * pixel;
  float line = 0.0;
  float depth = 1.0;
  for (int index = 0; index < SAMPLES; index++) {
    float angle = FULL_TURN * float(index) / float(SAMPLES);
    vec2 offset = vec2(cos(angle), sin(angle)) * LINE_WIDTH * pixelRatio * pixel;
    line = max(line, texture(silhouette, here + offset).r);
    // a little further in, as a mesh's edge only partly covers its pixels
    depth = min(depth, texture(silhouetteDepth, here + 1.5 * offset).r);
  }
  float opacity = line * (1.0 - texture(silhouette, here).r);
  if (opacity == 0.0) discard;
  gl_FragDepth = depth - DEPTH_TOLERANCE;
  gl_FragColor = vec4(color, opacity);
  #include <colorspace_fragment>
}`;

// %% outline

export class HighlightOutline extends THREE.Mesh {
  /**
   * The highlighted meshes alone, as the camera sees them.
   * @type {THREE.WebGLRenderTarget}
   */
  #silhouette = new THREE.WebGLRenderTarget(1, 1, { samples: 4, depthTexture: new THREE.DepthTexture(1, 1) });

  /**
   * Draws the highlighted meshes into the silhouette.
   * @type {THREE.MeshBasicMaterial}
   */
  #flat = new THREE.MeshBasicMaterial({ side: THREE.DoubleSide });

  /**
   * Create the outline; it surrounds every mesh in the `HIGHLIGHT_LAYER`.
   */
  constructor() {
    const corners = new THREE.BufferGeometry().setAttribute('position', new THREE.BufferAttribute(new Float32Array(9), 3));
    super(corners, new THREE.ShaderMaterial({
      vertexShader: VERTEX_SHADER,
      fragmentShader: FRAGMENT_SHADER,
      transparent: true,
      uniforms: {
        silhouette: { value: null },
        silhouetteDepth: { value: null },
        color: { value: new THREE.Color(OUTLINE_COLOR) },
        pixelRatio: { value: 1 },
      },
    }));
    this.frustumCulled = false;
    // before the see-through parts of the scene, such as a window the mesh is behind
    this.renderOrder = -1;
    this.material.uniforms.silhouette.value = this.#silhouette.texture;
    this.material.uniforms.silhouetteDepth.value = this.#silhouette.depthTexture;
  }

  /**
   * Draw the silhouette, just before the outline is drawn from it.
   * @param {THREE.WebGLRenderer} renderer The view's renderer, left as it was.
   * @param {THREE.Scene} scene The view's scene, left as it was.
   * @param {THREE.Camera} camera The view's camera, left as it was.
   */
  onBeforeRender(renderer, scene, camera) {
    this.material.uniforms.pixelRatio.value = renderer.getPixelRatio();
    const size = renderer.getDrawingBufferSize(new THREE.Vector2());
    this.#silhouette.setSize(size.x, size.y);
    const target = renderer.getRenderTarget();
    const { background, overrideMaterial } = scene;
    const { mask } = camera.layers;
    camera.layers.set(HIGHLIGHT_LAYER);
    scene.background = new THREE.Color(0x000000);
    scene.overrideMaterial = this.#flat;
    renderer.setRenderTarget(this.#silhouette);
    renderer.render(scene, camera);
    renderer.setRenderTarget(target);
    scene.overrideMaterial = overrideMaterial;
    scene.background = background;
    camera.layers.mask = mask;
  }
}
