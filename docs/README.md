# Stilo developer documentation

*For programmers who want to change Stilo, embed its editor, or write a
server that speaks its protocol. Plain Markdown, read on GitHub.*

The user manual (getting started, the web editor, the `stilo` command, the
document format) is not here: it is part of the OnLabs.org manual, linked
from the repository's [README](../README.md).

## Contents

- [Architecture](architecture.md): the three parts, the contract between
  them, what runs where, the extension points. Start here.
- [Development setup](setup.md): build, run, test and release.
- [The server](server.md): `Storage` (the interface), `FolderStorage`,
  `StorageWrapper`, `create_app()`, server extensions, the public API.
- [The CLI](cli.md): `Command`, `COMMANDS`, commands from other packages,
  the public API.
- [The tutorial](tutorial.md): `tutorial/`, the lessons `stilo tutor`
  serves, how they check exercises and how they are tested.
- [Packages and the Stilo library](packages.md): `stilo.toml`, the home
  `~`, references by name, `stilo init`, `stilo refs`, `stilo forge`, and `texl-lib/`.
- [The web app](web-app.md): the shell around the editor.
- [Extensions](extensions.md): writing an extension for the web app, the
  server and the CLI, every hook, and the extensions the API is checked
  against.
- [The editor](editor.md): `<texl-editor>`, cells, rendering.
- [Editor design](editor-design.md): the editing model and its open points.
- [Texl primer](texl-primer.md): the Texl you need to work on the editor.
- [Protocol v1](protocol.md): documents over plain HTTP, the contract
  between the web app and the server.
- [Packages forge protocol](forge-protocol.md): how Stilo sends,
  fetches and lists releases on a packages forge, a web server or a folder.
- [The editor component](component/README.md): using `<texl-editor>` in
  your own page or app.
  - [Embedding the editor](component/guide.md): a step-by-step tutorial.
  - [API reference](component/api.md): every property, event, class and
    function.
- [Style guide](STYLE.md): how to write these pages, docstrings and
  comments.

At the repository root: [CONTRIBUTING.md](../CONTRIBUTING.md),
[CHANGELOG.md](../CHANGELOG.md) and [DECISIONS.md](../DECISIONS.md), the
log of Stilo's design, technology and architecture decisions.

## How the documentation is organized

- **Developer docs** live here, next to the code, and change in the same
  commit as the code they describe. There is no build and no site.
- **The user manual** is built from the `onlabsorg.github.io` repository
  and kept current from Stilo's commits and these docs. Stilo does not link
  to it, except from its README. So state user-visible changes (editor
  features, keys, `stilo` options, the file format, install) plainly in
  commit messages and in `CHANGELOG.md`.
