# The CLI

*`src/stilo/cli/`, the module `stilo.cli`: the `stilo` command. Its user
documentation is in the OnLabs.org user manual.*

| Module                  | Role                                              |
|-------------------------|---------------------------------------------------|
| `stilo/cli/__init__.py` | `main()`: builds the argument parser from `COMMANDS` and the commands of other packages (`plugin_commands`), and runs the chosen command. The `stilo` script and `python -m stilo` (`stilo/__main__.py`) both call it. The [public API](#the-public-api), `__all__` |
| `stilo/cli/commands.py` | The subcommands, as `Command` entries in `COMMANDS` |
| `stilo/cli/web.py`      | `WEB_DIST`, `run_server(app, host, port, open_url)` |
| `stilo/cli/package.py`  | Packages: `create_engine()` (the engine every command renders with, `~` resolved), `TEXL_LIB`, the text of a new `stilo.toml` |

## `Command`

```python
@dataclass
class Command:
    name: str
    help: str
    add_arguments: Callable   # (parser) -> None
    run: Callable             # (args) -> exit status
```

Describes one subcommand: its name, the help line that `stilo --help`
shows, a function that adds its arguments to an `argparse` parser, and a
function that runs it with the parsed arguments and returns the exit status.

## `COMMANDS`

```python
COMMANDS = [
    Command("init", "make a folder a Stilo package, with the Stilo library", init_arguments, init),
    Command("render", "render a Texl document", render_arguments, render),
    Command("serve", "serve a folder of Texl documents with the web app", serve_arguments, serve),
]
```

Lists Stilo's own subcommands, in the order `stilo --help` shows them. It
is the only place where Stilo's commands are defined; other packages add
theirs as [plugins](#commands-from-other-packages), listed after these.

### Add a command

Write the two functions and add an entry:

```python
def check_arguments(parser):
    parser.add_argument("file", type=Path, help="document to check")


def check(args) -> int:
    """Prints the cells of a document that render an undefined value."""
    ...
    return 0


COMMANDS = [
    ...,
    Command("check", "check a Texl document", check_arguments, check),
]
```

Print errors to standard error, prefixed with `stilo:`, and return 1. Add a
test in `tests/cli/` that calls `main([...])`, and state the new command
plainly in the commit message: the OnLabs.org user manual is updated from
it.

## `render`

```python
def render(args) -> int
```

Renders `args.file` with the engine of `create_engine()`, loading it by its
`file:` URI so that relative imports resolve from its folder and `~` from
its package home ([Packages](packages.md)), and writes the
rendering to standard output or to `args.output`. Returns 1 if the document
cannot be loaded (`pytexl.LoadError`; the message says why) or the output
cannot be written.

If the document returned undefined values, one line on standard error says how
many. The output stays as any Texl host renders it, and the exit status stays
0. Two options change that:

- `-d`, `--debug` numbers the values in the output (`[[Undefined #1]]`, the
  same value keeps its number) and explains each one on standard error.
- `--strict` returns 1 if there are any. The output is still written.

```text
#2 report.texl:9:33  cannot multiply an undefined value by the number `2`
     A chain of causes: <% (2 + "b") * 2 %>
                                     ^
     caused by report.texl:9:26: cannot add the number `2` and the text `"b"`
```

### `errors.py`

`src/stilo/cli/errors.py` finds and formats the errors. An error is an undefined
value a tag returned, directly or as an item of a tuple
([S7](../DECISIONS.md)):

| Function | Purpose |
|----------|---------|
| `find_errors(doc)` | The `DocumentError`s of a document: number, value and places. Values with the same `uri`, `pos` and `description` are one error with several places; a value with no `pos` is told apart by its tag. |
| `count_returned(errors)` | How many values were returned, repeats included. |
| `numbered_text(doc, errors)` | The text with each value as `[[Undefined #n]]`. |
| `format_report(doc, errors)` | The report above. |

The location comes from the value (`uri`, `pos`, `source`), so an error made in
an imported document points into that document, without loading it again. A
value with no `pos`, such as one from `undef.from`, points at the tag that
returned it. `cause` is walked with `is not None`, since an undefined value is
falsy in Python.

## `init`

```python
def init(args) -> int
```

Makes `args.folder` (default: the current folder, created if missing) a
package: writes `stilo.toml` (S46), with `name` (`--name`, default the
folder's name) and `stilo_version` (the installed package's version) in
`[package]`, and the library, `"onlabs/stilo" = "<version>"`, in `[references]`
(`library_id()`), and `index.texl`, the main document, with the name as its
title in a `rich` cell (`index()`), creates `references/`, and writes `TEXL_LIB` packed
there, `references/onlabs/stilo@<version>.texlz` (`library_file()`,
`library_archive()`, deterministic; S24, S51). An existing file is left as
it is. In a folder that is already a package (`complete_package`), it
leaves `stilo.toml` as it is, adds no `index.texl` (`--name` is ignored, with a note) but for
listing the library if it is not listed, installs the listed library if
it is Stilo's own (`is_bundled`) and missing (`add_library`), and says how to move off
an old `references/stilo.texlz` or `references/stilo/` if there is one;
with nothing to add it says so. It returns 0 in both cases, 1 only if a file
cannot be written or `stilo.toml` is not valid TOML. A `package.texl` left by
an older Stilo is not read; `init` says so.
The work is done by `make_package(folder, name)` in `package.py`, which
`stilo tutor` shares. See [Packages and the Stilo library](packages.md).

## `refs`

```python
def refs(args) -> int
```

`stilo refs [--package DIR] [--forge FORGE] [list|add|remove|install]`
(`refs.py`; S32, S51): the references of the package around `--package`
(default: the current folder). What each action does for the user is in
[Packages](packages.md#stilo-init-and-stilo-refs). The work is in `Package`:

- `installed(listed)` walks the listed references and their own through the
  files that are there (`Installed`: each file with its sources, what is
  missing, and the files Stilo 0.13 made).
- `install(refs, report, others, before)` walks them fetching what is missing
  or damaged, and writes only when everything is there; two different releases
  for one file are refused.
- `prune(before, report)` deletes the files that were used and no longer are,
  and those of Stilo 0.13 that no document imports by their path
  (`replaced`); nothing while a reference is missing.
- `reference_files()` gives the installed references, a reference's own
  included: what `stilo build` and `stilo release` leave out.

A `Wanted` is a reference with the forge it is fetched from and whether the
user's own package lists it; `references_of` gives those of a packed package,
from the forge it names, if on the web, else the one it came from. `fetch`
opens no `file://` listed by another's package. `onlabs/stilo` is the bundled
library (`is_bundled`). Problems in the list (`check_list`) are reported on
standard error. Returns 1 when a reference cannot be fetched, an id or
`stilo.toml` cannot be read, or the folder is in no package. The rule that
finds a reference by its name is `stilo.server.refs`
([Packages](packages.md#references-by-name)).

## `forge`, `release`, `login`

```python
def forge(args) -> int
def release(args) -> int
def login(args) -> int
```

In `release.py` (S37, S40, S49, S50), clients of a packages forge
([forge protocol](forge-protocol.md)) through `forge.py`: `open_forge(address)`
gives a `Forge` (a web server) or a `FolderForge` (a folder), with the same
`send_release`, `get_release` and `releases`. `choose_forge(given, home)` says
which one a package uses: `--forge`, `stilo.toml`, `$STILO_FORGE`, else an
error that says how to set one.

- `stilo forge [--package DIR] [show | set ADDRESS]` shows the forge in use
  and where it is set, or writes it in `stilo.toml` (`write_forge`, `tomlkit`:
  the rest stays). It refuses an address with credentials, a folder that does
  not exist, and one inside the package.
- `stilo release <owner>/<name>@<tag> [--package DIR] [--no-tag]` packs
  the package without its installed references (as `stilo build`)
  and sends it. In a git
  repository the package must have no uncommitted changes, and the
  commit is then tagged `<name>@<tag>` and the tag pushed to `origin`, if
  any; a tag that exists already stops it before sending. A release that
  exists on the forge (`409`) is refused: releases never change.
- `stilo login [FORGE] [--user NAME] [--forget]` asks for a user name and
  a token, checks them (`GET /whoami`; a forge without it keeps them
  unchecked, with a warning) and has git keep them (`git credential
  approve`), per forge, as git keeps those of a git host. Without a
  credential helper set in git it refuses, saying how to set one. Stilo
  never writes credentials itself. A folder needs no login, and it says so.

Every request to a web forge, fetching too, sends the credentials git keeps
for it. They go to that server only: a redirect to another scheme, host or port
goes without them (`_Redirects`; `urllib` alone sends them on). A `401` says to
run `stilo login`.

## `changes`, `clone`, `remote`

```python
def changes(args) -> int
def clone(args) -> int
def remote(args) -> int
```

Versions on git (`changes.py`; S33). The work is done by
`stilo.vcs.Repository` (`src/stilo/vcs/repository.py`, ported from Papiro
0.2.0's `Scratch`), on the git repository around `--dir` (default: the
current folder): its checked-out branch and its remote `origin`. Git runs
as a subprocess (`GIT_TERMINAL_PROMPT=0`: credentials come from git's own
helpers, never a prompt). `Repository` also writes, once, `.trash/` into
the repository's `info/exclude` and a conflict-marker size of 15 into its
`info/attributes`, so Stilo's trash stays out of the history and a
Markdown underline is never taken for a conflict marker.

| Command | What |
|---------|------|
| `stilo changes` / `stilo changes list` | the files changed since the last commit (`added`, `modified`, `deleted`, `conflict`), the commits not synced, a sync in progress |
| `stilo changes commit -m MSG` | commits every change (a commit has a message only) |
| `stilo changes diff [FILE…] [--remote]` | the differences since the last commit, new files included; with `--remote`, from the last commit to the remote's as last synced (what a sync would bring) |
| `stilo changes sync [-m MSG]` | commits what changed (then `-m` is needed), fetches, merges the remote (never a rebase), pushes; a conflict stops it in the middle of the merge, nothing pushed, and lists the files |
| `stilo changes sync --continue` / `--abort` | finishes a sync whose conflicts are resolved, or goes back to before it |
| `stilo changes log [-n N] [--files]` | the commits, newest first, merges left out, each marked if not synced; with `--files`, what each changed |
| `stilo changes resolve FILE --keep mine\|theirs` | resolves one conflicted file with one side |
| `stilo changes restore FILE [--from COMMIT]` | brings a file back as in the last commit, or in `COMMIT` |
| `stilo clone URL [FOLDER]` | a working copy of a remote repository (git's default branch) |
| `stilo remote [show]` / `stilo remote set URL` | the remote `origin`, shown or set |

A refusal (`VersionError`: no repository, no remote, nothing to commit, a
sync in progress, git's own errors) prints its message and returns 1.
Credentials in an address (`https://user:token@host/…`) are never shown:
`hide_credentials` (`stilo.vcs`) takes them out of every message, git's
included; git itself keeps the address as given, in `.git/config`.
The same operations reach the web app through the server extension
`changes` ([protocol](protocol.md#version-control-extension-changes)).

## `build`

```python
def build(args) -> int
```

`stilo build [path] [-o FILE] [--with-references]` (`build.py`; S23, S48)
packs a package into one file, `<folder>.texlz` next to the folder; without a
path, the **current package** (`current_package`: the nearest folder at or
above the current folder that holds `stilo.toml`, or the current folder if none
does). The work, and what goes in, is `pack_package` in the server's
`archive.py` ([Packed packages](server.md#packed-packages-archivepy)), so the
same files always give the same bytes; the output is left out when it is
inside the folder, and so are the installed references, a reference's own
included (`Package.reference_files`), unless `--with-references`: who uses the
package installs them (`stilo refs install`). It prints the number of files and
the SHA-256 of the result. Returns 1 for a folder that is not a package or an
output that cannot be written.

HTML and PDF builds, `--format`, `stilo pack` and `stilo publish` are gone
(S48): each says so, or what to use, and returns 2 (`REMOVED` in
`commands.py`).

## `create_engine`

```python
def create_engine() -> pytexl.Engine
```

In `package.py`: a `pytexl.Engine` whose loader for `file:` URLs and plain
paths resolves `~` segments before reading (`resolve_file`), with the rule
of the server's `home.py`, and for a path with `~` returns the real file as
the document's final URL, `(final_url, source)`, as the server's redirect
does ([Packages](packages.md#how--resolves)). Its top, the highest folder
the search for a home may reach, is the user's home directory, or the
file-system root for a document outside it. A path that goes through a
packed package (`.texlz`) is read inside it, in memory, with the server's
`Archives` (`ARCHIVES`, one cache per process; `read_archived`), and `~`
looks for `stilo.toml` inside archives too, so `stilo render` reads
archives as the server does, nested ones included. A folder or a packed
package is read as its `index.texl` (`Archives.is_folder`, `INDEX`; S25),
with that file as the final URL, as the server's redirect does: an
import of `~/references/steel-revA.texlz` or of `references/steel/`
reads the reference's main document, and `stilo render` accepts a folder
or a `.texlz` file. A command that renders
creates its engine here.

## `serve`

```python
def serve(args) -> int
```

Runs the app of `open_target(args.folder, args.web)` (for a folder,
`create_app(folder, web, extensions=builtin_extensions(folder))`) with
uvicorn on
`args.host` (default `127.0.0.1`) and `args.port` (default 8010, as for
`tutor`), through `run_server(app, host, port, open_url=None)` (`web.py`, shared with `tutor` and open to plugins).
`builtin_extensions` gives Stilo's own server extensions: `changes`
(`stilo.vcs.changes_extension`, S33) when the folder is the top of a git
repository (it holds `.git`), so the web app shows the History and
Conflicts panels; none otherwise. Returns 1 if `args.folder` is not a folder.

What it serves comes from `open_target` (`targets.py`, shared with
`edit`). Given a packed package (a `.texlz` file), it is served to be
edited (S35): `PackedStorage.open(file, packed_reference(file))` from the
server ([Editing a packed package](server.md#editing-a-packed-package-packedpy)),
closed when the server stops. `packed_reference` gives the references
the package lists but the file does not hold: the library this Stilo
bundles, the installed file in a `references/` folder at or above the
file's folder, or the release (a web address, or on the forge the file's
`stilo.toml` names, if that is a web address, else `$STILO_FORGE`; a folder or
a `file://` in it is not opened); those still missing are named on standard error.
Returns 1 for a file that is not a packed package.

Ctrl+C stops the server. uvicorn shuts down cleanly, then re-raises the
interrupt for its caller (asyncio raises it out of a `CancelledError`);
`run_server` catches it and prints a goodbye instead of a traceback, and
the command returns 0.

The default for `--web` is `WEB_DIST`, the folder `stilo/web` of the
package: the build of the web app, in a checkout as in an installed package
(see [Development setup](setup.md#the-package-stilo)). The server never
looks for the web app itself: the CLI hands it over to `create_app()`.

## `edit`

```python
def edit(args) -> int
```

`stilo edit [path] [--web DIR]` (S36) opens Stilo in a window of its own:
`stilo.desktop.run_app(path, web)`, imported only then, so that the CLI
works without the extra `stilo-cli[app]` (pywebview; on Linux with Qt,
`pywebview[qt]`, as pywebview's GTK needs PyGObject built against the
system). Without it, the command says how to install it and returns 1.

What opens is the same as for `serve`, through `open_target(path, web)`
(`targets.py`, shared with `serve`): a folder (with the `changes`
extension at the top of a git repository), a packed package to edit
(S35), or a document, whose package (or folder, outside any) is served
and the document opened first. `Target` holds the app, the document,
warnings and `close()`.

`stilo.desktop` (`app.py`):

- `ServerThread` runs the app with uvicorn in a thread, on a free port
  of `127.0.0.1` (`free_port`), without signal handlers (the window's
  toolkit owns the main thread); `start()` waits until it accepts
  connections.
- `DesktopApp` holds one window (`webview.create_window`), and the
  start page shown without a path (Open folder…, Open file…). `open(path)` serves the new target on a new port, loads it,
  names the window (`<name> — Stilo`), then stops the old server and
  closes the old target; an error shows on the start page.
- `Api` is what the page may call (`js_api`, `window.pywebview.api`):
  `open_folder`, `open_file`, `open_in_browser`, `quit`. The start page's
  buttons use it, and the web app's **File** menu
  (`web/src/builtins/desktop.js`; S42): the window has no native menu.
  Each call returns at once and acts from another thread, since pywebview
  answers it in the page, which may be gone by the end.
- Unsaved changes: a thread asks the page every second
  (`document.querySelector('stilo-app').stilo.document.anyUnsaved`), as the
  window's own thread cannot (it would wait for itself, seen with Qt).
  Opening something else, or closing with changes not saved, asks first;
  a close is held (`closing` returns False) while another thread asks.
- `webview.start(..., private_mode=False, storage_path=...)` keeps the
  web app's settings between runs, in the user's data folder
  (`platformdirs`).

`tests/desktop/test_app.py` tests it with a stand-in for pywebview; no
window opens in the tests.

## `tutor`

```python
def tutor(args) -> int
```

In `tutor.py` (DECISIONS.md S14). The tutorial's source is `tutorial/` at
the root of the checkout, shipped in the wheel as `stilo/tutorial`
(`TUTORIAL`, found as `TEXL_LIB` is). `prepare(folder, reset)` makes sure
the working folder (`--dir`, default `default_folder()`:
`platformdirs.user_data_path("stilo")/tutorial`) holds a copy:

- missing or empty: `create_copy` copies `TUTORIAL`, runs `make_package`
  (as `stilo init`, name "Stilo tutorial") and writes
  `references/tutorial/folder.texl` (`FOLDER_DOCUMENT`), which binds
  `folder`, the copy's path. That document marks a copy (`is_copy`), and
  lessons 1 and 11 show its value; a copy with an older manifest
  (`OLD_MANIFESTS`) still counts as one, made by an older Stilo;
- a copy: reused. If its `stilo_version` is older than the installed one
  (`is_older`, numeric parts only), a message proposes `--reset`;
- anything else (a non-empty folder that is not a copy, a file): refused,
  status 1, also with `--reset`.

With `--reset`, an existing copy is first renamed `<name>-old-<date-time>`
next to it (`move_aside`); nothing is deleted. Then `run_server` serves the
folder on 127.0.0.1:`--port` and, unless `--no-browser`, opens
`index.texl` in the browser once the server has started.

How the lessons are written and tested: [The tutorial](tutorial.md).

## Commands from other packages

A package adds commands to `stilo` through the entry-point group
`stilo.commands`, each entry point a `Command`:

```toml
# pyproject.toml of the package stilo-pdf
[project.entry-points."stilo.commands"]
pdf = "stilo_pdf.cli:command"
```

```python
# stilo_pdf/cli.py
import asyncio
from pathlib import Path
from stilo.cli import Command, create_engine

def arguments(parser):
    parser.add_argument("file", type=Path, help="document to export")

def run(args) -> int:
    doc = asyncio.run(create_engine().load(args.file.resolve().as_uri()))
    ...                       # turn doc.text into a PDF
    return 0

command = Command("pdf", "export a Texl document to PDF", arguments, run)
```

Once the package is installed beside Stilo, `stilo pdf report.texl` runs
it and `stilo --help` lists it. `main()` reads the group on every run
(`plugin_commands` in `__init__.py`), after Stilo's own commands:

- plugins come after Stilo's commands, sorted by name;
- Stilo's own commands always win a name clash; between two plugins with
  one name, the first by distribution name wins;
- an entry point that fails to load, or is not a `Command`, or loses a
  clash is skipped, with a warning on standard error (`stilo: plugin
  <name> (<distribution>) skipped: <reason>`), and `stilo` goes on.

A plugin's module is imported on every run of `stilo`, so it should import
heavy libraries inside `run`. A command that serves a folder with server
extensions of its own builds the app and hands it to `run_server`:

```python
from stilo.cli import WEB_DIST, run_server
from stilo.server import create_app

run_server(create_app(args.folder, WEB_DIST, extensions=[history]), "127.0.0.1", args.port)
```

**Trying a plugin from a Stilo checkout.** Without installing it, add the
plugin to the checkout's environment for one run with uv, and run Stilo
as a module:

```bash
uv run --with-editable ../stilo-pdf python -m stilo pdf report.texl
```

Not `uv run --with-editable ../stilo-pdf stilo pdf …`: the `stilo` script
belongs to the checkout's environment, which does not see what `--with`
adds, so the plugin's commands are missing (`invalid choice: 'pdf'`).
`python -m stilo` runs in the environment that has both. Installed
into the environment (`uv pip install -e ../stilo-pdf`, until the next
`uv sync` removes it; or `pip install` elsewhere), the plugin works with
the `stilo` script too. If the plugin lists `stilo-cli` among its
dependencies, `--with` may install the published Stilo next to the
checkout's, and the run uses that one: leave it out while trying the
plugin against a checkout, or point uv at the checkout (`[tool.uv.sources]`
in the plugin's `pyproject.toml`).

## The public API

`stilo.cli.__all__` is what a plugin may use: `Command`, `COMMANDS`,
`main`, `create_engine`, `WEB_DIST`, `run_server`. Anything else in the
modules may change without notice; `tests/cli/test_plugins.py` pins the
list. The server's own public API is `stilo.server.__all__`
([The server](server.md#the-public-api)).

## Tests

`tests/cli/test_render.py` runs `main()` on the sample documents in
`examples/`: rendering with imports, writing to a file, a missing file, and
every example rendered with `--strict`.
`tests/cli/test_package.py` covers `stilo init` (the library packed in
full from a git-ignored folder too) and `~` in `render`, with
`Path.home()` moved into a temporary folder.
`tests/cli/test_errors.py` covers the report of undefined values, on documents
it writes to a temporary folder. `tests/cli/test_tutor.py` covers `stilo
tutor`: copy, reuse, reset, refusals, the version check (with `run_server`
replaced), and the real command serving the index in a subprocess.
`tests/cli/test_web.py` covers Ctrl+C in `run_server`.
`tests/cli/test_refs_command.py` and `test_refs_owners.py` cover `stilo refs`,
`test_folder_forge.py` a folder as a forge, `stilo forge` and the full cycle
with no server, `test_forge_redirects.py` that credentials stay with their
server, `test_release.py` `stilo release` and `stilo login` against a fake
forge.
`tests/cli/test_pack.py` covers `stilo build` and `pack_package`: the
same bytes from the same files (other times and permissions), sorted
entries with fixed dates and permissions, hidden entries, links and
git-ignored files left out by the rules of S26 (the enclosing
repository's, or only the package's own `.gitignore` when that repository
ignores the package folder), refused when `stilo.toml` would be left
out, the output left out, and `stilo render`
through packed packages, nested ones included.
`tests/cli/test_plugins.py` covers commands from other packages (with
fake entry points): running one, the order in `--help`, name clashes,
broken plugins, and the public API.

```sh
uv run pytest tests/cli
```
