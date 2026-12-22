# The web app

*`web/`: the user interface around the editor. Lit 3 web components in
plain JavaScript, bundled by Vite. The editor itself, `web/src/editor/`, has
its own page: [The editor](editor.md).*

## Modules

| Module                         | Role                                                 |
|--------------------------------|------------------------------------------------------|
| `src/main.js`                  | Entry point: loads the theme CSS, the editor and the app; exports `startStilo` and `API_VERSION` |
| `src/start.js`                 | `startStilo()`: starts the app with extensions ([below](#extensions-startstilo-and-extensions)) |
| `src/components/stilo-app.js`  | `StiloApp`, `<stilo-app>`: the shell. Creates and provides the services, the layout, link clicks |
| `src/components/menu-bar.js`   | `<menu-bar>`: a menu per command group, those that do not fit in ⋮; the Extensions menu |
| `src/components/brand.js`      | The brand and its style, for the menu bar and the top bar |
| `src/components/top-bar.js`    | `<top-bar>`: the tabs, one per open document, the status (`ui`), the items of `topBar`; on a touch screen, the ⋮ menu |
| `src/components/panel-rail.js` | `<panel-rail>`: the panel rail at the right edge, a button per panel (`panels`), with its badge |
| `src/components/nav-pane.js`   | `<nav-pane>`: the tree of folders and files (`tree`), its menus (`menus`) and keys (`keys`) |
| `src/components/context-menu.js` | `<context-menu>`: a menu at a point of the window, or hanging from a title of the menu bar (`drop`); sub-menus unfold in place |
| `src/components/move-dialog.js` | `<move-dialog>`: Move to…, choosing a folder       |
| `src/components/stilo-dialog.js` | `<stilo-dialog>`: a modal dialog (the `ui` service's `dialog`, `confirm`, `prompt`) |
| `src/components/comments-pane.js` | `<comments-pane>`: the comments of each line (`comments`) |
| `src/components/errors-pane.js` | `<errors-pane>`: the errors of the document (`errors`) |
| `src/components/variables-pane.js` | `<variables-pane>`: the names the document binds and their values (`variables`) |
| `src/components/shared.js`     | Shared styles (`base`) and icons for the components |
| `src/core/`                    | The core services (S17): `createStilo()`, `Service`, `StiloController`, `<stilo-provider>`; `commands`, `keys`, `menus`, `ui`, `panels`, `topBar`, `status` (`registry.js`), `errors`, `variables`, `comments`, `editor`, `document`, `router`, `tree`, `extensions` |
| `src/builtins/`                | Stilo's own contributions, registered through the services: `commands.js` (commands, keys, menus), `panels.js` (the right pane's panels), `go-to.js` (going to a place the errors or comments pane points to), `files.js` (the commands on files and folders), `documents.js` (closing a document, going to the next one); `index.js` (`activateBuiltins`) |
| `src/api.js`                   | The protocol client, `Transport`: the only module that talks to the server |
| `src/builtins/packages.js`     | Package folders in the navigation pane: their icon, a `tree.decorate` provider |
| `src/builtins/server.js`       | What the server says, applied through the services: its read-only items (a `tree.readOnly` provider) and its asking for a login (a transport middleware) |
| `src/builtins/desktop.js`      | Open folder…, Open file…, Open in browser and Quit in the File menu, in the window of `stilo edit` only (`window.pywebview`) |
| `src/route.js`                 | Browser address ↔ `{root, doc}`                     |
| `src/theme.js`, `src/theme.css` | Light and dark theme, design tokens               |

## The core: `src/core/`

The app's state and behaviour live in **core services**
([S17](../DECISIONS.md)); the components only show them and call them.
Stilo's own commands and panels are registered through the services, as
an extension's will be, so the services are complete: nothing of Stilo
goes around them. Extensions reach them through `startStilo` and the
`extensions` service ([below](#extensions-startstilo-and-extensions));
[Extensions](extensions.md) is the guide and the reference of every
hook.

- `createStilo({transport?})` (`core/index.js`) builds the `stilo` object,
  the services of one app: `transport` (a `Transport`, below),
  `commands`, `keys` and `menus` (see [Commands](#commands-keys-and-menus)),
  `ui`, `panels`, `topBar` and `status` (see
  [The window](#the-window-ui-panels-topbar-and-status)), `errors`
  (see [Errors](#errors-errors)), `variables` (see
  [Variables](#variables-variables)), `comments` (see
  [Comments](#comments-comments)), `editor`, `document` and `router` (see
  [The document](#the-document-editor-document-and-router)), `tree` (see
  [The tree](#the-tree-tree)), `extensions` (see
  [Extensions](#extensions-startstilo-and-extensions)), `changes` (see
  [Versions](#versions-changes)), and `apiVersion`.
  Some listen
  to others (the errors to the editor, for instance), so `createStilo`
  makes them in order.
- Stilo's own contributions are in `src/builtins/`, as `activate(stilo)`
  functions that register them through the services, as an extension
  would; `<stilo-app>` runs them once on its `stilo` object
  (`activateBuiltins`).
- `Service` (`core/service.js`) is their base: an `EventTarget` with
  `on(name, listener)`, which returns a function that stops listening,
  `emit(name, detail)`, and `changed()`, which fires `change` after every
  change of state.
- `<stilo-app>` creates the `stilo` object (or takes one set as its `stilo`
  property before it connects) and provides it by Lit context
  (`@lit/context`, `stiloContext` in `core/context.js`). An element inside,
  at any depth and through shadow roots, gets it with a `StiloController`:

  ```js
  this._stilo = new StiloController(this, (stilo) => [stilo.errors]);
  // this._stilo.stilo is the object; a change of stilo.errors renders again
  ```

- `<stilo-provider .stilo=${stilo}>` provides a `stilo` object to what is
  inside it, without the app: for tests and for front ends composed of
  Stilo's components.

## Extensions: `startStilo` and `extensions`

An **extension** is a plain object (S17):

```js
export default {
    id: "word-count",          // lowercase letters, digits, dashes
    apiVersion: "1.0",         // the API version it was written for
    activate(stilo) {          // may be async
        stilo.commands.register({ id: "word-count.count", label: "Count words", group: "Document", run: () => {} });
    },
    deactivate() {},           // optional: what dispose() does not undo
};
```

`startStilo({target, extensions, transport})` (`src/start.js`, exported by
the package) creates the services (`createStilo`), activates Stilo's own
contributions, reads the server's info (`info.load()`), then activates the
extensions in order, and appends a `<stilo-app>`
to `target` (`document.body` by default); it resolves to the app. Stilo's
own `index.html` calls `startStilo()`.

The **`extensions`** service (`core/extensions.js`) does the work:

| Member             | Is or does                                          |
|--------------------|-----------------------------------------------------|
| `activate(ext)`    | Checks and activates an extension; resolves to whether it was |
| `deactivate(id)`   | Its `deactivate()`, then undoes every registration it made |
| `list()`, `get(id)` | The active extensions (Stilo's own contributions are not listed) |
| `failures`         | `{id, reason}` of each extension not activated     |

An extension is skipped, reported in the console and the status, with
whatever it registered undone, when it has no `activate`, its id is not
valid or taken, its `apiVersion` does not match (`API_VERSION`, now
`"1.4"`: the same major version, a minor version up to this one), or its
`activate` throws.

`activate` gets a **scoped `stilo`**: the same services, through a proxy
that records each registration (the table `REGISTRATIONS`: `commands.register`
and `commands.hide`,
`keys.bind`, `menus.add`, `register`, `replace` and `hide` of `panels`, `topBar`,
`status` and `views`, `panels.setBadge`, `transport.use`, `decorate`, `filter` and `readOnly` of
`tree`, `editor.decorate`, the listeners of its
`settings`, and every service's `on`), so
`deactivate(id)` undoes all
of them, the latest first (of the badges, an extension's latest on each
panel: a `dispose()` with a `key` replaces the record of the one before);
a `dispose()` the extension calls itself is not
undone twice. The ids of its commands, panels, views and top-bar
and status items
must start with `<id>.`; another is refused (and an `activate` that does
it fails). `replace` may take the place of one of Stilo's own, and
`hide` may hide one of Stilo's own (S41).

The menu bar ends with an **Extensions** menu, listing the active
extensions and, in the danger colour with the reason as tooltip, those
not activated; it shows only while there is one, so nothing changes for
users of Stilo alone. The object also holds what an element needs, so an
extension imports nothing from Stilo: `html`, `css`, `svg`, `LitElement`,
`StiloController`, `TexlCell`, `styles.base` (the shared styles of
`components/shared.js`), `apiVersion`, and its own `settings`.

**`cells`** registers cell types (`register(CellClass)`, through the
editor's `registerCell`) with their "Make it …" command and key; disposing
removes the command, while the type stays known to the editor (a custom
element cannot be undefined). `types()` lists them.

## The window: `ui`, `panels`, `topBar` and `status`

**`ui`** holds what the window shows around the document, each with a
getter, and changes it in its methods:

| State     | Meaning                                   | Changed by |
|-----------|-------------------------------------------|------------|
| `status`, `level` | The message in the top bar ("Saved", an error), or `""`; how it reads, `info`, `warning` or `error` (coloured) | `notify(message, {level})` |
| `navOpen` | Whether the navigation pane is open       | `setNavOpen(open)`, `toggleNav()` |
| `pane`    | The id of the panel open in the right pane, or `null` | `openPane(id)`, `togglePane(id)` |
| `menuOpen` | Whether a menu of the menu bar is open (which one is the bar's) | `setMenuOpen(open)`, `toggleMenu()` |
| `source`  | The document's text shown read-only in place of the editor (Show source), or `null` | `setSource(text)` |

**Dialogs.** `<stilo-app>` shows the dialogs of `ui` (it is their view,
`setDialogView`), modal, over the window, one at a time (the latest on
top, `currentDialog`); the window's shortcuts are off while one is open,
and closing it gives the focus back.

- `dialog(render)` shows `render(close)`, a Lit template, and resolves to
  the value given to `close(value)`; Escape closes it with `undefined`.
  Without a view for dialogs, it rejects.
- `confirm(message, {ok, cancel, danger})` asks a question with two
  buttons ("OK" and "Cancel" unless named; `danger` colours OK) and
  resolves to whether the user agreed; Enter agrees, Escape does not.
  Stilo's own: "Discard", "Delete" (danger), "Save", "Rename".
- `prompt(message, value, {ok, cancel})` asks for a text and resolves to
  it, or `null`.
- `write(message, value, {ok, cancel})` asks for a short rich text (a
  message, a note) with the editor of `rich` cells (S29): a `rich` cell
  element in edit mode, its toolbar and keys included. OK or Ctrl+Enter
  resolve to the text as the Markdown a `rich` cell stores; Cancel or
  Escape to `null`. `value` is Markdown too.

Without a view for dialogs (a front end that shows none), `confirm`,
`prompt` and `write` use the browser's (`write` asks for the Markdown
itself). The dialogs' forms take the styles of
`<stilo-dialog>`: `.message`, an input, `.rich-text`, `.buttons` with `button.primary`
(`.danger`) and `button.secondary`.
`settled()` resolves when the window shows the latest state, e.g. the
navigation pane after `setNavOpen(true)` or the editor after
`setSource(null)`; the app that renders the window sets how
(`setSettle`).

**`panels`** holds the panels of the right pane:

```js
stilo.panels.register({
    id: "comments",                      // an extension's: "<extension-id>.<name>"
    label: "Comments",                   // the button's name
    icon: commentsIcon,                  // a Lit template (SVG)
    order: 30,                           // buttons in the rail, from the top
    render: (stilo) => html`<comments-pane></comments-pane>`,
});                                      // returns dispose(); a taken id throws
stilo.panels.setBadge("errors", { text: "2", label: "2 errors", tone: "danger" });
```

`setBadge` works on any panel and returns the function that takes that
badge away, if it is still the one shown; an extension's badges, on its
own panels or on Stilo's, go when it is deactivated.

`<panel-rail>`, a narrow bar at the right edge of the window, always
shown, has a button per panel, in `order` from the top, with its badge
(the text under the icon, coloured by its tone); a click toggles it
(`ui.togglePane`), and the open panel's button is pressed. Only panels go
there; buttons that run an action are `topBar` items (S28). `<stilo-app>` renders the open panel's
`render(stilo)` in the right pane: a panel of one element fills the
pane's height (Stilo's own scroll their list inside it); a panel of
several elements (a header, then the content) stacks them from the top,
and the pane scrolls. Stilo's panels are registered by
`builtins/panels.js`: errors (20), comments (30),
variables (40); the
errors badge is their count, which `builtins/panels.js` sets whenever
it changes.

`panels`, `topBar` and `status` are **registries** (`Registry`,
`core/registry.js`): items by id, listed by `order`, then in the order
added. `register(item)` refuses a taken id; `replace(id, item)` puts
another item in the place of one (an extension's panel instead of
Stilo's comments panel, say). An id holds a stack: the latest shows,
and the `dispose()` of each registration or replacement takes it out,
bringing back the one before. `hide(id)` hides an id, registered yet or
not, until every `hide` of it is disposed: `list()` and `get(id)` leave
it out, so the rail has no button for a hidden panel and an open pane
with its id shows nothing. `commands.hide(id)` does the same for a
command: the menu bar and the menus leave it out, and its keys do
not run it (a key the editor handles itself, an editing key, stays the
editor's; in a read-only document those do nothing anyway).

```js
stilo.topBar.register({ id: "login.user", order: 10, render: (stilo) => html`Ada` });
stilo.status.register({ id: "word-count.words", render: () => `${words} words` });
stilo.status.changed();                  // render the items again
```

**`topBar`** items show on the right of the top bar: the place for
buttons that run an action (a panel's button is in the panel rail).
Its **brand**, at the left of the menu bar (of the top bar on a touch
screen; `components/brand.js`, S43), is the wordmark "¶stilo" until `topBar.setBrand(render)` sets another: `render(stilo)`, like
an item's, gives a Lit template (the name of a product that embeds
Stilo, a link to its home page with a `title`), shown inside `.brand`,
whose font it keeps and whose colour a link inherits. Brands stack:
the latest shows, and the `dispose()` it returns brings back the one
before; `topBar.brand` is the shown one's `render`, `null` for Stilo's.
**`status`** items show in the **status line** at the bottom of the
window, right-aligned, as in Word; the line shows only while it has
items, so without extensions the window is as before. An item's
`render(stilo)` is called again when its registry changes (`changed()`),
or it renders an element that follows the services itself.

## The server: `info`

The `info` service holds what the server is and can do (protocol v1),
read once (`load`, which reads it only the first time it is called):
by `startStilo` before it activates the extensions, so an extension can
ask `has` and `hasExtension` in its `activate`, or, in a front end that
does not use `startStilo`, when `<stilo-app>` connects. A `401` to this
request does not ask the user to sign in (the app and its dialogs are not
there yet); the app's first request after it does:

| Member | Is or does |
|--------|------------|
| `protocol` | The protocol version the server speaks (0 for a server without `/_api/info`), `null` until read |
| `server` | `{name, version}`, or `null` |
| `capabilities`, `has(name)` | What it can do (`files`, `tree`, `folders`, `move`, `upload`, `rewrite`, `trash`, `home`, `archives`, `index`); `has` is `true` until the info is read, or if it cannot be (`error`), so nothing is greyed out for nothing |
| `extensions`, `hasExtension(id)` | The server's extensions, with endpoints under `/_api/x/<id>/` |

Stilo's commands that need a capability are greyed out without it, with
the reason: New folder… and deleting a folder (`folders`), Upload files…
(`upload`), Rename and Move to… (`move`). The server's read-only items
(`readOnly` in the tree) are a read-only provider of the `tree` service
(`builtins/server.js`), so they get the lock, the disabled commands and
the read-only editor like any other. An item outside the navigation root
is not in the tree: the server still refuses it, with `403`.

## Versions: `changes`

The `changes` service (`core/changes.js`; S33) holds the versions of the
served folder, through the server extension `changes`
([protocol](protocol.md#version-control-extension-changes)): `available`
(the server's info lists it), `status`, `history` (`local`, `synced`),
`conflicts` (while a sync is stopped), `fetchError`, `busy`, `error`;
`refresh({fetch})`, `changeOf(path)`, `enabled()` (`true` or why not),
`commitFiles(commit)` and `loadCommit`, `showMore()`; the operations
`commit(message)`, `sync(message?)` (a conflict throws an `ApiError` whose
`body.conflicts` lists the files), `resolve(body)`, `finish()`, `abort()`,
`restore(path, from?)`. It fires `change`, and `files` after an operation
that changed files on disk.

`builtins/changes.js` registers, through the services, the commands
`changes-commit` (Commit…), `changes-sync` (Sync) and `changes-history`
(group Versions; greyed out with the reason when the server keeps no
versions), and, once the info lists `changes`: the panels
`changes.history` (`<history-pane>`: Save, Commit…, Sync; the changes
since the last commit, each with undo; the commits not synced and those
on the remote, each opening to its files, each with restore) and
`changes.conflicts` (`<conflicts-pane>`: keep mine, the remote's or both
for each conflict, or edit the text; Finish sync, Abort sync), their
badges, the navigation pane's marks (A, M, D; C for a conflict, whose file
is read-only until resolved) and a status line. It reads the state again
after a save, on opening a document, on a change of the tree, and, asking
the remote too, when the History panel opens; after a sync or a
resolution it refreshes the tree and reads the open documents without
unsaved changes again (`document.refresh`).

## Settings: `settings`

`settings` keeps settings in the browser (`localStorage`), as JSON, by
namespace: `get(key, fallback)`, `set(key, value)`, `remove(key)`,
`keys()`; `change` (`{key, value}`) after a change, also one made in
another tab. The app's is the namespace `stilo`; an extension's
`stilo.settings` is its own, named by its id (`scope(id)`; stored as
`stilo.ext.<id>.<key>`), and its listeners stop when it is deactivated.
Where the browser keeps nothing, settings last as long as the page.
Settings stored in the folder are left for later (S17).

## Errors: `errors`

The `errors` service holds the errors of the open document's latest
rendering, the editor's `DocumentError`s ([API](component/api.md)):

| Member          | Is or does                                             |
|-----------------|--------------------------------------------------------|
| `list`          | The errors, as the editor gives them                   |
| `count`         | How many undefined values were returned, all together  |
| `current`       | The key of the error pointed out, or `null`            |
| `set(list)`     | Takes the errors of a new rendering (the editor's `errors-change`) |
| `clear()`       | Forgets them, when another document opens               |
| `show(key)`     | Points one out and opens the errors panel (the editor's `error-click`) |
| `goTo(place)`   | Fires `go-to` with `{line}` in the open document, or `{uri, line}` in another |

`<errors-pane>` shows `list`, highlights and scrolls to `current`, and calls
`goTo` on a click. `builtins/go-to.js` handles `go-to`: it selects that
line, opening the other document first if needed.

## Variables: `variables`

The `variables` service holds the names the open document bound in its
latest rendering, with their values: the editor's `data` (Texl's, the
values converted to JavaScript; [API](component/api.md)). The `texl`
namespace every document binds is left out.

| Member          | Is or does                                             |
|-----------------|--------------------------------------------------------|
| `list`          | `[{name, value}]`, in order of name (`x2` before `x10`) |
| `set(data)`     | Takes the names of a new rendering (the editor's `data-change`) |
| `clear()`       | Forgets them, when another document opens              |

`core/variables.js` also exports how a value is shown: `valueKind(value)`
(`"number"`, `"text"`, `"boolean"`, `"nothing"`, `"undefined"`,
`"function"`, `"promise"`, `"namespace"`, `"list"`, `"tuple"`, `"other"`),
`isContainer`, `children(value)` (`[{name, value}]`: a namespace's members
by name, a list's or tuple's items by index from 0) and
`describeValue(value)` (one line: `"text"` in quotes, `TRUE`, `Nothing`,
`List of 3`, …).

`<variables-pane>` shows `list`, one row per name; a namespace, list or
tuple unfolds on a click, its own containers folded, and everything starts
folded. What is unfolded stays so while the document changes, and folds
again when another document opens. It shows at most 200 values of one
container, then how many more there are.

## Comments: `comments`

The `comments` service holds the cell comments of the open document, read
from its text (`<!--[ ... ]-->` in each cell). Discussions kept outside the
document (threads, issues) are not comments: an extension shows them in a
panel of its own, with marks on their cells (S30).

| Member          | Is or does                                             |
|-----------------|--------------------------------------------------------|
| `list`          | `[{line, comments}]`: every line (from 1) with the texts of its comments, maybe none |
| `line`          | The line pointed out, or `null`                        |
| `read(text)`    | Reads them again, on opening the document and on every change |
| `clear()`       | Forgets them, when another document opens              |
| `show(line)`    | Points out a line and opens the comments panel (the editor's `comments-click`) |
| `goTo(line)`    | Points out a line and fires `go-to` with `{line}`       |

`<comments-pane>` shows the lines that have comments, highlights and
scrolls to `line`, and calls `goTo` on a click.
`builtins/go-to.js` handles `go-to` with `editor.goTo`: it opens the
document if needed, selects the line, back in the editor view, and
focuses the editor.

## The document: `editor`, `document` and `router`

Several documents can be open, a tab each; one of them is shown, and "the
open document" on this page is that one (S44).

**`editor`** stands for the open document's `<texl-editor>`. Every open
document has its own (Lit's `repeat` in `<stilo-app>`), hidden while
another is shown, so value, undo history, selection, scroll position and a
cell being edited are as they were left; after every rendering the app
attaches the one shown (`attach(element)`). The service passes on
the editor's events as its own: `edit` (the editor's `change`),
`comments-click`, `errors-change`, `error-click`, `selection-change`,
`mark-click`, `data-change`.

**Marks.** `decorate(provider)` adds a mark provider (a checker, say) and
returns `dispose()`: `provider({path, value, cells})` returns the marks of
the open document, `[{cell, text, tone?, title?}]`, each on a cell by its
name, shown in the cell's right margin in the colours of errors and
comments (`tone`: `accent`, `warning`, `danger`), `title` as hover text.
`cells` are the cells as the file format reads them, with their `line`.
The service asks the providers when a document opens, after every edit,
and on `invalidate()`, and gives the editor the result (`marks`). A click
on a mark fires `mark-click` (`{line, cell, mark}`). A provider that
throws is reported in the console and left out.

| Member             | Is or does                                          |
|--------------------|-----------------------------------------------------|
| `element`, `value`, `editing`, `selection` | The element (or `null`), its text, whether a cell is being edited, the selected line and its cell's name with the open document's path (`{path, line, cell}`, or `null`; `cell` is `null` for a line without a name, and in a read-only document for a cell read without one) |
| `lineOf(cell)`     | The line of the cell with that name (without case) in the open document, or `null` |
| `goTo({path?, uri?, line?, cell?})` | Opens the document (by path or public URL; the open one without either), as a link does, then selects the cell with that name, or the line, and focuses it; resolves to whether it got there (S29) |
| `renderHtml(text, {url?, hidden?})` | Renders a Texl text that is not the open document, as the document at `url` (by default the open one's), imports through the transport, and resolves to the HTML of its cells as `renderedHtml` gives it (S29) |
| `whenReady()`      | The editor once attached; `null` if another document comes first |
| `settled()`        | The editor once the window shows the latest state (`ui.settled`) |
| `reveal(line)`     | Back in the editor view, selects the line and focuses it |
| `runCommand(name)` | Back in the editor view, runs an editor command (`docs/component/api.md`) |
| `renderedHtml({hidden})` | The open document as rendered, the HTML of its cells (the editor's `renderedHtml`); `""` without an editor |
| `reset()`          | Lets go of the editor: another document is coming    |

**`document`** holds the open documents and which one is shown. `list`
gives them in the order they were opened, each an `OpenDocument`: `path`,
`name`, `kind`, `dirty`, `unsaved`, `readOnly`, `error`, and `element`, its
editor once read. `kind` is `"document"`, or `"text"` for a text file that
is not a Texl document (S45): its editor is a `<text-file-editor>`
([docs/editor.md](editor.md#text-files)), it is read with `strict`, and the
`comments` and `editor` services find no cells in it; on a server without
the capability `rewrite` it is read-only. `anyUnsaved` says whether any has unsaved changes, `within(path)`
gives those that are a tree item or in it, `recent` is the path of the one
shown last. The service's own properties are those of the document shown,
and say `null` or `false` without one: `path`, `kind`, `error` (why it could not be
read), `dirty` (unsaved changes), `unsaved` (the same, or a cell being
edited), `readOnly` (why it cannot be changed, from the `tree` service's
read-only providers, or `null`). An edit makes it dirty and clears the
status. A read-only document opens in the editor's read-only mode
(`<stilo-app>` sets `readonly`), the top bar shows "Read-only" with the
reason as hover text, and `save` refuses it.

| Method       | Does                                                       |
|--------------|------------------------------------------------------------|
| `load(path)` | Shows a document. Resets the status, comments, errors, variables and source view; one not open yet is read: it waits for the new editor and gives it the text. One open already comes back in its editor, rendered again, since what it imports may have changed. Fires `open` (`{path, text}`) both times. Used by the router |
| `save(path?)` | Of the document shown, or the open one at `path`: commits the cell being edited, then `updateFile` with the editor's value and the ETag of the last read or write; a cell that refuses its edit stops the save, a `412` shows "changed on the server, reload it". A save that did not happen shows as a warning when the user can fix it in the editor (a read-only document, a cell to correct), as an error when the server refused it or could not be reached. Fires `save` (`{path}`) |
| `saveAll(docs?)` | Saves the open documents with unsaved changes; stops at the first that is not saved, and resolves to whether none is left |
| `reload()`   | Reads the document again, after confirming if dirty         |
| `refresh()`  | The files changed on the server: reads the open documents again, those not shown when they are next shown; one with unsaved changes stays as it is |
| `close(path?)` | Closes a document, after confirming if it has unsaved changes; resolves to whether it did. In place of the one shown comes the next, or the one before |
| `drop(docs)` | Closes documents of `list` without asking (they were deleted) |
| `follow(from, to)` | An item of the tree moved: the open documents in it take their new paths and are read again |
| `discard()`  | Forgets the unsaved changes of the document shown (it is going away) |

**`router`** follows the browser's address ([Routing](#routing-routejs)):
`root` is the navigation root. `go(route)` adds a history entry; the
document shown before stays open, so it never asks.
`replace(route)` changes the current entry (after a move, a delete or
closing a document, when the old address is gone); `start()`, called by the app when
it connects, applies the address and follows the back and forward buttons.
A route whose document is not the one shown shows it (`document.load`).
The address names the document shown only: a reload of the page opens that one.
`view` and `params` are the view shown in place of a document, if any
(below); `route` is the route shown now, `{root, doc, view, params}`.

**`views`** holds the pages that are not a document (S17): a dashboard, a
comparison of two versions, a settings page. It is a registry, like
`panels`:

```js
stilo.views.register({
    id: "dash.board",                     // an extension's: "<extension-id>.<name>"
    label: "Dashboard",                   // its tab in the top bar while it is open
    render: (stilo, params) => html`…`,   // shown in place of the editor
});                                       // returns dispose()
stilo.views.open("dash.board", { folder: "packages" }); // router.go, a history entry
```

A view has an address, `/?view=<id>`, with the navigation root and its
parameters in the query string ([Routing](#routing-routejs)), so it can
be bookmarked and the back button works; never a path, since every path
is a file's public URL. While one is shown no document is
(`document.path` is `null`), but the documents stay open; closing its tab
goes back to `document.recent`. `<stilo-app>` renders the view in the main area,
on a sheet like the editor's; an address naming a view that is not
registered (its extension is not installed) shows "This page is not
available". A link in a view or a document to `?view=` on this server
opens the view in the app.

## The shell: `StiloApp`

`<stilo-app>` holds no state of its own. It creates the services (or takes
a `stilo` object set as its property before it connects), provides them by
context, activates Stilo's own contributions on them (`activateBuiltins`),
and tells `ui` how to wait for its rendering (`ui.setSettle`). It lays out
the window in a CSS grid (menu bar; the navigation pane at full height,
beside the top bar over main area, right pane and panel rail; status line) and
renders:

- the editors of the open documents, all but the one shown hidden (their
  `url` is the document's public address, so relative imports resolve from
  the document's folder); the one shown has the attribute `data-shown` and
  is attached to the `editor` service after every rendering. A text file
  has a `<text-file-editor>` in place of the `<texl-editor>`;
- the view of the address, if any (`router.view`, `views`), or the source
  view, whose close button runs Show source again;
- the menu bar, or on a touch screen (`touch`, from the media query
  `pointer: coarse`) no row for it, and `<menu-bar compact>` in the top
  bar;
- the open panel (`panels`, `ui.pane`) in the right pane;
- the status line (`status`), only while it has items;
- `<move-dialog>` while `tree.moving` is set: its `choose` event goes to
  `tree.chooseMove`, `close` to `tree.endMove`.

It also listens on the window: shortcuts bound `when: "global"` run their
commands (not while the Move to… dialog is open), and a page with unsaved
changes in any open document asks before it is left. A click on a link in the main area
resolves the link from the open document's address: a `.texl` document on
this server opens in the app (`router.go`); anything else over HTTP,
another file or another site, opens in a new tab; other schemes (`mailto:`)
stay with the browser. `runCommand(id, node?)` runs a command, on a tree
node if given.

## The tree: `tree`

The `tree` service holds what the navigation pane shows:

| Member              | Is or does                                          |
|---------------------|-----------------------------------------------------|
| `root`, `tree`, `error` | The navigation root (`router.root`), its tree (a node of the protocol's QUERY, `null` while read), why it could not be read |
| `refresh()`         | Reads the tree again; the old one stays until the new one is there. A new root reads its tree by itself |
| `current`, `setCurrent(path)` | The item last focused or right-clicked in the pane; found again in a new tree |
| `target`            | What a tree command acts on without a node: `current`, or else the open document |
| `folderFor(node?)`  | Where a new item goes: `node` if a folder, the folder of `node` if a file; without `node` likewise from `current`, else the root |
| `showInTree(path)`  | Reads the tree again, then makes `path` the current item |
| `showOther`, `setShowOther(on)`, `toggleShowOther()` | Whether other files show (default on); the toggle remembers it in the browser |
| `askName(request)`  | Asks for a name in the pane, opened if needed (above) |
| `moving`, `startMove`, `chooseMove`, `failMove`, `endMove` | The Move to… dialog: the item and the whole tree, a folder chosen, a failure shown in the dialog, closing it |
| `isArchive(path)`   | Whether the item is a packed package (`archive` in the tree, S23) |
| `archiveOf(path)`   | The packed package the item at `path` is in, the innermost if nested, or `null`; by the path alone (S29) |
| `addReason(path)`   | Why nothing can be added to the folder at `path`: its read-only reason, or for a packed package `ARCHIVE_REASON`; `null` if items can be added |

**Providers.** Extensions (and Stilo) add to the tree through providers,
each added by a method that returns `dispose()`; `invalidate()` says that
what they return has changed, so the views ask again. A provider that
throws counts as saying nothing.

| Method | The provider | Read with |
|--------|--------------|-----------|
| `decorate(provider)` | `(node) => {badge?, tooltip?, tone?, muted?, icon?}` or nothing: a short text after the name, a line of hover text, the badge's colour (`accent`, `warning`, `danger`), the item muted, its icon in place of Stilo's (a Lit template, an `<svg class="icon" viewBox="0 0 24 24">` drawn with `currentColor`) | `decoration(node)`: `{badges, tooltip, muted, icon}` of all of them (`icon` the last one given, or `null`), or `null` |
| `filter(provider)` | `(node) => false` leaves the node, and what is in it, out of the pane | `shows(node)` |
| `readOnly(provider)` | `(path) =>` why the item cannot be changed (a text, or `true`), or nothing | `readOnlyReason(path)`: the first reason (`true` reads "Read-only"), or `null`; `lockedReason(node)`: the same, or for a folder "It holds read-only items" |

Which folders are open is the pane's own state, not the service's: every
folder starts folded, at every level, and a folder keeps its state while
its parent is folded and opened again. The folders holding the open
document (`document.path`; for a packed package's index, the folders
above the package) and the current item (`current`, so also after
`showInTree`) open when those change, and `askName` opens the folder it
asks in.

`<nav-pane>` shows a lock after a read-only item's name, the decorations'
badges after it, their tooltips and the read-only reason in its hover
text, a decoration's icon in place of its own, and leaves filtered items
out. Stilo uses the same hook for **package folders** (S10): a folder,
not a packed package, holding a `stilo.toml` shows with `packageIcon`
and the hover line "A package" (`builtins/packages.js`, `isPackageFolder`);
an extension's icon replaces it. The Move to… dialog refuses a
read-only folder or a packed package (`chooseMove`, with `addReason`),
and does not list packed packages.

**Packed packages** (S23). The server shows a `.texlz` file as a folder
node with `archive: true`, its items marked `readOnly`; the archive node
itself is not read-only, since its file can be renamed, moved and deleted.
The pane shows it with its own icon (`archiveIcon`), the class `archive`
and a lock ("A packed package: what is in it cannot be changed",
`ARCHIVE_REASON` in `core/tree.js`), and opens the menu `tree/archive` on
it. It reads as a file: a click opens its `index.texl` (the item is then
`aria-current`, a second click adds no history entry), a double-click or a
click on its chevron unfolds it; one without an index only unfolds. Opening
its index does not unfold it (the pane opens only the folders above it); a
document deeper inside does. `lockedReason` does not look inside one, so a folder holding a packed
package is not locked by it, and the archive itself moves as one file.
The server's read-only provider (`builtins/server.js`) also marks a path
the tree does not show if it goes through a packed package (`inArchive`
in `api.js`), so a document opened by its address inside one opens
read-only too.

`checkName(typed, folder, type)` checks a name typed for a document, another
file, a folder or a packed package (`archive`: the name without
`.texlz`) against the protocol's rules for paths; `findNode`,
`parentFolder` and `baseName` help with tree nodes and paths.

The commands on files and folders are in `builtins/files.js`, one function
each, taking the services and a node: `newDocument`, `newFile` (a text
file, its whole name typed, extension included: with `.texl` the document
`newDocument` makes, else empty), `duplicate`,
`newFolder`, `upload` (the browser's file dialog; a name that exists or
cannot be used is skipped, and the status lists it), `rename` (the name is
asked in the item's row; a document's without `.texl`, another file's with
its extension, which cannot become `.texl`), `moveTo` (the dialog carries
the warning about links), `deleteItem` (closes the open documents that were
deleted; for a folder the question counts the documents and other files
that go with it; a packed package is deleted as a file), `copyLink`
(Copy relative path: the item's path relative to the open document,
`relativeLink` in `route.js`, for any item), `copyHomePath` (Copy package
path: `~/` and the path from the package home of the open document, or of
the item without one, as the server resolves `~`, `transport.homeOf`; an
item outside that home is refused with a status message), `download`
(a file, or a packed package as its file, by its public URL with
`?download`, since a read of a packed package leads to its index; S25) and
`openAsRoot`. `rename` keeps a packed package's `.texlz`, as a
document's `.texl`.

## Routing: `route.js`

The browser address decides what the app shows, so every view can be
bookmarked and the back button works (the `router` service):

```text
/                            root = the server root, no document open
/packages/beam/check.texl    root = the server root, check.texl open
/packages/beam/check.texl?root=packages
                             root = packages, check.texl open
/?view=dash.board&root=packages&folder=a
                             the view dash.board, params {folder: "a"}
/?file=data/loads.csv        the text file data/loads.csv open (its own path
                             is the address of the file itself)
```

`readRoute(url)` returns `{root, doc, view, params}` for an address (with
a view, no document; `params` are the query's other parameters);
`routeUrl({root, doc, view, params})` builds the address. `router.go` pushes a history entry when it
opens a document, and the router applies the route again on `popstate`.

The editor's events go to the services directly: an edit makes the
document dirty and the comments are read again; `errors-change` and
`error-click` go to `errors`, `data-change` to `variables`,
`comments-click` to `comments`.

## Commands, keys and menus

Three services (`src/core/`); Stilo's own entries are registered by
`src/builtins/commands.js`.

**`commands`** holds every command, by id:

```js
stilo.commands.register({
    id: "save",                         // unique; an extension's: "<extension-id>.<name>"
    label: "Save",
    group: "File",                      // its menu in the menu bar
    section: "document",                // its part of that menu, between lines; optional
    run: (stilo, { node }) => ...,      // node: the tree item, if called on one;
                                        // from the menu on a cell: { line, cell }
    checked: (stilo) => ...,            // for an option: on or off, in menus
    enabled: (stilo, { node }) => ...,  // true, or why it does not apply now
});                                     // returns dispose(); a taken id throws
stilo.commands.run("save", { node });
stilo.commands.disabledReason("save", { node }); // null, or the reason ("" if none)
stilo.commands.list();                  // in the order added: the menu bar
```

A command whose `enabled` returns a text (the reason) or `false` does not
apply now: the menus, the menu bar and the navigation pane's buttons (New
document, New folder) show it greyed out, with the reason as hover text, and `run` does not run it but says in the status "Save is
not available: …". Stilo's own: Save and the editor commands that change
the document (`changes` in `editorCommands()`) do not apply to a read-only
document; Rename, Move to… and Delete not to a read-only item, nor to a
folder holding one (`tree.lockedReason`); New document…, New file…, New folder…,
Upload files… and Duplicate not where the new item would go in a read-only
folder or a packed package (`tree.addReason`); Download only to a file or
a packed package.

**`keys`** binds shortcuts to commands:
`bind("Mod+S", "save", {when, show})`, which returns `dispose()`. `Mod` is
Ctrl, or ⌘ on macOS (`formatKeys` shows it). `when` says where it applies:

- `global`, the default: the app's `keydown` listener on the window runs
  it (`match(e, "global")`), unless something inside, such as the editor,
  already handled the key (`defaultPrevented`).
- `tree`: when an item of the navigation pane has the focus (F2 and
  Delete, since Delete also deletes cells in the editor).
- `editor`: the editor's own keys. The editor handles them itself, before
  anyone else; they are bound only to be listed.

A letter with Alt matches by its place on the keyboard (`e.code`), since
Alt changes the character on macOS. Modifiers must match exactly. For the
same keys and place the last binding wins, with a warning in the console;
disposing it brings back the one before. `keysFor(id)` is the shortcut
shown for a command; `show: false` keeps a binding out of the lists (⌫ as
Delete on macOS).

**`menus`** says what each menu offers: `add(menu, commandId, {group,
order})`, returning `dispose()`; `items(menu)` gives the command ids with
`"-"` between groups. The navigation pane's menus are `tree/document`,
`tree/other`, `tree/folder`, `tree/archive` (a packed package) and
`tree/pane`. **`editor/cell`** opens on a cell of the editor (S29): a
right click, the menu key or Shift+F10 selects the line (unless it is in
the selection) and `<stilo-app>` shows the menu at the cell (the
editor's `cell-menu`), its commands run with `{line, cell}`, the line
and its cell's name; with no item, the browser's own menu opens, and a
cell being edited keeps the browser's menu. Stilo's own entries: Edit,
Change the cell type…; Cut, Copy, Paste; Insert a cell above, below,
Delete; Show the cell's comments. Those that change the document are
greyed out in a read-only one.

Stilo's own commands:

- **Editor commands** come from the editor itself, with their labels,
  keys and groups (`editorCommands()`, `docs/component/api.md`, Commands);
  their id is the editor command's name. Running one calls
  `editor.runCommand(id)`, back in the editor view. They are read once,
  when the built-ins are activated: a cell type registered later gets no
  `make-<type>` command in the list.
- Commands without `run` (Mod+E and Shift+F2 inside a cell's text
  editor, `cell` in `editorCommands()`) are listed for reference: they
  belong to the cell.
- **Navigation pane commands** (ids `tree-*`, New document and New file) act on a
  tree node, the functions of `builtins/files.js`. From a menu or a key of
  `<nav-pane>` the node is the item's (`commands.run(id, {node})`). From
  the menu bar they act on `tree.target`: the item last focused or
  right-clicked in the tree, or else the open document. Their keys, F2 and
  Delete (⌫ too on macOS), are bound `when: "tree"`: `<nav-pane>` runs
  them only when one of its items has the focus, since Delete also
  deletes cells in the editor.

**The menu bar.** `<menu-bar>` shows a menu per `group` of `commands`, in
the order the groups were first used, with a line between `section`s
(S42). A `ResizeObserver` compares the bar's width with its titles'
natural widths (a hidden copy, `.measure`): the menus that do not fit are
sub-menus of a last menu, ⋮; with `compact` all of them are. A command
without `run` is greyed out: its key is the cell's. F1 (`open-menu`) opens
the first menu; ← and → go to the next one, ↑ and ↓ through the items, and
→ and ← unfold and fold a sub-menu. A menu takes the focus, and gives it
back when it closes, before the picked command runs, so a cell being
edited stays so.

**Other files.** The tree lists every file. Files that are not documents
(`isDocument`) are muted (`--text-faint`, their own icon), and so are
folders holding files but no document at any depth; an empty folder is not
muted, being a place for documents. A text file (`isTextFile` in
`editor/languages.js`, by its name) opens in the text editor on a click
(S45); its row is a link to that address, `/?file=<path>`, so the browser's
own ways to open a link work too. Any other file's row is a link to its
public URL with `target="_blank"` and `rel="noopener"`, so a click or
Enter opens it in a new tab, where the server sandboxes what could run
scripts. With `showOther` off (Show other files, in the pane's menu)
`<nav-pane>` leaves the muted items out. Their menu, `tree/other`, starts
with Edit as text (`tree-edit-text`, for any file: one that is not text in
UTF-8 is refused when it is read) and Open in a new browser tab
(`tree-open-tab`). With a text file open, the commands on cells and Show
source are greyed out; Undo and Redo work.

`<nav-pane>` is the `tree` service's view for names: `tree.askName(request)`
opens the pane if needed and calls the pane's `askName({folder, replaces,
value, label, icon, submit})`, which opens a row in the folder, or in place of
the item at `replaces`, and resolves to whether it was done. `submit(name)` does the work; it returns a
message if the name cannot be used, and the row stays and shows it, or `false` to
give up. Enter submits; Escape, leaving the row or an empty name give up.

**Moving what is open.** Before a rename or a move of an item holding open
documents, `files.js` offers to save unsaved changes (`saveFirst`); declining
stops the command. Afterwards it follows the item with the open documents (`document.follow`) and the
navigation root (`afterMove`, with `router.replace`), replacing the history entry, since the old address is gone. The
documents are read again in new editors, so their undo history starts afresh.

`formatKeys(keys)` (`core/keys.js`) turns `Mod+S` into the platform's
notation.

## The protocol client: `api.js`

`Transport` is the protocol client; the app's one is `stilo.transport`. Its
`origin` is the server's, the page's by default. Every request goes through
its `fetch(url, init)`, which throws an `ApiError` for a failed one.

**Middleware.** `use((url, init, next) => response)` adds a function that
every request goes through, the Texl imports included; it returns
`dispose()` (an extension's is undone when it is deactivated). It may
change the request (a header, credentials), call `next(url, init)` and
change the response, or answer itself (a `401` that sends the user to a
login page). The one added last is the outermost. `send(url, init)` is the
request through the middleware, failed or not; `fetch` checks it.

A middleware added with `use(middleware, {outermost: true})` wraps all the
others, so it sees what they made of the response: Stilo's own handling
of a login is one (below), and an extension's ordinary middleware can
handle a `401` before it.

**Errors.** A failed request throws an `ApiError`: `status`, the message
(the server's `error`) and `body`, the whole error body (`login` with a
`401`). A `403` shows its reason where the request was made ("Not
saved: …").

**Login** (`builtins/server.js`). A response `401` with a `login` address
asks the user, in a dialog ("Sign in to continue", the server's `error`,
with a Sign in button), and if they agree goes to the login page, adding
`next=<the page's address>` (`loginUrl`); the request fails as it would.
Requests that fail together ask once.

**Server info.** `info()` reads `GET /_api/info`; a `404` gives a version 0
server: protocol 0, the capabilities of version 0, no extensions.

**Imports.** `load(url)` reads a Texl document through the middleware:
`{url, source}`, the URL being the final one after redirects (a `~` in an
import's path is a redirect). `loader` is `load` bound to the transport:
`<stilo-app>` gives it to the editor (`loader`), so every `texl.import` of
the open document goes through the transport.

Its methods:

| Method                     | Protocol                 | Returns            |
|----------------------------|--------------------------|--------------------|
| `readFile(path, {strict}?)` | GET a file; with `strict`, the exact text, a byte order mark included, and an error if it is not UTF-8 | `{text, etag}` |
| `createFile(path, text)`   | CREATE                   | the ETag           |
| `uploadFile(path, file)`   | CREATE, with the bytes of a `File` | —        |
| `updateFile(path, text, etag)` | UPDATE with `If-Match`, of a document or another file (`rewrite`), with a text or a `Blob` | the new ETag |
| `sha256(path)`             | GET with `?download`, then hashed here (`crypto.subtle`, a secure context) | the SHA-256 of the file's bytes, hex: a packed package's identity (S29) |
| `homeOf(folder)`           | HEAD of `<folder>/~/stilo.toml`, following its redirect | the folder's package home, as the server resolves `~`, or `null` |
| `readTree(path, depth?)`   | QUERY the tree           | the tree           |
| `createFolder(path)`       | CREATE a folder          | —                  |
| `moveItem(path, to)`       | MOVE                     | —                  |
| `deleteFile(path)`         | DELETE a file            | —                  |
| `deleteFolder(path)`       | DELETE a folder          | `{deleted}`        |
| `documentUrl(path)`        | —                        | the public address |
| `documentPath(url)`        | —                        | the path of a public address on this server, or `null` |
| `contentUrl(path)`, `treeUrl(path)` | —               | a file's or a folder's address in the API |

`ApiError`'s `status` is the HTTP status, and its message the server's
`error`. Paths are relative to the server root, without a leading `/`.
`isDocument(path)`, whether a path ends in `.texl`, is a plain function of
the module; so are `ARCHIVE_SUFFIX` (`.texlz`) and `inArchive(path)`,
whether a path goes through a packed package.

## Theme: `theme.css` and `theme.js`

`theme.css` defines the design tokens as CSS custom properties (colors,
fonts, sizes), in a light and a dark variant, chosen by the `data-theme`
attribute of `<html>`. It also maps them onto the editor's `--texl-*`
properties. Components use colors only through these tokens, so both
themes always work. `main.js` imports the document font (Atkinson
Hyperlegible Next, from `@fontsource-variable/*`), which the build bundles
with the app, so Stilo needs no network for it.

`theme.js` switches the theme (`toggleTheme`) and remembers it in the
browser. The default is dark; `index.html` applies the saved theme before
the first paint.

The tab icon is `web/public/favicon.svg`, linked from `index.html`: the
OnLabs.org mark, two concentric circles, the outer one with a sharp corner
at the bottom left, in Stilo's blue with an orange centre. Vite copies `public/` into the build as it is,
so the server serves it at `/_app/favicon.svg`.

## Rules for the web app

- Declare a component's reactive properties in `static properties` and
  initialize them in the constructor, never as class fields: in plain
  JavaScript, class fields hide Lit's accessors.
- State and behaviour go in a service (`src/core/`); a component is a
  view: it reads the services through a `StiloController`, renders again
  when they change, and calls them. It keeps only what is its own to show
  (a folded group, an open menu, the row asking for a name).
- Stilo's own commands, keys, menus and panels are registered through the
  services (`src/builtins/`), never wired around them: what Stilo needs,
  an extension will be able to use too.
- The app talks to the server only through the transport (`api.js`,
  `stilo.transport`).
- Colors only through the tokens of `theme.css`; check both themes.
