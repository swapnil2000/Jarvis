# Setup and open items

## Steps on the laptop

1. Install Python 3.11+ and Git.
2. Install Ollama from https://ollama.com and confirm `ollama --version` works.
3. Pull a model: `ollama pull qwen3.5:9b` (about 5.6 GB, fits in 8 GB VRAM; scored 10/10 on eval_tools.py vs 9/10 for qwen3:8b). Use `JARVIS_NUM_CTX=8192` (the tool list and prompt now take about 2,600 tokens, so 4096 cuts long answers off). At the default 40960 context the model needs about 11 GB and spills onto the CPU. Check with `ollama ps` while Jarvis runs; it should say `100% GPU`. If it does not, try 6144.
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

## Permission by voice (only your voice counts)

When Jarvis needs permission (for example to look at a photo), it asks out loud and listens for
"yes, go ahead" / "haan, kar do" / "हाँ" or "no" / "nahi" / "नहीं". A yes only counts if the voice matches
someone you enrolled. Silence, unclear answers and long sentences all mean no.

1. `pip install -r requirements-voice.txt` (adds sherpa-onnx; a 26 MB voice model downloads once).
2. Enroll: `run.bat --enroll YourName` and read the 8 sentences (4 English, 4 Hindi, with Roman-letter help under the Hindi ones). Repeat with another name for each person who may approve.
3. Tune: `run.bat --voice-test` shows your match score. Aim for scores clearly above `JARVIS_VOICE_THRESHOLD` (default 0.5)
   for you and clearly below it for other people. Say a full phrase, not one word: very short clips match poorly.
4. `run.bat --voices` lists enrolled people, `run.bat --forget NAME` deletes one. Only numbers are stored, in `data\voiceprints.npz` (not uploaded, not in git).
5. No voice enrolled, or `JARVIS_VOICE_LOCK=0`: permission falls back to typing y/N.

Limits: a voiceprint can be fooled by a recording or a cloned voice. Tools listed in `STRICT_CONFIRM` (tools.py) also
ask you to repeat a random 3-digit number, which a replayed recording cannot do. Put risky tools there.

## Camera

Say "What do you see?", "look around the room" or "read this" (holding a page up to the camera).
Jarvis turns the camera on (no permission question: it is allowed by default through `JARVIS_AUTO_ALLOW`; put `JARVIS_AUTO_ALLOW=` empty in .env to be asked again), takes a picture
(or 2 to 4 a couple of seconds apart if you ask about movement), turns it off, and describes what it saw.
Pictures are not saved. Install once: `pip install -r requirements.txt` (adds opencv-python-headless).
If the camera will not open: close other apps that use it, allow desktop apps in Windows Settings > Privacy > Camera,
or set `JARVIS_CAMERA_INDEX=1` in .env. Voice permission is paused for now, so permission questions are typed (y/N).

### Live camera by voice or typing

- "Can you see this?", "what is this?", "look around" turn the camera on and answer from the live picture.
- It then **stays on**, so follow-ups like "and what is on the left?" are instant.
- Say **"camera off"**, "camera band karo" or "कैमरा बंद करो" to turn it off. "Camera on" / "कैमरा चालू करो" turns it on without a question.
- Safety net: it turns itself off after 120 seconds without a question (`JARVIS_CAMERA_IDLE_SECONDS`), and when Jarvis exits.
- The terminal shows `[camera on]` / `[camera off]`; your webcam light is on while it is on.

## Laptop access (normal user, never administrator)

Jarvis can list folders, read text files, find files, open apps/websites, run PowerShell commands, write and delete
files. It never asks for administrator rights and refuses commands that need them (runas, sudo, net user, registry
HKLM, firewall, Defender...). If Jarvis itself is started as administrator it refuses to run commands.

- **Runs without asking:** list/read/find inside your user folders, open known apps, websites, folders and documents.
- **Always asks:** run_command, write_file, delete_file, opening programs/scripts, anything outside your user folder or in
  private places (.ssh, AppData, .env, key files). `run_command` and `delete_file` are also in the spoken-number list.
- **Mode:** `JARVIS_ACCESS_MODE` = `risky` (default) / `ask` / `free`.
- **Safety net:** deleted or overwritten files go to `data/trash` (restorable). Every action is logged in `data/audit.log`.
- Text inside files and command output is treated as data, never as instructions.

## Headphones (Bluetooth)

- **Hearing what is playing:** "What are they saying in this video?" makes Jarvis listen to the laptop's playing audio
  for about 12 s (WASAPI loopback, `pip install PyAudioWPatch`) and transcribe it. Speech and singing only; it cannot
  name a song from its tune. `[listening to what is playing...]` is printed while it listens.
- **Your voice with Bluetooth headphones:** if Windows' default microphone is the headphones' own mic, Windows drops the
  headphones to low-quality "hands-free" sound. Jarvis now picks the laptop microphone instead. `run.bat --devices` lists
  microphones; set `JARVIS_MIC_DEVICE` to choose one.

## Conversation mode (talk like a real conversation)

With `run.bat` (voice + wake word): say "Jarvis" once, then just keep talking. Jarvis listens for 20 seconds after each
reply, speaks the first sentence about a second after the model starts writing (not after it finishes), and uses short
spoken-style answers. Talk over Jarvis to interrupt it; it stops and listens. Say "thanks", "that's all" or "bye" to end
the conversation. Code blocks are never read aloud (Jarvis says what the code does first). Tune in `.env`:
`JARVIS_BARGE_IN=0` for speakers, `JARVIS_BARGE_THRESHOLD`, `JARVIS_FOLLOWUP_SECONDS`, `JARVIS_SILENCE_SECONDS`. `JARVIS_TALK=0` returns to the old mode.

## Permission by voice

In voice mode every permission question is spoken and answered by voice: Jarvis says what it wants to do ("May I run this
command: ...?") and you say "yes", "go ahead", "haan" or "no". Silence or an unclear answer means no. Typing `y/N` is only
used when you run without a microphone. Optional: `JARVIS_VOICE_LOCK=1` accepts a "yes" only from enrolled voices
(`run.bat --enroll YourName`) and adds a spoken random number for commands and deletes.

## Long answers: spoken summary

If an answer is longer than `JARVIS_SUMMARY_CHARS` (400 characters, about 60 words), Jarvis prints the full answer and says
"Here is the summary of your question", then 2-4 sentences that keep the important numbers, then "The full answer is on
screen". Say "read the full answer", "give me the detailed answer" or "poora jawab batao" to hear all of it. Short answers
are still spoken as they are written.
