# The packages forge protocol

*Version 1 (2026-12-18; without its part on sites since 2026-12-22). How Stilo
sends releases to a packages forge, lists them and fetches them (OnLabs D27,
D30; Stilo S32, S37, S40, S48-S51). Anyone may implement it: a forge is a plain
HTTP server, or [a folder](#a-folder-as-a-forge).*

Requests go to the forge's base URL, `{forge}`: `--forge`, or the package's
`stilo.toml`, or `$STILO_FORGE` ([Packages](packages.md#the-packages-forge));
there is no default. Each part of a path is
percent-encoded. Answers with a body are JSON, unless said otherwise;
errors are `{"error": "<message for the user>"}` with the status below.

## Identity

The client sends **HTTP Basic** credentials, `Authorization: Basic …`,
user name and password, where the password is whatever the forge hands
out for programs (a token). Stilo keeps them with git's credential
helper, per forge, as git keeps those of a git host: `stilo login
{forge}` asks for them once (S37). Requests that need no identity may go
without. The credentials are for `{forge}`'s scheme, host and port: the client
does not send them on when a redirect leads elsewhere, so a forge that hands
its files to another server must give an address that needs none.

```
GET {forge}/whoami
→ 200 {"user": "<name>"}        who the credentials are
→ 401                            no credentials, or wrong ones
```

`401` means "who are you?": wrong or missing credentials. `403` means the
user may not do this; `error` says why.

## Releases

A **release** is a packed package (`.texlz`, [Packages](packages.md#packed-packages-texlz))
that never changes, named by its owner, its name and its tag, and
identified by its SHA-256. Its reference id is `<owner>/<name>@<tag>`;
owner, name and tag start with a letter or a digit, then letters, digits,
`.`, `_` and `-` (a tag also `+`).

### Send a release

```
PUT {forge}/packages/{owner}/{name}/releases/{tag}
Content-Type: application/zip
X-Content-SHA256: <hex SHA-256 of the body>
<the bytes of the .texlz file>
→ 201 {"id": "<owner>/<name>@<tag>", "sha256": "<hex>", "url": "<where to fetch it>"}
```

The forge checks that the body is a packed package (`stilo.toml` at its
root) and that its SHA-256 is the one sent (else `400`), and keeps it as
it is, byte for byte. A release never changes: a tag that exists is `409`,
even with the same bytes. Who may send releases for an owner is the
forge's business (`401`, `403`).

### Fetch a release

```
GET {forge}/packages/{owner}/{name}/releases/{tag}
→ 200 OK, the bytes of the .texlz file
```

A missing release is `404`; a release the client may not read is `401`
or `403`. The body is the release itself, so its SHA-256 is the
release's. The client checks that it is a packed package with
`stilo.toml` at its root.

A release can also be fetched by any URL that serves its file, named
`<name>@<tag>.texlz` (a reference id that is a URL; `file://` works too).

### List the releases of a package

```
GET {forge}/packages/{owner}/{name}/releases
→ 200 {"releases": [{"tag": "<tag>", "sha256": "<hex>", "date": "<ISO 8601>"}, …]}
```

Newest first: `stilo refs add <owner>/<name>`, without a tag, takes the first.
An entry may lack its `date`; if one does and there are several, Stilo does not
guess, and asks for a tag. A package with no release, or none the user may see,
is `404`.

If the answer is not such a list, or is `403`, `404` or `405`, the client tries
`…/releases/index.json`, in the same form: what a static web server has to
give (below). So a tag cannot be `index.json`.

## A folder as a forge

A forge can be a plain folder (S49), on the computer or shared, given by its
path or as `file://…`. It holds the protocol's own addresses as files:

```text
packages/<owner>/<name>/releases/<tag>         a release, the .texlz file as it is
packages/<owner>/<name>/releases/index.json    the list of releases, as above
```

So any static web server can offer the folder read-only, as a forge at its
address: fetching works as it is, and the list through `index.json`. There is
no identity, and `stilo login` says that none is needed.

**A release is never written over.** Stilo writes it beside its place, then
gives it its name with a hard link, which the file system refuses if the name
exists; so of two people releasing one tag at once, one is refused. Where there
are no hard links (FAT drives, some network drives) it holds a file `.lock` in
the folder while it looks and renames. A `.lock` left behind by a Stilo that
was stopped is named in the message, to be deleted by hand. The forge's folder
itself is never created: a drive that is not connected is an error, not a new
folder.

`index.json` gives the order and the dates, since files' own dates change when a
folder is copied or synchronised. If it loses an entry, the next release puts
it back, last and without a date.

**What is not guaranteed:**

- A folder has no permissions of its own: who can write in it can change or
  delete a release, and Stilo does not notice (S51).
- In a folder that a program keeps the same on several computers (Google Drive,
  OneDrive, Dropbox), each computer has its own copy. Two people who release the
  same tag before their copies meet both succeed; the program then keeps one, or
  renames the other. Agree on who gives the tags, or use a web forge.
- On a network drive, "never written over" is only as good as the drive: it
  relies on the server refusing a hard link, or a new file, whose name exists.
  Tested on Linux with a local disk, and with hard links made to fail; not on
  real network or synchronised drives.

An owner, a name or a tag that would lead outside the folder is refused, and so
are names that Windows cannot keep (`con`, a dot at the end); tags that differ
only by case are one.
