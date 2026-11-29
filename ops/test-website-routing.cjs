const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const ctx = vm.createContext({});
vm.runInContext(fs.readFileSync('ops/website-routing.js', 'utf8'), ctx);
for (const [path, expected] of Object.entries({
  '/owner-dashboard':'/index.html', '/owner-dashboard/settings':'/index.html',
  '/superadmin-login':'/index.html', '/merchant-login':'/index.html',
  '/merchant-portal':'/index.html', '/agent-portal':'/index.html',
  '/checkout/abc':'/index.html', '/receipt/abc':'/index.html',
  '/agenticcheckouttest':'/index.html', '/receipt/abc':'/index.html',
  '/':'/index.html','/about':'/about/index.html','/assets/app.js':'/assets/app.js'
})) {
  assert.equal(ctx.handler({request:{uri:path}}).uri, expected, path);
}
console.log('11 original React route checks passed');
