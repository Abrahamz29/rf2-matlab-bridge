import test from 'node:test';
import assert from 'node:assert/strict';
import {acceptsTest} from './qsa_matrix_case_gate.mjs';

test('normal matrix recording accepts case 4 at every grid point', () => {
  for (const id of [4, 9, 14, 299]) assert.equal(acceptsTest({}, {test_id:id}), true);
  for (const id of [0, 2, 3, 5, 8, -1]) assert.equal(acceptsTest({}, {test_id:id}), false);
});

test('diagnostic recording accepts only the requested first-grid case', () => {
  assert.equal(acceptsTest({expected_test_id:2}, {test_id:2}), true);
  for (const id of [4, 7, 9]) assert.equal(acceptsTest({expected_test_id:2}, {test_id:id}), false);
  assert.equal(acceptsTest({expected_test_id:5}, {test_id:5}), false);
});
