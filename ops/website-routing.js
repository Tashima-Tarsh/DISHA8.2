function handler(event) {
  var r = event.request;
  var p = r.uri;
  if (!p.split('/').pop().includes('.') && /^\/(owner-dashboard|owner|merchant-portal|merchant|agent-portal|login|merchant-login|superadmin-login|admin\/login|checkout|receipt|agenticcheckouttest)(\/|$)/.test(p)) {
    r.uri = '/react-ui/index.html';
  } else if (p === '/why-disha' || p === '/why-disha/') {
    r.uri = '/about/index.html';
  } else if (p.endsWith('/')) {
    r.uri = p + 'index.html';
  } else if (!p.split('/').pop().includes('.')) {
    r.uri = p + '/index.html';
  }
  return r;
}
