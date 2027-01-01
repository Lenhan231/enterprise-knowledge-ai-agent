"""Uploaded files in a folder on this machine, for running without Supabase Storage."""
from pathlib import Path


class LocalStorage:
    """The part of the Supabase client the app uses: client.storage.from_(bucket).upload/download/remove."""

    def __init__(self, root: str):
        self._root = Path(root).resolve()

    @property
    def storage(self):
        return self

    def from_(self, bucket: str):
        return LocalStorage(str(self._root / bucket))

    def _path(self, name: str) -> Path:
        path = (self._root / name).resolve()
        if path == self._root or not path.is_relative_to(self._root):
            raise ValueError("The file name leaves the storage folder")
        return path

    def upload(self, name: str, content: bytes, options: dict | None = None) -> None:
        path = self._path(name)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("wb" if (options or {}).get("upsert") == "true" else "xb") as file:
            file.write(content)

    def download(self, name: str) -> bytes:
        return self._path(name).read_bytes()

    def remove(self, names: list[str]) -> None:
        for name in names:
            self._path(name).unlink(missing_ok=True)
