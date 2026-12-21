# Packages and the Stilo library

*How a document finds the references of its package: `stilo.toml`, the
home `~`, `references/`, `stilo init`, and Stilo's own library in
`texl-lib/`; packed packages. Decisions: [S10](../DECISIONS.md),
[S21](../DECISIONS.md) (the name), [S22](../DECISIONS.md) (`references/`),
[S23](../DECISIONS.md) (packed packages), [S32](../DECISIONS.md)
(references listed, installed flat, found by name),
[S46](../DECISIONS.md) (`stilo.toml`).*

## A package and its home

A **package** is a folder that holds a `stilo.toml` (a `package.texl` up to
Stilo 0.12, S46; a *project* with a `project.texl` up to 0.5, S21): the tree of files rooted there. A
subfolder with its own `stilo.toml` is a separate package. Here the word
always means this bundle of Texl files (a *Texl package*), never Stilo's
own Python or npm package. The package is the self-contained unit: its
documents import each other and its **references**, the packages it uses,
kept in its `references/` folder (`lib/` up to Stilo 0.5; S22), so the
folder works as a whole, wherever it is copied. A reference is to a package
what a library is to a software package.

```text
beam/
├─ stilo.toml               the manifest: this folder is the home; lists the references
├─ references/
│  ├─ stilo@0.12.1.texlz    a listed reference, installed: the Stilo library
│  └─ steel/index.texl      a reference copied in: a folder of Texl files
└─ docs/checks/
   └─ beam-check.texl       imports "stilo/index.texl" and "~/references/steel/"
```

A reference listed in `stilo.toml` is imported by its name (below,
[References by name](#references-by-name)):

```texl
<% texl.import "stilo/index.texl" ~> (lib -> bind "stilo" lib.data.stilo) %>
```

The **home** of a folder is the nearest folder at or above it that holds a
`stilo.toml`. In an import, a path segment `~` stands for the home, so
any file of the package can be reached:

```texl
<% texl.import "~/references/steel/index.texl" ~> (lib -> bind "steel" lib.data) %>
```

Both lines work in every document of the package, at any depth.
A folder or a packed package can be imported by itself: the import reads
its `index.texl`, and the folder's relative imports resolve from there
(S25).

## How `~` resolves

Texl gives `~` no meaning: it resolves the import as a relative path, so
`docs/checks/beam-check.texl` asks for
`docs/checks/~/references/steel/index.texl`.
The host then replaces each `~` segment, from the left, with the home of
the folder before it. One rule, in one module,
`src/stilo/server/home.py`, used in two places:

| Where      | How                                                        | Top |
|------------|------------------------------------------------------------|-----|
| Server     | `Storage.expand_home`: a read with `~` is redirected to the real path ([protocol](protocol.md#url-space)); so the web app's editor needs nothing of its own | the served folder |
| CLI        | the file loader of `create_engine()`, which gives the real file as the final URL ([CLI](cli.md#create_engine)) | the user's home directory; the file-system root outside it |

Both give Texl the real path as the document's **final URL** (Texl 0.8): the
server by a redirect, the CLI from its loader. An imported document is
thus the one at its real path, wherever it was imported from: its `uri` and
the base of its relative imports are its real path, and within one
rendering, imports of it by different paths share one document.

The **top** is where the search stops, and the home when no `stilo.toml`
is found. So without a manifest the two can disagree: in the web
`~/references` is the served folder's `references/`, on the command line
`$HOME/references`. Run
`stilo init` to make them agree.

Rules worth knowing:

- **A reference's own `~`.** A document at `references/a/a.texl` that
  imports `~/references/b/b.texl` asks for
  `references/a/~/references/b/b.texl`, so its `~` resolves from
  `references/a/`: to the reference's own home if it has a `stilo.toml`,
  else to the package's. A reference meant to import its sibling
  references has no manifest; one that brings its own `references/` has
  one. A path may hold
  several `~` (a client that does not follow redirects asks for them);
  they resolve from the left.
- **Cycles.** A document importing itself through `~` asks again for its
  own real path, so Texl sees an import cycle and the import is undefined
  (`import.cycle`). This is why the Stilo library's own text must not quote its
  import tag: a tag runs wherever it is, even in a Markdown code block.
  More than 16 `~` segments in one path are refused, a safeguard for
  clients that do not follow redirects.
- **`~/..`** cancels the `~`: URL resolution removes both, so
  `~/../x.texl` is a plain relative path.
- **A folder named `~`** is hidden by the server and cannot be created
  through it: in a path, `~` always means the home.
- **A missing reference** is an ordinary failed import: the tag's value is
  undefined. Documents and the editor work without a package.

## `stilo.toml`

The package's configuration, in [TOML](https://toml.io), written by `stilo
init` (S46):

```toml
[package]
name = "beam"
stilo_version = "0.13.0"

[references]
stilo = "onlabs/stilo@0.13.0"
```

| Key                     | What it is                                       |
|-------------------------|--------------------------------------------------|
| `package.name`          | the package's name, a text                       |
| `package.stilo_version` | the Stilo that created the package, not one it requires |
| `references`            | the packages it uses ([below](#references-by-name)) |

An empty file is enough to make a folder a package. Other keys and tables
are left alone. It is not a document: text about the package goes in its
`index.texl`, and a value documents share in a document they import. In the
web app it opens in the text editor. `stilo build --format html` leaves it out of
the site. A file that is not valid TOML still marks the home, but lists no
references; `stilo refs` and `stilo init` say what is wrong, and never write
over it.

**From `package.texl`** (up to Stilo 0.12). It is no longer read: until the
folder has a `stilo.toml`, `~` does not stop at it. Run `stilo init` in the
folder; `package.texl` is then an ordinary document, to delete, or to keep
if documents import values from it. Packed packages made before, as
`references/stilo.texlz`, do not open: pack them again, and import the
library as `stilo/index.texl`.

## References by name

`stilo.toml` lists the package's references in one table, `[references]`,
from the name documents import a reference by to its **reference id**:

```toml
[references]
stilo = "onlabs/stilo@0.12.1"
steel = "kci/steel@revA"
```

A reference id is `<owner>/<name>@<tag>` on a packages forge
([forge protocol](forge-protocol.md)), or the URL of a release whose file
is named `<name>@<tag>.texlz`. The references are installed **flat** in
`references/`, each as `<name>@<tag>.texlz` (the import name, then the tag),
the release as it is (its SHA-256 unchanged); a reference's own references
are installed in the same folder, so two tags of one name may stand side by
side. Import names are Swan names (letters, digits, `_`).

An import finds a listed reference by its name: `texl.import
"steel/sections.texl"` from `docs/a.texl` reads
`references/steel@revA.texlz/sections.texl`, and `texl.import "steel"` its
`index.texl`. Texl has joined the path with the importing document's folder
before the host sees it (`docs/steel/sections.texl`), so the rule
(`src/stilo/server/refs.py`, shared by the server and the CLI as
`home.py` is) looks at that path: at the first segment, from the left,
that names nothing (no file or folder, on disk or in a packed package), if
the segment is a reference listed in the manifest of the package around the
folder before it, the path continues in that package's
`references/<name>@<tag>.texlz`, or, if that file is missing, in its
parent package's (the package around its home's folder). So:

- a path that names something keeps its meaning: an existing folder
  `docs/steel/` wins over the reference, and every relative import that
  worked before still works;
- the tag comes from the importing document's package, so each package of
  a chain resolves a name through its own list, and a reference installed
  flat finds its own references in the folder beside it (its parent
  package's `references/`);
- a path with `~` never uses the rule: `~/` always means the package home;
- `./steel/…` is the same path as `steel/…` to the host: it finds the
  reference too when there is no `steel` there.

The server redirects (`307`) to the real path, as for `~`
([protocol](protocol.md#url-space)); the CLI's loader returns it as the
final URL.

## `stilo init` and `stilo refs`

`stilo init [folder] [--name NAME]` writes `stilo.toml`, listing the
Stilo library as the reference `stilo` (`onlabs/stilo@<version>`), and `index.texl`, the
package's main document, with the package's name as its title; it creates
`references/` and installs there the library Stilo bundles,
`references/stilo@<version>.texlz` (S24, S32): a reference like any other,
which cannot be changed in place. It never overwrites `stilo.toml`, an
`index.texl` or an installed file: run in a folder that is already a package, it only lists
the library if `stilo.toml` lists no `stilo`, and installs it if it is
missing, so running it again is safe. To move over a package made before
Stilo 0.13, run `stilo init` in it, change its imports of
`~/references/stilo.texlz/` to `stilo/`, and delete that file, which no
longer opens ([above](#stilotoml)).

`stilo refs [--package DIR] [--forge URL] [list|add|remove|install]`
manages the list and the folder (`src/stilo/cli/refs.py`). It changes only
the entries concerned: comments and the rest of `stilo.toml` stay as they
are.

| Command | What |
|---------|------|
| `stilo refs` / `stilo refs list` | the listed references, and whether each is installed |
| `stilo refs add <ref-id> [--as NAME]` | lists the reference (or changes its tag) and installs it, with its own references |
| `stilo refs remove <name>` | takes it off the list |
| `stilo refs install` | installs what the list names and `references/` lacks, own references included |

`add` and `remove` delete the files of `references/` that were used and
that nothing listed uses any more; files nothing ever listed are left
alone. A forge id needs a forge: `--forge URL`, or `$STILO_FORGE` (there
is no default yet: Papiro will be). `onlabs/stilo@<version of this
Stilo>` comes from Stilo itself. A fetched file must be a packed package
with `stilo.toml` at its root. Copying a folder into `references/` by
hand still works: it is imported with `~`.

## Packed packages (`.texlz`)

A package can also be one file: a **packed package**, a zip file named
`*.texlz` with `stilo.toml` at its root, made with `stilo build --format texlz
[folder] [-o file]` (or `stilo pack`; without the installed references
unless `--with-references`, S38). It is shared as one file, as a Word file is, and a reference
can be one:

```text
beam/
├─ stilo.toml
├─ references/
│  └─ steel@revA.texlz    a packed reference (examples/packages/steel, packed)
└─ basis-of-design.texl   imports "steel"
```

Stilo reads it as a folder that cannot be changed, in the server and in
`stilo render` alike. Its main document is `index.texl`: importing the
packed package itself, `~/references/steel@revA.texlz` (or `steel`, by
its name), imports it, as
importing a folder (`~/references/steel/`) imports the folder's
`index.texl` (S25). Further: a path through the file names an entry
inside it, relative imports resolve inside it, and `~` inside it stands
for its root
(it holds a `stilo.toml`), or for a package nested in it. Packed
packages nested in packed packages work the same way. The file itself is
an ordinary file: it is uploaded, renamed, moved and deleted, and its own
path with `?download` serves the file. `stilo build --format texlz` leaves out hidden
entries (`.git/`, `.trash/`), links and files git ignores (the rules of
the repository the package belongs to; in a folder that repository
ignores, or outside any, only the `.gitignore` files inside the package;
S26), refuses a package whose `stilo.toml` would be left out, and gives the
same bytes for the same files, so a release can be named by its hash. Details:
[The server](server.md#packed-packages-archivepy).

## The Stilo library, `texl-lib/`

`texl-lib/` at the repository root is the source of the library `stilo
init` installs as `references/stilo@<version>.texlz` (`library_archive()` in
`stilo/cli/package.py`, when the package is made, so the source stays
plain files; git's ignore rules do not apply to it, S26). It is a package itself, with its own `stilo.toml`, which
packing needs. Its main document, `index.texl`,
binds one name, `stilo`, a
namespace of Swan functions, gathered from one document per function in the
same folder, imported by a relative path:

| Function           | Document         | What it does                         |
|--------------------|------------------|--------------------------------------|
| `stilo.dataframe`  | `dataframe.texl` | A table of data: column names and rows, shown as a Markdown table (the `data` cell writes it) |
| `stilo.charts`     | `charts.texl`    | Charts as SVG images: `stilo.charts.line {x, y, x_label, y_label, title}` (the `chart` cell writes it) |

Each document's text is the function's documentation, readable on GitHub.
A document of the library must not quote an import tag of the library (or
any tag it does not mean to run): tags run everywhere in a Texl document,
code blocks included.

The wheel ships the folder as `stilo/texl-lib` (`force-include` in
`pyproject.toml`); in a checkout the CLI reads `texl-lib/` where it is.
Both paths end in one constant, `TEXL_LIB` (`src/stilo/cli/package.py`).

To add a function: write it in a new document of `texl-lib/`, describe it
in that document's text, and add it to the namespace `index.texl` binds.
Avoid unbounded recursion: Texl has no depth limit yet, and a runaway
recursion crashes the engine instead of giving an undefined value. Test it
with cases in a JSON file under `tests/texl_lib/`, `<function>-cases.json`
(see `dataframe-cases.json`), which both engines run: `tests/texl_lib/` with
`pytexl`, `web/test/texl-lib.test.js` in the browser (add the file's name to
its list). Each case renders as a document of `texl-lib/` after the import
of `index.texl`, and checks its `text`, or parts it `contains` and
`excludes`. Swan texts have no escapes, so a function that writes markup
quotes its attributes with `'` (`charts.texl`).
