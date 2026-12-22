"""References found by their name in import paths (DECISIONS.md S32, S46, refs.py)."""

import pytest
from fastapi.testclient import TestClient

from stilo.server import create_app, pack_package
from stilo.server.refs import (RefIdError, check_list, file_0_13, parse_ref_id, read_list, write_list)
from stilo.server.storage import FolderStorage


def write(root, files):
    for path, content in files.items():
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            (root / path).write_bytes(content)
        else:
            (root / path).write_text(content)


def packed(tmp_path, name, files):
    """A packed package made from `files`."""
    folder = tmp_path / "_sources" / name
    write(folder, files)
    return pack_package(folder)


@pytest.fixture
def root(tmp_path):
    """
    served/
      proj/stilo.toml                       lists kci/lib 1, kci/dep 2, kci/gone 1; real: kci/real@1
      proj/references/kci/lib@1.texlz       lists kci/dep 3; imports it
      proj/references/old/lib@1.texlz       made with Stilo 0.13: lists dep: kci/dep@2
      proj/references/kci/dep@2.texlz, dep@3.texlz
      proj/docs/a.texl
      proj/docs/real/x.texl, kci/x.texl     real folders
      proj/sub/stilo.toml                   a package inside proj; lists kci/lib 1
      proj/sub/b.texl
    """
    lib = packed(tmp_path, "lib", {"stilo.toml": '[references]\n"kci/dep" = "3"\n', "index.texl": "lib"})
    old = packed(tmp_path, "old", {"stilo.toml": '[references]\ndep = "kci/dep@2"\n', "index.texl": "old"})
    served = tmp_path / "served"
    write(served, {
        "proj/stilo.toml": ('# proj\n[references]\n"kci/lib" = "1"\n"kci/dep" = "2"\n"old/lib" = "1"\n'
                            'real = "kci/real@1"\n"kci/gone" = "1"\nsteel = "kci/lib@1"\n'
                            '"forge.example/u" = "https://forge.example/x/u@1.texlz"\n'),
        "proj/references/kci/lib@1.texlz": lib,
        "proj/references/old/lib@1.texlz": old,
        "proj/references/kci/dep@2.texlz": packed(tmp_path, "dep2", {"stilo.toml": "", "index.texl": "dep"}),
        "proj/references/kci/dep@3.texlz": packed(tmp_path, "dep3", {"stilo.toml": "", "index.texl": "dep3"}),
        "proj/references/forge.example/u@1.texlz": packed(tmp_path, "u", {"stilo.toml": "", "index.texl": "u"}),
        "proj/docs/a.texl": "a",
        "proj/docs/real/x.texl": "real",
        "proj/deep/kci/x.texl": "a folder named as the owner",
        "proj/sub/stilo.toml": '[references]\n"kci/lib" = "1"\n',
        "proj/sub/b.texl": "b",
    })
    return served


@pytest.fixture
def storage(root):
    return FolderStorage(root)


LIB = "proj/references/kci/lib@1.texlz"


@pytest.mark.parametrize("path, target", [
    ("proj/docs/kci/lib/index.texl", f"{LIB}/index.texl"),
    ("proj/docs/kci/lib", f"{LIB}/index.texl"),                            # then its index (S25)
    ("proj/kci/lib/index.texl", f"{LIB}/index.texl"),
    ("proj/sub/kci/lib/index.texl", f"{LIB}/index.texl"),                  # parent's references
    ("proj/deep/kci/lib/index.texl", f"{LIB}/index.texl"),                 # a folder named as the owner
    ("proj/deep/kci/x.texl", "proj/deep/kci/x.texl"),
    ("proj/docs/forge.example/u", "proj/references/forge.example/u@1.texlz/index.texl"),  # listed by URL
    # A reference's own reference, by its own list, from the parent package's folder
    (f"{LIB}/kci/dep/index.texl", "proj/references/kci/dep@3.texlz/index.texl"),
    ("proj/docs/kci/dep/index.texl", "proj/references/kci/dep@2.texlz/index.texl"),
    # The form of Stilo 0.13: a name of its own, or the owner and name
    ("proj/docs/steel/index.texl", f"{LIB}/index.texl"),
    ("proj/references/old/lib@1.texlz/dep", "proj/references/kci/dep@2.texlz/index.texl"),
    ("proj/references/old/lib@1.texlz/kci/dep", "proj/references/kci/dep@2.texlz/index.texl"),
    ("proj/docs/real/x.texl", "proj/docs/real/x.texl"),                    # a real folder wins
    ("proj/docs/kci/gone/x.texl", "proj/docs/kci/gone/x.texl"),            # listed, not installed
    ("proj/docs/kci/other/x.texl", "proj/docs/kci/other/x.texl"),          # not listed
    ("proj/docs/lib/index.texl", "proj/docs/lib/index.texl"),              # without its owner
    ("proj/docs/~/kci/lib/index.texl", "proj/kci/lib/index.texl"),         # ~ never uses the rule
    ("kci/lib/index.texl", "kci/lib/index.texl"),                          # no package around
])
def test_read_target(storage, path, target):
    assert storage.read_target(path) == target


def test_a_real_folder_named_as_a_reference_wins(storage, root):
    (root / "proj" / "docs" / "kci" / "lib").mkdir(parents=True)
    (root / "proj" / "docs" / "kci" / "lib" / "index.texl").write_text("mine")
    assert storage.read_target("proj/docs/kci/lib/index.texl") == "proj/docs/kci/lib/index.texl"


def test_the_server_redirects_to_the_installed_reference(root):
    client = TestClient(create_app(root))
    response = client.get("/_api/files/proj/docs/kci/lib/index.texl", follow_redirects=False)
    assert response.status_code == 307
    assert response.headers["location"] == "/_api/files/proj/references/kci/lib@1.texlz/index.texl"
    assert client.get("/_api/files/proj/docs/kci/lib/index.texl").text == "lib"
    assert client.get("/_api/files/proj/references/kci/lib@1.texlz/kci/dep").text == "dep3"


@pytest.mark.parametrize("text, name, tag, owner", [
    ("kci/steel@revA", "steel", "revA", "kci"),
    ("onlabs/stilo@0.13.0", "stilo", "0.13.0", "onlabs"),
    ("https://forge.example/x/steel-lib@1.2.texlz", "steel-lib", "1.2", None),
    ("file:///tmp/a/steel@B.texlz", "steel", "B", None),
])
def test_parse_ref_id(text, name, tag, owner):
    ref = parse_ref_id(text)
    assert (ref.name, ref.tag, ref.owner, str(ref)) == (name, tag, owner, text)


@pytest.mark.parametrize("text, file", [
    ("kci/steel@revA", "kci/steel@revA.texlz"),
    ("https://Forge.example:8080/x/steel@1.texlz", "forge.example/steel@1.texlz"),
    ("file:///tmp/a/steel@B.texlz", "file/steel@B.texlz"),
    ("http://[::1]/steel@B.texlz", "1/steel@B.texlz"),
    ("https://../steel@B.texlz", "file/steel@B.texlz"),
])
def test_the_file_a_reference_is_installed_as(text, file):
    assert parse_ref_id(text).file == file


@pytest.mark.parametrize("text", ["steel@revA", "kci/steel", "kci/steel@", "a/b/c@1",
                                  "https://x/steel.texlz", "kci/st eel@1", "kci/steel@-x"])
def test_parse_ref_id_refuses(text):
    with pytest.raises(RefIdError):
        parse_ref_id(text)


MANIFEST_TEXT = """\
# My package
[package]
name = "p"  # the name

[references]
# the library
"onlabs/stilo" = "1"
"kci/steel" = "A"  # as agreed
old = "kci/old@1"

[other]
key = [1, 2]
"""


def test_read_and_write_the_list():
    refs = read_list(MANIFEST_TEXT)
    assert {name: str(ref) for name, ref in refs.items()} == {
        "onlabs/stilo": "onlabs/stilo@1", "kci/steel": "kci/steel@A", "old": "kci/old@1"}
    assert write_list(MANIFEST_TEXT, refs) == MANIFEST_TEXT
    refs["kci/steel"] = parse_ref_id("kci/steel@B")
    refs["old"] = parse_ref_id("kci/old@2")
    refs["kci/units"] = parse_ref_id("kci/units@1")
    refs["x.org/u"] = parse_ref_id("https://x.org/u@1.texlz")
    del refs["onlabs/stilo"]
    written = write_list(MANIFEST_TEXT, refs)
    assert read_list(written) == refs
    # Only the list's own lines change: comments and other tables stay
    assert '"kci/steel" = "B"  # as agreed\nold = "kci/old@2"\n' in written
    assert '"kci/units" = "1"\n"x.org/u" = "https://x.org/u@1.texlz"\n' in written
    assert written.startswith('# My package\n[package]\nname = "p"  # the name\n\n[references]\n# the library\n')
    assert written.endswith("\n[other]\nkey = [1, 2]\n")
    assert file_0_13("steel", "B") == "steel@B.texlz"


@pytest.mark.parametrize("text", ["", "# mine\n", '[package]\nname = "p"\n', "[references]\n"])
def test_write_the_first_reference(text):
    refs = {"kci/steel": parse_ref_id("kci/steel@B")}
    written = write_list(text, refs)
    assert written.startswith(text) and read_list(written) == refs
    assert read_list(write_list(written, {})) == {}


def test_write_keeps_entries_that_cannot_be_read():
    written = write_list('[references]\na = "nope"\n', {"x/b": parse_ref_id("x/b@1")})
    assert 'a = "nope"' in written and '"x/b" = "1"' in written


def test_check_list():
    assert check_list("") == []
    assert check_list('[references]\n"x/a" = "1"\na = "x/a@1"\n') == []
    assert check_list('[references]\na = "nope"\nb = 1\nc-d = "1"\n"x/a" = "-1"\n'
                      '"x/u" = "https://y.org/u@1.texlz"\n') == [
        "nope: a reference id is <owner>/<name>@<tag>, or the URL of a release",
        "b: its tag is a text, between quotes",
        'c-d: a reference is listed as "<owner>/<name>" = "<tag>"',
        "x/a: '-1' is not a tag",
        "x/u: the release at https://y.org/u@1.texlz is listed as y.org/u"]


@pytest.mark.parametrize("text, problem", [
    ("[references\n", "stilo.toml is not valid TOML"),
    ('references = "x/a@1"\n', "references in stilo.toml is not a table"),
])
def test_a_manifest_that_cannot_be_read(text, problem):
    """It lists nothing for an import, and is never written over."""
    assert read_list(text) == {}
    assert problem in check_list(text)[0]
    with pytest.raises(RefIdError, match=problem):
        write_list(text, {})
