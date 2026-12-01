/**
 * Local SenseVoice ASR sidecar for the Awesome Schedule backend.
 *
 * FastAPI sends raw 16 kHz / 16-bit / mono PCM here; the model and native
 * sherpa-onnx runtime stay on the server. Audio is never written to disk.
 */
const http = require('http');
const fs = require('fs');
const path = require('path');
const {performance} = require('node:perf_hooks');
const sherpa = require('sherpa-onnx-node');

const ROOT = path.resolve(__dirname, '..');
const MODEL = process.env.SENSEVOICE_MODEL || path.join(ROOT, 'data', 'models', 'sensevoice', 'model.int8.onnx');
const TOKENS = process.env.SENSEVOICE_TOKENS || path.join(ROOT, 'data', 'models', 'sensevoice', 'tokens.txt');
const PORT = Number(process.env.SENSEVOICE_PORT || 8890);
const HOST = process.env.SENSEVOICE_HOST || '127.0.0.1';
const LANGUAGE = process.env.SENSEVOICE_LANGUAGE || 'zh';
const THREADS = Number(process.env.SENSEVOICE_THREADS || 2);
const MAX_BYTES = 16000 * 2 * 60;

if (!fs.existsSync(MODEL) || !fs.existsSync(TOKENS)) {
  console.error('SenseVoice model is missing. Run: npm run install-model');
  process.exit(2);
}

function int16ToFloat32(buffer) {
  const samples = new Float32Array(Math.floor(buffer.length / 2));
  for (let i = 0; i < samples.length; i++) {
    samples[i] = buffer.readInt16LE(i * 2) / 32768;
  }
  return samples;
}

const started = performance.now();
const recognizer = new sherpa.OfflineRecognizer({
  featConfig: {sampleRate: 16000, featureDim: 80},
  modelConfig: {
    senseVoice: {
      model: MODEL,
      language: LANGUAGE,
      useInverseTextNormalization: 1,
    },
    tokens: TOKENS,
    numThreads: THREADS,
    provider: 'cpu',
    debug: 0,
  },
});
console.log(`sensevoice ready in ${(performance.now() - started).toFixed(1)} ms`);

const server = http.createServer((request, response) => {
  if (request.method === 'GET' && request.url === '/health') {
    response.writeHead(200, {'Content-Type': 'application/json'});
    response.end(JSON.stringify({ok: true, engine: 'sensevoice', model: path.basename(MODEL)}));
    return;
  }
  if (request.method !== 'POST' || request.url !== '/transcribe') {
    response.writeHead(404);
    response.end();
    return;
  }
  const chunks = [];
  let size = 0;
  request.on('data', (chunk) => {
    size += chunk.length;
    if (size > MAX_BYTES) {
      response.writeHead(413, {'Content-Type': 'application/json'});
      response.end(JSON.stringify({error: 'audio too long'}));
      request.destroy();
      return;
    }
    chunks.push(chunk);
  });
  request.on('end', () => {
    if (response.writableEnded) return;
    if (size === 0) {
      response.writeHead(422, {'Content-Type': 'application/json'});
      response.end(JSON.stringify({error: 'empty audio'}));
      return;
    }
    const prepareStarted = performance.now();
    try {
      const stream = recognizer.createStream();
      stream.acceptWaveform({sampleRate: 16000, samples: int16ToFloat32(Buffer.concat(chunks))});
      const decodeStarted = performance.now();
      const prepareMs = decodeStarted - prepareStarted;
      try {
        recognizer.decode(stream);
      } finally {
        const decodeMs = performance.now() - decodeStarted;
        response.setHeader('Server-Timing',
          `sensevoice_prepare;dur=${prepareMs.toFixed(2)}, sensevoice_decode;dur=${decodeMs.toFixed(2)}`);
      }
      const text = String(recognizer.getResult(stream).text || '').trim();
      if (!text) {
        response.writeHead(422, {'Content-Type': 'application/json'});
        response.end(JSON.stringify({error: 'no speech'}));
        return;
      }
      console.log(`transcribed ${size} bytes in ${(performance.now() - prepareStarted).toFixed(1)} ms`);
      response.writeHead(200, {'Content-Type': 'application/json; charset=utf-8'});
      response.end(JSON.stringify({text, engine: 'sensevoice'}));
    } catch (error) {
      console.error(`sensevoice decode failed: ${error.message}`);
      response.writeHead(500, {'Content-Type': 'application/json'});
      response.end(JSON.stringify({error: 'decode failed'}));
    }
  });
});

server.listen(PORT, HOST, () => {
  console.log(`sensevoice listening on http://${HOST}:${PORT}`);
});

for (const signal of ['SIGINT', 'SIGTERM']) {
  process.on(signal, () => server.close(() => process.exit(0)));
}
