# Setup and open items

## Steps on the laptop

1. Install Python 3.11+ and Git.
2. Install Ollama from https://ollama.com and confirm `ollama --version` works.
3. Pull a model: `ollama pull qwen3.5:9b` (about 5.6 GB, fits in 8 GB VRAM; scored 10/10 on eval_tools.py vs 9/10 for qwen3:8b). Keep `JARVIS_NUM_CTX=4096`: at the default 40960 context the model needs about 11 GB and spills onto the CPU. Check with `ollama ps`; it should say `100% GPU`.
4. Create a virtual environment and install dependencies (see README quick start).
5. Copy `.env.example` to `.env` and adjust the model if needed.
6. Run `python eval_tools.py` and keep the results table.
7. Run the chat with `src` on the path: `$env:PYTHONPATH="src"` (PowerShell) or `set PYTHONPATH=src` (cmd), then `python -m jarvis.main`.
8. Try: "what time is it?", "turn on the bedroom light", "save a note: call the client tomorrow", "what notes do I have?", "turn on the light" (it should ask which room). Notes and light states are saved in `data/`.

## Voice mode

1. `pip install -r requirements-voice.txt`
2. For GPU speech recognition, install the NVIDIA CUDA 12 runtime and cuDNN 9. Without them it falls back to CPU (slower). You can force CPU with `JARVIS_STT_DEVICE=cpu`.
3. `python -m jarvis.main --voice`, press Enter to start speaking and Enter again to stop.
4. The first run downloads the Whisper model (`large-v3-turbo`, about 1.6 GB).
5. Spoken replies use Piper on the CPU (no GPU memory). The first run downloads two voices into `voices/`: `en_US-ryan-medium` and `hi_IN-pratham-medium`. Change them with `JARVIS_TTS_VOICE_EN` / `JARVIS_TTS_VOICE_HI` (Hindi options: `hi_IN-priyamvada-medium`, `hi_IN-rohan-medium`).
6. Start with `run.bat` (voice and spoken replies), `run.bat --mute` (no speech out) or `run.bat --text` (typing).
7. Reply text in Devanagari is read by the Hindi voice. Hinglish in Roman letters is read by the English voice, which sounds accented; test it and tell us if it is good enough.

## Planned next

| Stage | Item | Needs |
|-------|------|-------|
| 1 | Terminal chat with local model and tool calling | Written, mocked-model test passed. Needs `eval_tools.py` run on the laptop |
| 2 | Speech to text | Done (faster-whisper, push-to-talk). Needs testing on the laptop |
| 3 | Text to speech | Written (Piper, English and Hindi voices). Needs testing on the laptop |
| 4 | Social media post drafting | Decide platforms and tone examples |
| 5 | Home automation | List of devices and protocol (MQTT, Home Assistant, etc.) |
| 6 | Hardware node | Arduino Nano ESP32 or Raspberry Pi; on hold |

## Needed from me

- Which devices to automate first
- Which social platforms to draft for, plus a few sample posts for tone
- Wake word or push-to-talk preference
- Decision on Home Assistant vs direct integrations

## Wake word ("Hey Jarvis")

`run.bat` now waits for you to say "Hey Jarvis". Jarvis beeps, says "What can I help you with?",
listens until you pause, answers, then keeps listening for about 8 seconds so you can ask a follow-up
without the wake word. If you say nothing it goes back to sleep.

- Install once: `pip install -r requirements-voice.txt` (adds openwakeword; the model downloads on first run).
- `run.bat --push` = press Enter to talk, as before. `run.bat --mute` = silent replies. `run.bat --text` = typing only.
- Misses you? Lower `JARVIS_WAKE_THRESHOLD` (default 0.5, try 0.35). Wakes by mistake? Raise it (try 0.7).
- Cuts you off mid-sentence? Raise `JARVIS_SILENCE_SECONDS` (default 1.2).
- The wake word runs on the CPU and nothing is recorded before it fires.

## Reading photos

Say or type e.g. "What is in the photo receipt.jpg?" Jarvis looks for the file in Pictures, Downloads,
Desktop and the Jarvis `files` folder (change with `JARVIS_ALLOWED_DIRS` in .env), asks `allow look_at_image(...)? [y/N]`
in the terminal, then describes the image with the same qwen3.5:9b model. Big photos are shrunk to 1024 px first.
Install once: `pip install -r requirements.txt` (adds Pillow). Files outside the allowed folders are refused.
