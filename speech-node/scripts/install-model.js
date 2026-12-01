/**
 * Fetch the SenseVoice int8 model used by the local speech sidecar.
 * Model files stay under data/models/sensevoice (ignored by Git).
 */
const fs = require('fs');
const path = require('path');
const crypto = require('crypto');

const ROOT = path.resolve(__dirname, '..', '..');
const DIR = path.join(ROOT, 'data', 'models', 'sensevoice');
const BASE = (process.env.SENSEVOICE_MIRROR || 'https://hf-mirror.com/csukuangfj/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17/resolve/main').replace(/\/$/, '');
const FILES = [
  {name: 'model.int8.onnx', size: 239233841, sha256: 'c71f0ce00bec95b07744e116345e33d8cbbe08cef896382cf907bf4b51a2cd51'},
  {name: 'tokens.txt', size: 315894, sha256: 'f449eb28dc567533d7fa59be34e2abca8784f771850c78a47fb731a31429a1dc'},
];

function digest(file) {
  return crypto.createHash('sha256').update(fs.readFileSync(file)).digest('hex');
}

async function main() {
  fs.mkdirSync(DIR, {recursive: true});
  for (const file of FILES) {
    const target = path.join(DIR, file.name);
    if (fs.existsSync(target) && fs.statSync(target).size === file.size && digest(target) === file.sha256) {
      console.log(`${file.name} already installed`);
      continue;
    }
    console.log(`downloading ${file.name} (${Math.round(file.size / 1024 / 1024)} MB)`);
    const response = await fetch(`${BASE}/${file.name}`, {redirect: 'follow'});
    if (!response.ok) throw new Error(`${file.name}: HTTP ${response.status}`);
    const body = Buffer.from(await response.arrayBuffer());
    if (body.length !== file.size) throw new Error(`${file.name}: expected ${file.size}, got ${body.length}`);
    if (crypto.createHash('sha256').update(body).digest('hex') !== file.sha256) {
      throw new Error(`${file.name}: SHA-256 mismatch`);
    }
    fs.writeFileSync(target, body);
    console.log(`${file.name} installed`);
  }
}

main().catch((error) => {
  console.error(error.message);
  process.exit(1);
});
