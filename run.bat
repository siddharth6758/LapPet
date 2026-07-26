@echo off
REM Launch LapPet with no console window. Pass any extra flags through, e.g.
REM   run.bat --debug
REM   run.bat --time-scale 60
start "" pythonw "%~dp0main.py" %*
