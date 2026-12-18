"""`stilo build`: one builder per output (S34).

Each builder is a `Builder`, as each command is a `Command`: a name, a
help line, a function that adds its arguments to a parser and one that
runs it. `BUILDERS` lists Stilo's own (`texlz`, `html`, `pdf`); other
packages add theirs through the entry-point group `stilo.builders`
(`plugin_builders`). `stilo build` alone builds the `.texlz` of the
current folder.
"""

import argparse
import importlib.metadata
import sys
from dataclasses import dataclass
from typing import Callable

BUILDER_GROUP = "stilo.builders"


@dataclass(frozen=True)
class Builder:
    """One output of `stilo build <name>`."""

    name: str
    help: str
    add_arguments: Callable[[argparse.ArgumentParser], None]
    run: Callable[[argparse.Namespace], int]


from .texlz import texlz, texlz_arguments  # noqa: E402  (they use nothing above but are listed below)
from .site import html, html_arguments  # noqa: E402
from .pdf import pdf, pdf_arguments  # noqa: E402

BUILDERS = [
    Builder("texlz", "pack a package into one file (.texlz), without its references unless asked",
            texlz_arguments, texlz),
    Builder("html", "render a document, or every document of a folder, as web pages", html_arguments, html),
    Builder("pdf", "render a document, or every document of a folder, as PDF files", pdf_arguments, pdf),
]


def plugin_builders(taken: set[str]) -> list[Builder]:
    """The builders of installed packages, from the entry-point group
    `stilo.builders`, each entry point a `Builder`, sorted by name; one
    that fails to load, is not a `Builder` or takes a name already taken
    is skipped with a warning, as a plugin's command is."""
    taken = set(taken)
    found = []
    for point in importlib.metadata.entry_points(group=BUILDER_GROUP):
        where = f"{point.name} ({point.dist.name})" if getattr(point, "dist", None) else point.name
        try:
            builder = point.load()
        except Exception as e:  # a broken plugin must not break stilo
            print(f"stilo: builder {where} skipped: {type(e).__name__}: {e}", file=sys.stderr)
            continue
        if not isinstance(builder, Builder):
            print(f"stilo: builder {where} skipped: not a stilo.cli.Builder", file=sys.stderr)
            continue
        found.append((builder.name, where, builder))
    builders = []
    for name, where, builder in sorted(found, key=lambda entry: (entry[0], entry[1])):
        if name in taken:
            print(f"stilo: builder {where} skipped: the builder {name!r} already exists", file=sys.stderr)
            continue
        taken.add(name)
        builders.append(builder)
    return builders


def all_builders() -> list[Builder]:
    return BUILDERS + plugin_builders({builder.name for builder in BUILDERS})


def build_arguments(parser: argparse.ArgumentParser) -> None:
    sub = parser.add_subparsers(dest="builder", metavar="BUILDER")
    for builder in all_builders():
        builder.add_arguments(sub.add_parser(builder.name, help=builder.help, description=builder.help))
    parser.set_defaults(builder=None)


def build(args: argparse.Namespace) -> int:
    """Runs the builder named; none: `texlz` on the current folder."""
    if args.builder is None:
        parser = argparse.ArgumentParser()
        texlz_arguments(parser)
        args = parser.parse_args([])
        return texlz(args)
    builder = next(b for b in all_builders() if b.name == args.builder)
    return builder.run(args)
