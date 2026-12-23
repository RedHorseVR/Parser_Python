"""The MCP bridge of a Zygote window (Z 2.19.126.61): what a chatbot may do through the bridge, and how the server's request reaches the window.

The server (functional/mcp_server.py) answers on its own thread; Zygote's window may only be touched from its own thread. So a request becomes a Job: the server thread puts it on the window's thread
(a queued signal) and waits for its words; the window's thread runs it and finishes it. A tool that needs a folder to be read first (selecting a file whose folder is not listed yet) leaves
its job waiting; the folder's own "loaded" signal finishes it (no timer, no polling). A job the server gave up waiting for is dropped.

Every tool is the same path a button would take: Run presses the Run button; execute_command runs a tool of the commands folder through the Tools menu's own method; the workbench tools use the
tree and the folder views. Only a tool of the project's commands folder whose file says "mcp": true can be run; a file given to it must be inside the workbench and not one of Zygote's own."""
import datetime
import json
import threading
from functools import partial
from pathlib import Path

from PySide6.QtCore import QObject, Qt, Signal

from functional import core
from functional.mcp_owner import RoutingOwner, WAIT_SECONDS
from functional.mcp_server import McpToolError

LIST_LIMIT = 300                                               # most names workbench_list returns


class Job:
    """One tool call on its way to the window's thread."""

    def __init__(self, name, arguments):
        self.name, self.arguments = name, arguments
        self.done = threading.Event()
        self.text = ''
        self.failed = False
        self.abandoned = False
        self.wanted = None                                     # a file this job waits to select, once its folder is listed

    def finish(self, text, failed=False):
        self.text, self.failed = text, failed
        self.done.set()


class BridgeTools:
    """The tools, on the window's thread. A tool is the method of the same name as in data/mcp_tools.json; it returns its words or raises McpToolError."""

    def __init__(self, window, bridge):
        self.window, self.bridge = window, bridge
        self.written = []                                      # the temp files this session wrote (removed when MCP goes off)
        self.downloading = []                                  # download_file jobs that wait for their file (finished when it arrives, or when the bridge goes)

    def project(self):
        if self.window.project is None:
            raise McpToolError('No project is open in this Zygote window.')
        return self.window.project

    def inside(self, text, what):
        """A path the chatbot wrote, as an absolute path inside the workbench. '' is the top. Zygote's own folders and anything outside are refused."""
        path, rel = self.resolved(text, what)
        if rel and not core.is_working(core.clean_path(self.project()), path):
            raise McpToolError(f'{what}: "{text}" is one of Zygote\'s own items (.git, .zygote, zip, the launcher ...), not part of the workbench.')
        return path

    def seen(self, text, what):
        """Z 2.19.126.69: the path of something the chatbot may LOOK at: the workbench, and also the downloads folder and what is in it (read only: nothing here is ever written or run).
        Every other one of Zygote's own items is still refused."""
        path, rel = self.resolved(text, what)
        if rel.split('/')[0].lower() == core.DOWNLOADS_NAME:
            return path
        return self.inside(text, what)

    def resolved(self, text, what):
        """(absolute path, path relative to the workbench) of what the chatbot named. A spoken name works: case, spaces and underscores do not matter ('open Zygote runtime' finds Zygote_runtime); a bare name
        is looked for in the folder shown first, then its parent, then the top. Outside the workbench is refused."""
        project = core.clean_path(self.project())
        rel = str(text or '').replace('\\', '/').strip('/')
        if '..' in rel.split('/'):
            raise McpToolError(f'{what}: "{text}" is outside the workbench.')
        path = self.named(project, rel)
        self.window.say(f'MCP path ({what}): asked "{text}"; this window is project "{Path(project).name}" (focus: {self.window.isActiveWindow()}); the bridge was started by "{self.bridge.started_by.get("project")}"; tried {path}; exists: {path.exists()}')       # Z 2.19.126.74: one log line per path, to debug a call that resolves against the wrong window's workbench
        made = core.project_relative(project, path)
        if made is None:
            raise McpToolError(f'{what}: "{text}" is outside the workbench.')
        return path, made if rel else ''

    def named(self, project, rel):
        if not rel:
            return project
        parts = rel.split('/')
        starts = [project]
        shown = self.window.shown_folder() if len(parts) == 1 else None
        if shown:
            folder = Path(shown)
            starts = [one for one in (folder, folder.parent, project) if core.project_relative(project, one) is not None]
        for start in starts:
            found = self.walk(start, parts)
            if found is not None:
                return found
        return Path(project / rel)

    def walk(self, start, parts):
        here = Path(start)
        for part in parts:
            if not here.is_dir():
                return None
            if (here / part).exists():
                here = here / part
                continue
            same = [one for one in here.iterdir() if core.spoken_key(one.name) == core.spoken_key(part)]
            if len(same) != 1:
                return None
            here = same[0]
        return here

    def listed(self, entry):
        """An entry of a folder the chatbot looks at: the person's own items, and what is inside downloads."""
        project = core.clean_path(self.project())
        rel = core.project_relative(project, entry) or ''
        return core.is_working(project, entry) or rel.split('/')[0].lower() == core.DOWNLOADS_NAME

    def relative(self, path):
        return core.project_relative(core.clean_path(self.project()), path) or ''

    def run_project(self, arguments, job):
        button = self.window.run_button
        if not button.isEnabled():
            raise McpToolError('Run is not available now (the Run button is off).')
        self.window.say('MCP: Run')
        self.window.message_strip.show_message('Running (asked through the MCP bridge)')
        button.click()
        running = self.window.console_view().is_running()
        where = f'the Zygote window of project {self.bridge.started_by["project"]}'
        return f'Run pressed in {where}: the program was started in its Console tab (whether it printed anything is for the Console tab to show).' if running else f'Run pressed in {where}: nothing is running in its Console now (see the Zygote log; Zygote may be asking something).'

    def show_tab(self, arguments, job):
        """Z 2.19.126.78: show one tab of the bottom row (Zygote log, Project log, Console, a shell) by its spoken name."""
        wanted = core.spoken_key(arguments.get('name', ''))
        tabs = self.window.bottom_tabs
        names = [tabs.tabText(i) for i in range(tabs.count()) if tabs.tabText(i)]
        for i in range(tabs.count()):
            if tabs.tabText(i) and core.spoken_key(tabs.tabText(i)) == wanted:
                tabs.setCurrentIndex(i)
                self.window.say(f'MCP: showing the tab {tabs.tabText(i)}')
                return f'Showing the tab {tabs.tabText(i)}.'
        raise McpToolError(f'There is no tab "{arguments.get("name", "")}". Tabs: {", ".join(names)}.')

    def read_console(self, arguments, job):
        """Z 2.19.126.78: the last lines of the Console tab and whether its program still runs (read only)."""
        view = self.window.console_view()
        lines = [one.rstrip() for one in view.screen_text().splitlines()]
        count = max(1, min(int(arguments.get('lines') or 30), 200))
        tail = '\n'.join(lines[-count:]).strip()
        return f'{"Still running." if view.is_running() else "Not running (ended; the exit code is in the Zygote log when it is known)."}\n{tail or "(the Console shows nothing)"}'

    def press(self, button, words):
        if button is None or not button.isEnabled():
            raise McpToolError(f'{words} is not available now (its button is off or not there).')
        self.window.say(f'MCP: {words}')
        button.click()

    def press_commit(self, arguments, job):
        action = self.window.commit_action
        if not action.isEnabled():
            raise McpToolError('Commit is not available now (see its tooltip in the Git menu).')
        self.window.say('MCP: Commit')
        action.trigger()
        return 'Commit pressed: it runs the way the Git menu runs it (the Zygote log shows how it goes).'

    def press_git_push(self, arguments, job):
        from PySide6.QtWidgets import QMessageBox
        if QMessageBox.question(self.window, 'Push', 'The chatbot asks to push the commits to the remote (Git > Push). Allow?') != QMessageBox.Yes:
            return 'The person said no in the window: nothing was pushed.'
        action = self.window.push_action
        if not action.isEnabled():
            raise McpToolError('Push is not available now.')
        self.window.say('MCP: Git push (the person said yes)')
        action.trigger()
        return 'Pushed as Git > Push does (the Zygote log shows how it went).'

    def press_deploy(self, arguments, job):
        from PySide6.QtWidgets import QMessageBox
        if QMessageBox.question(self.window, 'Deploy', 'The chatbot asks to open Deploy. Allow?') != QMessageBox.Yes:
            return 'The person said no in the window: Deploy was not opened.'
        self.press(self.window.deploy_button, 'Deploy')
        return 'Deploy pressed: its window is open for the person.'

    def press_pull_zip(self, arguments, job):
        panel = self.window.chatbot_panel
        self.press(None if panel is None else panel.get_button, 'Pull ZIP')
        return 'Pull ZIP pressed.'

    def press_push_zip(self, arguments, job):
        panel = self.window.chatbot_panel
        self.press(None if panel is None else panel.send_button, 'Push ZIP')
        return 'Push ZIP pressed.'

    READ_BYTES = 60000                                         # Z 2.19.126.79: read_file never returns more than this (a bigger file is read in parts)
    SEND_BYTES = 20 * 1024 * 1024                              # send_file_to_chat refuses a bigger file, with a plain message

    def workbench_file(self, arguments, what):
        path = self.inside(arguments.get('path', ''), what)
        if not path.is_file():
            raise McpToolError(f'{what}: "{arguments.get("path", "")}" is not a file of the workbench.')
        return path

    def read_file(self, arguments, job):
        """Z 2.19.126.79: the live text of one workbench file, in parts (start line, line count); says its size and line total. A file that is not text is refused."""
        path = self.workbench_file(arguments, 'read_file')
        size = path.stat().st_size
        try:
            lines = path.read_text(encoding='utf-8').splitlines()
        except UnicodeDecodeError as error:
            raise McpToolError(f'read_file: {path.name} is not a text file ({size} bytes). Use send_file_to_chat to give it to the chat.') from error
        start = max(1, int(arguments.get('start') or 1))
        count = int(arguments.get('lines') or len(lines))
        chosen, used = [], 0
        for number in range(start, min(len(lines), start + count - 1) + 1):
            line = lines[number - 1]
            if used + len(line) + 1 > self.READ_BYTES:
                break
            chosen.append(line)
            used += len(line) + 1
        last = start + len(chosen) - 1
        more = f' More: call again with start {last + 1}.' if last < len(lines) else ''
        return f'{self.relative(path)}: {size} bytes, {len(lines)} lines. Lines {start} to {last}.{more}\n' + '\n'.join(chosen)

    def send_file_to_chat(self, arguments, job):
        """Z 2.19.126.79: the file goes into the chat through the one attach path the Send log and the handoff use (attach_file), with one short line and Enter. The file itself is kept."""
        path = self.workbench_file(arguments, 'send_file_to_chat')
        size = path.stat().st_size
        if size > self.SEND_BYTES:
            raise McpToolError(f'send_file_to_chat: {path.name} is {size} bytes; the limit is {self.SEND_BYTES} bytes.')
        panel = self.window.chatbot_panel
        if panel is None:
            raise McpToolError('send_file_to_chat: the Chatbot tab is not open in this Zygote window. Ask the person to open it.')
        self.window.say(f'MCP: sending {self.relative(path)} to the chat')
        panel.attach_file(path, f'File sent from Zygote: {path.name}', True)
        return f'Sending {self.relative(path)} ({size} bytes) to the chat: it arrives as an attached file with one short line, sent by Zygote.'

    def workbench_list(self, arguments, job):
        folder = self.seen(arguments.get('path', ''), 'workbench_list')
        if not folder.is_dir():
            raise McpToolError(f'workbench_list: "{arguments.get("path", "")}" is not a folder.')
        names = []
        for entry in sorted(folder.iterdir(), key=lambda one: (not one.is_dir(), one.name.lower())):
            if self.listed(entry):
                names.append(entry.name + ('/' if entry.is_dir() else ''))
        shown = names[:LIST_LIMIT]
        more = f'\n... and {len(names) - LIST_LIMIT} more' if len(names) > LIST_LIMIT else ''
        return f'{self.relative(folder) or "(workbench top)"}: {len(names)} items\n' + '\n'.join(shown) + more

    def workbench_expand(self, arguments, job):
        return self.set_open(arguments, True)

    def workbench_collapse(self, arguments, job):
        return self.set_open(arguments, False)

    def set_open(self, arguments, opened):
        folder = self.seen(arguments.get('path', ''), 'workbench tree')
        if not folder.is_dir():
            raise McpToolError(f'workbench tree: "{arguments.get("path", "")}" is not a folder.')
        if not self.window.set_tree_folder_open(folder, opened):
            raise McpToolError(f'workbench tree: the tree does not show "{arguments.get("path", "")}".')
        self.window.say(f'MCP: {"expanded" if opened else "collapsed"} {self.relative(folder) or "the top"} in the tree')
        return f'{"Expanded" if opened else "Collapsed"} {self.relative(folder) or "the top"} in the workbench tree.'

    def workbench_select(self, arguments, job):
        path = self.seen(arguments.get('path', ''), 'workbench_select')
        if path.is_dir():
            self.window.open_inside(path)
            self.window.say(f'MCP: selected folder {self.relative(path) or "the top"}')
            return f'Selected the folder {self.relative(path) or "(workbench top)"} in the tree; its files are shown.'
        if not path.is_file():
            raise McpToolError(f'workbench_select: "{arguments.get("path", "")}" is not a file or a folder of the workbench.')
        self.window.browse(path.parent)
        if self.window.select_in_views(path) is not None:
            return self.selected_text(path)
        job.wanted = path                                      # its folder is not listed yet: the folder's loaded signal finishes this job
        self.bridge.waiting.append(job)
        self.window.icon_model.reload(str(path.parent))
        return None

    def selected_text(self, path):
        self.window.say(f'MCP: selected {self.relative(path)}')
        return f'Selected the file {self.relative(path)} (shown in {self.relative(path.parent) or "the workbench top"}).'

    def workbench_selected(self, arguments, job):
        file = self.window.selected_file()
        folder = self.window.shown_folder()
        shown = self.relative(Path(folder)) or '(workbench top)' if folder else '(none)'
        return f'Selected file: {self.relative(Path(file)) if file else "(none)"}\nFolder shown: {shown}'

    def write_temp_file(self, arguments, job):
        """The one place the bridge writes: a file the chatbot made goes into temp, or into downloads when its name starts with downloads/ (Z 2.20.25.63, Luis). A name that is already there is REWRITTEN in place
        (never a name_2 copy); in downloads the old file first goes to the trash. Only what is written in temp is removed when MCP goes off; downloads is the person's and stays."""
        try:
            written, replaced = core.write_work_file(self.project(), arguments.get('name', ''), arguments.get('content', ''), replace=True)
        except core.ZygoteError as error:
            raise McpToolError(str(error)) from error
        in_temp = core.under(written, core.temp_rel(core.clean_path(self.project())))
        if in_temp and written not in self.written:
            self.written.append(written)
        self.window.say(f'MCP: a chatbot file was {"rewritten" if replaced else "written"}: {written}')
        if in_temp:
            return f'{"Rewritten" if replaced else "Written"} {written}. Run a tool on it with execute_command (file: "{written}"). It is removed when MCP goes off.'
        return f'{"Rewritten" if replaced else "Written"} {written}.' + (' The old file is in the trash.' if replaced else '') + ' It stays in downloads when MCP goes off.'

    def delete_temp_file(self, arguments, job):
        """Z 2.20.25.60 (Luis): the one delete of the bridge: one FILE of the temp folder, only after the person presses Yes in a question that names it. It goes to Zygote's trash (it can be put back).
        Nothing outside temp, no folder, no command and no project file can be named: the same gate as a run, with the temp boundary."""
        project = self.project()
        try:
            path = core.check_inside_boundary(project, 'temp', arguments.get('name', ''))
        except core.ZygoteError as error:
            self.window.say(f'MCP: delete refused on {arguments.get("name", "")}: {error}')
            raise McpToolError(str(error)) from error
        from PySide6.QtWidgets import QMessageBox
        if QMessageBox.question(self.window, 'Delete', f'The chatbot asks to delete the temp file {path.name}. It goes to the trash. Delete?') != QMessageBox.Yes:
            self.window.say(f'MCP: delete of {path.name} was declined by the person.')
            raise McpToolError(f'The person pressed No: {path.name} was not deleted.')
        try:
            core.trash_path(core.clean_path(project), path)
        except core.ZygoteError as error:
            raise McpToolError(str(error)) from error
        self.window.say(f'MCP: temp file deleted (to the trash): {path.name}')
        return f'Deleted {path.name} (it is in the trash).'

    def download_file(self, arguments, job):
        """Z 2.19.126.71: the file the chatbot made in its chat is downloaded THROUGH THE CHAT PAGE of this window (the page is signed in; nothing travels through the connector) into the chat's own
        downloads folder, and a copy goes to temp. The page's finder takes the card whose title or file name is `name`. The job waits for the download's own messages (no timer)."""
        name = str(arguments.get('name', '')).strip()
        if not name:
            raise McpToolError('download_file needs the name of the file you made in the chat (as the chat shows it).')
        panel = self.window.mcp_chat_panel()
        if panel is None:
            raise McpToolError('The chat page is not open in this Zygote window: ask the person to open the Chatbot tab.')
        self.downloading.append(job)
        panel.fetch_file(name, partial(self.downloaded, job))
        return None

    def downloaded(self, job, text, failed, copy=''):
        """The chat page's answer for a download_file job (the file arrived, or why it did not). The copy made in temp is removed when MCP goes off, as every temp file of this session."""
        if copy:
            self.written.append(copy)
        if job in self.downloading:
            self.downloading.remove(job)
        if not job.abandoned:
            job.finish(text, failed)

    def clear_temp(self):
        """MCP went off (a button press): the files this session wrote are removed, and the temp folder when it is then empty. Files of other origin are never touched."""
        project = core.clean_path(self.project())
        temp = project / core.temp_rel(project)
        for rel in self.written:
            try:
                path = project / rel
                path.unlink()
                for folder in path.parents:                                  # a subfolder this session made goes when it is empty (never one with other files)
                    if folder == temp or temp not in folder.parents:
                        break
                    folder.rmdir()
            except OSError:
                pass
        self.written = []
        try:
            (project / core.temp_rel(project)).rmdir()
        except OSError:
            pass

    def list_commands(self, arguments, job):
        lines = []
        for file_name, tool, problem in core.all_commands(self.project()):      # Z 2.19.126.77: the Zygote commands too, read fresh on every call
            if tool is None:
                lines.append(f'{file_name}: cannot be read ({problem})')
            elif tool['mcp'] and tool['use']:
                takes = 'takes a file (optional)' if tool['input'] == 'file' and tool['optional'] else ('takes a file' if tool['input'] == 'file' else 'takes no file')
                where = ', '.join(tool['boundary'])
                lines.append(f'{tool["name"]}: {takes}{"; a file may be named, inside: " + where if tool["boundary"] else "; runs on the selected file only" if tool["input"] == "file" else ""}{"; flags allowed: " + " ".join(tool["mcp_flags"]) if tool["mcp_flags"] else ""}')      # Z 2.20.25.69 (Luis): the send-file and chatbot-file ticks are gone; the boundaries are the one gate
        return '\n'.join(lines) or 'No command allows the bridge (a command file says "mcp": true to allow it).'

    def execute_command(self, arguments, job):
        project = self.project()
        try:
            tool = core.find_folder_tool(project, arguments.get('name', ''))
        except core.ZygoteError as error:
            raise McpToolError(str(error)) from error
        if not tool['use']:
            raise McpToolError(f'The command "{tool["name"]}" is switched off (its Use tick is off in Command settings).')
        if not tool['mcp']:
            raise McpToolError(f'The command "{tool["name"]}" is not allowed for the bridge (its file says "mcp": false).')
        if arguments.get('file'):
            try:
                checked = core.check_inside_boundary(project, tool['boundary'], arguments['file'])      # Z 2.20.25.56 (Luis): the one gate: no "..", the real path inside the command's boundary (Z 2.20.25.60: it says which spelling it took)
            except core.ZygoteError as error:
                self.window.say(f'MCP: refused {tool["name"]} on {arguments["file"]}: {error}')
                raise McpToolError(str(error)) from error
            wanted = self.inside(checked.relative_to(core.clean_path(project).resolve()).as_posix(), 'execute_command')      # Z 2.20.25.60: the path the gate took, from the project top, never looked for in the shown folder
            if not wanted.is_file():
                raise McpToolError(f'execute_command: "{arguments["file"]}" is not a file of the workbench.')
            file = str(wanted)
        else:
            file = self.window.selected_file() if tool['input'] == 'file' else ''
            if tool['input'] == 'file' and not file and not tool['optional']:
                self.window.say(f'MCP: refused {tool["name"]}: the command works on a file and none was given or selected.')
                raise McpToolError(f'Refused by the selection rule: the command "{tool["name"]}" works on a file. None was named (file) and the workbench has no file selected (workbench_selected shows what is). Give file: "app_tree/temp/<name>".')
            if file:
                try:
                    core.check_inside_boundary(project, tool['boundary'], file)                  # the selected file is a path too: the same gate
                except core.ZygoteError as error:
                    self.window.say(f'MCP: refused {tool["name"]} on the selected file: {error}')
                    raise McpToolError(str(error)) from error
        flags = list(arguments.get('flags') or [])
        for one in flags:
            if one not in tool['mcp_flags']:
                raise McpToolError(f'The command "{tool["name"]}" does not allow the flag "{one}". Flags it allows: {" ".join(tool["mcp_flags"]) or "none"}.')
        if flags:
            tool = dict(tool, command=tool['command'] + ' ' + ' '.join(flags))
        self.window.say(f'MCP: executing command {tool["name"]}{" on " + self.relative(Path(file)) if file else ""}')
        started = self.window.run_command_tool(tool, file)
        if not started:
            raise McpToolError(f'The command "{tool["name"]}" did not start (see the Zygote log).')
        copy = getattr(self.window, 'last_copy_sentence', '')               # Z 2.20.25.40 (Luis): the bridge says which copy it started, and its version
        return f'Executing {tool["name"]}{" on " + self.relative(Path(file)) if file else " (no file)"}: it runs in the Console tab.' + (f' {copy}' if copy else '')


class WindowSide(QObject):
    """The window's side of every job (Z 2.19.126.72: shared by the owner's bridge and by a window that is attached to another window's bridge, so both run a call by the same code)."""
    job_ready = Signal(object)
    noted = Signal(str)                                        # a line for the Zygote log from another thread (queued onto the window's thread)

    def __init__(self, window, project_name=''):
        super().__init__(window)
        self.window = window
        self.started_by = {'zygote': True, 'project': project_name, 'started': datetime.datetime.now().strftime('%Y-%m-%d %H:%M')}   # the payload of the port check (data, never the token)
        self.tools_run = BridgeTools(window, self)
        self.waiting = []                                      # jobs that wait for a folder to be listed
        self.job_ready.connect(self.execute, Qt.QueuedConnection)
        self.noted.connect(window.say, Qt.QueuedConnection)
        window.icon_model.directoryLoaded.connect(self.folder_loaded)

    def note(self, text):
        self.noted.emit(text)

    def execute(self, job):
        try:
            text = getattr(self.tools_run, job.name)(job.arguments, job)
        except McpToolError as error:
            job.finish(str(error), True)
            return
        except core.ZygoteError as error:
            self.window.say(f'MCP: {job.name} failed: {error}')
            job.finish(str(error), True)
            return
        except Exception as error:                              # the words are the point: said in the log and sent back, never swallowed
            self.window.say(f'ERROR: MCP {job.name}: {error}')
            job.finish(f'{job.name} failed inside Zygote: {error}', True)
            return
        if text is not None:
            job.finish(text)

    def folder_loaded(self, _folder):
        """A folder was listed: a job waiting to select a file in it is tried again."""
        for job in list(self.waiting):
            if job.abandoned:
                self.waiting.remove(job)
            elif self.window.select_in_views(job.wanted) is not None:
                self.waiting.remove(job)
                job.finish(self.tools_run.selected_text(job.wanted))

    def shut_down(self):
        """The bridge goes: every job still waiting is told so."""
        for job in self.waiting:
            job.finish('The Zygote bridge was turned off.', True)
        self.waiting = []
        for job in list(self.tools_run.downloading):
            job.finish('The Zygote bridge was turned off.', True)
        self.tools_run.downloading = []
        self.tools_run.clear_temp()


class ZygoteBridge(WindowSide, RoutingOwner):
    """The owner the server talks to (on the server's thread). Z 2.19.126.77: it routes a call by the project name it carries (functional/mcp_owner.py, shared with the MCP Portal)."""

    def __init__(self, window, session, project_name=''):
        super().__init__(window, project_name)
        self.setup_routing(session, project_name)              # the one-use token and the fingerprint (mcp_session.McpSession), the router, the tool list

    def payload(self):
        """The answer to a Zygote window's check of the port: who started this bridge and when. Never the token."""
        return dict(self.started_by)

    def call_here(self, name, arguments):
        """A call for the owner's own project: the window runs it on its own thread."""
        job = Job(name, arguments)
        self.job_ready.emit(job)
        if not job.done.wait(WAIT_SECONDS):
            job.abandoned = True
            raise McpToolError(f'Busy: Zygote did not answer in {WAIT_SECONDS} seconds (a question or a program may be waiting in the window). The request was dropped.')
        if job.failed:
            raise McpToolError(job.text)
        return job.text

    def shut_down(self):
        """The bridge goes: the attached windows are let go, then every job still waiting is told so."""
        self.router.close()
        super().shut_down()
