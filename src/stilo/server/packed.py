"""Editing a packed package (S35): a `.texlz` file served as a folder that
can be changed, as Word edits a `.docx`.

`PackedStorage.open(file)` unpacks the file into a temporary folder and
serves that folder (a `FolderStorage`); every change written through it
packs the folder again into the file, deterministically (`pack_package`),
replacing it at once. The file is read-only (every write refused with a
reason) when it cannot be written, or when it is an installed reference,
in a package's `references/` (S23). A file changed by another program
since it was opened refuses the next write (`409`): reopen it.

The references the package lists but the file does not hold (left out by
`stilo build`) are brought into the temporary folder, so that its
documents render, by a function the caller gives (`fetch_reference`: the
CLI finds them next to the file, or gives the library it bundles), and so
are their own references; they are left out again when the file is packed.
"""

from __future__ import annotations

import os
import shutil
import stat
import tempfile
import threading
import weakref
from pathlib import Path
from typing import Callable

from .archive import ARCHIVE_SUFFIX, Archive, ArchiveError, pack_package
from .home import MANIFEST
from .refs import REFERENCES, RefId, read_list
from .storage import Conflict, FolderStorage, Forbidden, StorageWrapper

FetchReference = Callable[[str, RefId], "bytes | None"]


def _read_only_reason(file: Path) -> str | None:
    # references/<owner>/<name>@<tag>.texlz, or a file right in references/
    if any(folder.name == REFERENCES and (folder.parent / MANIFEST).is_file()
           for folder in (file.parent, file.parent.parent)):
        return "It is an installed reference: a release, which stays as it is"
    if not os.access(file, os.W_OK) or not os.access(file.parent, os.W_OK):
        return f"The file {file.name} cannot be written"
    return None


def _remove(folder: str) -> None:
    """Removes a temporary folder, read-only parts included."""
    if not os.path.isdir(folder):
        return
    for here, _, _ in os.walk(folder):
        os.chmod(here, stat.S_IRWXU)
    shutil.rmtree(folder, ignore_errors=True)


class PackedStorage(StorageWrapper):
    """A `.texlz` file served as a folder; see the module's text. Make one
    with `open`; `close()` removes the temporary folder (also done when
    the object is collected, and at exit)."""

    def __init__(self, file: Path, folder: Path, added: list[Path], read_only: str | None):
        super().__init__(FolderStorage(folder))
        if read_only:
            # Every item reads as read-only, with why, and refuses changes
            self.inner.read_only = lambda target: read_only
        self.file = file
        self.folder = folder
        self.added = added
        # The references listed but neither held nor brought in, by name
        self.missing = [name for name, ref in read_list(
            (folder / MANIFEST).read_text(encoding="utf-8", errors="replace")).items()
            if not (folder / REFERENCES / ref.file).exists()]
        self.read_only_reason = read_only
        self._lock = threading.RLock()
        self._stamp = self._file_stamp()
        self._finalizer = weakref.finalize(self, _remove, str(folder))

    @classmethod
    def open(cls, file: Path | str, fetch_reference: FetchReference | None = None) -> PackedStorage:
        """Unpacks `file` to serve it. Raises `ArchiveError` if it is not a
        packed package, or is refused (the checks of `Archive`)."""
        file = Path(file).resolve()
        if not file.is_file() or file.suffix != ARCHIVE_SUFFIX:
            raise ArchiveError(f"{file}: not a {ARCHIVE_SUFFIX} file")
        archive = Archive(file.read_bytes(), file.name)
        folder = Path(tempfile.mkdtemp(prefix="stilo-", suffix=f"-{file.stem}"))
        try:
            for inner in archive.files:
                target = folder / inner
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(archive.read(inner))
            added = cls._add_references(folder, fetch_reference)
            reason = _read_only_reason(file)
        except BaseException:
            _remove(str(folder))
            raise
        return cls(file, folder, added, reason)

    @staticmethod
    def _add_references(folder: Path, fetch_reference: FetchReference | None) -> list[Path]:
        """The listed references the package does not hold, brought in, and
        the references these list."""
        if fetch_reference is None:
            return []
        added = []
        pending = list(read_list((folder / MANIFEST).read_text(encoding="utf-8", errors="replace")).items())
        asked = set()
        while pending:
            name, ref = pending.pop(0)
            target = folder / REFERENCES / ref.file
            if ref.file in asked:
                continue
            asked.add(ref.file)
            if not target.exists():
                data = fetch_reference(name, ref)
                if data is None:
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
                added.append(target)
            try:
                text = Archive(target.read_bytes(), ref.file).read(MANIFEST).decode("utf-8", "replace")
            except (OSError, ArchiveError):
                continue
            pending.extend(read_list(text).items())
        return added

    def close(self) -> None:
        self._finalizer()

    # -- writing ---------------------------------------------------------------

    def _file_stamp(self):
        try:
            info = self.file.stat()
        except OSError:
            return None
        return (info.st_mtime_ns, info.st_size)

    def _write(self, operation: Callable[[], object], *paths: str):
        """Runs a change of the folder, then packs it into the file."""
        if self.read_only_reason:
            raise Forbidden(self.read_only_reason)
        if any(path.strip("/") == MANIFEST for path in paths):
            raise Forbidden(f"{MANIFEST} holds the package together: it cannot be moved or deleted")
        with self._lock:
            if self._file_stamp() != self._stamp:
                raise Conflict(f"{self.file.name} was changed by another program since it was "
                               "opened: open it again")
            result = operation()
            try:
                content = pack_package(self.folder, exclude=self.added)
            except ArchiveError as e:
                raise Conflict(f"{self.file.name} was not saved: {e}") from e
            temporary = self.file.with_name(f".{self.file.name}.saving")
            temporary.write_bytes(content)
            os.replace(temporary, self.file)
            self._stamp = self._file_stamp()
            return result

    def create(self, path: str, content: bytes) -> str:
        return self._write(lambda: super(PackedStorage, self).create(path, content))

    def update(self, path: str, content: bytes, if_match: str | None = None) -> str:
        return self._write(lambda: super(PackedStorage, self).update(path, content, if_match))

    def delete_file(self, path: str) -> None:
        return self._write(lambda: super(PackedStorage, self).delete_file(path), path)

    def delete_folder(self, path: str) -> dict:
        return self._write(lambda: super(PackedStorage, self).delete_folder(path))

    def move(self, path: str, to: str) -> str:
        return self._write(lambda: super(PackedStorage, self).move(path, to), path)

    def create_folder(self, path: str) -> None:
        return self._write(lambda: super(PackedStorage, self).create_folder(path))
