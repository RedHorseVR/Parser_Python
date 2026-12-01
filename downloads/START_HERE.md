# START_HERE — Zygote (Zide)

© 2026 Luis R. Lopez (RedHorseVR). All rights reserved.

Read this file first, then follow DOCTRINE.md. This file keeps one name and is updated in place on every build.

## NEXT PINS (top 1-3 from TODO.md, in Luis's order)
1. (copy pin 1 from TODO.md)
2. (copy pin 2 from TODO.md)
3. (copy pin 3 from TODO.md)

## DESIGN DISCUSSION
Flag: NONE
Area / notes: (fill in only when Luis calls a design discussion)

## Build
- Version: see VERSION.txt. The ZIP is named exactly as VERSION.txt plus .zip, dots kept.
- Update COMMIT.bat on every version bump (version and release notes).
- Patch bump (x.y.Z) for small changes and UI tweaks. Minor bump (x.Y.0) only for a substantial feature batch.
- Warn explicitly if any files must be REMOVED from the working folder.

## Memory files to read for this project
- areas/mcp-bridge.md (MCP Bridge, mic button)
- areas/zygote-assets-and-chat-bar-nov29.md (assets folders, chat bar)
- areas/zygote-chatbot-window.md (Chatbot window)
- areas/zygote-deploy-design.md (Deploy, installable ZIP/EXE)
- areas/zygote-install-design.md (setup script, version picker)
- areas/zygote-zide-and-tree-nov20.md (Zide, work tree)
- areas/zygote-file-view-and-ai-plan.md (file view, AI panel)
- areas/zygote-debugger-and-language-bundles.md (debug toolbar, bundles)
- areas/zygote-undo-history.md (Revert history)
- areas/zygote-portability.md (relative paths)
- areas/vflow.md and topics/vflow-diagnostics.md (VFlow; which logs to ask for)
- areas/project-egg.md (egg and zygote skeleton)

## Doctrine in brief (DOCTRINE.md is the full text)
- Never change, move or restyle the UI without asking. Never cut an existing feature unless Luis complains.
- Never generate code from code. Pipeline outputs are .json only.
- Never define a function inside a function. Use a class or a utility module.
- Launchers (.bat) stay dumb: run the program, stop on error. No implicit defaults at startup.
- Marker files are illegal. Nothing happens because a file exists.
- Subprocesses must be proposed and authorized before the code is built.
- Processes start and stop only from an explicit UI action. Servers stop themselves after an idle period.
- Best timer is no timer. Find the root cause before any fix. Patches only to unblock a test.
- No platform-specific code. Ask first.
- No stale data. Re-read from the one source of truth before save or output.
- Fail loud. No silent fallbacks.
- Stable file names. Dates live inside the data, never in the name or the file mtime.
- Flag any exception to the doctrine, with the reason, before approval.

## Every build reply
1. NUMBERED list (under 10) of gaps Claude could not test.
2. NUMBERED list of tests, fewest words each, each starting with WHERE to look in caps.
3. The pre-deploy regression-test list. Each fixed bug gets a regression test.
- Run the entry points and the tests before packaging. Say what could not be run in the sandbox.
