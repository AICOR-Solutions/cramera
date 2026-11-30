/**
 * A connection to a live publisher: polls its information, state, plan, statechart,
 * recording, the events its detectors saw and its debug markers, keeps only the newest
 * answers, and reports them to the application. Where the viewer's update stream
 * follows the publisher, the session takes each part from the stream as it changes and
 * asks for nothing while the stream is open.
 */

import { Capability, LiveInfoKey, LiveRoute, LiveSceneKey, LiveStateKey, MarkerOverlayKey, ViewerEvent } from '../protocol.js';
import { StreamState, liveTopic } from '../core/updates.js';

/**
 * How often each part of the publisher is polled, in milliseconds.
 */
export const PollInterval = Object.freeze({ INFO: 1000, STATE: 100, PLAN: 500, RECORDING: 1000, RESOLUTIONS: 400, QUERY_STEPS: 250, DETECTED_EVENTS: 500, MARKER_TOPICS: 2000 });

/**
 * How often each part is polled while the world rests, in milliseconds: a world whose
 * state did not change for `REST_AFTER` is asked rarely, and at the full rate again as
 * soon as a poll of its state sees it change.
 */
export const IdleInterval = Object.freeze({ INFO: 2000, STATE: 1000, PLAN: 2000, RECORDING: 2000, RESOLUTIONS: 2000, QUERY_STEPS: 2000, DETECTED_EVENTS: 2000, MARKER_TOPICS: 5000 });

/**
 * How long, in milliseconds, the world's state must stay unchanged before it rests.
 */
export const REST_AFTER = 2000;

// %% callbacks

/**
 * What a session reports to.
 */
export class LiveListener {
  /**
   * @param {function(string): void} showScene Shows the bundle of the publisher's world.
   * @param {function(Object): void} showState Applies a new world state.
   * @param {function(Object): void} showPlan Shows the executing plan.
   * @param {function(Object): void} showStatechart Shows the ticked statechart.
   * @param {function(Object): void} showRecording Shows the recording's status.
   * @param {function(Object): void} showResolutions Shows how the plans' open parts were
   *   resolved.
   * @param {function(Object): void} showQuerySteps Shows the queries the process asked.
   * @param {function(): number|null} shownRevision The revision of the query steps
   *   shown, so only a newer one is read whole.
   * @param {function(Object): void} showDetectedEvents Shows the events the detectors
   *   saw so far.
   * @param {function(Object): void} showMarkers Draws a new marker overlay.
   * @param {function(Object): void} showMarkerTopics Shows the marker topics read and on
   *   offer.
   */
  constructor(showScene, showState, showPlan, showStatechart, showRecording, showResolutions = () => {}, showQuerySteps = () => {}, shownRevision = () => null, showDetectedEvents = () => {}, showMarkers = () => {}, showMarkerTopics = () => {}) {
    /**
     * Shows the bundle of the publisher's world.
     * @type {function(string): void}
     */
    this.showScene = showScene;
    /**
     * Applies a new world state.
     * @type {function(Object): void}
     */
    this.showState = showState;
    /**
     * Shows the executing plan.
     * @type {function(Object): void}
     */
    this.showPlan = showPlan;
    /**
     * Shows the ticked statechart.
     * @type {function(Object): void}
     */
    this.showStatechart = showStatechart;
    /**
     * Shows the recording's status.
     * @type {function(Object): void}
     */
    this.showRecording = showRecording;
    /**
     * Shows how the plans' open parts were resolved.
     * @type {function(Object): void}
     */
    this.showResolutions = showResolutions;
    /**
     * Shows the queries the process asked.
     * @type {function(Object): void}
     */
    this.showQuerySteps = showQuerySteps;
    /**
     * The revision of the query steps shown.
     * @type {function(): number|null}
     */
    this.shownRevision = shownRevision;
    /**
     * Shows the events the detectors saw so far.
     * @type {function(Object): void}
     */
    this.showDetectedEvents = showDetectedEvents;
    /**
     * Draws a new marker overlay.
     * @type {function(Object): void}
     */
    this.showMarkers = showMarkers;
    /**
     * Shows the marker topics read and on offer.
     * @type {function(Object): void}
     */
    this.showMarkerTopics = showMarkerTopics;
  }
}

/**
 * The parts the session follows in the update stream, each with the reads it makes of
 * the publisher; a part that arrives runs that read again.
 */
const STREAMED_PARTS = Object.freeze({
  [LiveRoute.INFO]: (session) => session.pollInfo(),
  [LiveRoute.STATE]: (session) => session.pollState(),
  [LiveRoute.PLAN]: (session) => session.pollPlan(),
  [LiveRoute.STATECHART]: (session) => session.pollPlan(),
  [LiveRoute.RECORDING]: (session) => session.pollRecording(),
  [LiveRoute.RESOLUTIONS]: (session) => session.pollResolutions(),
  [LiveRoute.QUERY_STEPS]: (session) => session.pollQuerySteps(),
  [LiveRoute.DETECTED_EVENTS]: (session) => session.pollDetectedEvents(),
  [LiveRoute.MARKER_TOPICS]: (session) => session.pollMarkerTopics(),
});

// %% session

export class LiveSession {
  /**
   * The publisher's routes.
   * @type {import('./live-client.js').LiveClient}
   */
  client;

  /**
   * Starts and stops timers; `window` in the browser.
   * @type {{setInterval: Function, clearInterval: Function}}
   */
  #timers;

  /**
   * The bus connection changes are published on.
   * @type {import('../core/event-bus.js').EventBus}
   */
  #bus;

  /**
   * What the session reports to.
   * @type {LiveListener}
   */
  #listener;

  /**
   * The running timers.
   * @type {Array<number>}
   */
  #intervals = [];

  /**
   * The viewer's update stream of the publisher, or null to poll it.
   * @type {import('../core/updates.js').UpdateStream|null}
   */
  #updates = null;

  /**
   * The prefix of the publisher's topics in the update stream.
   * @type {string}
   */
  #topicPrefix = '';

  /**
   * Whether the session runs, between `start` and `stop`.
   * @type {boolean}
   */
  #running = false;

  /**
   * The routes a part arrived for while their read was in flight, read again once it
   * answered.
   * @type {Set<string>}
   */
  #arrived = new Set();

  /**
   * The publisher's last information, or null while it does not answer.
   * @type {Object|null}
   */
  info = null;

  /**
   * The bundle signature whose scene is shown.
   * @type {string|null}
   */
  #shownSignature = null;

  /**
   * The newest state applied.
   * @type {number}
   */
  #sequenceNumber = -1;

  /**
   * Whether the publisher's scene is shown, so states can be applied.
   * @type {boolean}
   */
  #sceneShown = false;

  /**
   * The version of the marker overlay drawn, or null before one is.
   * @type {number|null}
   */
  #markersVersion = null;

  /**
   * The requests in flight, by route, so a slow answer is not overtaken.
   * @type {Set<string>}
   */
  #pending = new Set();

  /**
   * When the world last changed, connected or was shown, by the session's clock.
   * @type {number}
   */
  #changedAt = 0;

  /**
   * When each part was last polled, by its `PollInterval` name.
   * @type {Map<string, number>}
   */
  #polledAt = new Map();

  /**
   * The session's clock, in milliseconds.
   * @type {function(): number}
   */
  #clock;

  /**
   * @param {import('./live-client.js').LiveClient} client The publisher's routes.
   * @param {{setInterval: Function, clearInterval: Function}} timers Starts and stops timers.
   * @param {import('../core/event-bus.js').EventBus} bus The bus connection changes are published on.
   * @param {LiveListener} listener What the session reports to.
   * @param {function(): number} clock The time in milliseconds.
   * @param {import('../core/updates.js').UpdateStream|null} updates The viewer's update
   *   stream of the publisher, or null to poll it.
   * @param {string} topicPrefix The prefix of the publisher's topics in the stream,
   *   such as `TopicPrefix.LIVE`.
   */
  constructor(client, timers, bus, listener, clock = () => Date.now(), updates = null, topicPrefix = '') {
    this.client = client;
    this.#timers = timers;
    this.#bus = bus;
    this.#listener = listener;
    this.#clock = clock;
    this.#updates = updates;
    this.#topicPrefix = topicPrefix;
    if (!updates) return;
    for (const [route, read] of Object.entries(STREAMED_PARTS)) updates.on(liveTopic(topicPrefix, route), () => this.#arrive(route, read));
    updates.onState((state) => {
      if (!this.#running) return;
      if (state === StreamState.OPEN) this.#stopTimers();
      else if (this.#intervals.length === 0) this.#startTimers();
    });
  }

  /**
   * Start following the publisher: by the update stream, and by polling while the
   * stream is not open.
   */
  start() {
    this.stop();
    this.#running = true;
    this.#changed();
    if (this.#updates) {
      this.#updates.follow(Object.keys(STREAMED_PARTS).map((route) => liveTopic(this.#topicPrefix, route)));
      this.#updates.start();
    }
    if (!this.#updates?.open && this.#intervals.length === 0) this.#startTimers();
    this.pollInfo();
  }

  #startTimers() {
    this.#every('INFO', () => this.pollInfo());
    this.#every('STATE', () => this.pollState());
    this.#every('PLAN', () => this.pollPlan());
    this.#every('RECORDING', () => this.pollRecording());
    this.#every('RESOLUTIONS', () => this.pollResolutions());
    this.#every('QUERY_STEPS', () => this.pollQuerySteps());
    this.#every('DETECTED_EVENTS', () => this.pollDetectedEvents());
    this.#every('MARKER_TOPICS', () => this.pollMarkerTopics());
  }

  #stopTimers() {
    for (const interval of this.#intervals) this.#timers.clearInterval(interval);
    this.#intervals = [];
    this.#polledAt.clear();
  }

  /**
   * A part of the publisher arrived in the update stream: read it, or once the read in
   * flight answered.
   * @param {string} route The part's `LiveRoute`.
   * @param {function(LiveSession): Promise<void>} read Reads it and reports it.
   */
  #arrive(route, read) {
    if (!this.#running) return;
    if (this.#pending.has(route)) {
      this.#arrived.add(route);
      return;
    }
    read(this);
  }

  /**
   * Stop following the publisher.
   */
  stop() {
    this.#running = false;
    this.#updates?.stop();
    this.#arrived.clear();
    this.#stopTimers();
    if (this.info) this.#bus.publish(ViewerEvent.LIVE_DISCONNECTED, null);
    this.info = null;
    this.#shownSignature = null;
    this.#sceneShown = false;
    this.#markersVersion = null;
  }

  /**
   * @param {string} capability A `Capability` value.
   * @returns {boolean} Whether the connected publisher offers it.
   */
  offers(capability) {
    return (this.info?.[LiveInfoKey.CAPABILITIES] ?? []).includes(capability);
  }

  /**
   * Tell the session that the publisher's scene is shown, so states apply to it.
   */
  sceneShown() {
    this.#changed();
    this.#sceneShown = true;
    this.#sequenceNumber = -1;
    this.#markersVersion = null;
    // a world that rests sends no state again; the one the stream delivered applies now
    if (this.#updates?.open) this.pollState();
  }

  /**
   * Read the publisher's information; when the world's model changed, have the
   * publisher bundle it unless it names its bundle already, and show that bundle.
   * @returns {Promise<void>} Settles once read or failed.
   */
  async pollInfo() {
    const info = await this.#once(LiveRoute.INFO);
    if (info === undefined) return;
    if (info === null) {
      if (this.info) this.#changed();
      if (this.info) this.#bus.publish(ViewerEvent.LIVE_DISCONNECTED, null);
      this.info = null;
      return;
    }
    const connected = !this.info;
    if (connected) this.#changed();
    if (connected) this.#bus.publish(ViewerEvent.LIVE_CONNECTED, info);
    this.info = info;
    // the parts the stream delivered before the publisher was known are read now
    if (connected && this.#updates?.open) for (const [route, read] of Object.entries(STREAMED_PARTS)) if (route !== LiveRoute.INFO) this.#arrive(route, read);
    const signature = info[LiveInfoKey.BUNDLE_SIGNATURE] ?? null;
    if (signature === this.#shownSignature) return;
    const scene = info[LiveInfoKey.SCENE] ?? (await this.#once(LiveRoute.LIVE_SCENE))?.[LiveSceneKey.SCENE];
    if (!scene) return;
    this.#shownSignature = signature;
    this.#sceneShown = false;
    this.#listener.showScene(scene);
  }

  /**
   * Read the world state and apply it when it is newer than the last one, and the marker
   * overlay when the state names a version not drawn yet.
   * @returns {Promise<void>} Settles once read or failed.
   */
  async pollState() {
    if (!this.info || !this.#sceneShown) return;
    const state = await this.#once(LiveRoute.STATE);
    if (!state) return;
    if (state[LiveStateKey.SEQUENCE_NUMBER] > this.#sequenceNumber) {
      this.#changed();
      this.#sequenceNumber = state[LiveStateKey.SEQUENCE_NUMBER];
      this.#listener.showState(state);
    }
    await this.#readMarkers(state[LiveStateKey.MARKERS_VERSION]);
  }

  /**
   * Read the marker topics read and on offer when the publisher reads markers.
   * @returns {Promise<void>} Settles once read or failed.
   */
  async pollMarkerTopics() {
    if (!this.info || !this.offers(Capability.MARKERS)) return;
    const topics = await this.#once(LiveRoute.MARKER_TOPICS);
    if (topics) this.#listener.showMarkerTopics(topics);
  }

  /**
   * Read the marker overlay unless its version is drawn; a version that could not be
   * read is read again with the next poll, although the world rests.
   * @param {number|undefined} version The version a state names.
   * @returns {Promise<void>} Settles once read or failed.
   */
  async #readMarkers(version) {
    if (version === undefined || version === this.#markersVersion || !this.offers(Capability.MARKERS)) return;
    const overlay = await this.#once(LiveRoute.MARKERS);
    if (!overlay || !this.#sceneShown) return;
    this.#markersVersion = overlay[MarkerOverlayKey.VERSION];
    this.#listener.showMarkers(overlay);
  }

  /**
   * Read the plan and the statechart when the publisher offers them.
   * @returns {Promise<void>} Settles once read or failed.
   */
  async pollPlan() {
    if (!this.info) return;
    const [plan, chart] = await Promise.all([
      this.offers(Capability.PLAN) ? this.#once(LiveRoute.PLAN) : null,
      this.offers(Capability.STATECHART) ? this.#once(LiveRoute.STATECHART) : null,
    ]);
    if (plan) this.#listener.showPlan(plan);
    if (chart) this.#listener.showStatechart(chart);
  }

  /**
   * Read the recording's status when the publisher records.
   * @returns {Promise<void>} Settles once read or failed.
   */
  async pollRecording() {
    if (!this.info || !this.offers(Capability.RECORDING)) return;
    const status = await this.#once(LiveRoute.RECORDING);
    if (status) this.#listener.showRecording(status);
  }

  /**
   * Read how the plans' open parts were resolved when the publisher publishes it.
   * @returns {Promise<void>} Settles once read or failed.
   */
  async pollResolutions() {
    if (!this.info || !this.offers(Capability.RESOLUTIONS)) return;
    const resolutions = await this.#once(LiveRoute.RESOLUTIONS);
    if (resolutions) this.#listener.showResolutions(resolutions);
  }

  /**
   * Read the queries the process asked when the publisher publishes them, naming the
   * revision shown so an unchanged one is not read whole.
   * @returns {Promise<void>} Settles once read or failed.
   */
  async pollQuerySteps() {
    if (!this.info || !this.offers(Capability.QUERY_STEPS)) return;
    const steps = await this.#once(LiveRoute.QUERY_STEPS, () => this.client.readQuerySteps(this.#listener.shownRevision()));
    if (steps) this.#listener.showQuerySteps(steps);
  }

  /**
   * Read the events the detectors saw when the publisher's detectors watch the run.
   * @returns {Promise<void>} Settles once read or failed.
   */
  async pollDetectedEvents() {
    if (!this.info || !this.offers(Capability.DETECTED_EVENTS)) return;
    const detected = await this.#once(LiveRoute.DETECTED_EVENTS);
    if (detected) this.#listener.showDetectedEvents(detected);
  }

  /**
   * @param {string} route A `LiveRoute` value.
   * @param {function(): Promise<Object>} read Reads the route; a plain read by default.
   * @returns {Promise<Object|null|undefined>} The answer, null when the publisher did
   *   not answer, undefined when a request to the route is still in flight or the open
   *   update stream is yet to deliver the part.
   */
  async #once(route, read = () => this.client.read(route)) {
    if (this.#pending.has(route)) return undefined;
    // a part the open stream follows but did not deliver yet arrives on its own
    const topic = liveTopic(this.#topicPrefix, route);
    if (this.#updates?.open && this.#updates.follows(topic) && !this.#updates.knows(topic)) return undefined;
    this.#pending.add(route);
    const ask = this.#updates ? () => this.#updates.read(topic, read) : read;
    const answer = await ask().catch(() => null);
    this.#pending.delete(route);
    if (this.#arrived.delete(route)) queueMicrotask(() => this.#arrive(route, STREAMED_PARTS[route]));
    return answer;
  }

  /**
   * Note that the world changed, so every part is polled at its full rate again.
   */
  #changed() {
    this.#changedAt = this.#clock();
  }

  /**
   * @param {string} part The part's name in `PollInterval` and `IdleInterval`.
   * @param {function(): Promise<void>} poll The poll to repeat: at the part's full rate, and at
   *   its idle interval while the world rests.
   */
  #every(part, poll) {
    const tick = () => {
      const now = this.#clock();
      const rests = now - this.#changedAt >= REST_AFTER;
      if (rests && now - (this.#polledAt.get(part) ?? -Infinity) < IdleInterval[part]) return;
      this.#polledAt.set(part, now);
      return poll();
    };
    this.#intervals.push(this.#timers.setInterval(tick, PollInterval[part]));
  }
}
