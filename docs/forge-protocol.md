# The packages forge protocol

*Version 1 (2026-12-18). How Stilo sends releases to a packages forge,
fetches them, and publishes sites (OnLabs D27; Stilo S32, S37, S40).
Papiro implements it, and anyone may: a forge is a plain HTTP server.*

Requests go to the forge's base URL, `{forge}` (`--forge`, or
`$STILO_FORGE`; there is no default yet). Each part of a path is
percent-encoded. Answers with a body are JSON, unless said otherwise;
errors are `{"error": "<message for the user>"}` with the status below.

## Identity

The client sends **HTTP Basic** credentials, `Authorization: Basic …`,
user name and password, where the password is whatever the forge hands
out for programs (a token). Stilo keeps them with git's credential
helper, per forge, as git keeps those of a git host: `stilo login
{forge}` asks for them once (S37). Requests that need no identity may go
without.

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

Newest first. A package with no release, or none the user may see, is
`404`.

## Sites

A **site** is a static web site, the HTML build of a package (`stilo
build --format html`), published at an address the forge chooses. Publishing
again replaces it.

```
PUT {forge}/sites/{owner}/{name}
Content-Type: application/zip
<a zip of the site's files, index.html (if any) at its root>
→ 200 {"url": "<the site's address>"}
```

The forge refuses a zip it cannot read, or one that breaks its limits,
with `400`. It serves the files as they are, by their type; it should
serve them from an origin of their own, as their pages are made from
untrusted documents (`docs/protocol.md`, "Public document URLs").

A site can also be published without a forge: `stilo publish --branch`
pushes the build to a branch of the package's git remote, for a git host
that serves a branch as a site.
