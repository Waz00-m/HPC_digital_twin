import http from 'node:http';
import { readFile } from 'node:fs/promises';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { once } from 'node:events';
import { previewScenario } from '../simulation/engine.mjs';
import { createScenarioStore } from '../simulation/store.mjs';
import { previewIndustrialScenario } from './industrial-scenario.mjs';
import { warehouseCount } from './public/warehouse-seed.mjs';
import { createInventoryService, sanitizeSource } from './industrial-inventory.mjs';
const root = dirname(fileURLToPath(import.meta.url));
export async function createDashboard({ port = 4321, fleetProvider = null, storePath = resolve(root, '.data/scenarios.json'), industrialHome = false, inventoryDirectory = process.env.SMARTBIN_INVENTORY_DIR } = {}) {
  const inventory = createInventoryService(inventoryDirectory);
  const store = createScenarioStore(storePath);
  let cached, pending;
  async function fleet() {
    if (cached?.expires > Date.now()) return cached.value;
    if (pending) return pending;
    pending = (async () => {
      const response = fleetProvider ? await fleetProvider() :
        await fetch((process.env.SMARTBIN_API_URL || 'http://127.0.0.1:4324') + '/api/fleet', { signal: AbortSignal.timeout(10000) });
      const value = fleetProvider ? response : await response.json();
      if (!fleetProvider && !response.ok) throw new Error(value.detail || value.error || 'Python backend is unavailable.');
      cached = { expires: Date.now() + 1500, value }; return value;
    })();
    try { return await pending; } finally { pending = null; }
  }
  const assets = new Map([['/', [industrialHome ? 'industrial-launch.html' : 'index.html', 'text/html']], ['/app.js', ['app.js', 'text/javascript']], ['/operations.js', ['operations.js', 'text/javascript']], ['/ui-3d.js', ['ui-3d.js', 'text/javascript']], ['/styles.css', ['styles.css', 'text/css']], ['/warehouse-hero.svg', ['warehouse-hero.svg', 'image/svg+xml']]]);
  for (const [url, name, type] of [
    ['/industrial-icons.mjs', 'industrial-icons.mjs', 'text/javascript'],
    ['/industrial-icons.css', 'industrial-icons.css', 'text/css'],
    ['/industrial-start', 'industrial-launch.html', 'text/html'],
    ['/industrial-launch.css', 'industrial-launch.css', 'text/css'],
    ['/india-geometry.mjs', 'india-geometry.mjs', 'text/javascript'],
    ['/warehouse-3d', 'warehouse-3d.html', 'text/html'],
    ['/warehouse-3d.css', 'warehouse-3d.css', 'text/css'],
    ['/warehouse-3d.mjs', 'warehouse-3d.mjs', 'text/javascript'],
    ['/warehouse-seed.mjs', 'warehouse-seed.mjs', 'text/javascript'],
    ['/warehouse-scene.mjs', 'warehouse-scene.mjs', 'text/javascript'],
    ['/warehouse-weight.mjs', 'warehouse-weight.mjs', 'text/javascript'],
    ['/industrial-bin-models.mjs', 'industrial-bin-models.mjs', 'text/javascript'],
    ['/industrial-globe.mjs', 'industrial-globe.mjs', 'text/javascript'],
    ['/industrial-layout.mjs', 'industrial-layout.mjs', 'text/javascript'],
    ['/industrial-forklifts.mjs', 'industrial-forklifts.mjs', 'text/javascript'],
    ['/industrial-scenario-panel.mjs', 'industrial-scenario-panel.mjs', 'text/javascript'],
    ['/three.module.min.js', 'three.module.min.js', 'text/javascript'],
    ['/Three-LICENSE.txt', 'Three-LICENSE.txt', 'text/plain'],
  ]) assets.set(url, [name, type]);
  function json(res, status, body) { res.writeHead(status, { 'content-type': 'application/json' }); res.end(JSON.stringify(body)); }
  const server = http.createServer(async (req, res) => {
    res.setHeader('cache-control', 'no-store'); res.setHeader('x-content-type-options', 'nosniff');
    res.setHeader('content-security-policy', "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'");
    const url = new URL(req.url, 'http://localhost');
    try {
      if (req.method === 'GET' && url.pathname === '/api/industrial/inventory') {
        const count = Number(url.searchParams.get('warehouses') ?? warehouseCount);
        const warehouse = Number(url.searchParams.get('warehouse') ?? 0);
        if (!Number.isInteger(count) || count < 1 || count > warehouseCount ||
            !Number.isInteger(warehouse) || warehouse < 0 || warehouse > count) throw Error('Choose a warehouse in the active fleet.');
        return json(res, 200, await inventory.read(count, warehouse, sanitizeSource(await fleet())));
      }
      if (industrialHome && ['/api/fleet','/api/scenarios','/api/simulation/preview'].includes(url.pathname)) {
        return json(res, 404, { error: 'Not found.' });
      }
      if (req.method === 'GET' && url.pathname === '/api/fleet') return json(res, 200, await fleet());
      if (req.method === 'GET' && url.pathname === '/api/scenarios') return json(res, 200, { scenarios: await store.list() });
      if (req.method === 'POST' && ['/api/scenarios', '/api/simulation/preview', '/api/industrial/scenario'].includes(url.pathname)) {
        if (req.headers.origin && req.headers.origin !== 'http://' + req.headers.host) return json(res, 403, { error: 'Open this dashboard directly on localhost.' });
        if (!(req.headers['content-type'] || '').startsWith('application/json')) return json(res, 415, { error: 'Send JSON.' });
        let body = ''; for await (const chunk of req) { body += chunk; if (body.length > 16000) throw new Error('Scenario is too large.'); }
        const input = JSON.parse(body);
        if (url.pathname === '/api/scenarios') return json(res, 201, await store.save(input));
        if (url.pathname === '/api/industrial/scenario') {
          if (!industrialHome && !input.preset) return json(res, 200, previewIndustrialScenario(await fleet(), input));
          const { warehouseNumber, warehouseLimit, preset } = input;
          if (!Number.isInteger(warehouseLimit) || warehouseLimit < 1 || warehouseLimit > warehouseCount ||
              !Number.isInteger(warehouseNumber) || warehouseNumber < 1 || warehouseNumber > warehouseLimit) {
            throw Error('Choose a warehouse in the active fleet.');
          }
          return json(res, 200, await inventory.preview(warehouseLimit, warehouseNumber, sanitizeSource(await fleet()), preset));
        }
        return json(res, 200, previewScenario(await fleet(), input));
      }
      if (req.method === 'GET' && assets.has(url.pathname)) {
        const [name, type] = assets.get(url.pathname);
        const bytes = await readFile(resolve(root, 'public', name));
        const count = Number(url.searchParams.get('warehouses'));
        const warehouseLimit = Number.isInteger(count) && count >= 1 && count <= warehouseCount ? count : warehouseCount;
        const content = name === 'industrial-launch.html'
          ? bytes.toString('utf8').replaceAll('{{maxWarehouses}}', String(warehouseCount)).replace('{{warehouseLimit}}', String(warehouseLimit))
          : bytes;
        res.writeHead(200, { 'content-type': type + '; charset=utf-8' });
        return res.end(content);
      }
      return json(res, 404, { error: 'Not found.' });
    } catch (error) { json(res, url.pathname === '/api/fleet' ? 503 : 400, { error: error.message }); }
  });
  const bindHost = process.env.SMARTBIN_BIND_HOST || '127.0.0.1';
  if (!['127.0.0.1', '0.0.0.0'].includes(bindHost)) throw new Error('Use loopback or the explicit container bind host.');
  server.listen(port, bindHost); await once(server, 'listening');
  return { url: 'http://127.0.0.1:' + server.address().port, close: () => new Promise(resolveClose => server.close(resolveClose)) };
}
if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  createDashboard({ port: Number(process.env.DASHBOARD_PORT || 4321), industrialHome: process.env.SMARTBIN_INDUSTRIAL_HOME === '1' }).then(app => {
    console.log('SmartBin twin dashboard: ' + app.url);
    for (const signal of ['SIGINT', 'SIGTERM']) process.once(signal, () => app.close().then(() => process.exit(0)));
  }).catch(error => { console.error(error.message); process.exitCode = 1; });
}
