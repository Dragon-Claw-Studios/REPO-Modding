@echo off
setlocal EnableDelayedExpansion
cd /d "%~dp0"
title R.E.P.O. Rip Fixer

rem --- find Python 3 (the "py" launcher first, then "python"; --version rejects the Microsoft Store stub) ---
set "PY="
py -3 --version >nul 2>nul && set "PY=py -3"
if not defined PY python --version >nul 2>nul && set "PY=python"
if not defined PY (
    echo Python 3.8 or newer was not found.
    echo Install it from https://www.python.org/downloads/ and tick "Add python.exe to PATH", then run this again.
    pause
    exit /b 1
)
set "SCRIPT=%~dp0rip_fixer.py"

:menu
cls
echo ==========================================================
echo   R.E.P.O. Rip Fixer
echo ==========================================================
echo   Run after every rip of the game (Assets\REPO).
echo   Previews change nothing. Close Unity before applying.
echo.
echo   FIXES  (silent sounds, empty navmesh, dark TMP text)
echo     1  Preview fixes (dry run)
echo     2  Apply fixes
echo.
echo   KEEP YOUR MOD ASSETS LINKED ACROSS RE-RIPS
echo     3  Take a snapshot of the CURRENT rip (do this BEFORE re-ripping)
echo     4  Preview remap of your assets against a snapshot
echo     5  Apply remap
echo.
echo     6  Scan what your assets reference in Assets\REPO
echo     Q  Quit
echo.
choice /c 123456Q /n /m "  Choose: "
if errorlevel 7 goto :eof
if errorlevel 6 ( call :run scan & goto :menu )
if errorlevel 5 ( call :remap --apply & goto :menu )
if errorlevel 4 ( call :remap & goto :menu )
if errorlevel 3 ( call :snapshot & goto :menu )
if errorlevel 2 ( call :run fix --apply & goto :menu )
if errorlevel 1 ( call :run fix & goto :menu )
goto :menu

:run
echo.
%PY% "%SCRIPT%" %*
echo.
pause
exit /b

:snapshot
set "NAME="
echo.
set /p "NAME=Snapshot name, e.g. 2026-11 (Enter for a date-based default): "
if defined NAME ( call :run snapshot --name "!NAME!" ) else ( call :run snapshot )
exit /b

:remap
echo.
echo Snapshots available:
if exist "%~dp0snapshots\*.json.gz" ( dir /b "%~dp0snapshots\*.json.gz" ) else ( echo   ^(none - take one with option 3 before the next re-rip^) )
echo.
set "SNAP="
set /p "SNAP=Snapshot file name (as listed above): "
if not defined SNAP exit /b
if not exist "%~dp0snapshots\!SNAP!" (
    echo Not found: snapshots\!SNAP!
    pause
    exit /b
)
call :run remap --snapshot "%~dp0snapshots\!SNAP!" %*
exit /b
