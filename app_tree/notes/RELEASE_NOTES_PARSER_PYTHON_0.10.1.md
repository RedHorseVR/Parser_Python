# PARSER_PYTHON_0.10.1 (2026-12-12)

## Delete first
- `language.json` at the project root (it moved).
- Any `env` folder or `requirements.txt` at the root (0.10.0 already asked for this).

## What changed
- `language.json` now lives in `app_tree/language/PYTHON/language.json`, the one language folder of this parser, as Parser_SCAD 0.0.20 and Zygote's app-tree layout ask. `FOLDER` in `app/Language.py` names the folder; `app/Language.py` is the stem cell's, with the path changed.
- `app_tree/language/PYTHON/README.md` and `app_tree/user/README.md` (the project's own user folder, empty until a program writes there).
- `app_tree/dependencies.json`: the Language entry points at the new path.
- Tests: 219 (two new: the file lives in its language folder and not at the root; a missing language file stops loudly with its path).

## Not exercised
- Zygote's deploy reading the new Language path in `dependencies.json`.
