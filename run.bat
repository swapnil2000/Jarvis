@echo off
rem Starts Jarvis. No arguments = voice mode with spoken replies.
rem Examples:  run.bat          (voice)      run.bat --mute        (voice, silent)
rem            run.bat --text   (typing only, no speech)
cd /d "%~dp0"
set PYTHONPATH=src
set HF_HUB_DISABLE_SYMLINKS_WARNING=1
if "%~1"=="" (
  python -m jarvis --voice
) else if /i "%~1"=="--text" (
  python -m jarvis
) else (
  python -m jarvis --voice %*
)
