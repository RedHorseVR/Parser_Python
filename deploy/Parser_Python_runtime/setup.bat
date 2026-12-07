@echo off
py -3 "%~dp0program\deploy_setup.py" %*
if errorlevel 9009 echo Python 3 was not found on this computer. Install Python 3 first, then run this again.
if errorlevel 1 pause
