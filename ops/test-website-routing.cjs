const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const ctx = vm.createContext({});
vm.runInContext(fs.readFileSync('ops/website-routing.js', 'utf8'), ctx);
for (const [path, expected] of Object.entries({
  '/owner-dashboard':'/react-ui/index.html', '/owner-dashboard/settings':'/react-ui/index.html',
  '/superadmin-login':'/react-ui/index.html', '/merchant-login':'/react-ui/index.html',
  '/merchant-portal':'/react-ui/index.html', '/agent-portal':'/react-ui/index.html',
  '/checkout/abc':'/react-ui/index.html', '/receipt/abc':'/react-ui/index.html',
  '/agenticcheckouttest':'/react-ui/index.html', '/checkout/assets/app.js':'/checkout/assets/app.js',
  '/':'/index.html','/about':'/about/index.html','/assets/app.js':'/assets/app.js'
})) {
  assert.equal(ctx.handler({request:{uri:path}}).uri, expected, path);
}
console.log('React public and authenticated route checks passed');
