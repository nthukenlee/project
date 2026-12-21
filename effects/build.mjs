import { mkdtempSync, writeFileSync, rmSync, mkdirSync } from 'node:fs';
import { spawnSync } from 'node:child_process';
import { join } from 'node:path';
import { tmpdir } from 'node:os';
import { fileURLToPath } from 'node:url';
import { crc32 } from 'node:zlib';

const browser = process.argv[2] ?? 'C:/Program Files/Google/Chrome/Application/chrome.exe';
const previewPath = process.argv[3];
const sprites = process.argv[4];
const assetDir = fileURLToPath(new URL('../assets/boss_fx/',import.meta.url));

function capture(hash) {
  const profile = mkdtempSync(join(tmpdir(), 'nthu-fx-'));
  const page = new URL('./preview.html#'+hash, import.meta.url);
  try {
    const output = spawnSync(browser, ['--headless', '--disable-gpu', '--no-first-run',
      '--no-default-browser-check', '--user-data-dir='+profile, '--dump-dom', page.href],
      {encoding:'utf8', timeout:40000, maxBuffer:40*1024*1024, windowsHide:true});
    if (output.error) throw output.error;
    const match = output.stdout?.match(/<pre id="rendered-effects">([^<]+)<\/pre>/);
    if (output.status || !match) throw new Error(output.stderr || 'Chromium did not render the images.');
    return JSON.parse(match[1]);
  } finally {
    try { rmSync(profile, {recursive:true,force:true}); }
    catch { process.stderr.write('Chromium will finish closing its temporary profile.\n'); }
  }
}

function readPng(source) {
  const png = Buffer.from(source, 'base64');
  const data = [];
  let header;
  for (let offset=8;offset<png.length;) {
    const length=png.readUInt32BE(offset);
    const kind=png.toString('ascii',offset+4,offset+8);
    const payload=png.subarray(offset+8,offset+8+length);
    if(kind==='IHDR') header=payload;
    if(kind==='IDAT') data.push(payload);
    offset += length+12;
  }
  return {header,data:Buffer.concat(data)};
}

function chunk(kind, data) {
  const tag = Buffer.from(kind,'ascii');
  const header = Buffer.alloc(4);
  const checksum = Buffer.alloc(4);
  header.writeUInt32BE(data.length);
  checksum.writeUInt32BE(crc32(data,crc32(tag)));
  return Buffer.concat([header,tag,data,checksum]);
}

function animatedPng(frames) {
  const images = frames.map(readPng);
  const first = images[0].header;
  const control=Buffer.alloc(8);
  control.writeUInt32BE(images.length);
  const output=[Buffer.from([137,80,78,71,13,10,26,10]),chunk('IHDR',first),chunk('acTL',control)];
  let sequence=0;
  for (const [i,image] of images.entries()) {
    const frame=Buffer.alloc(26);
    frame.writeUInt32BE(sequence++,0);
    first.copy(frame,4,0,8);
    frame.writeUInt16BE(1,20);
    frame.writeUInt16BE(20,22);
    output.push(chunk('fcTL',frame));
    if(i===0) output.push(chunk('IDAT',image.data));
    else {
      const identifier=Buffer.alloc(4);
      identifier.writeUInt32BE(sequence++);
      output.push(chunk('fdAT',Buffer.concat([identifier,image.data])));
    }
  }
  output.push(chunk('IEND',Buffer.alloc(0)));
  return Buffer.concat(output);
}

mkdirSync(assetDir,{recursive:true});
for (const [key, base64] of Object.entries(capture(sprites ? 'export='+sprites : 'export'))) {
  writeFileSync(join(assetDir,key+'.png'),Buffer.from(base64,'base64'));
  process.stdout.write(key+'.png\n');
}
if (previewPath) writeFileSync(previewPath, animatedPng(capture('clip')));

