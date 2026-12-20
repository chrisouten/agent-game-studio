@echo off
rem Opens the designer's inbox: one page with the questions from every game made from this kit.
rem Starts the small local server if it is not already running (no window).
where pyw >nul 2>nul
if %errorlevel%==0 (
  start "" pyw -3 "%~dp0inbox\inbox_server.py" --open
) else (
  start "Studio inbox" /min py -3 "%~dp0inbox\inbox_server.py" --open
)
