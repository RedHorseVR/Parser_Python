@echo off
rem @@NAME@@ - written by Zygote (Setup, every Save in Project settings, and every core update). Do not edit: the next write replaces it.
rem It starts the program with the project's own Python. If ANY word of the command line starts with -- it runs in this prompt (python); if none does it starts with no console (pythonw).
rem It runs in the folder the person typed it in (no cd): a bare file name on the command line is read from there. The project's own variables (its home folder among them) are set for THIS run only (setlocal), the same as a run inside Zygote.
rem Every start in the prompt, and every failure, first prints the banner (:banner): where it runs and what it uses.
rem The Python is app_tree\env\Scripts\python.exe, the requirements are app_tree\requirements.txt: with another Python, run @@ENTRY@@ from the project root.
setlocal
for %%I in ("%~dp0..\..\..") do set "ROOT=%%~fI"
set "PYTHON=%ROOT%\app_tree\env\Scripts\python.exe"
set "PYTHONW=%ROOT%\app_tree\env\Scripts\pythonw.exe"
set "REQUIREMENTS=%ROOT%\app_tree\requirements.txt"
set "ENTRY=%ROOT%\@@ENTRY@@"
@@VARIABLES@@
set "CONSOLE="
for %%A in (%*) do call :look "%%~A"
set "MISSING="
if not exist "%PYTHON%" set "MISSING=%PYTHON% - the project environment, run Setup in Zygote"
if not defined MISSING if not exist "%PYTHONW%" set "MISSING=%PYTHONW% - the project environment, run Setup in Zygote"
if not defined MISSING if not exist "%REQUIREMENTS%" set "MISSING=%REQUIREMENTS% - the requirements file"
if not defined MISSING if not exist "%ENTRY%" set "MISSING=%ENTRY% - the entry point"
if defined MISSING call :failed & exit /b 1
if defined CONSOLE call :banner
if defined CONSOLE "%PYTHON%" "%ENTRY%" %* & exit /b
start "" "%PYTHONW%" "%ENTRY%" %*
exit /b 0
:look
set "word=x%~1"
if "%word:~0,3%"=="x--" set "CONSOLE=1"
exit /b 0
:banner
echo ----------------------------------------
echo launcher      %~f0
echo working folder %CD%
echo root          %ROOT%
echo python        %PYTHON%
echo pythonw       %PYTHONW%
echo requirements  %REQUIREMENTS%
echo entry point   %ENTRY%
echo command line  %*
if defined CONSOLE echo mode          console, this prompt (python)
if not defined CONSOLE echo mode          no console (pythonw)
@@VARIABLE_ECHOES@@
echo ----------------------------------------
exit /b 0
:failed
call :banner
echo NOT STARTED. Missing: %MISSING%
pause
exit /b 1
