# Koala Skills

A growing suite of reusable skills and workflows for AI agents. Each skill lives in its own directory with a `SKILL.md` entry point, keeping agent instructions focused and easy to install individually.

## Skills

| Skill | Purpose |
| :--- | :--- |
| **[koala-research](./koala-research/SKILL.md)** | Token-efficient exploratory and conclusive research across web pages, PDFs, YouTube transcripts, books, and local files, with provenance tagging, evidence logging, and report validation. |

*(More skills and workflow guides will be added here over time.)*

## `koala-research` Quick Notes

- **Optional dependencies** (stdlib fallbacks work without them):
  ```bash
  pip install trafilatura pypdf youtube-transcript-api
  ```
- **Optional `playwright-cli` browser fallback** (only needed for public JS-only pages; static extraction works without it):
  ```bash
  npm install -g @playwright/cli && playwright-cli install-browser
  ```
- **Run tests** (requires `pytest` or `uv`):
  ```bash
  uv run --with pytest pytest ./koala-research/tests
  ```
- **Details**: See [SKILL.md](./koala-research/SKILL.md) for usage, modes, and script flags.

## Installing a Skill

Copy a skill folder (for example, `koala-research/`) into your agent's global skills directory (without this root `README.md`).
