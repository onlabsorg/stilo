"""Editing a packed package (S35): `PackedStorage`."""

import os
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from stilo.server import ArchiveError, PackedStorage, create_app, pack_package


def make_package(folder: Path, files: dict[str, str]) -> Path:
    for path, text in files.items():
        (folder / path).parent.mkdir(parents=True, exist_ok=True)
        (folder / path).write_text(text)
    return folder


@pytest.fixture
def packed(tmp_path):
    source = make_package(tmp_path / "src", {
        "stilo.toml": '[references]\n"acme/units" = "1"\n',
        "index.texl": "Hello",
        "notes/a.texl": "A",
    })
    file = tmp_path / "report.texlz"
    file.write_bytes(pack_package(source))
    return file


@pytest.fixture
def units(tmp_path):
    source = make_package(tmp_path / "units", {"stilo.toml": "", "index.texl": "<% mm = 1 %>"})
    return pack_package(source)


def opened(file, fetch=None):
    storage = PackedStorage.open(file, fetch)
    return storage, TestClient(create_app(storage))


def entries(file: Path) -> dict[str, bytes]:
    with zipfile.ZipFile(file) as archive:
        return {name: archive.read(name) for name in archive.namelist()}


def test_its_files_are_served_and_a_change_rewrites_the_file(packed):
    storage, client = opened(packed)
    names = [c["name"] for c in client.get("/_api/tree/").json()["children"]]
    assert sorted(names) == ["index.texl", "notes", "stilo.toml"]
    tag = client.get("/_api/files/index.texl").headers["etag"]
    assert client.put("/_api/files/index.texl", content=b"Changed", headers={"If-Match": tag}).status_code == 200
    assert entries(packed)["index.texl"] == b"Changed"
    assert packed.read_bytes() == pack_package(storage.folder)  # deterministic
    client.post("/_api/files/notes/b.texl", content=b"B")
    assert client.post("/_api/move/notes/a.texl", json={"to": "c.texl"}).status_code == 200
    assert sorted(entries(packed)) == ["c.texl", "index.texl", "notes/b.texl", "stilo.toml"]
    storage.close()
    # Opened again, the changes are there
    again, client = opened(packed)
    assert client.get("/_api/files/c.texl").text == "A"
    again.close()


def test_deleted_files_leave_the_file_and_the_trash_stays_out(packed):
    storage, client = opened(packed)
    assert client.delete("/_api/files/notes/a.texl").status_code in (200, 204)
    assert sorted(entries(packed)) == ["index.texl", "stilo.toml"]
    storage.close()


def test_the_manifest_cannot_be_moved_or_deleted(packed):
    storage, client = opened(packed)
    response = client.delete("/_api/files/stilo.toml")
    assert response.status_code == 403
    assert "stilo.toml" in response.json()["error"]
    assert "stilo.toml" in entries(packed)
    storage.close()


def test_listed_references_are_brought_in_and_left_out_again(packed, units):
    asked = []

    def fetch(name, ref):
        asked.append((name, ref.tag))
        return units if name == "acme/units" else None

    storage, client = opened(packed, fetch)
    assert asked == [("acme/units", "1")]
    assert client.get("/_api/files/references/acme/units@1.texlz/index.texl").status_code == 200
    tag = client.get("/_api/files/index.texl").headers["etag"]
    client.put("/_api/files/index.texl", content=b"x", headers={"If-Match": tag})
    assert not any(name.startswith("references/") for name in entries(packed))
    storage.close()


def test_the_references_of_a_reference_are_brought_in_too(packed, units, tmp_path):
    lib = pack_package(make_package(tmp_path / "lib", {
        "stilo.toml": '[references]\n"acme/mm" = "2"\n', "index.texl": "lib"}))
    storage, client = opened(packed, lambda name, ref: {"acme/units": lib, "acme/mm": units}[name])
    assert client.get("/_api/files/references/acme/mm@2.texlz/index.texl").status_code == 200
    client.post("/_api/files/new.texl", content=b"n")
    assert not any(name.startswith("references/") for name in entries(packed))
    storage.close()


def test_a_reference_the_file_holds_is_kept(tmp_path, units):
    source = make_package(tmp_path / "src", {"stilo.toml": '[references]\n"acme/units" = "1"\n'})
    (source / "references/acme").mkdir(parents=True)
    (source / "references/acme/units@1.texlz").write_bytes(units)
    file = tmp_path / "with.texlz"
    file.write_bytes(pack_package(source))
    storage, client = opened(file, lambda name, ref: pytest.fail("not asked"))
    client.post("/_api/files/new.texl", content=b"n")
    assert "references/acme/units@1.texlz" in entries(file)
    storage.close()


def test_a_file_changed_by_another_program_refuses_the_next_write(packed):
    storage, client = opened(packed)
    packed.write_bytes(packed.read_bytes() + b"")  # same bytes, new time
    os.utime(packed, ns=(1, 1))
    response = client.post("/_api/files/x.texl", content=b"x")
    assert response.status_code == 409
    assert "another program" in response.json()["error"]
    storage.close()


def test_an_installed_reference_opens_read_only(tmp_path, units):
    package = make_package(tmp_path / "p", {"stilo.toml": ""})
    (package / "references/acme").mkdir(parents=True)
    file = package / "references/acme/units@1.texlz"
    file.write_bytes(units)
    storage, client = opened(file)
    assert storage.read_only_reason.startswith("It is an installed reference")
    response = client.post("/_api/files/x.texl", content=b"x")
    assert response.status_code == 403
    assert client.get("/_api/tree/").json()["children"][0]["readOnly"] == storage.read_only_reason
    assert file.read_bytes() == units
    storage.close()


@pytest.mark.skipif(os.geteuid() == 0, reason="root writes anything")
def test_a_file_that_cannot_be_written_opens_read_only(packed):
    packed.chmod(0o444)
    storage, client = opened(packed)
    assert client.post("/_api/files/x.texl", content=b"x").status_code == 403
    storage.close()


def test_closing_removes_the_temporary_folder(packed, tmp_path, units):
    storage = PackedStorage.open(packed)
    folder = storage.folder
    assert (folder / "index.texl").is_file()
    storage.close()
    assert not folder.exists()
    package = make_package(tmp_path / "p", {"stilo.toml": ""})
    (package / "references").mkdir()
    (package / "references/u@1.texlz").write_bytes(units)
    read_only = PackedStorage.open(package / "references/u@1.texlz")
    folder = read_only.folder
    read_only.close()
    assert not folder.exists()


def test_what_is_not_a_packed_package_is_refused(tmp_path):
    (tmp_path / "x.texlz").write_bytes(b"not a zip")
    with pytest.raises(ArchiveError):
        PackedStorage.open(tmp_path / "x.texlz")
    (tmp_path / "y.zip").write_bytes(b"")
    with pytest.raises(ArchiveError):
        PackedStorage.open(tmp_path / "y.zip")
