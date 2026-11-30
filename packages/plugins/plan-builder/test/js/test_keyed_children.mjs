import { test } from 'node:test';
import assert from 'node:assert/strict';

import { FakeDocument } from 'cramera-testing/fake-document.mjs';
import { DomEvent, KeyedChildren, showsTheSame } from '../../src/cramera_plan_builder/web/builder/elements.js';

/**
 * @param {string} text An item's text.
 * @param {Array<string>} clicks Where the item's clicks are noted.
 * @returns {function(Object): HTMLElement} Builds a clickable list item with that text.
 */
const item = (text, clicks) => (elements) => elements.button(text, 'pick', () => clicks.push(text));

function list() {
  const document = new FakeDocument();
  const parent = document.createElement('ul');
  return { document, parent, children: new KeyedChildren(parent, document) };
}

test('children that show the same stay, with their listeners; changed ones are replaced', () => {
  const { parent, children } = list();
  const clicks = [];
  children.show([{ key: 'a', build: item('a', clicks) }, { key: 'b', build: item('b', clicks) }]);
  const [a, b] = parent.children;
  children.show([{ key: 'a', build: item('a', clicks) }, { key: 'b', build: item('b!', clicks) }]);
  assert.equal(parent.children[0], a);
  assert.notEqual(parent.children[1], b);
  assert.equal(a.listenerCount(DomEvent.CLICK), 1);
  assert.equal(b.listenerCount(DomEvent.CLICK), 0);
  parent.children[0].click();
  parent.children[1].click();
  assert.deepEqual(clicks, ['a', 'b!']);
});

test('children move to their new places and those no longer shown leave', () => {
  const { parent, children } = list();
  children.show(['a', 'b', 'c'].map((key) => ({ key, build: item(key, []) })));
  const [a, , c] = parent.children;
  children.show(['c', 'a'].map((key) => ({ key, build: item(key, []) })));
  assert.deepEqual(parent.children, [c, a]);
  assert.equal(c.parentElement, parent);
});

test('a control that holds another value shows something else', () => {
  const document = new FakeDocument();
  const shown = document.createElement('input');
  const built = document.createElement('input');
  shown.value = '1';
  built.value = '1';
  assert.ok(showsTheSame(shown, built));
  built.value = '2';
  assert.equal(showsTheSame(shown, built), false);
  built.value = '1';
  built.disabled = true;
  assert.equal(showsTheSame(shown, built), false);
});

test('an element the caller keeps is shown as it is', () => {
  const { document, parent, children } = list();
  const kept = document.createElement('li');
  children.show([{ key: 'kept', build: () => kept }]);
  kept.textContent = 'changed meanwhile';
  children.show([{ key: 'kept', build: () => kept }]);
  assert.deepEqual(parent.children, [kept]);
});

test('disposing removes the listeners of every shown child', () => {
  const { parent, children } = list();
  children.show([{ key: 'a', build: item('a', []) }]);
  children.dispose();
  assert.equal(parent.children[0].listenerCount(DomEvent.CLICK), 0);
});
