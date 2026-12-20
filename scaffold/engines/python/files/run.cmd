@echo off
REM {{GAME_NAME}} launcher (batch, so PowerShell execution policy does not apply).
REM   run.cmd [args]               play the game (py -3 -m game)
REM   run.cmd test [name ...]      run every tests\test_*.py through
REM                                tools\test_runner.py, each file in its own
REM                                process with a timeout. Exit code is non-zero
REM                                if anything failed.
REM   run.cmd playtest [args]      headless playtest harness (tools\playtest\playtest.py).
REM                                Not built yet in a new game: see docs\playtest_hooks.md.
REM                                Until it is, the exit code is 2.
REM
REM Needs Python 3 and nothing else. Python is started through the py launcher
REM (py -3), which python.org's installer adds. On a computer with no launcher,
REM set STUDIO_PYTHON to the full path of the python.exe to use. A bare
REM "python" from PATH is never used, because it can be another program's own.
setlocal
REM The game's folder, read now. The "shift" below also moves the name this
REM file was started by, and after it the folder can no longer be read.
set "HERE=%~dp0"
set "RC=1"
set "PY=py -3"
if defined STUDIO_PYTHON set PY="%STUDIO_PYTHON%"
%PY% -c "import sys" >nul 2>&1 || goto no_python
set "CMD=%~1"
REM Everything after the first argument, however many there are.
set "REST="
:rest
shift
if "%~1"=="" goto run
set "REST=%REST% %1"
goto rest

:run
pushd "%HERE%"
if "%CMD%"=="test" goto test
if "%CMD%"=="playtest" goto playtest
if "%CMD%"=="" goto play
%PY% -m game "%CMD%"%REST%
goto done

:play
%PY% -m game
goto done

:test
%PY% "%HERE%tools\test_runner.py"%REST%
goto done

:playtest
if not exist "%HERE%tools\playtest\playtest.py" goto no_playtest
%PY% "%HERE%tools\playtest\playtest.py"%REST%
goto done

:no_playtest
echo The playtest harness is not built yet. See docs\playtest_hooks.md.
popd
endlocal & exit /b 2

:no_python
if defined STUDIO_PYTHON goto bad_python
echo Python 3 was not found. Install it from python.org and open a new terminal, or set STUDIO_PYTHON to a python.exe.
endlocal & exit /b 1

:bad_python
echo Python 3 was not found at "%STUDIO_PYTHON%" - check STUDIO_PYTHON.
endlocal & exit /b 1

:done
set "RC=%ERRORLEVEL%"
popd
endlocal & exit /b %RC%
