"""One right-click menu class for ALL JSON files (Z 2.20.25.70, Luis, LINK PROJECT).

The first thing it does is read the JSON file for the element "right_click_menu" (core.json_menu_items): a list of {"label", "action"} items that are added to the menu of THAT file. A link file asks for Open
project; any other kind of JSON file may ask for its own items later with no change here (no list of file kinds anywhere). An item only NAMES an action Zygote already has (ACTIONS below); it never holds code or a
command line, and nothing happens because the file exists: an item runs only when it is pressed.
Actions are methods of JsonActions (a class, so each is a plain method). An action that Zygote does not have is shown greyed with the plain words, never hidden and never guessed."""
import functools
from pathlib import Path

from functional import core, env_vars


class JsonActions:
    """What an item may name. Each method gets the path of the JSON file and says what it did through the window."""

    def __init__(self, window):
        self.window = window

    def open_project(self, path):
        """Open the project a link file points to, in its own Zygote window (core.start_zygote_for_project). A missing folder is said, never replaced by another."""
        link = core.read_project_link(path, env_vars.values(self.window.project))
        if not link['found']:
            raise core.ZygoteError(f'The linked project {link["project"]} is not at {link["target"]} (the link says "{link["path"]}"). Nothing was opened.')
        core.start_zygote_for_project(link['target'])
        self.window.say(f'Opened {link["project"]} in its own window (from {Path(path).name}).')
        self.window.show_toast(f'Opening {link["project"]}', seconds=6)


class JsonMenu:
    """Adds the items a JSON file asks for to its right-click menu."""

    def __init__(self, window):
        self.window = window
        self.actions = JsonActions(window)

    def known(self, name):
        return callable(getattr(self.actions, name, None)) and not name.startswith('_')

    def add_items(self, menu, path):
        """Called for every file whose name ends in .json. Returns how many items were added."""
        items, problem = core.json_menu_items(path)
        if problem:
            self.window.say(f'JSON menu: {problem}')
        for one in items:
            action = menu.addAction(one['label'], functools.partial(self.window.guarded, functools.partial(self.run, one['action'], path)))
            if not self.known(one['action']):
                action.setEnabled(False)
                action.setToolTip(f'Zygote has no action called "{one["action"]}".')
        return len(items)

    def run(self, name, path):
        getattr(self.actions, name)(path)
