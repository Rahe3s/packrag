"""The pack.yaml contract: everything a domain pack may configure.

Each later step adds its own section here, together with the code that reads it.
"""

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Sources(BaseModel):
    # forbid: a typo such as "loadr" must be an error, not silently ignored.
    model_config = ConfigDict(extra="forbid")

    loader: Literal["html"]
    # Relative to the pack folder in pack.yaml; load_pack makes it absolute.
    list_file: Path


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
