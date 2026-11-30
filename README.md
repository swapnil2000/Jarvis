# Jarvis

A personal, local-first JARVIS-style assistant for home automation and social media drafting. It runs on my laptop and uses local models through [Ollama](https://ollama.com), so it can work offline.

## Status

Phase 1 verified on the laptop (`eval_tools.py` 10/10 with qwen3.5:9b). Phase 2 in progress: voice input works in English, Hindi and Hinglish; spoken replies (Piper) are written and waiting for a test on the laptop. The hardware node (Arduino Nano ESP32) is on hold until the software works.

## Goals

- Talk to a local LLM from the terminal, then by voice
- Home automation commands (hardware node comes later)
- Draft social media posts
- Run offline wherever possible

## Quick start

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows
pip install -r requirements.txt
copy .env.example .env
ollama pull qwen3.5:9b
python eval_tools.py        # checks the model picks the right tools
set PYTHONPATH=src          # Windows PowerShell: $env:PYTHONPATH="src"
python -m jarvis.main
```

Voice mode (push-to-talk speech in, spoken replies out):

```bash
pip install -r requirements-voice.txt
run.bat                 # Windows: voice mode with spoken replies
run.bat --mute          # voice in, silent replies
run.bat --text          # typing only
```

Replies are spoken in the language of the reply: Devanagari goes to the Hindi voice, everything else to the English voice. Code and long answers are not read out; Jarvis speaks a short summary and the full text stays on screen. Voices download once on first run into `voices/`. Choose voices with `JARVIS_TTS_VOICE_EN` and `JARVIS_TTS_VOICE_HI` in `.env`.

See [docs/SETUP.md](docs/SETUP.md) for the full setup steps and what is still needed.

## Layout

```
src/jarvis/     application code (main.py chat loop, tools.py tools, stt.py speech to text)
eval_tools.py   tool-calling check for the local model
docs/           setup notes and roadmap
.env.example    configuration template (copy to .env, never commit .env)
```

## Dev machine

i7-14700HX, 16 GB DDR5, 1 TB NVMe, RTX 4070 8 GB. 7-8B parameter models run comfortably on the GPU.

## License

MIT. See [LICENSE](LICENSE).

## Wake word

`run.bat` listens for "Hey Jarvis", greets you, listens until you pause, and replies out loud.
See docs/SETUP.md ("Wake word") for options.
