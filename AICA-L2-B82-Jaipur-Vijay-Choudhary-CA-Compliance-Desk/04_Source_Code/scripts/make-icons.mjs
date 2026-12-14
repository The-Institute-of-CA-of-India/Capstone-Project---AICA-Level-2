// Generates the PWA icons (white "CA" on teal). Run: node scripts/make-icons.mjs
import { mkdirSync, writeFileSync } from "node:fs";
import { crc32, deflateSync } from "node:zlib";

const C = [".###", "#...", "#...", "#...", ".###"];
const A = [".##.", "#..#", "####", "#..#", "#..#"];
const GRID = C.map((row, i) => `${row}.${A[i]}`); // 9 x 5

function chunk(type, data) {
  const body = Buffer.concat([Buffer.from(type), data]);
  const out = Buffer.alloc(body.length + 8);
  out.writeUInt32BE(data.length, 0);
  body.copy(out, 4);
  out.writeUInt32BE(crc32(body), body.length + 4);
  return out;
}

function icon(size) {
  const cell = Math.floor((size * 0.6) / 9); // stays inside the maskable safe zone
  const left = Math.floor((size - cell * 9) / 2);
  const top = Math.floor((size - cell * 5) / 2);
  const raw = Buffer.alloc(size * (size * 3 + 1));
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      const on = GRID[Math.floor((y - top) / cell)]?.[Math.floor((x - left) / cell)] === "#";
      raw.set(on ? [255, 255, 255] : [15, 118, 110], y * (size * 3 + 1) + 1 + x * 3);
    }
  }
  const header = Buffer.alloc(13);
  header.writeUInt32BE(size, 0);
  header.writeUInt32BE(size, 4);
  header.set([8, 2, 0, 0, 0], 8);
  return Buffer.concat([
    Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]),
    chunk("IHDR", header),
    chunk("IDAT", deflateSync(raw)),
    chunk("IEND", Buffer.alloc(0)),
  ]);
}

mkdirSync("public/icons", { recursive: true });
for (const size of [192, 512]) writeFileSync(`public/icons/icon-${size}.png`, icon(size));
