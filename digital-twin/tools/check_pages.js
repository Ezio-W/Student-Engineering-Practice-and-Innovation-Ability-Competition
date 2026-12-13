// Static sanity check for the two pages: every DOM id referenced by $('...')
// must exist in the markup, and every asset must be a local path (no CDN -- the
// playbook forbids any external request on stage).
const fs = require('fs');
const path = require('path');

const root = path.resolve(__dirname, '..');
const pages = ['web/twin/index.html', 'web/pad/index.html'];
let bad = 0;

for (const p of pages) {
  const html = fs.readFileSync(path.join(root, p), 'utf8');
  const ids = new Set([...html.matchAll(/id="([^"]+)"/g)].map(m => m[1]));
  const refs = new Set([...html.matchAll(/\$\('([^']+)'\)/g)].map(m => m[1]));
  const missing = [...refs].filter(r => !ids.has(r));
  const ext = [...html.matchAll(/(?:src|href)="(https?:\/\/[^"]+)"/g)].map(m => m[1]);
  console.log(`${p}: ids=${ids.size} refs=${refs.size} missing=[${missing.join(',')}] external=[${ext.join(',')}]`);
  if (missing.length || ext.length) bad++;

  // client.js handlers referenced by name must exist as functions
  const handlers = [...html.matchAll(/\b(?:function\s+)?(\w+)\s*\(/g)].map(m => m[1]);
  for (const need of ['renderState', 'pushAlert']) {
    if (html.includes('TwinClient') && !handlers.includes(need) && p.includes('twin')) {
      console.log(`  WARN: handler ${need} not defined`);
      bad++;
    }
  }
}

const js = fs.readFileSync(path.join(root, 'web/shared/client.js'), 'utf8');
for (const need of ['TwinClient', 'wsUrl', 'scheduleRetry']) {
  if (!js.includes(need)) { console.log(`client.js missing ${need}`); bad++; }
}

console.log(bad ? 'STATIC CHECK FAILED' : 'STATIC CHECK OK');
process.exit(bad ? 1 : 0);