# Working rules for AI assistants in this repo

Project: packrag, a domain-agnostic RAG engine. Python 3.12, pip + venv, src layout, Windows + PowerShell. Dependencies are declared in pyproject.toml; lock files are generated with pip-compile.

Owner is learning: every change must be understandable and explainable.

## How to work
- Explain first: approach + 1–2 alternatives with trade-offs. Wait for my OK before writing code.
- One step at a time. Touch only the files I name. No extra files, no refactors I didn't ask for.
- After writing: list what to test and 3 questions to check my understanding.
- Prefer simple, readable code with type hints and short docstrings over clever code.

## Never
- Never create, read or edit `.env`, or put secrets, keys or real data in any file.
- Never add a dependency without telling me why, its licence, and an alternative.
- No AGPL/GPL dependencies (e.g. PyMuPDF). Permissive licences only.
- Never run git commit/push; I commit myself.
