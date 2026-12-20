@echo off
REM {{GAME_NAME}} launcher (batch, so PowerShell execution policy does not apply).
REM   run.cmd                      play the game
REM   run.cmd editor               open the Godot editor
REM   run.cmd import               headless asset import (after adding assets
REM                                or new class_name scripts)
REM   run.cmd test [Name ...]      run every tests/*Test.tscn headless through
REM                                tools\test_runner.py (imports first, per-scene
REM                                timeout, fails on SCRIPT ERROR). Exit code is
REM                                non-zero if anything failed.
REM   run.cmd shot [scene] [out.png] [frames]
REM                                render a scene in a real window and save a PNG
REM                                (default scene Main, default out captures\<scene>.png).
REM                                Extra --key value args go to the scene's capture_setup.
REM   run.cmd playtest [args]      headless playtest harness (tools\playtest\Playtest.tscn).
REM                                Not built yet in a new game: see docs\playtest_hooks.md.
REM                                Until it is, the exit code is 2.
REM   run.cmd res://path.tscn      run a specific scene
REM
REM Godot 4.7 is found through environment variables, so no path to one
REM computer is kept in the repo. Set GODOT_DIR to the folder that holds the two
REM Godot executables (once, for your user: setx GODOT_DIR "D:\Tools\Godot"),
REM or set GODOT and GODOT_CONSOLE to the two files themselves.
setlocal
if not defined GODOT if defined GODOT_DIR set "GODOT=%GODOT_DIR%\Godot_v4.7-stable_win64.exe"
if not defined GODOT_CONSOLE if defined GODOT_DIR set "GODOT_CONSOLE=%GODOT_DIR%\Godot_v4.7-stable_win64_console.exe"
if not defined GODOT_CONSOLE (
  echo Godot is not set up. Set GODOT_DIR to the folder holding Godot 4.7's executables. See run.cmd.
  exit /b 1
)
if not defined GODOT set "GODOT=%GODOT_CONSOLE%"
if not exist "%GODOT_CONSOLE%" (
  echo Godot not found at "%GODOT_CONSOLE%" - check GODOT_DIR, or GODOT and GODOT_CONSOLE.
  exit /b 1
)
pushd "%~dp0"
if "%~1"=="editor" (
  "%GODOT%" --path "%CD%" -e
) else if "%~1"=="import" (
  "%GODOT_CONSOLE%" --headless --path "%CD%" --import
) else if "%~1"=="test" (
  py -3 "%~dp0tools\test_runner.py" %2 %3 %4 %5 %6 %7 %8 %9
) else if "%~1"=="playtest" (
  if not exist "%~dp0tools\playtest\Playtest.tscn" (
    echo The playtest harness is not built yet. See docs\playtest_hooks.md.
    REM Leave through :done. Started without "call", cmd gives exit code 0
    REM when an "exit /b" has more commands after it in the same block.
    set "RC=2"
    goto done
  )
  call :import_quiet
  "%GODOT_CONSOLE%" --headless --path "%CD%" res://tools/playtest/Playtest.tscn -- %2 %3 %4 %5 %6 %7 %8 %9
) else if "%~1"=="shot" (
  call :import_quiet
  call :shot %*
) else if "%~1"=="" (
  call :import_quiet
  "%GODOT%" --path "%CD%"
) else (
  call :import_quiet
  "%GODOT%" --path "%CD%" "%~1"
)
set "RC=%ERRORLEVEL%"
:done
popd
endlocal & exit /b %RC%

REM run.cmd shot: forwards every argument after the frame count (batch's %%5..%%9
REM stop at five), so a capture view can take any number of --key value pairs.
:shot
set "SHOT_SCENE=%~2"
set "SHOT_OUT=%~3"
set "SHOT_FRAMES=%~4"
set "SHOT_EXTRA="
shift & shift & shift & shift
:shot_args
if "%~1"=="" goto shot_run
set "SHOT_EXTRA=%SHOT_EXTRA% %1"
shift
goto shot_args
:shot_run
"%GODOT_CONSOLE%" --path "%CD%" res://tools/capture/Capture.tscn -- --scene "%SHOT_SCENE%" --out "%SHOT_OUT%" --frames "%SHOT_FRAMES%" %SHOT_EXTRA%
goto :eof

REM Refresh Godot's import and class_name cache before playing. Merged task
REM branches add new class_name scripts that a stale cache cannot see, which
REM shows up as "Could not find type ..." parse errors. Takes a few seconds.
:import_quiet
echo Importing...
"%GODOT_CONSOLE%" --headless --path "%CD%" --import >nul 2>&1
goto :eof
