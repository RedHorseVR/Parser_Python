# This is the RUNTIME copy of the program
It is made to RUN the program, not to change it. To develop it, get the development copy (the project itself). Edits made here would drift away from the real project.

## First time on this computer
1. Run the setup file for your system, one time:
   - Windows: `setup.bat`
   - Linux: `setup.sh` (if it will not start, run `chmod +x setup.sh` once, or `sh setup.sh`)
   - Mac: `setup.command` (same `chmod +x` note)
2. Setup checks what this computer already has and builds only what is missing. It never installs Python: Python 3 must be on the computer already.
3. Start the program with its launcher inside the `program` folder, named for the program in capitals: `NAME.bat` (Windows), `NAME.sh` (Linux), `NAME.command` (Mac).

Setup then offers, with a tick for each: shortcuts (next to this folder, at the top of this folder, on the desktop) and the program's name on the PATH, so you can type the name and its arguments in any new console. It also lists what an earlier setup made, so you can remove it.

Until setup has run once, the start file says "Run setup first" and stops.

## Moved the folder, or a different computer?
If you move this folder, run setup again, because the shortcuts remember where it was. Run setup again. It looks at the system and the Python version. When they differ from the ones the environment was built for, it says so and asks before it removes the old environment and builds a new one. It removes only what setup itself built; it never touches the program files.

## If a package cannot be installed on this system
Setup stops and names the package, the system and the reason. It leaves nothing half-built. The log is `program/deploy_error.log`.

## Git
If this folder carries a `.git` copy, set up your own remote and branch before you push anything.
