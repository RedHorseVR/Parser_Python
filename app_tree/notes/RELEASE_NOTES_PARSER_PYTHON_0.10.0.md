# PARSER_PYTHON_0.10.0 (2026-12-11)

The parser takes the harness of the stem cell (Parser_SCAD 0.0.19 and Stem_Parser_Harness 0.1.1). The Python language part (Black, the AST walk, detect, recover, the check) is not touched.

## Delete first
Nothing. (`LICENSE` was already deleted by you.)

## What changed
- `language.json` at the project root names the parser: name, VFlow key (`python.key`), extensions (`.py`, `.pyw`), entry. `Language.py` reads it; the footer key and the window titles come from it.
- Extension window: a file whose extension is not listed opens a window (Continue or Cancel). Cancel parses nothing, the last line is `CANCELLED: the extension was not accepted, nothing was parsed`, exit 1. With no screen a warning line is printed and the file is parsed.
- Combine flags: `--combine [types | all]`, `--no-combine [types]` (also `--nocombine`). A kind named after `--no-combine` is never boxed and ends the run; it wins over `--combine`. A bare `--no-combine` still turns the combine off. Unknown kind names are refused (exit 2).
- The project's own Python environment: the folder `app_tree/env`, built from `app_tree/requirements.txt` (`black==26.10.1`, beside the folder because Zygote never carries what is inside `app_tree/env`). When something is missing and `app_tree/env` does not exist, a window (screen) or the console (no screen) asks; one yes builds it (venv, then pip install -r), and the run goes on inside it. A missing requirements file stops the run before anything is built. The build box has a Copy button. The Black need now asks Python 3.10 or newer and says so plainly.
- The install window (InstallPanel) and the environment window now open whenever a screen exists, also from a console (the 0.5.0 rule "console first when a person can type" is gone, as in Parser_SCAD). With no screen the console question stays.
- The flow file footer carries the window position: half of the main screen, a random shift of up to 150 pixels so parsed files do not pile up (WindowPlace, from Parser_CPP 0.0.6). With no screen the standard size.
- `app_tree/dependencies.json`: Language and Requirements entries, Black pinned and Python 3.10.
- DOCTRINE.md Part 4 lists the exceptions this brings (flagged for your word).
- Tests: 217 (192 old, adjusted where the entry changed; 25 new: language file, extension window, combine breakers, the environment in the app tree with a stand-in window and a stand-in installer, the Copy button). No unit test downloads or installs anything.

## Not exercised
- A real first-run build on Windows; the windows were built under a virtual display but no button was pressed; VFlow reading the new `CANCELLED` line.
