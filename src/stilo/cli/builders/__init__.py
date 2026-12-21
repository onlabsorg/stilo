"""`stilo build [path] [--format FORMAT]`: one builder per format (S34, S47).

Each builder is a `Builder`, as each command is a `Command`: a name (the
format), a help line, a function that adds its options to a parser and
one that runs it. `BUILDERS` lists Stilo's own (`texlz`, `html`, `pdf`);
other packages add theirs through the entry-point group `stilo.builders`
(`plugin_builders`). `stilo build` itself takes the path (by default the
current package) and `-o`; a builder adds only options. `stilo build`
alone builds the `.texlz` of the current package.
"""

import argparse
import importlib.metadata
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from stilo.server.home import holds_manifest

BUILDER_GROUP = "stilo.builders"


@dataclass(frozen=True)
class Builder:
    """One format of `stilo build --format <name>`. `add_arguments` adds
    the builder's own options (no positional arguments: the path and `-o`
    are `stilo build`'s); `run` gets them with `path` and `output`."""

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


DEFAULT_FORMAT = "texlz"


class _Options:
    """What a builder's `add_arguments` gets: adds its options to the
    group of format options, sharing an option another builder already
    added with the same flags, and records which are the builder's."""

    def __init__(self, group, flags: dict, owners: dict, name: str):
        self.group, self.flags, self.owners, self.name = group, flags, owners, name

    def add_argument(self, *names, **kwargs):
        if not names or not all(n.startswith("-") for n in names):
            raise ValueError(f"{names[0] if names else '?'}: a builder adds options only")
        if names[0] in self.flags:
            action = self.flags[names[0]]
        else:
            action = self.group.add_argument(*names, **kwargs)
            for flag in action.option_strings:
                self.flags[flag] = action
        self.owners.setdefault(action, []).append(self.name)
        return action


def current_package(folder: Path | None = None) -> Path:
    """The package `folder` (the current folder by default) is in: the
    nearest folder at or above it that holds `stilo.toml`; the folder
    itself if none does."""
    folder = (folder or Path.cwd()).resolve()
    return next((f for f in (folder, *folder.parents) if holds_manifest(f)), folder)


def path_arguments(parser: argparse.ArgumentParser, output_help: str) -> None:
    parser.add_argument("path", type=Path, nargs="?",
                        help="the package, folder or document to build (default: the current package)")
    parser.add_argument("-o", "--output", type=Path, help=output_help)


def build_arguments(parser: argparse.ArgumentParser) -> None:
    builders = all_builders()
    parser.add_argument("-f", "--format", choices=[b.name for b in builders], default=DEFAULT_FORMAT,
                        help=f"what to build (default: {DEFAULT_FORMAT}): "
                             + "; ".join(f"{b.name}, {b.help}" for b in builders))
    path_arguments(parser, "where to write (default: next to the path, named after it: "
                           "<package>.texlz, <document>.html, <folder>-html/, <document>.pdf, ...)")
    group = parser.add_argument_group("options of some formats only")
    flags, owners, usable = {}, {}, []
    for builder in builders:
        options = _Options(group, flags, owners, builder.name)
        try:
            builder.add_arguments(options)
        except Exception as e:  # a broken plugin must not break stilo
            print(f"stilo: builder {builder.name} skipped: {type(e).__name__}: {e}", file=sys.stderr)
            continue
        usable.append(builder)
    for action, names in owners.items():
        action.help = f"{action.help or ''} [--format {', '.join(names)}]".strip()
    parser.set_defaults(_builders=usable, _owners=owners)


def build(args: argparse.Namespace) -> int:
    """Runs the builder of `--format` on the path (the current package by
    default); an option of another format only is refused."""
    builder = next((b for b in args._builders if b.name == args.format), None)
    if builder is None:
        print(f"stilo: the format {args.format} is not available", file=sys.stderr)
        return 1
    for action, names in args._owners.items():
        if builder.name not in names and getattr(args, action.dest, action.default) != action.default:
            print(f"stilo: {action.option_strings[-1]} is not an option of the format {builder.name} "
                  f"(only of {', '.join(names)})", file=sys.stderr)
            return 2
    if args.path is None:
        args.path = current_package()
    return builder.run(args)
