import test from 'node:test';
import assert from 'node:assert/strict';
import http from 'node:http';
import { once } from 'node:events';
import { createDittoClient } from './ditto-client.mjs';

test('Ditto discovery follows cursors, bounds GETs and supports warehouse filtering', async t => {
  const queries = [], batches = [];
  const server = http.createServer((req, res) => {
    const url = new URL(req.url, 'http://localhost');
    res.setHeader('content-type', 'application/json');
    if (url.pathname.endsWith('/search/things')) {
      queries.push(url.searchParams.get('filter'));
      const next = url.searchParams.get('option').includes('cursor(next-page)');
      const values = Array.from({ length: next ? 151 : 200 }, (_, i) => ({ thingId: 'smartbin:bin-' + (i + (next ? 200 : 0)) }));
      res.end(JSON.stringify({ items: values, ...(next ? {} : { cursor: 'next-page' }) }));
    } else {
      const ids = url.searchParams.get('ids').split(','); batches.push(ids.length);
      res.end(JSON.stringify(ids.map(thingId => ({ thingId }))));
    }
  });
  server.listen(0, '127.0.0.1'); await once(server, 'listening');
  t.after(() => new Promise(resolve => server.close(resolve)));
  const origin = 'http://127.0.0.1:' + server.address().port;
  const things = await createDittoClient({ origin }).readThings({ warehouseId: 'wh-001' });
  assert.equal(things.length, 351); assert.ok(Math.max(...batches) <= 50);
  assert.ok(queries.every(value => value.includes('eq(attributes/warehouseId,"wh-001")')));
  await assert.rejects(createDittoClient({ origin, maxThings: 300 }).readThings(), /silently truncated/);
});
