"""The pack.yaml contract: everything a domain pack may configure.

Each later step adds its own section here, together with the code that reads it.
"""

from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field


class Sources(BaseModel):
    # forbid: a typo such as "foldr" must be an error, not silently ignored.
    model_config = ConfigDict(extra="forbid")

    # Exactly one is set. Both are relative to the pack folder in pack.yaml;
    # load_pack checks this and makes the path absolute.
    # list_file: web pages, downloaded into snapshot/ by `packrag fetch`.
    list_file: Path | None = None
    # folder: files kept in the pack itself, such as a company handbook.
    folder: Path | None = None


class Parsing(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Headings whose whole section is left out of the text, e.g. a reference list.
    skip_headings: list[str] = []


class Pack(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Stored in the database and typed on the command line, so kept plain.
    name: str = Field(pattern=r"^[a-z0-9_-]+$")
    version: str
    description: str
    sources: Sources
    parsing: Parsing = Field(default_factory=Parsing)
