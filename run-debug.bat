@echo off
REM Launch LapPet with the state HUD visible and a 60x clock, so an hour of
REM hunger passes in a minute. Keeps the console open to show any errors.
python "%~dp0main.py" --debug --time-scale 60 --start-toys %*
pause
