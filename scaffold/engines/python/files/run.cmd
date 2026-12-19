@echo off
REM {{GAME_NAME}} launcher (batch, so PowerShell execution policy does not apply).
REM   run.cmd [args]               play the game (python -m game)
REM   run.cmd test [name ...]      run every tests\test_*.py through
REM                                tools\test_runner.py, each file in its own
REM                                process with a timeout. Exit code is non-zero
REM                                if anything failed.
REM   run.cmd playtest [args]      headless playtest harness (tools\playtest\playtest.py).
REM                                Not built yet in a new game: see docs\playtest_hooks.md.
REM
REM Needs Python 3 and nothing else. The py launcher is used when it works,
REM otherwise whatever "python" is on PATH.
setlocal
set "RC=1"
set "PY=py -3"
%PY% -c "import sys" >nul 2>&1 || set "PY=python"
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
pushd "%~dp0"
if "%CMD%"=="test" goto test
if "%CMD%"=="playtest" goto playtest
if "%CMD%"=="" goto play
%PY% -m game "%CMD%"%REST%
goto done

:play
%PY% -m game
goto done

:test
%PY% "%~dp0tools\test_runner.py"%REST%
goto done

:playtest
if not exist "%~dp0tools\playtest\playtest.py" goto no_playtest
%PY% "%~dp0tools\playtest\playtest.py"%REST%
goto done

:no_playtest
echo The playtest harness is not built yet. See docs\playtest_hooks.md.
popd
endlocal & exit /b 2

:no_python
echo Python 3 was not found. Install it from python.org, then open a new terminal.
endlocal & exit /b 1

:done
set "RC=%ERRORLEVEL%"
popd
endlocal & exit /b %RC%
