@echo off
rem Starts Jarvis. No arguments = say "Hey Jarvis" to wake it, replies are spoken.
rem   run.bat          wake word + voice
rem   run.bat --push   press Enter to talk (no wake word)
rem   run.bat --mute   wake word + voice, replies silent
rem   run.bat --text   typing only, no speech
cd /d "%~dp0"
set PYTHONPATH=src
set HF_HUB_DISABLE_SYMLINKS_WARNING=1
if "%~1"=="" (
  python -m jarvis --voice --wake
) else if /i "%~1"=="--text" (
  python -m jarvis
) else if /i "%~1"=="--push" (
  python -m jarvis --voice
) else (
  python -m jarvis --voice --wake %*
)
