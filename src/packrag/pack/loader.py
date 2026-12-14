"""Read a pack folder's pack.yaml into a validated Pack, failing early and clearly."""

from pathlib import Path

import yaml
from pydantic import ValidationError

from packrag.pack.schema import Pack


class PackError(Exception):
    """A pack folder is missing a file or its pack.yaml is invalid."""


def load_pack(pack_dir: Path) -> Pack:
    path = pack_dir / "pack.yaml"
    try:
        # safe_load only builds plain data; yaml.load could run code from the file.
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
        pack = Pack.model_validate(raw)
    except (OSError, yaml.YAMLError, ValidationError) as error:
        raise PackError(f"{path}: {error}") from error

    if pack.name != pack_dir.name:
        raise PackError(
            f"{path}: name {pack.name!r} must match the folder name {pack_dir.name!r}"
        )

    list_file = (pack_dir / pack.sources.list_file).resolve()
    if not list_file.is_file():
        raise PackError(f"{path}: sources.list_file not found: {list_file}")
    pack.sources.list_file = list_file
    return pack
