#!/usr/bin/env node
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import * as esbuild from 'esbuild';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(__dirname, '..');

const bundled = await esbuild.build({
  entryPoints: [path.join(root, 'src', 'ui', 'main.js')],
  bundle: true,
  write: false,
  format: 'iife',
  target: ['es2022'],
  minify: true,
});

const jsCode = bundled.outputFiles[0].text;
const cssCode = fs.readFileSync(path.join(root, 'src', 'ui', 'styles.css'), 'utf8');
const template = fs.readFileSync(path.join(root, 'src', 'ui', 'template.html'), 'utf8');

const html = template
  .replace('/*__TABDECK_CSS__*/', () => cssCode)
  .replace('/*__TABDECK_JS__*/', () => jsCode.replace(/<\/script>/gi, '<\\/script>'));

const outDir = path.join(root, 'dist');
fs.mkdirSync(outDir, { recursive: true });
const outPath = path.join(outDir, 'app.html');
fs.writeFileSync(outPath, html, 'utf8');
const kb = (Buffer.byteLength(html, 'utf8') / 1024).toFixed(1);
console.log(`Built ${outPath} (${kb} KB)`);
