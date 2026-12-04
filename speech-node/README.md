# Local SenseVoice ASR sidecar

This Node service hosts SenseVoice for the server's default ASR route
(`/api/mobile/v1/speech/transcribe`). The Android app ships its own on-device
Zipformer model and can request Baidu explicitly through FastAPI. See the
[Android voice workflow](../android/README.md#从语音到日程).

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
SPEECH_MODE=1
SENSEVOICE_ENDPOINT=http://127.0.0.1:8890
```

| Mode | Audio recognition |
| --- | --- |
| `0` | Disabled. Typed schedule drafts remain available. |
| `1` | Local SenseVoice only. This is the default. |
| `2` | Local SenseVoice first. If it fails or returns no text, retry the recording with Baidu ASR. Set `BAIDU_API_KEY` and `BAIDU_SECRET_KEY` in this mode. |

`SPEECH_MODE` replaces the old `SPEECH_ENGINE` setting. Restart FastAPI after changing it.
The table applies to the default server route. An explicit `?engine=baidu`
request uses Baidu directly when server ASR is enabled. The switch applies to
the server. The Android app's on-device recognition is controlled by the app.
Restart the sidecar after upgrading to get its audio preparation and model decoding
timings. FastAPI records both attempts and the combined fallback latency under
**Android 语音与日程解析** in the admin dashboard.

## Deployment

Run this process next to FastAPI under the same supervisor. The Node runtime and
model directory must be present on the server; `node_modules` and the 228 MB
model are not committed to Git. The Android APK is unchanged.

Benchmark on the current machine (int8, 2 CPU threads): model load about 2.3 s,
decode about 0.10–0.38 s for 2–7 s utterances (RTF ~0.05).
