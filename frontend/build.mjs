import {build} from 'esbuild';
import {mkdir, writeFile, rm} from 'node:fs/promises';
await rm('dist', {recursive:true, force:true});
await mkdir('dist/assets', {recursive:true});
const bundle = await build({
  entryPoints:['src/App.tsx'], bundle:true, minify:true, outdir:'dist/assets',
  entryNames:'app-[hash]', metafile:true, define:{'process.env.NODE_ENV':'"production"'}
});
const files = Object.keys(bundle.metafile.outputs).map(p=>p.replace(/^dist/, ''));
await writeFile('dist/index.html', `<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Cloud Lab | WD1450</title><link rel="stylesheet" href="${files.find(f=>f.endsWith('.css'))}"></head>
<body><div id="root"></div><script src="${files.find(f=>f.endsWith('.js'))}" defer></script></body></html>`);
