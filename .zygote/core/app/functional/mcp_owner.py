"""The owner of an MCP bridge (Z 2.20.25.64): what is the same for the Zygote window that owns a bridge and for the MCP Portal (its own program): the tool list, the tokens (one per project), the check of a call
(project name + its token), and the routing of the call to the window of that project. ONE code path for both (Luis: build shared classes for like things).

What differs is only the call for the owner's OWN project (a window answers it from its own workbench; the portal has no project of its own, so every call goes to an attached window) and where `note` says what
happened (the Zygote log; the portal's log window). Plain Python, no Qt, no files, no timers: the state lives in memory and goes with the bridge."""
import json
from pathlib import Path

from functional import core
from functional.mcp_router import McpRouter, RouterError
from functional.mcp_server import McpToolError

WAIT_SECONDS = 20                                              # how long the owner waits for the window that answers (a dialog may be open)
TOOLS_FILE = Path(__file__).resolve().parents[1] / 'data' / 'mcp_tools.json'
TOKEN_WORDS = 'The token Zygote typed into the chat for this project, exactly as sent. It stays the same for the whole session (pressing the MCP button again gives the same one) and is used together with the project name.'
PROJECT_WORDS = 'The project name Zygote typed into the chat together with the token. The name decides which Zygote window answers.'


class RoutingOwner:
    """The owner the server talks to (on the server's thread). A call carries the project name and its token; the NAME decides which window answers (functional/mcp_router.py)."""
    session = None                                             # mcp_session.McpSession: the tokens
    router = None                                              # mcp_router.McpRouter: which window holds which project name
    definitions = ()

    def setup_routing(self, session, owner_project):
        """The tokens, the router (owner_project = the project of the window that owns the bridge, None for the portal) and the tool list."""
        self.session = session
        self.router = McpRouter(owner_project)
        self.definitions = self.read_definitions()

    @staticmethod
    def read_definitions():
        """The tools of data/mcp_tools.json, each with the `project` and `token` arguments every call needs added to its input (Z 2.19.126.62)."""
        try:
            tools = json.loads(TOOLS_FILE.read_text(encoding='utf-8'))['tools']
        except (OSError, ValueError, KeyError) as error:
            raise core.ZygoteError(f'The MCP tool list cannot be read ({TOOLS_FILE}): {error}') from error
        for one in tools:
            schema = one['inputSchema']
            schema.setdefault('properties', {})['token'] = {'type': 'string', 'description': TOKEN_WORDS}
            schema['properties']['project'] = {'type': 'string', 'description': PROJECT_WORDS}
            schema['required'] = list(schema.get('required', [])) + ['project', 'token']
        return tools

    def version(self):
        return core.installed_version()

    def state_words(self):
        """Z 2.20.25.65 (Luis): what the bridge says about itself in every refusal. Only the MCP Portal knows its own link (tunnel and contact), so only it says anything here."""
        return ''

    def contacted(self):
        """A request came through the tunnel (the chat reached this server). The portal keeps it as its CONNECTED state."""

    def tools(self):
        return self.definitions

    def token_for(self, project):
        """The token of a project (asked on this computer only): made once, the same every time after."""
        return self.session.token_for(project)

    def call(self, name, arguments):
        if not any(one['name'] == name for one in self.definitions):
            raise McpToolError(f'Zygote has no tool "{name}". Tools: {", ".join(one["name"] for one in self.definitions)}.')
        arguments = dict(arguments or {})
        token, project = arguments.pop('token', None), arguments.pop('project', None)
        if not self.session.accept(project, token):             # nothing runs: the name and its token are the pair (Z 2.19.126.77)
            reason = self.session.why_refused(project, token)
            self.note(f'MCP: a call to {name} was REFUSED: {reason}.')
            names = ', '.join(one['name'] for one in self.definitions)
            raise McpToolError(f'Refused: {reason}. {self.state_words()}Commands, once the token is right: {names}. Do not guess another token. Ask the user to press the green MCP button in the Zygote window of the project: it types the project name and the current token into the chat.')
        try:
            remote = self.router.target(project)
        except RouterError as error:
            raise McpToolError(str(error)) from error
        if remote is None:                                      # the owner's own project
            return self.call_here(name, arguments)
        text, failed = self.routed(remote, name, arguments)     # the project is held by another Zygote window: it answers from its own workbench and tools
        if failed:
            raise McpToolError(text)
        return text

    def call_here(self, name, arguments):
        raise McpToolError('This bridge has no window of its own to answer: ask for a project that is attached.')

    def routed(self, remote, name, arguments):
        """The call goes to the attached window of the project; its words (or its refusal) come back. Returns (text, failed); call() raises a failure."""
        self.note_routed(remote, name, arguments)
        try:
            text, failed = self.router.send(remote, name, arguments, WAIT_SECONDS)
        except RouterError as error:
            text, failed = str(error), True
        return text, failed

    def note_routed(self, remote, name, arguments):
        """What is said when a call is sent to its window (the portal says it as a line of its traffic log)."""
        self.note(f'MCP: {name} routed to the window of project {remote.project} (its name was in the call).')

    def window_answered(self, window_id, call_id, text, failed):
        return self.router.answer(window_id, call_id, text, failed)

    def note(self, text):
        raise NotImplementedError
