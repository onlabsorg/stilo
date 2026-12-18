# The packages forge protocol

*Draft (2026-12-18). How Stilo fetches a release from a packages forge
(OnLabs D27; Stilo S32, S37). Only fetching is written so far, for `stilo
refs`; sending releases (`stilo release`) and publishing come with S37.
Papiro will implement this protocol, and anyone may.*

## Releases

A **release** is a packed package (`.texlz`, [Packages](packages.md#packed-packages-texlz))
that never changes, named by its owner, its name and its tag, and
identified by its SHA-256. Its reference id is `<owner>/<name>@<tag>`;
owner, name and tag start with a letter or a digit, then letters, digits,
`.`, `_` and `-` (a tag also `+`).

## Fetch a release

```
GET {forge}/packages/{owner}/{name}/releases/{tag}
→ 200 OK, the bytes of the .texlz file
```

`{forge}` is the forge's base URL (`stilo refs --forge`, or
`$STILO_FORGE`); each part of the path is percent-encoded. A missing
release is `404`; a release the client may not read is `401` or `403`, as
in the [editing protocol](protocol.md). The body is the release itself,
byte for byte, so its SHA-256 is the release's. The client checks that it
is a packed package with `package.texl` at its root.

A release can also be fetched by any URL that serves its file, named
`<name>@<tag>.texlz` (a reference id that is a URL; `file://` works too).
