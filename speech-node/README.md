# Local SenseVoice ASR sidecar

This Node service is the self-hosted second ASR engine. FastAPI keeps the mobile
contract (`/api/mobile/v1/speech/transcribe`); this process owns the model and
native runtime so neither the Android APK nor the browser ever sees them.

- Runtime: `sherpa-onnx-node` 2.0.3 + native `sherpa-onnx-win-x64` (about 23 MB).
- Model: SenseVoiceSmall int8 ONNX, about 228 MB, Chinese/English/Cantonese/Japanese/Korean.
- Audio contract: raw 16 kHz / 16-bit / mono PCM, maximum 60 seconds.
- No audio is written to disk or logged.

## Install and run

```powershell
cd speech-node
npm install --omit=dev
npm run install-model     # downloads int8 model + tokens into ../data/models/sensevoice
npm start                 # http://127.0.0.1:8890
```

Health check:

```powershell
Invoke-RestMethod http://127.0.0.1:8890/health
```

The model mirror defaults to `hf-mirror.com`; override with
`SENSEVOICE_MIRROR`. Model SHA-256 values are checked by the installer.

## FastAPI selection

In `.env`:

```env
SPEECH_ENGINE=auto          # auto | baidu | sensevoice
SENSEVOICE_ENDPOINT=http://127.0.0.1:8890
```

`auto` tries SenseVoice first and falls back to Baidu when the local sidecar is
down. Set `sensevoice` to make it the only engine; set `baidu` to bypass it.
If both fail, the Android client shows a readable error and keeps the text box.

## Deployment

Run this process next to FastAPI under the same supervisor. The Node runtime and
model directory must be present on the server; `node_modules` and the 228 MB
model are not committed to Git. The Android APK is unchanged.

Benchmark on the current machine (int8, 2 CPU threads): model load about 2.3 s,
decode about 0.10–0.38 s for 2–7 s utterances (RTF ~0.05).
