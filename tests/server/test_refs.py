"""References found by their name in import paths (DECISIONS.md S32, S46, refs.py)."""

import pytest
from fastapi.testclient import TestClient

from stilo.server import create_app, pack_package
from stilo.server.refs import (RefIdError, check_list, file_name, parse_ref_id, read_list, write_list)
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
      proj/stilo.toml                lists lib: kci/lib@1, dep: kci/dep@2, gone: kci/gone@1
      proj/references/lib@1.texlz      lists dep: kci/dep@2; imports dep
      proj/references/dep@2.texlz
      proj/docs/a.texl
      proj/docs/real/x.texl            a real folder
      proj/sub/stilo.toml            a package inside proj; lists lib: kci/lib@1
      proj/sub/b.texl
    """
    lib = packed(tmp_path, "lib", {
        "stilo.toml": '[references]\ndep = "kci/dep@2"\n',
        "index.texl": "lib",
    })
    dep = packed(tmp_path, "dep", {"stilo.toml": "", "index.texl": "dep"})
    served = tmp_path / "served"
    write(served, {
        "proj/stilo.toml": ('# proj\n[references]\nlib = "kci/lib@1"\ndep = "kci/dep@2"\n'
                            'real = "kci/real@1"\ngone = "kci/gone@1"\n'),
        "proj/references/lib@1.texlz": lib,
        "proj/references/dep@2.texlz": dep,
        "proj/docs/a.texl": "a",
        "proj/docs/real/x.texl": "real",
        "proj/sub/stilo.toml": '[references]\nlib = "kci/lib@1"\n',
        "proj/sub/b.texl": "b",
    })
    return served


@pytest.fixture
def storage(root):
    return FolderStorage(root)


@pytest.mark.parametrize("path, target", [
    ("proj/docs/lib/index.texl", "proj/references/lib@1.texlz/index.texl"),
    ("proj/docs/lib", "proj/references/lib@1.texlz/index.texl"),           # then its index (S25)
    ("proj/lib/index.texl", "proj/references/lib@1.texlz/index.texl"),
    ("proj/sub/lib/index.texl", "proj/sub/../references/lib@1.texlz/index.texl"),  # parent's references
    # A reference's own reference, from the same flat folder (the parent package's)
    ("proj/references/lib@1.texlz/dep/index.texl", "proj/references/dep@2.texlz/index.texl"),
    ("proj/docs/real/x.texl", "proj/docs/real/x.texl"),                    # a real folder wins
    ("proj/docs/gone/x.texl", "proj/docs/gone/x.texl"),                    # listed, not installed
    ("proj/docs/other/x.texl", "proj/docs/other/x.texl"),                  # not listed
    ("proj/docs/~/lib/index.texl", "proj/lib/index.texl"),                 # ~ never uses the rule
    ("lib/index.texl", "lib/index.texl"),                                  # no package around
])
def test_read_target(storage, path, target):
    expected = target.replace("proj/sub/../", "proj/")
    assert storage.read_target(path) == expected


def test_a_real_folder_named_as_a_reference_wins(storage, root):
    (root / "proj" / "docs" / "lib").mkdir()
    (root / "proj" / "docs" / "lib" / "index.texl").write_text("mine")
    assert storage.read_target("proj/docs/lib/index.texl") == "proj/docs/lib/index.texl"


def test_the_server_redirects_to_the_installed_reference(root):
    client = TestClient(create_app(root))
    response = client.get("/_api/files/proj/docs/lib/index.texl", follow_redirects=False)
    assert response.status_code == 307
    assert response.headers["location"] == "/_api/files/proj/references/lib@1.texlz/index.texl"
    assert client.get("/_api/files/proj/docs/lib/index.texl").text == "lib"
    assert client.get("/_api/files/proj/references/lib@1.texlz/dep").text == "dep"


@pytest.mark.parametrize("text, name, tag, owner", [
    ("kci/steel@revA", "steel", "revA", "kci"),
    ("onlabs/stilo@0.13.0", "stilo", "0.13.0", "onlabs"),
    ("https://forge.example/x/steel-lib@1.2.texlz", "steel-lib", "1.2", None),
    ("file:///tmp/a/steel@B.texlz", "steel", "B", None),
])
def test_parse_ref_id(text, name, tag, owner):
    ref = parse_ref_id(text)
    assert (ref.name, ref.tag, ref.owner, str(ref)) == (name, tag, owner, text)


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
stilo = "onlabs/stilo@1"
steel = "kci/steel@A"  # as agreed

[other]
key = [1, 2]
"""


def test_read_and_write_the_list():
    refs = read_list(MANIFEST_TEXT)
    assert {name: str(ref) for name, ref in refs.items()} == {"stilo": "onlabs/stilo@1", "steel": "kci/steel@A"}
    assert write_list(MANIFEST_TEXT, refs) == MANIFEST_TEXT
    refs["steel"] = parse_ref_id("kci/steel@B")
    refs["units"] = parse_ref_id("kci/units@1")
    del refs["stilo"]
    written = write_list(MANIFEST_TEXT, refs)
    assert read_list(written) == refs
    # Only the list's own lines change: comments and other tables stay
    assert 'steel = "kci/steel@B"  # as agreed\n' in written
    assert written.startswith('# My package\n[package]\nname = "p"  # the name\n\n[references]\n# the library\n')
    assert written.endswith("\n[other]\nkey = [1, 2]\n")
    assert file_name("steel", "B") == "steel@B.texlz"


@pytest.mark.parametrize("text", ["", "# mine\n", '[package]\nname = "p"\n', "[references]\n"])
def test_write_the_first_reference(text):
    refs = {"steel": parse_ref_id("kci/steel@B")}
    written = write_list(text, refs)
    assert written.startswith(text) and read_list(written) == refs
    assert read_list(write_list(written, {})) == {}


def test_write_keeps_entries_that_cannot_be_read():
    written = write_list('[references]\na = "nope"\n', {"b": parse_ref_id("x/b@1")})
    assert 'a = "nope"' in written and 'b = "x/b@1"' in written


def test_check_list():
    assert check_list("") == []
    assert check_list('[references]\na = "x/a@1"\n') == []
    assert check_list('[references]\na = "nope"\nb = 1\nc-d = "x/c@1"\n') == [
        "nope: a reference id is <owner>/<name>@<tag>, or the URL of a release",
        "b: a reference id is a text, between quotes",
        "c-d: not a name documents can import by (letters, digits and _, not first a digit)"]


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
