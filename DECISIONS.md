# Stilo — Decision Log

*Decisions about Stilo's design, technology and architecture, newest last.
Each entry: date, decision, reason. To revisit a decision, add a new entry
that supersedes it; do not edit old ones.*

*Scope.* Decisions about OnLabs.org as a whole (vision, products, business,
the set of repositories) stay in the coordination folder's log,
`../DECISIONS.md`; one that changes Stilo is recorded there, and its
consequences for Stilo here. Detailed editor design choices (key map,
changing a cell's type, table storage, …) are recorded with their options
in [`docs/editor-design.md`](docs/editor-design.md); an entry here only when
one shapes the whole repository.

S1–S6 were moved from the OnLabs.org log on 2026-10-30 (OnLabs D22; full
original text there at commit `4700343`). Their text is kept as written;
notes in *Since then* say where later work changed a detail.

## S1 — 2026-10-18 — Editing model: a stack of cells (was OnLabs D9)

The web editor shows a document as a vertical stack of cells, navigated like
a spreadsheet (select a cell, press Enter to edit). Each cell has a type
(text, formula, table, chart, …), an edit mode with its own widget and a
render mode. A cell turns the user's input into plain Texl; that Texl is the
only thing stored, so a document is still one Texl file that renders without
the editor. Cells start with an HTML comment marker
(`<!--% name | type %-->`). Text cells are Markdown first; a WYSIWYG text cell
follows, before Christmas 2026 if possible. Revisions, comments, release and
accept belong to the platform, not the editor.
*Reason:* the cell-and-Enter model is what Excel users already know, and it
lets each kind of content get a familiar widget, while the stored documents
stay clean Texl for linking, services and power users.
*Since then:* the marker is `<!--{ name : type }-->` (older markers still
open). Cell comments live in the document (`<!--[ ... ]-->`). OnLabs D11
(no formula cell) was withdrawn with D22: a `formula` cell exists, and a
type change never converts content because a type is offered only if it
accepts the cell's source (the shape rule, `docs/editor-design.md`).

## S2 — 2026-10-18 — Open source (MIT), Lit web components (was OnLabs D10)

The editor is MIT licensed, built as web components in plain JavaScript
with Lit: a base cell, one component per cell type, and the editor itself
as an embeddable `<texl-editor>` component.
*Reason:* developers can write their own cell types; the editor can be
embedded in other apps and in the OnLabs web app.
*Since then:* the editor was the separate `texl-editor` repository; it is
now `web/src/editor/` in Stilo (S6), and all of Stilo is MIT. The split
between open source and private code is set by OnLabs D18 (Stilo open,
Papiro private).

## S3 — 2026-10-24 — Server, web app and an HTTP protocol (was OnLabs D12)

Stilo has three parts: a **server** in Python (FastAPI; `pytexl` for
rendering), a **web app** of Lit web components built with Vite that embeds
the editor, and a **protocol** of plain HTTP: GET a file, create (POST),
update (PUT with ETag), query a folder's tree (JSON). Documents are files
on the server's file system, and each has one public URL, `/<path>`, that
serves the web app to browsers and the file to `texl.import`.
*Reason:* Python matches `pytexl` and the founder's tools; Lit matches the
editor; plain HTTP is what `texl.import` already speaks, so documents render
the same in the web app, the CLI and Python, and standard ETags give safe
saves.
*Since then:* this was the private `platform` scaffolding; with OnLabs D18
it became Stilo, and the protocol is `docs/protocol.md`. Papiro is meant to
speak the same protocol.

## S4 — 2026-10-25 — Render the whole document per pass (was part of OnLabs D17)

Texl engines render per document, with no cache across renderings (OnLabs
D17). The editor therefore renders the whole document with one
`render(documentUrl, source)` and splits the output at its own cell markers,
matched in order (markers from imported documents are content); the host
gives the editor the document's URL instead of a base URL.
*Reason:* a rendering then depends only on the document's source and the
current content of what it imports, the same as in every other Texl host;
a changed library shows on the next rendering.

## S5 — 2026-10-26 — Python for now, modular, extension points in one place (from OnLabs D18)

The server and CLI are in Python for now, kept strictly modular so that
another server (e.g. Node.js) can replace the Python one, and later a native
application (e.g. Electron) can wrap the web app. There is no plugin system
at first, but each extension point is kept in one place: the cell registry
(`web/src/editor/registry.js`), the CLI command table (`COMMANDS`,
`src/stilo/cli/commands.py`) and the server app factory (`create_app()`), so
plugins (custom cells, commands, loaders) can be added later without a
refactoring.
*Reason:* one developer until funding: Python is fastest now, and the
protocol, not the language, is the contract; keeping the extension points
together keeps a plugin system cheap to add.

## S6 — 2026-10-26 — One repository; Stilo is the only Texl CLI (from OnLabs D19)

The `texl-editor` repository moved into Stilo (code in `web/src/editor/`),
together with the platform's server, web app, protocol and examples, in a
fresh history; the olojs-era code is kept under the tag `olojs-v0.19.4`.
`stilo` is the only Texl command line (`texl-cli` is removed from the Texl
repository). A Rust CLI may replace the Python one after the MVP.
*Reason:* one repository for the whole editor is simpler for one developer
and keeps web app and editor in step; one CLI avoids two renderers drifting
apart.
*Since then:* the editor's docs are `docs/editor.md`, `docs/editor-design.md`
and `docs/component/` (not `docs/editor/`); server and CLI are one Python
package, `stilo` (`stilo-cli` on PyPI).

## S7 — 2026-11-05 — Only a returned undefined value is an error

The CLI and the editor report an undefined value only when a tag returns it,
directly or as an item of a returned tuple. An undefined value that is only
assigned, or that sits inside a list or a namespace, is not reported, and
neither is `Nothing`. All undefined values count alike, including those made
with `undef.from`. The default output stays `[[Undefined]]`, as in every other
Texl host; a host adds its report beside it.
*Reason:* an undefined value is like an error object: creating one is harmless,
and returning one is throwing it. So what the reader sees as `[[Undefined]]` is
exactly what gets reported. Scanning `data` for assigned values, and marking
`undef.from` values as made on purpose, were considered and rejected. Blanks
from unknown names are Texl's behaviour, not something a host should patch.

## S8 — 2026-11-06 — Delete moves Texl files to a trash folder

The Delete command of the navigation pane moves documents to a `.trash` folder
at the server root; it does not erase them. Deleting a document leaves its
folder, even if empty. Deleting a folder deletes the `.texl` files in it, at any
depth, and removes the folder if nothing else is left in it; other files stay.
The tree can show or hide empty folders, an empty folder being one with no
`.texl` files in it, at the user's choice; they are shown by default. Renaming or
moving a document does not update the links to it; for the MVP the user gets a
warning. In the protocol, DELETE is its own operation, not a MOVE to `.trash`:
what deleting means is up to the server. Folders cannot be duplicated in the MVP.
*Reason:* Word and Excel users expect to get a deleted file back, and Stilo has
no history of its own. The tree shows only folders and `.texl` files, so
deleting anything else would remove files the user cannot see. Links are Swan
code, which cannot be rewritten reliably. A git repository can ignore `.trash`.
A folder document (a file in each folder, shown as the folder) was considered and
dropped: a folder is just a folder. As a consequence, git does not keep empty
folders.

## S9 — 2026-11-07 — Rich text cell: ProseMirror over Markdown, the default type
The `rich` cell edits text as in Word, with ProseMirror, and stores it as the
Markdown of the `markdown` cell, read with the same parser (`marked`). New cells
and empty lines are `rich`; a configuration file may change that default later.
The type refuses, with a message, a source it could not write back with the same
meaning (raw HTML, tables). Word's colours, fonts and alignment are left out, and
repeated empty paragraphs collapse. In edit mode arrow keys stay in the cell.
*Reason:* the MVP must feel like Office to Office users, while files stay readable
and small to diff, since a release is a commit. Markdown keeps a type change from
converting anything, and one parser cannot disagree with itself; that is why
TipTap and `prosemirror-markdown` (markdown-it) were not used. HTML as the source
would allow all of Word's formatting, at the cost of files people cannot review.

## S10 — 2026-11-08 — Projects, a home folder `~`, and the Texl library in `lib/`
A **project** is a folder with a manifest, `project.texl`: a Texl document
whose text is notes and whose tags bind configuration values, for now
`project_name` and `stilo_version` (the version that created it, not a
requirement). The folder of the nearest `project.texl` at or above a document
is its **home**. In an import URL, a path segment `~` stands for the home: the
URL resolves as usual, then each `~` segment, left to right, becomes the home
of the folder before it. A library under `lib/` is just a folder of Texl files;
a library with its own `project.texl` is its own home. Without a manifest the
home is the highest folder reachable: the served folder for the server, the
user's home directory for the CLI (the filesystem root for a document outside
it). Folders named `~` are hidden and refused, like hidden names. `..` after
`~` cancels it (`~/../x.texl` is a plain relative path). The server resolves
`~` for every client (a protocol rule); the CLI does it in a `file` loader.
The server only checks that a manifest exists; it never renders it.
More than 16 `~` segments are refused: Texl tells an import cycle by its
URLs, and those of a cycle through `~` grow at every turn.
`stilo init` creates `project.texl` and `lib/`, and copies the library
Stilo bundles into `lib/stilo/`; it refuses to run where `project.texl`
exists and never overwrites `lib/stilo/`. There is no package manager:
libraries are copied or cloned by hand, and versions and clashes are the
project's business. A missing library is an ordinary failed import
(`Undefined`), and the editor works without a project. Stilo's library is
written in `texl-lib/` (a third source folder beside `src/` and `web/`),
copied into the package at build time, and published on its own. Its first
function, `stilo.dataframe`, is what the coming `data` cell writes; that cell
replaces the dropped `spreadsheet` cell.
*Reason:* the self-contained unit is the project, not the document: a document
already depends on others in its folder, as a module depends on its library. A
project that holds its libraries keeps working when external URLs change or
vanish, which a versioned web URL cannot promise for libraries we do not
publish. Copying folders by hand is enough until a package manager is needed.
This replaces the design agreed earlier the same day: importing the library by
a versioned GitHub URL that Stilo mapped to its bundled copy.
*Not settled:* the editor's import cell and the "add-in" view of libraries.

## S11 — 2026-11-09 — `~` resolves to the real path, the document's final URL
A path with `~` gives Texl the real path as the document's *final URL*
(Texl 0.8, texl decision T18): the server answers a read (`GET`, `HEAD`,
public URL or `/_api/files/`) whose path has `~` with `307 Temporary
Redirect` to the real path, and the CLI's file loader returns
`(final_url, source)` with the real file. This supersedes, in S10, the server
answering a `~` path with the file itself; the rule of S10 for finding the
home is unchanged. The limit of 16 `~` segments stays, as a safeguard for
clients that do not follow redirects.
*Reason:* Texl identifies a document by its URL. With the file served in
place, a library was a different document at every path that led to it:
two paths rendered it twice, its relative imports resolved from the alias,
and a library importing itself through `~` asked for a longer URL at every
turn, ending only at the limit. With the real path as final URL, a library is
one document, and such a cycle is an ordinary import cycle. A redirect, not a
header, because HTTP clients (the browser's `fetch`, `load_http`) already
report the URL after redirects, so every Texl host, and Papiro, gets it
without knowing Stilo. Temporary, because the home depends on manifests that
can change.

## S12 — 2026-11-09 — The data cell, and the editor adds the imports a cell type needs
The `data` cell ("Data table", key `d`) stores one formula,
`<% name: stilo.dataframe {columns: [...], rows: [[...], ...]} %>`, row by
row, with the column names as texts and each value as a Swan expression
(an empty one is `""`); the name is optional. It is edited as a name and a
grid, and shown as the table that `stilo.dataframe` (the Stilo library,
S10) gives as its text. Its values do not refer to each other. A value that
would break the row is refused on commit, checked by the browser's Texl
engine. A cell type may declare a document its cells import
(`TexlCell.requires`); when a cell of that type is first written with
content and no cell mentions the imported path, the editor adds a visible
formula cell with the import at the top of the document. For the data cell
that is `~/lib/stilo/index.texl`, always the whole library. Undefined values
inside the table show as `[[Undefined]]` and are not listed as errors (S7
unchanged).
*Reason:* a data set cell is more general than an imitation of an Excel
sheet (analysis, reports, charts), and Swan already does what Excel
formulas do; without references between values, rows and columns can move
freely. The source is row by row because Swan enumerates namespace members
sorted and drops `()` from lists, and headers must be free text. A
syntax error inside a list drops the item silently, so the editor must
refuse it. The import is a plain cell so the document still renders in
`stilo render` and any Texl host, which a hidden import would not allow; it
is added once, so a user who removes it is not overruled at every edit.
This settles the import cell that S10 left open; the "add-in" view of
libraries stays open.

## S13 — 2026-11-09 — Hidden cells
A cell marker may carry options after the type, each after a bar; the first
is `hidden`: `<!--{ name : type | hidden }-->`. A hidden cell is out of
sight in the editor, as a hidden row in Excel: it keeps its line number and
still renders in its place, the line numbers skip it, and a double rule
shows where hidden lines are. Hide, Unhide (the hidden cells inside the
selection) and "Show hidden" (a view setting, not saved) are commands. The
import of the Stilo library that the editor adds for a data table (S12) is
added hidden. Unknown options are kept as written.
*Reason:* some cells are machinery a reader does not need to see, such as
an import; hiding them keeps the document readable without changing what it
computes. Hidden rows are what Excel users know. The option lives in the
marker, which other Texl hosts read as a comment, so the file still renders
anywhere; and a bar after the type leaves room for further options.


## S14 — 2026-11-09 — `stilo tutor`: a tutorial of Texl documents, in a working copy
Stilo ships a guided tutorial for new users, served in the web app by
`stilo tutor`. It teaches by doing; the OnLabs.org manual stays the
reference, and lessons link to it instead of repeating it.

- **Source:** `tutorial/` at the root of the repository, shipped in the
  wheel as `stilo/tutorial` (like `texl-lib/`, S10): `index.texl`, numbered
  lessons (`01-welcome.texl`, …), and the files they link to or import (an
  image, a PDF, a library). About ten short lessons make the core path
  (30–45 minutes in all), web app and CLI; optional advanced lessons follow.
- **Working copy:** the user never edits the source. `stilo tutor` copies
  it into a working folder (default: the user data folder,
  `platformdirs.user_data_path("stilo")/tutorial`; `--dir PATH` for
  another) and makes it a project with the same code as `stilo init`, so
  `~` imports and data tables work. An existing copy is reused, so progress
  is kept. `stilo tutor --reset` moves the old copy aside, next to it,
  never deleting it; there is no reset in the web app for now. If the copy's
  `stilo_version` (in `project.texl`) is older than the installed Stilo,
  `stilo tutor` says so and proposes `--reset`; it never overwrites on its
  own. Then it serves the copy like `stilo serve` and opens the browser at
  `index.texl` (`--port`, `--no-browser`).
- **Exercises check themselves with Texl:** where Texl can see the result
  (a name, a value, a data table, an import), a check cell shows "✓ Done" or
  "○ Not yet", computed by a small tutorial library in the copy
  (`lib/tutorial/`). `index.texl` imports the lessons and counts the checks
  their tags returned, so progress needs no extra state. Steps Texl cannot
  see (hiding a cell, using a pane, formatting) are "try it" steps.
- **CI:** every lesson renders with `stilo render --strict` in a fresh copy;
  a lesson that teaches errors declares how many it expects
  (`expected_errors`), and the test checks that number. Each lesson's
  solutions are applied in a test, which checks that every check turns to
  "✓ Done". Copy, reset, the version check and serving the index are
  tested too.
- **Kept current:** a user-visible change updates the matching lesson, in
  the same commit, as with the summary (`CLAUDE.md`, `/commit-changes`).

*Reason:* a new user learns faster by doing than by reading, and Stilo's own
documents are the best place to do it: the tutorial is itself an example of
what Stilo makes. A copy keeps the shipped lessons intact and makes the
user's progress theirs; moving an old copy aside and never overwriting
protects work done in it. Checks written in Texl need no new machinery in
the app or the server, render in `stilo render`, and keep the tutorial a
folder of plain Texl files. Testing the lessons in CI, with their solutions,
keeps them true as the app changes.

## S15 — 2026-11-09 — The navigation tree shows every file; Delete takes a folder whole

Supersedes the parts of S8 on other files and empty folders.

- **Every file in the tree.** The navigation pane lists every file, not only
  `.texl` documents: images, PDFs, data files. Other files and folders that
  hold only other files (no document at any depth) are muted, so documents
  stand out; an empty folder is not muted. A click opens another file by its
  public URL in a new browser tab. "Show other files", in the pane's menu,
  hides them (on by default, remembered per browser); "Show empty folders" is
  gone.
- **Upload.** Folders and the pane have **Upload files…**, the browser's
  file dialog for now (drag and drop later). An upload never overwrites: a
  name that exists or cannot be used is skipped and reported.
- **Other files can be managed.** Rename, Move to…, Copy link and Delete work
  on them as on documents; Duplicate stays for documents. A rename or a move
  never turns a file into a document or back (the `.texl` extension cannot be
  gained or lost).
- **Delete takes a folder whole**: everything in it, other files and hidden
  entries too, goes to the trash, and the folder is gone. An empty folder is
  a real empty folder.
- **Protocol:** QUERY lists every file; CREATE takes any file; MOVE and
  DELETE take any file; DELETE of a folder answers `{"deleted": <files>}`.
  UPDATE stays for documents.

*Reason:* a project is more than its documents: the figures, PDFs and data a
report links to live beside it, and the user needs to see, add and tidy them
without leaving Stilo. S8 kept other files out of Delete because the tree did
not show them; now it does, and the trash keeps deletion recoverable, so the
simpler rule, a folder goes with everything in it, is safe and what Word and
Excel users expect from a file manager. Keeping the document/other-file
distinction fixed through renames keeps the editor from opening, or losing,
a file by surprise.

## S16 — 2026-11-17 — The web app is published on npm as `@onlabsorg/stilo-web`

Extends S5.

- **Two outputs, one repository, one version.** `stilo-cli` on PyPI (the
  server, the CLI and the *built* web app, as today) and
  `@onlabsorg/stilo-web` on npm (the web app's source, `web/src/`, as ES
  modules). Both are published by the release workflow from the same `v*`
  tag, with the same version; the workflow checks that `pyproject.toml`
  and `web/package.json` both match the tag. The Python package does not
  depend on the npm package.
- **The public API is the `exports` map**; everything else is internal and
  may change without notice. At first it exposes only what exists: the app
  (`.`, what `main.js` does: fonts, theme, `<stilo-app>`), the editor
  (`./editor`: `<texl-editor>`, `TexlCell`, `registerCell`, the document
  functions) and `./theme.css`. The panes are not exported until the
  core services (S17) have settled their shape.
- **Consumers build with Vite** (or a bundler that understands the same
  imports: `?inline` CSS, assets by `new URL(…, import.meta.url)`), with
  `@onlabsorg/texl` excluded from dependency pre-bundling. The
  documentation gives the configuration, and CI builds a small consumer
  project with exactly that configuration. A consumer brings its own
  `index.html` (tab icon, early theme script).
- **0.x is unstable.** Until 1.0 any version may change the API, as the
  changelog already says for the whole of Stilo.

*Reason:* extensions and other front ends (S17) need Stilo's components as
a dependency, not a fork. Publishing the source rather than a bundle keeps
one copy of Lit and the editor in a consumer's build and needs no second
build. Same version for both keeps a single release; a Python-only fix
publishing an unchanged npm package is a small price. Exporting little at
first keeps the promise small while the panes are being rewritten.

## S17 — 2026-11-17 — Extensions: core services, registries and Lit context

Extends S5; the cell registry, `COMMANDS` and `create_app()` stay the
places named there, and become part of this system.

Stilo stays a single-user editor of one folder. Anything beyond it is
built outside Stilo as an **extension**, which uses Stilo as a dependency
and plugs into public hooks; a hook Stilo lacks is added to Stilo in
general terms, never for one consumer. The system is general: the test is
a list of example extensions (word count, checker, version history,
read-only folders, a server behind a login, outside comments, export to
PDF, a dashboard page, a custom cell type, a replaced panel) that must be
writable with the public API alone (`docs/extensions.md`, when written).

- **Core services hold the data and behaviour**; panes only show them. What
  `StiloApp` holds today moves into services (`commands`, `keys`, `menus`,
  `tree`, `document`, `editor`, `comments`, `errors`, `views`, `panels`,
  `topBar`, `status`, `transport`, `ui`, `settings`, `info`). Each service
  is an `EventTarget` that fires `change`; panes re-render through one
  Lit controller that watches services. `<stilo-app>` keeps the layout.
- **Lit context.** `<stilo-app>` provides the `stilo` object with
  `@lit/context`; any element inside, at any depth, gets the services from
  it.
- **Registries, not slots.** Visible contributions (right-pane panels,
  top-bar and status items) are added through the registries and rendered
  by `<stilo-app>`. A front end built differently composes the exported
  components itself.
- **An extension** is a plain object `{id, apiVersion, activate(stilo),
  deactivate?}`. Every registration returns a `dispose()`. The `stilo`
  object is complete on its own: services plus what an element needs
  (`html`, `css`, `LitElement`, the shared styles), so an extension that
  imports nothing from Stilo works bundled into a front end or loaded at
  run time. An extension whose `activate` throws, or whose `apiVersion`
  does not match, is reported and skipped.
- **Stilo uses its own API**: the commands pane, the comments pane, the
  errors pane and Stilo's own commands are registered like extensions.
  The **navigation pane is part of the core**, not an extension: it is
  extended through the `tree` and `menus` services (markers, filters,
  read-only items, menu entries), not replaced.
- **Ids and keys.** Commands, panels and views of an extension are named
  `<extension-id>.<name>`; Stilo's own keep their names. A duplicate id
  is refused at registration. Key bindings have a context (`global`,
  `tree`, `editor`); the editor's own keys always come first; for the same
  key and context the last binding wins, with a warning, and disposing it
  brings back the one before. The editor owns the labels and keys of its
  commands; the commands pane reads them from it.
- **Read-only items.** A provider in the `tree` service can mark paths as
  read-only. Such a document can be opened and viewed, but not changed:
  it opens in the editor's read-only mode, and save, rename, move and
  delete are disabled, with the reason. The editor gains a read-only mode.
- **Views** (pages that are not a document) are addressed in the query
  string (`?view=<id>`, like `?root=`), never by a path: every path is a
  file's public URL, owned by the server.
- **Comments from other sources** are anchored to cells by name, not to
  lines, and are read-only unless their provider handles edits.
- **The transport** wraps every request to the server, imports by Texl
  included (the editor takes a loader for its engine; Texl's `addLoader`).
- **Settings** of extensions are kept per browser, namespaced by
  extension. Settings stored in the folder are left for later.
- **No veto on save**: extensions hear `save` after the fact; refusing a
  change is done by read-only items, and by the server.
- **Server**: `create_app()` takes a storage (any object with the methods
  of `Storage`) and extra routers and middleware as arguments, mounted
  under `/_api/x/<extension-id>/` before the catch-all routes. CLI
  commands can come from other packages through a Python entry-point
  group. Protocol additions (`/_api/info`, access-control answers,
  read-only items) go to `docs/protocol.md` first (S3).
- **Nothing visible changes** for users until an extension is installed;
  the list of active extensions shows only when there is a third-party one.

The work goes in phases, each leaving Stilo releasable: publish the
package (S16); move the state into services with no change for users;
the extension API; the protocol; the Python side; plugins installed with
`pip` and loaded at run time, later.

*Reason:* S5 kept the extension points together so that a plugin system
would be cheap; the platform and other tools now need to change Stilo
deeply without forking it, while Stilo itself stays single-user and
simple. Services with views make the API complete because Stilo's own
panes depend on it. Registries are one route where slots and registries
would be two; context is the standard Lit way to reach shared services
across shadow roots. The navigation pane is too tied to the commands that
ask for names and to the tree's keys to be worth making replaceable; its
hooks cover what extensions need. Cell names are the only stable anchor in
a document; a path-based view would collide with files.

## S18 — 2026-11-17 — The extension API of the web app, as built

Refines S17 with what phase 3 settled; S17 stays in force.

- **Activation.** `startStilo({target, extensions, transport})` activates
  Stilo's own contributions, then the extensions in order. An
  extension's `apiVersion` is `"major.minor"`: it works with the same
  major version and a minor version up to Stilo's (`API_VERSION`,
  `"1.0"`). Stilo's own contributions are not listed as extensions and
  keep their bare ids.
- **A recording `stilo`.** Each extension gets the services through a
  proxy that records its registrations (one table, `REGISTRATIONS`), so
  deactivating it undoes everything, even what it forgot to dispose. The
  object also carries Lit, `StiloController`, `TexlCell` and the shared
  styles, so an extension imports nothing from Stilo.
- **Registries hold stacks.** Panels, top-bar and status items and views
  share one `Registry`: `replace(id, item)` puts an extension's item in
  place of any, Stilo's too, and disposing it brings the old one back.
  This is how a built-in panel is replaced.
- **The status line** is at the bottom of the window, as in Word, and
  shows only while it has items, so nothing changes without extensions.
- **No `document.open({source})`.** The `document` service is always the
  file on the server. A document as it was earlier is an extension's
  view that renders a read-only `<texl-editor>` with that text.
- **Commands say when they do not apply** (`enabled`: `true` or the
  reason); menus and the commands pane grey them out with the reason,
  and running one only says why. Read-only items use it.
- **Comments and marks are anchored by cell name**, in the `comments`
  service (providers, read-only) and the `editor` service (mark
  providers, synchronous: an asynchronous checker calls `invalidate()`).
- **Dialogs are Stilo's own** (`ui.dialog`, `confirm`, `prompt`), also for
  Stilo's questions, with buttons that say what they do; the browser's
  are used only where no view shows dialogs, and for leaving the page.
- **`info` waits for the protocol** (phase 4, `/_api/info`); until then
  `extensions.list()` gives the active extensions.

*Reason:* each point is the smallest design that lets the Validation
extensions be written with the public API alone (`docs/extensions.md`)
while keeping Stilo without extensions unchanged for users, except the
dialogs, which look like the app and name their actions. A recording
`stilo` makes deactivation reliable without asking extensions to be
careful; stacks make replacement a registration like any other; a view
for old versions keeps one meaning for "the open document".

## S19 — 2026-11-17 — Protocol v1: the server describes itself, read-only items, login

Extends S3 and S17 (phase 4); the protocol is `docs/protocol.md`.

- **Version 1 adds to version 0 and changes none of it.** A version 0
  client works with a version 1 server; a server without `/_api/info`
  counts as version 0, with every capability of version 0.
- **`GET /_api/info`** gives the protocol version, the server, its
  capabilities (`files`, `tree`, `folders`, `move`, `upload`, `trash`,
  `home`) and its extensions. A client hides what a server cannot do; a
  request for it gets `501`. Clients ignore what they do not know. The web
  app reads it once (`stilo.info`); until then nothing is greyed out.
- **`/_api/x/<id>/`** is reserved for server extensions, listed in
  `info`. Stilo's server answers `404` there until `create_app()` takes
  extensions (phase 5).
- **Read-only items** are marked in the tree (`readOnly`, the reason) and
  refused with `403` on writing. Stilo's own server marks what it cannot
  write on its file system, a file in a folder it cannot write included,
  since a document is saved by renaming a sibling over it. The web app
  turns the marks into a read-only provider of the `tree` service, so
  phase 3's lock, greyed-out commands and read-only editor apply.
- **Login and refusal**: `401` with `login`, an address; the client sends
  the user there, adding `next=<the page>`, and does not retry on its own.
  `403` with a reason a user can read. Stilo's server sends neither for
  access. The web app's handling of `401` is a transport middleware that
  wraps all others (`use(…, {outermost: true})`), so an extension can
  handle a `401` first.

*Reason:* a front end must work against servers that can do less (or
more) than Stilo's, and against a platform that knows its users (Papiro,
D18), without changing; describing the server and marking items in the
tree keeps the protocol plain HTTP, and reusing the read-only machinery of
phase 3 gives one behaviour whatever says an item is read-only. The client
adds `next` because it alone knows where the user was.

## S20 — 2026-11-18 — The Python side of extensions: storage, server extensions, CLI plugins

Refines S17 with what phase 5 settled; S17 stays in force.

- **`Storage` is an interface**, a `typing.Protocol` with the nine methods
  `create_app()` uses; the folder on disk is `FolderStorage`, the default,
  and `StorageWrapper` passes every call to another storage, so a wrapper
  overrides only what it changes. A storage refuses by raising the
  `StorageError` subclasses, which carry the HTTP status.
- **One value per server extension**: `ServerExtension(id, router,
  wrap_storage, capabilities, version)`, given to `create_app(storage,
  web_dist, extensions=…, middleware=…)`. Routers go under
  `/_api/x/<id>/`; wrappers wrap in order, the last outermost, and every
  route, Stilo's too, uses the result (`get_storage`); middleware wraps the
  whole app. A later loader of installed packages (phase 6) takes the same
  value from an entry point.
- **An extension's capabilities stay in its own entry** of `/_api/info`
  (`{id, version?, capabilities?}`), never in the protocol's list, so
  names cannot collide. Still protocol 1.
- **CLI commands from other packages** through the entry-point group
  `stilo.commands`, each a `Command`, listed after Stilo's own, sorted by
  name. Stilo's own commands win a name clash; a broken plugin, or one that
  loses a clash, is skipped with a warning, never stops `stilo`.
- **Public APIs are named and pinned**: `stilo.server.__all__` (the app,
  server extensions, storages, errors, the helpers another server reuses:
  file types and safety headers, ETags, the `~` rule) and
  `stilo.cli.__all__` (`Command`, `COMMANDS`, `main`, `create_engine`,
  `WEB_DIST`, `run_server`); anything else may change. A contract test
  writes Validation 3 and 7 with these names alone.
- **`stilo serve` takes no server extensions yet**: until phase 6, a
  package with one offers its own command to serve, built on
  `create_app()` and `run_server()`.

*Reason:* each point is the smallest design that lets the Validation
extensions be written as separate Python packages with the public API
alone. A protocol rather than a base class lets a storage of any kind
plug in without inheriting from Stilo; one value per extension keeps its
parts together and makes run-time loading a loader only; a plugin that
cannot break `stilo` or take its commands' names keeps installing one
safe. Pinned lists make the public API a deliberate choice, as the
`exports` map is for the npm package (S16).

## S21 — 2026-11-18 — A folder with `package.texl` is a package; "project" is left to OnLabs
The folder unit of S10 is renamed: a **package** is a folder with a
manifest, `package.texl`, which is its home (`~`). Everything else in S10 and
S11 is unchanged. The binding `project_name` becomes `package_name`; the
example moves to `examples/packages/beam/`, the guide to `docs/packages.md`,
the module to `stilo.cli.package`. `project.texl` is no longer read: a clean
rename, with no fallback, because two manifest names would blur the one home
rule. Only `stilo tutor` still recognises a tutorial copy made with
`project.texl`, so that it can propose `--reset`. This supersedes the name
"project" in S10.
*Reason:* the founder keeps the word *project* for planned work done with
Texl over a finite time, for a particular purpose, which may consist of one
or more packages: an OnLabs concept (`../CONCEPTS.md`), not a Stilo one.
"Package" is neutral: it names what the folder is, a bundle of Texl files
with its own `lib/`, nestable like npm or Cargo packages, without suggesting
a purpose. It is done before 1.0, while few folders have a manifest.

## S22 — 2026-11-18 — A package's references live in `references/` (was `lib/`)
Following OnLabs D23, the packages a package uses are its **references**,
and they live in its `references/` folder, which replaces `lib/` (S10). `stilo
init` creates `references/` and copies the Stilo library into
`references/stilo/`, so its import is `~/references/stilo/index.texl`; the
data and chart cells write that import, and the example package and the
tutorial (`references/tutorial/`, `references/steel/`) follow. Stilo
never gave `lib/` a meaning beyond `stilo init`, so an old `lib/` is
neither read nor warned about: it is an ordinary folder, and its imports
keep working until the user moves it. The rename ships in the same
version as S21, so users migrate once: rename `project.texl` to
`package.texl`, `lib/` to `references/`, and `~/lib/` to `~/references/`
in imports. Words follow too: in Stilo's docs, help texts and tutorial,
what a package imports from `references/` is a *reference*, not a
library; "the Stilo library" stays the name of that one reference, and a
document that gives names to values for others may still be called a
library. This supersedes the folder name `lib/` in S10 and S21.
*Reason:* OnLabs D23 gives Stilo and Papiro one vocabulary: a reference
is to a package what a library is to software, and "references" names
what the folder holds, as the references of an engineering report. A
fallback or a warning would keep two folder names alive for a rename that
costs users one `mv` and a search-and-replace, before 1.0.

## S23 — 2026-11-19 — Packed packages: a package in one `.texlz` file, read as a read-only folder
A **packed package** is a zip file named `*.texlz` (one constant,
`ARCHIVE_SUFFIX`) with `package.texl` at its root. Stilo reads it as a
folder that cannot be changed, everywhere it loads documents, and makes
one with `stilo pack`.

- **In `FolderStorage`**, not in the app, so a wrapped storage (Papiro
  wraps one per package) gets it too. A path through a `.texlz` file names
  an entry inside it; nested archives work the same way. The code is in
  `stilo/server/archive.py`, which the CLI's file loader shares, so the
  browser (through the server) and `stilo render` read archives alike.
- **The endpoint tells the file from the folder**, not the URL's shape:
  the path of the archive itself is the file for `/_api/files/` and the
  public URL (a download), and the folder for `/_api/tree/`. No trailing
  slash or query parameter carries meaning, which keeps paths as they are
  everywhere else in the protocol.
- **In the tree**, an archive is a folder node with `"archive": true` and
  its file's `size` and `modified`; its items carry `readOnly`. The
  archive node itself is not `readOnly`: the file moves, renames and
  deletes as one item (protocol v1 says a read-only folder cannot be
  moved). Writes inside get `403`. An archive keeps its extension when
  moved, and a folder cannot be named `*.texlz`, so an item never turns
  from a folder into a file. Still protocol 1, with the capability
  `archives`: a client that ignores `archive` sees read-only items.
- **`~` inside an archive** stands for its root, by the unchanged home
  rule: every archive holds a manifest, and `home_of`/`expand_home` take
  an `is_package` check that looks inside archives.
- **Untrusted, in memory**: never extracted; entries with absolute paths,
  `..`, links, duplicates, encryption or another compression are refused,
  as are archives over 10 000 entries, 256 MiB unpacked (by declared
  sizes, which reading enforces) or 8 levels of nesting. Opened archives
  are cached by path, modification time and size.
- **`stilo pack` is deterministic**: sorted entries, a fixed date and
  permissions, no folder entries, deflate at level 9 (archives inside
  stored). It packs every regular file except hidden entries, `~`, links
  and files git ignores (the repository's rules, not the user's global
  ones). `pack_package` is in `stilo.server.__all__` for Papiro's
  releases.

*Reason:* Papiro will publish a release as a packed package, a file people
download, email and keep; references then become packed packages, and a
single user shares a package the same way, so it belongs in open-source
Stilo. Reading in place keeps the release's bytes, and so its hash, the
identity of what was released; read-only follows from that. Deflate
rather than stored keeps files small; its bytes are the same for the same
zlib, which is the reproducibility a release needs (the hash is taken
once, of the file published).

## S24 — 2026-11-19 — The Stilo library goes into a package packed, as `references/stilo.texlz`
`stilo init` (and so `stilo tutor`) writes the Stilo library into a
package as a packed package (S23), `references/stilo.texlz`, instead of
copying it into a `references/stilo/` folder. Its import is
`~/references/stilo.texlz/index.texl`, which the data and chart cells
write. The source stays plain files in `texl-lib/`, which becomes a
package with its own `package.texl` (packing needs one); the archive is
packed when a package is made (`library_archive()`), so the wheel ships no
binary and needs no build step. The example package commits the packed
library, and a test checks its entries against `texl-lib/`. A package
made before keeps its `references/stilo/` folder, which still works; there
is no fallback in the cells, as for S21 and S22. Instead `stilo init`, run
in a folder that is already a package, no longer refuses: it leaves
`package.texl` as it is and adds a missing `references/stilo.texlz`, so
moving a package over is `stilo init` and a search-and-replace of the
imports. This supersedes the
folder `references/stilo/` of S10 and S22.
*Reason:* the library is a reference the user does not edit, and a packed
package says so: it opens read-only, travels as one file, and shows that
Stilo's own references are packed packages like those Papiro will
release. Packing at `init`, deterministically, keeps one source for the
library and gives every package made by one Stilo version the same bytes.

## S25 — 2026-11-19 — A folder, or a packed package, reads as its `index.texl`; `?download` fetches a file
A read of a folder or of a packed package is redirected (`307`) to its
`index.texl`, by both forms (`/_api/files/` and the public URL), with or
without a final `/`, after `~` is expanded; a browser asking for HTML
still gets the web app. The CLI's loader does the same, returning the
index as the final URL, from one rule (`INDEX`, `Archives.is_folder`). So
`texl.import "~/references/steel-revA.texlz"` or `"~/references/steel/"`
imports the reference's main document. The server does not check that the
index exists. `index.texl` was already the main document of the Stilo
library and of the tutorial's references.

Since the path of a packed package now reads as its index, its file is
fetched with **`?download`**, which works on any file and sends it as an
attachment. This supersedes, in S23, the archive's own path serving the
file. The storage interface gets a tenth method, `read_target(path)`,
where a read leads (`~` and the index), which replaces the app's use of
`expand_home` for redirects; this changes the interface of S20 (pre-1.0;
`StorageWrapper` passes it on). Protocol 1, with the capability `index`;
a read of a folder answered `400` before.

*Reason:* importing a package by its name is what a reference is for, and
an archive shown as a folder should read like one. A redirect, not the
content, keeps the index the document at its real path, so its relative
imports resolve from its folder, as with `~` (S11). The download needs its
own address because a server cannot tell an import from a download by the
request; a query parameter keeps every path meaning one thing.

## S26 — 2026-11-20 — Which git ignore rules count when packing (amends S23)
`pack_package` leaves out the files git ignores, by these rules:

- **A package that belongs to a repository**, one whose working tree it is
  in and which does not ignore the package folder (or a folder above it):
  that repository's rules count, as before (its `.gitignore` files, those
  above the package included, and `.git/info/exclude`).
- **Otherwise** (no repository, or one that ignores the package folder):
  the package counts as the top of a repository of its own, so only the
  `.gitignore` files inside it count.
- Never the user's global excludes (as in S23).
- **Stilo's own library** is packed with no ignore rules at all
  (`gitignore=False`, a keyword of `pack_package`): `texl-lib/` is Stilo's
  source, nothing in it is private.
- **Packing refuses** (`ArchiveError`) when `package.texl` would be left
  out, ignored or excluded, instead of writing an archive that cannot be
  read as a package.

*Reason:* installed in a git-ignored virtual environment of a project
(Papiro's `.venv/`), the library was packed by the project's rules, which
ignore every file in it: `stilo init` wrote an empty
`references/stilo.texlz`. A rule that ignores the package folder itself
says the folder is not part of that repository, not that each file in it
is private. Papiro's releases (Papiro P5) pack a checkout whose top is the
package, where both cases give the same result; a package in a subfolder
of a repository keeps the repository's rules, `*.log` at its top
included.

## S27 — 2026-11-20 — Any file can be updated (protocol capability `rewrite`; supersedes part of S15)

Supersedes, in S15, "UPDATE stays for documents".

- **UPDATE takes any file**: a document or another file (a JSON file, an
  image, a PDF), with the same rules as a document: the file must exist
  (update never creates), the body replaces it whole, `If-Match` refuses a
  write over a change (`412`), read-only items and writes inside a packed
  package are refused (`403`). For another file the body is its bytes, of
  any type; the server never reads or runs it.
- **A capability, `rewrite`**, in `/_api/info`, says that a server does
  this. A server without it (an older Stilo, or another server of the
  protocol) answers `400` for a file that is not a document, as before;
  a client asks `info.has("rewrite")` first. Protocol 1: the change only
  adds.
- **The web app's client**: `transport.updateFile(path, text, etag)` takes
  a text or a `Blob`. The editor, the navigation pane and their commands do
  not change: Stilo itself still edits only documents.

*Reason:* extensions keep data beside the documents (issues, settings, a
glossary, a list of reviewed files), and the natural form for it is a plain
file, often JSON. Without UPDATE they could only create such a file once,
or delete and create it again, losing the ETag check, or they needed a
server extension for a simple save (found while building the extension
demo, 2026-11-20). S15 kept UPDATE for documents because only the editor
wrote files; extensions now write too. The ETag check protects other files
as it protects documents, and the server stays safe: other files are still
served by their public URL with their real type, sandboxed when they could
run scripts.

## S28 — 2026-11-20 — Panels open from a rail; the top bar holds actions
The buttons that open the right pane's panels are in a **panel rail**, a
narrow bar at the right edge of the window, between the top bar and the
status line, always shown: one button per panel, in `order` from the top,
with its badge under the icon; the open panel's button is pressed, with an
accent bar on the side that faces the pane. The **top bar** holds the
other buttons, those that run an action (`topBar` items), on its right.
Stilo's own panels come in this order: commands (with a list icon instead
of ⋮), errors, comments. The extension API does not change (`panels`,
`topBar`); only where Stilo draws them does.

*Reason:* a panel button and an action button behave differently (the
first stays pressed and opens one of several panels, like a tab; the
second runs once), and in one row they looked the same. A rail beside the
pane puts each toggle next to what it opens, as the side panels of Google
Docs and Outlook on the web do, and keeps room for extensions' panels
without crowding the title. Considered: one top-bar row in two groups
(weaker separation, crowds the bar), one toggle with tabs in the pane's
header (the panels are hidden while it is closed).

## S29 — 2026-11-24 — Hooks for notes and threads on a release (OnLabs D25)
OnLabs D25 puts review on Papiro in **threads**: discussions about one
cell of one release (a packed package, so open read-only), kept by Papiro
beside the package and shown by Papiro's extension in a **Threads panel**
of its own. The comments pane stays for the document's own comments
(Shift+F2). What Stilo gives such an extension, in general terms (a
single user's reviewer or annotation extension uses the same hooks):

- **A menu on a cell**, `editor/cell`: a right click, the menu key or
  Shift+F10 on a cell selects it (unless it is in the selection) and opens
  a menu of the commands put there with `menus.add`, run with
  `{line, cell}`, on read-only documents too. Stilo puts its own there
  (Edit, Change the cell type…; Cut, Copy, Paste; Insert above, below,
  Delete; Show the cell's comments), greyed out with the reason where they
  do not apply, as a Word or Excel user expects of a right click. The
  editor fires `cell-menu` (cancelable); the app shows the menu; a cell
  being edited keeps the browser's own menu.
- **Anchors are cell names in the file.** `editor.selection` is
  `{path, line, cell}`. In a read-only document the editor reports no
  name for a cell read without one: the name it gives such a cell is
  random and never written, so it would anchor nothing. A package to be
  reviewed must have named cells, which Stilo writes on every save.
- **Going to a cell**: `editor.goTo({path | uri, cell | line})` opens the
  document as a link does (one in a packed package too) and selects the
  cell by name; `editor.lineOf(cell)`. The `go-to` built-in uses it.
- **Writing a short rich text**: `ui.write(message, value)`, a dialog with
  the `rich` cell's own editor, resolving to the Markdown that cell
  stores, so messages are written as documents are.
- **Rendering a Texl text that is not open**: `editor.renderHtml(text,
  {url})` (and the editor module's `renderHtml`), the HTML of its cells as
  `renderedHtml()` gives it, sanitised, for a message or a preview in a
  panel.
- **The release of a document**: `tree.archiveOf(path)`, the innermost
  packed package on the path, and `transport.sha256(path)`, the SHA-256
  of a file's bytes computed in the browser, which is how D24 identifies
  a release.
- **Kept**: the comment providers (`comments.addProvider`), which Papiro
  will not use, stay for comments from elsewhere that belong in the
  comments pane (an issue tracker; Validation 6). Panels, badges and marks
  already did what a Threads panel needs.
- An example, `examples/extensions/review-notes.js` (Validation 11 in
  `docs/extensions.md`), keeps notes with a status on the cells of a
  release, tested in a real app.

The API version stays 1.0: the hooks only add, as `setBrand` and
`renderedHtml` did.

*Reason:* comments and threads are different things (one author's notes
in a source they edit; a discussion between parties on a frozen
release), so they get different panes, and Stilo provides only what any
panel about cells needs: acting on a cell of a read-only document, going
to it, writing and showing rich text, and knowing which release is open.
A right-click menu is where a Word or Excel user looks for "New
comment"; a stable anchor is the condition for a thread on revision A to
find its cell in revision B. Hashing in the browser makes the identity
the bytes the user has, not a server's claim (the ETag is also a
SHA-256, but a middleware or another server may differ). Considered:
mixing threads into the comments pane through the comment providers
(rejected by the founder: different things), a `dialog` slot for
arbitrary cell editors (more than a message needs), and rendering
through a hidden `<texl-editor>` (works, but leaks an engine per call).

## S30 — 2026-11-24 — No comments from outside the document
The comment providers (`comments.addProvider`, `comments.refresh`, the
`others` of each line in `comments.list`) are removed, with the editor's
`extraComments`, which existed only for them. The comments pane and the
margin's comment count show only the document's own comments, written in
its source. Supersedes the "comments from other sources" of S17 and the
"Kept" point of S29.

Discussions kept outside the document (Papiro's threads, an issue
tracker, a reviewer's notes) are shown by an extension in a panel of its
own, with marks on their cells (`editor.decorate`) and links to them
(`editor.goTo`), as `examples/extensions/review-notes.js` does
(Validation 6 and 11 in `docs/extensions.md`).

*Reason:* comments and discussions are different things (OnLabs D25):
one author's notes in a source they edit, against items with authors,
replies and statuses kept elsewhere. Mixing them in one pane blurs that,
and Papiro, the one known consumer, will not use the hook. The hooks of
S29 give an extension everything the providers gave, and more; one way to
show outside notes is simpler to keep and to explain. The API version
stays 1.0: Stilo is before 1.0, and no published extension uses the hook.

## S31 — 2026-12-18 — Stilo edits, versions, builds and releases (OnLabs D26, D27)
OnLabs D26 and D27 widen Stilo; they supersede OnLabs D18 where it keeps
revisions and release out of Stilo, and D24 where it keeps them in Papiro.
Stilo stays single-user (no accounts or permissions), but is no longer
indifferent to git, and release is no longer Papiro's only. Stilo gains,
built in this order (S32–S37), each as a built-in plugin through the
existing extension points (S17–S20) where it can be:

1. references management, `stilo refs` (S32);
2. version control on git, `stilo changes`, with the History and Conflicts
   panels of Papiro 0.2.0 (S33);
3. builders, `stilo build` (S34);
4. editing `.texlz` files (S35);
5. a native app, `stilo edit` (S36);
6. publishers, `stilo release` and `stilo publish` (S37);
7. the hooks Papiro's read-only review viewer needs, in general terms.

Milestone unchanged: Christmas 2026; if time runs short, 7, then 6, then
the PDF builder go after it.

*Reason:* OnLabs D26: the versioned, modular way of working of programmers
in the hands of every Stilo user, without an account; Papiro hosts.

## S32 — 2026-12-18 — References: listed in `package.texl`, installed flat, found by name
- **The list.** `package.texl` binds `references`, a namespace from the
  name documents import a reference by (a Swan name) to its reference id:
  `<% references = {stilo: "onlabs/stilo@0.13.0", steel: "kci/steel@revA"}
  %>`, one tag. `stilo refs add|remove` rewrite that tag only; the rest of
  the file is the user's. The server and the CLI read the tag as text,
  without running the document.
- **A reference id** is `<owner>/<name>@<tag>` on a packages forge, or a
  full URL of a release whose file is named `<name>@<tag>.texlz` (S37;
  fetching: `docs/forge-protocol.md`).
- **Installed flat**: `references/<name>@<tag>.texlz` (import name, tag),
  the release as it is (its SHA-256 unchanged). A reference's own
  references are installed in the same folder; two tags of one name may
  stand side by side. `stilo refs install` fetches what the list names and
  is missing; `add` and `remove` delete the files that no longer serve.
- **Found by name.** Texl joins an import path with the importing
  document's folder before the host sees it, so a host cannot tell
  `steel/…` from `./steel/…`. The rule therefore looks at the joined path:
  at its first segment, from the left, that names nothing (no file or
  folder, on disk or in a packed package), if the segment is a reference
  listed by the package around the folder before it, the path continues
  in `references/<name>@<tag>.texlz` of that package, else of its parent
  package (the package around its home's folder), with the tag from the
  importing package's list. A path that names something keeps its
  meaning, so every existing relative import still works; a path with `~`
  never uses the rule. One module, `src/stilo/server/refs.py`, shared by
  the server (a `307` redirect to the real path, as for `~`) and the CLI's
  loader, as `home.py` is.
- **Migration.** `stilo init` lists the library as `stilo:
  "onlabs/stilo@<version>"` and installs it as
  `references/stilo@<version>.texlz`; the data and chart cells, texl-lib,
  the tutorial and the examples import `stilo/index.texl`.
  `~/references/stilo.texlz/…` still works where that file is (a plain
  path).
- A `.texlz` build holds no references unless asked (S34).

*Reason:* OnLabs D26 and the founder's answers (refactoring response,
"Points left to the subproject sessions"). The rule on the joined path is
the only one a host can apply without a change to Texl; letting existing
paths win keeps every import that worked; the id in the list (not only the
tag) is what `stilo refs install` needs to fetch; taking the tag from the
importer lets each package of a chain pin its own.

## S33 — 2026-12-18 — Version control: `stilo changes`, on git
- Commands: `stilo changes list | commit -m | diff [file] | sync
  [--continue|--abort] | log | resolve <file> --keep mine|theirs | restore
  <file> [--from <commit>]`; at the top level `stilo clone <url>` and
  `stilo remote set <url>`. The group's name is provisional (OnLabs D26).
- Semantics of Papiro 0.2.0's `Scratch` (its P4, P6): a commit has a
  message only; sync is commit, merge, push, on one line of history;
  conflicts are resolved by the user; plain git remotes (D27). Release
  tags are written by `stilo release`, not here.
- The code is `Scratch` ported into `src/stilo/vcs/` (git through
  `subprocess`; no Python git library), used by the CLI and by a built-in
  server extension, `changes` (`/_api/x/changes/`), listed in
  `/_api/info` only when the folder is a git repository.
- The web app gets the **History** and **Conflicts** panels of Papiro
  0.2.0's extension as built-ins, through the panels and commands
  services, shown when the server lists `changes`.

*Reason:* the 0.2.0 code is tested and settled the hard cases; plain git
works with every host; a server extension keeps the protocol core
unchanged, so another server may leave version control out.

## S34 — 2026-12-18 — Builders: `stilo build`
- `stilo build [texlz|html|pdf] [path]`, `texlz` by default; `stilo
  pack` stays as an alias of `stilo build texlz`. `--with-references`
  puts the package's references into the `.texlz`.
- `html`: every document rendered to a static site, files copied, links
  between documents kept. `pdf`: proposal, the HTML build printed by a
  headless Chrome (still open; WeasyPrint is the alternative).
- Builders are a registry, extended by other packages through the
  entry-point group `stilo.builders`, as commands are through
  `stilo.commands`.

*Reason:* OnLabs D26 ("build" in CONCEPTS); one command for every output,
open to more builders by the same means as plugins' commands.

## S35 — 2026-12-18 — Editing a `.texlz` file
Opening a `.texlz` to edit it (as the root of `stilo serve`/`stilo
edit`) unpacks it into a temporary folder; every write rewrites the
archive, deterministically (`pack_package`), as Word does with `.docx`.
A `.texlz` inside a package's `references/` stays read-only (S23). An
edited release no longer matches its SHA-256.

*Reason:* OnLabs D26; a release is still the unchanged file, and the
SHA-256 tells an edited copy from it.

## S36 — 2026-12-18 — Native app: `stilo edit`, with pywebview
`stilo edit [path]` runs the server on a free local port and opens the
same web app in a native window (pywebview), with a file dialog to open a
`.texlz` or a package folder. It is a subpackage, `stilo.desktop`, a
client of the server; its dependencies are the extra `stilo-cli[app]`.
`stilo serve` is unchanged.

*Reason:* OnLabs D26; pywebview uses the system's web view, so the app
stays small, and the layout rule of `CLAUDE.md` (a desktop window as a
subpackage and an extra) already foresaw it.

## S37 — 2026-12-18 — Publishers: `stilo release`, `stilo publish`, `stilo login`
- `stilo release` sends a built `.texlz` with its tag to a packages forge
  and tags the commit; `stilo publish` sends an HTML build to a web host,
  or pushes it to a git branch.
- Forge and publishing speak a small HTTP protocol, written in
  `docs/forge-protocol.md` beside `docs/protocol.md` (OnLabs D27); Papiro
  will implement it. The tests run against a small local fake.
- Credentials are kept per remote by git's credential helper; `stilo
  login [service]` stores them. Papiro is the default service.

*Reason:* OnLabs D27: Stilo useful without Papiro, and any company able to
host its own forge.

## S38 — 2026-12-18 — Builders as built: rendered in Python, PDF by WeasyPrint
Settles S34's open point on PDF, and how pages are made.
- `stilo build html` and `pdf` render in Python, not in a browser: the
  CLI's engine (`stilo render`), the editor's rules for cells (which
  output is Markdown, hidden cells left out, undefined values marked)
  ported to `stilo.cli.builders`, Markdown by markdown-it, HTML
  sanitised by nh3, equations typeset by ziamath as SVG (no script in a
  page, and a PDF printer draws them), the document font shipped in the
  package. A page differs from the editor's view only in details (the
  equations' font).
- PDF: WeasyPrint, an optional dependency (`stilo-cli[pdf]`), as it needs
  system libraries; without it `stilo build pdf` says how to install it.
  No headless Chrome.
- A document builds to one file that stands alone (`report.html`, its
  style and fonts inside; `report.pdf`); a folder to `<folder>-html/` or
  `<folder>-pdf/`, a page or PDF per document at the same path, other
  files copied (HTML), links between documents kept. An existing output
  folder is replaced only if it is an earlier build.
- `stilo pack` is `stilo build texlz`, so it now leaves out the
  installed references (S32) unless `--with-references`.

*Reason:* the founder's choice (2026-12-18, Step 3): no browser needed to
build, and one Python package for every builder; the price is a second
implementation of the cells' view rules, kept small and tested.

## S39 — 2026-12-18 — The native window as built: Qt on Linux
Completes S36.
- The extra `stilo-cli[app]` is `pywebview` on Windows and macOS (their
  system web views) and `pywebview[qt]` on Linux: pywebview's GTK needs
  PyGObject, which pip builds only against the system's development
  headers; Qt's wheels install anywhere, at the price of size (about
  500 MB).
- `stilo edit [path]` opens a folder, a `.texlz` (edited, S35) or a
  document (in its package), served as `stilo serve` serves it (one
  shared `open_target`), on a free local port in a thread. A File menu
  opens another; unsaved changes are asked about before leaving.

*Reason:* a window that installs with one `pip install` on every system;
a smaller Linux install (GTK) can come later if it matters.

## S40 — 2026-12-18 — Publishers as built: forge protocol version 1
Completes S37.
- The forge protocol (`docs/forge-protocol.md`, version 1): HTTP Basic
  with a user name and a token; `GET /whoami`; releases sent with `PUT
  …/releases/{tag}` and their SHA-256, refused with `409` if the tag
  exists; `GET …/releases` lists them; a site is sent as one zip, `PUT
  /sites/{owner}/{name}`, and replaces the last one.
- `stilo release` sends the package without its installed references;
  in git it needs a committed package and tags the commit
  `<name>@<tag>` (the reference id's name and tag, so several packages
  can share one repository).
- `stilo publish --branch` pushes a commit of the site on top of the
  branch without touching the working copy (a temporary index).
- Credentials are only ever kept by git's credential helper (`git
  credential approve`); with none set, `stilo login` refuses rather
  than store them itself.

*Reason:* the smallest protocol a company can host with any web
server; no secrets in Stilo's own files.

## S41 — 2026-12-18 — Hiding Stilo's own panels and commands
- Every registry of visible contributions (`panels`, `topBar`, `status`,
  `views`) and `commands` get `hide(id)`, returning `dispose()`: the
  item, Stilo's own too, is left out of lists, `get`, menus and keys
  until disposed. Extension API 1.1.
- A read-only review viewer (Papiro's, OnLabs D28) is an extension of
  the web app: `tree.readOnly` for everything, `hide` for what it never
  offers, its brand and a Threads panel. Checked by Validation 12
  (`web/test/review-viewer.test.js`); nothing else was missing.
- A command that only does not apply stays greyed out with its reason;
  hiding is for what a front end never offers.

*Reason:* OnLabs D28: Papiro's viewer built from Stilo's code, through
the public API alone, with hooks in general terms (S17).

## S42 — 2026-12-21 — The commands in a menu bar; one ⋮ menu by touch
Supersedes the commands panel (S17, S28) and the native File menu (S36,
S39).
- The commands are in a **menu bar**, a row at the top of the window: a
  menu per command `group`, with lines between `section`s (new, extension
  API 1.2). The commands panel is removed; F1 opens the first menu.
- The menus that do not fit in the width are sub-menus of a last menu, ⋮.
  Where the main pointer is a finger (`pointer: coarse`), the whole menu
  is the ⋮ button, in the top bar, and the row is not there. Sub-menus
  unfold in place, one at a time, rather than fly out to the side.
- The window of `stilo edit` has no native menu: the web app adds Open
  folder…, Open file…, Open in browser and Quit to its File menu when the
  page runs in that window (`window.pywebview`).

*Reason:* the founder's choice (2026-12-21): Word and Excel users look for
a menu bar. Folding in place works without hovering and on a phone's
width. One menu for the window and the page takes the theme's colors; the
native one was white on white, unreadable, on the founder's computer.

## S43 — 2026-12-21 — The wordmark in the menu bar; the navigation pane at full height
Refines S42.
- The brand is at the left of the menu bar: `¶stilo`, the product's mark
  on www.onlabs.org, in its monospace font and orange (theme tokens
  `--brand-font`, `--brand`). On a touch screen, without a menu bar, it is
  in the top bar. `topBar.setBrand` keeps its name and replaces it in both.
- The navigation pane goes from the menu bar to the status line; its bar is
  as high as the top bar and in line with it, and starts with a button that
  closes the pane. The top bar covers the content only, and has the button
  that opens the pane while it is closed.

*Reason:* the founder's choice (2026-12-21): the same mark on the site and
in the program, and each button beside what it closes.

## S44 — 2026-12-21 — Several documents open, in tabs
- The top bar holds a tab per open document. A document opened, from the
  navigation pane or by a link, gets a tab, or goes to the one it has.
  Leaving a document no longer asks about unsaved changes; closing it does.
- Every open document keeps its own `<texl-editor>`, hidden while another
  is shown, so that nothing of it is lost; shown again it is rendered
  again, as what it imports may have changed.
- `document` and the services on it (`editor`, `errors`, `comments`,
  `variables`) stay about the one document shown; `document.list` has them
  all (extension API 1.3). Existing extensions keep working.
- The address names the document shown only. The open tabs are not kept
  over a reload of the page (open, to decide).
- The keys are Alt+W and Alt+Page Up/Down: browsers keep Ctrl+W, Ctrl+Tab
  and Ctrl+Page Up/Down for their own tabs.

*Reason:* the founder's choice (2026-12-21): a report is written with the
documents it takes its values from open beside it.

## S45 — 2026-12-21 — Text files are edited in the source editor
- A file that is not a Texl document opens in a tab as a document does, in
  `<text-file-editor>`: the CodeMirror editor of the cells
  (`code-editor.js`, shared with `TextCell`), with line numbers and the
  language of the file's name. It has the part of `<texl-editor>`'s
  interface that the services use, so they treat both alike;
  `document.kind` (extension API 1.4) tells them apart.
- Languages come from `@codemirror/language-data`, each loaded when a file
  first needs it. A click opens as text the files known by name (a
  language, or a short list of plain ones); images, SVG included, PDFs and
  unknown files open in the browser as before, with **Edit as text** in
  their menu.
- The address is `/?file=<path>`: `/<path>` is the file itself for every
  client (the protocol), and stays so. The protocol does not change.
- Only text in UTF-8 is opened, and what is not edited is written back as it
  was (line breaks, byte order mark), so that opening a file cannot damage
  it.

*Reason:* the founder's request (2026-12-21): a package holds data, notes
and scripts beside its documents, to be edited in the same place and with
the same editor.

## S46 — 2026-12-21 — The manifest is `stilo.toml`, configuration only (was `package.texl`)
- A **package** is a folder with a `stilo.toml`, in TOML: `[package]` with
  `name` and `stilo_version` (was `package_name`, `stilo_version`), and
  `[references]`, a line `<import name> = "<reference id>"` for each. An
  empty file is enough. This supersedes the manifest's name and format in
  S21, S23 and S32; the home rule, `~`, reference ids and how a reference is
  found do not change.
- It is no document: text about a package goes in its `index.texl`, a value
  documents share in a document they import. The one Stilo wrote itself, the
  tutorial's folder, is now in the copy's `references/tutorial/folder.texl`.
- `package.texl` is no longer read, with no fallback, as in S21: two names
  would blur the home rule. `stilo init` says so when it finds one, and only
  `stilo tutor` still recognises it, to propose `--reset`. Packed packages
  that hold one do not open and must be packed again; the list of references
  (S32) was never in a published version, so no published package loses one.
- Read with Python's `tomllib`; `stilo refs` and `stilo init` change it with
  `tomlkit` (a new dependency), entry by entry, so the user's comments and
  other keys stay. A file that is not valid TOML is reported and never
  written over.
- `stilo build html` leaves `stilo.toml` out of the site: it is for Stilo,
  not for readers.

*Reason:* the founder's choice (2026-12-21): the manifest mixed
configuration with text that had no function. TOML is a known format for
configuration, which Stilo and other programs read without parsing Texl. It
is done before 0.13, the first version with references by name, so that
users migrate once.

## S47 — 2026-12-21 — `stilo build [path] [--format FORMAT]`

- `stilo build` takes the path first and the format as an option:
  `stilo build [path] [--format texlz|html|pdf] [-o OUT]` (`-f` for
  short), in place of `stilo build [texlz|html|pdf] [path]` (S34).
  Without `--format` it builds the `.texlz`; without a path, the current
  package: the nearest folder at or above the current folder that holds
  `stilo.toml` (the current folder if none does), not the current folder
  itself. `stilo pack` takes the same default path.
- A `Builder`'s `add_arguments` adds options only; `stilo build` adds the
  path and `-o`, and `run` gets them as `path` and `output`. An option
  two builders add with the same flags is shared; an option the chosen
  format does not have is refused, not ignored. Plugin builders written
  for S34 (with a positional argument) must change.

*Reason:* the founder's choice (2026-12-21): what is built comes first,
and the common case, packing the package one is working in, needs no
argument from anywhere inside it.

## S48 — 2026-12-22 — `stilo build` makes a `.texlz` only; no sites, HTML or PDF

Applies OnLabs D30. Supersedes S38 and S47, S34 on formats and builders, and
S37 and S40 on `stilo publish` and sites.
- `stilo build [path] [-o FILE] [--with-references]` packs a package. Gone:
  `--format`, the HTML and PDF builders with their dependencies (`nh3`,
  `markdown-it-py`, `ziamath`, the extra `pdf`), `stilo publish`, the forge
  protocol's sites, `stilo pack` (the same as `stilo build`), and the builders of
  other packages (`Builder`, `BUILDERS`, `stilo.builders`).
- A command or option that is gone says what to use, or that it is gone for now
  (`REMOVED`), and does nothing. The code stays in git history.
- A build and a release leave out every installed reference, a reference's own
  included; before, those were packed.
- The credentials for a forge go only to its scheme, host and port, also after a
  redirect; `urllib` alone sends them on.

*Reason:* D30: fewer things to build and explain. A group for plugins that make
a format has no use while there is one format; commands from other packages
(`stilo.commands`) can still make any.

## S49 — 2026-12-22 — A folder as a packages forge

- A forge is a web address or a folder (a path or `file://`), with the same
  commands. The folder holds the protocol's addresses as files,
  `packages/<owner>/<name>/releases/<tag>`, and `releases/index.json`, the
  answer of the protocol's list. Where a web forge has no such list, the client
  tries that file: so a static web server that offers the folder is a forge to
  read from.
- `index.json` gives the order and the dates, never the files. A release the
  list lost is put back last, without a date; if a date is missing and there
  are several releases, "the latest" is not guessed: Stilo asks for a tag.
- A release takes its name by a hard link, refused if the name exists; without
  hard links, by a look and a rename under a `.lock` file.
- The forge's folder is never created, so an unmounted drive is an error; names
  that would lead outside it, or that Windows cannot keep, are refused.

*Reason:* D30: Stilo complete without Papiro, offline and with no account. What a
shared or synchronised folder cannot guarantee is in `docs/forge-protocol.md`.

## S50 — 2026-12-22 — The package's forge: `forge` in `[package]`, `stilo forge`

- `--forge`, then `forge` in the table `[package]` of `stilo.toml`, then
  `$STILO_FORGE`; no default. `stilo forge set` writes it, `stilo forge` shows it
  and where it is set. It supersedes S37's "Papiro is the default service".
- An address with a user name or password is refused. A relative folder stays
  relative to the package; a folder inside the package is refused, as releases
  would hold it. `forge set` says that a folder's path goes into every release.
- **A reference's own references** come from the forge its `stilo.toml` names, if
  a web address, else from the forge it came from. A folder or a `file://`
  written by someone else is never opened; the user can add that release by
  hand.

*Reason:* D30. A web address in another's package is reasonable to follow, as git
gives credentials only for their own host; a path is about another computer, and
opening it would let a package choose which local files Stilo reads.

## S51 — 2026-12-22 — References by owner and name, as npm's scoped packages

The founder's choice (2026-12-22), in place of D30's hashes and aliases (to be
superseded in the coordination folder). Supersedes S32 on the list, the files and
the names, and S24 on where the library is.
- `[references]` lists `"<owner>/<name>" = "<tag>"`: one tag of a package, no
  alias. A release given by its URL has the URL as its value, and its host as
  owner (`file` for `file://`).
- It is installed as `references/<owner>/<name>@<tag>.texlz`, the release as it
  is, and imported as `<owner>/<name>/…`, without the tag, found by the rule of
  S32 with two segments in place of one. The library is `onlabs/stilo/…`.
- `stilo refs add <id>` replaces the tag listed; without a tag it takes the
  latest release and lists its exact tag. No `--as`, no `update`.
- Two different releases for one file (two forges, or two URLs of one host) are
  refused. Nothing is written unless everything was fetched.
- **No hash is recorded**: a release changed on a folder forge is not noticed.
- **Lists of Stilo 0.13** (`steel = "kci/steel@revA"`) are still read, with their
  imports (`steel/…`), and never rewritten: releases made then cannot change, and
  documents import by those names. `stilo refs install` puts the files in the new
  place and deletes the old ones, unless a document imports one by its path.
- Stilo gives the library's earlier versions too while their functions are the
  same (`SAME_LIBRARY`: 0.13.0), so packages and releases made then stay offline.

*Reason:* the owner in the path tells apart the releases that 0.13.0 confused
(`alice/steel@r1` and `bob/steel@r1` were one file, and a reference silently read
the other's data), with names people can read in the navigation pane and in an
import, and nothing new to learn: no hash, no alias, no second command.
