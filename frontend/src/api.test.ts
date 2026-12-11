import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readJson} from './api.ts';
test('requests same-origin API data and reports HTTP errors', async () => {
  let path;
  globalThis.fetch = async url => {path=url; return Response.json([{id:1}]);};
  assert.deepEqual(await readJson('data'), [{id:1}]);
  assert.equal(path, '/api/data');
  globalThis.fetch = async () => new Response('', {status:503});
  await assert.rejects(readJson('data'), /503/);
});
