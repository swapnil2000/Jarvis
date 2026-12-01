# Jarvis

A personal, local-first JARVIS-style assistant for home automation and social media drafting. It runs on my laptop and uses local models through [Ollama](https://ollama.com), so it can work offline.

## Status

Phase 1 and Phase 2 (voice) verified on the laptop. Phase 2B is built and under real-hardware testing: wake word, photo and live camera reading, laptop access as a normal user, listening to what is playing in the headphones, and a Gemini-style conversation mode. Next: emotion-aware replies, n8n and Docker automation, then Phase 3 (home automation). The hardware node (Arduino Nano ESP32) is on hold until the software works. Plan and change log: Confluence page "Jarvis (Local AI Assistant) - Project Documentation"; tasks: Jira project JARVIS.

## What Jarvis can do

- **Talk:** say "Jarvis" once, then keep talking. Replies are spoken while they are written, you can talk over Jarvis to interrupt, and thanks or bye ends the conversation. English, Hindi and Hinglish, answered in the same language.
- **Long answers:** the full text stays on screen and Jarvis speaks a short summary that keeps the important numbers. Say "read the full answer" to hear everything.
- **See:** "can you see this?" turns on the webcam (with a live preview window) and answers from the live picture; "camera off" turns it off. It also reads photo files.
- **Laptop access (normal user, never administrator):** list, count, find and read files, open apps and websites, run PowerShell commands, write and delete files (deleted files go to `data/trash`). Risky actions ask first, by voice ("yes" / "no"). Every action is logged in `data/audit.log`.
- **Hear what is playing:** "what are they saying in this video?" transcribes the laptop's audio. Jarvis also uses the laptop microphone instead of a Bluetooth headset mic so headphones keep good sound.
- **Save things:** notes, and code or text as real files.
- **Optional cloud writer:** long, polished writing (stories, essays, emails) can go to Claude if you set `ANTHROPIC_API_KEY`. Off by default; everything else stays local.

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

Voice mode:

```bash
pip install -r requirements-voice.txt
run.bat                 # Windows: wake word ("Jarvis"), conversation mode, spoken replies
run.bat --push          # press Enter to talk instead of the wake word
run.bat --mute          # voice in, silent replies
run.bat --text          # typing only
run.bat --devices       # list microphones and show which one Jarvis uses
run.bat --enroll NAME   # optional voice lock: only enrolled voices may say yes
```

On an 8 GB GPU set these once for the Ollama server (then quit and restart Ollama) so the 8192-token memory stays at 100% GPU; check with `ollama ps`:

```
setx OLLAMA_FLASH_ATTENTION 1
setx OLLAMA_KV_CACHE_TYPE q8_0
```

Replies are spoken in the language of the reply: Devanagari goes to the Hindi voice, everything else to the English voice. Code and long answers are not read out; Jarvis speaks a short summary and the full text stays on screen. Voices download once on first run into `voices/`. Choose voices with `JARVIS_TTS_VOICE_EN` and `JARVIS_TTS_VOICE_HI` in `.env`.

See [docs/SETUP.md](docs/SETUP.md) for the full setup steps and what is still needed.

## Layout

```
src/jarvis/     application code: main.py (chat loop), tools.py, system.py (laptop access), camera.py, audio.py,
                stt.py / tts.py (speech), wake.py (wake word), approve.py + voice_id.py (voice permission), cloud.py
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
See docs/SETUP.md for the wake word, camera, laptop access, headphones, conversation mode and permission settings.
