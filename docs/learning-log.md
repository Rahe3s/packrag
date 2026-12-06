# Learning log

One entry per decision. Copy this template:

```markdown
## YYYY-MM-DD · Block · Decision

- **Options:**
- **Chosen because:**
- **Trade-off:**
- **Revisit if:**
```

---

## 2026-12-06 · B0.1 · Apache-2.0 licence

- **Options:** MIT; Apache-2.0; a copyleft licence such as GPL-3.0 or AGPL-3.0.
- **Chosen because:** Permissive like MIT, but adds an explicit patent grant and a NOTICE file for attribution.
- **Trade-off:** Longer licence text; redistributors must keep NOTICE and mark files they changed.
- **Revisit if:** I want modified versions to stay open source (copyleft), or need dual licensing.

## 2026-12-06 · B0.1 · Application inside an installable package (src layout)

- **Options:** Flat layout (`packrag/` at the repo root); src layout (`src/packrag/`, installed with `pip install -e .`); loose scripts with no package.
- **Chosen because:** Tests import the installed package, not whatever is in the current folder, so packaging mistakes show up locally instead of after release. CI installs it the same way.
- **Trade-off:** One extra folder level, and nothing imports until the package is installed.
- **Revisit if:** The project shrinks to a single script that is never installed.

## 2026-12-06 · B0.2 · `PACKRAG_` env var prefix

- **Options:** No prefix; `PACKRAG_` prefix; prefix plus aliases for standard names like `OPENAI_API_KEY`.
- **Chosen because:** Avoids clashes with generic names (`ENVIRONMENT`, `LOG_LEVEL`) and with an `OPENAI_API_KEY` exported for other tools. Tests can clear every packrag variable in one loop.
- **Trade-off:** Longer names, and a key already set for other tools is not reused.
- **Revisit if:** A hosting platform injects fixed names such as `DATABASE_URL`; then add an alias for that one field.
