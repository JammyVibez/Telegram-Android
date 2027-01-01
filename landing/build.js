#!/usr/bin/env node
/*
 * Bundles the installable web app into a single file so the download button
 * always ships the current build rather than a stale copy.
 *   node landing/build.js
 */
const { readFileSync, writeFileSync, mkdirSync } = require('node:fs');
const { dirname, join } = require('node:path');

const root = __dirname;
const read = (p) => readFileSync(join(root, p), 'utf8');

let html = read('app.html');
const css = read('app.css');
const js = read('app-app.js');

html = html.replace(
  /<link rel="stylesheet" href="app\.css">/,
  `<style>\n${css}\n</style>`
);
html = html.replace(
  /<script src="app-app\.js"><\/script>/,
  `<script>\n${js}\n</script>`
);

// The standalone file uses the system font stack; shipping webfonts would
// triple its size for no gain.
html = html.replace(/<link rel="stylesheet" href="assets\/fonts\/fonts\.css">\s*/, '');

html = html.replace(/(src|href)="(assets\/[^"]+)"/g, (_, attr, path) => {
  const data = readFileSync(join(root, path)).toString('base64');
  const type = path.endsWith('.svg') ? 'image/svg+xml' : 'image/png';
  return `${attr}="data:${type};base64,${data}"`;
});

if (/"assets\//.test(html)) {
  throw new Error('an asset reference was left unbundled');
}

const out = join(root, 'downloads', 'snapgram.html');
mkdirSync(dirname(out), { recursive: true });
writeFileSync(out, html);
console.log(`wrote ${out} (${(html.length / 1024).toFixed(0)} KB)`);
