// Builds a single Windows executable (EVOLO-Homecraft.exe) using Node's Single Executable Applications.
// Needs: npm run build (creates dist/), then this script.
import { execSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';

const root = path.resolve(import.meta.dirname, '..');
const out = path.join(root, 'release');
const tmp = path.join(root, 'build');
fs.rmSync(tmp, { recursive: true, force: true });
fs.mkdirSync(tmp, { recursive: true });
fs.mkdirSync(out, { recursive: true });
const run = (c) => execSync(c, { cwd: root, stdio: 'inherit' });

// 1. Bundle the server into one CommonJS file
run(`npx esbuild server.ts --bundle --platform=node --format=cjs --target=node22 --outfile=build/server.cjs --external:vite --define:import.meta.url=__importMetaUrl --banner:js="const __importMetaUrl=require('url').pathToFileURL(__filename).href;"`);

// 2. List every file in dist/ as an embedded asset
const assets = {};
const walk = (d) => {
  for (const f of fs.readdirSync(d, { withFileTypes: true })) {
    const full = path.join(d, f.name);
    if (f.isDirectory()) walk(full);
    else assets[path.relative(root, full).split(path.sep).join('/')] = full;
  }
};
walk(path.join(root, 'dist'));
fs.writeFileSync(path.join(tmp, 'sea-config.json'), JSON.stringify({
  main: path.join(tmp, 'server.cjs'), output: path.join(tmp, 'sea.blob'),
  disableExperimentalSEAWarning: true, assets,
}));
run('node --experimental-sea-config build/sea-config.json');

// 3. Inject the blob into a node binary. Pass a Windows node.exe as argv[2] to target Windows.
const base = process.argv[2] || process.execPath;
const exe = path.join(out, process.argv[3] || 'EVOLO-Homecraft.exe');
fs.copyFileSync(base, exe);
run(`npx postject "${exe}" NODE_SEA_BLOB build/sea.blob --sentinel-fuse NODE_SEA_FUSE_fce680ab2cc467b6e072b8b5df1996b2`);
console.log('Built', exe);
