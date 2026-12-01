# Skylight Agent Guidelines

## 1. Architecture & Conventions
- **Read [Documentation/ARCHITECTURE.md](Documentation/ARCHITECTURE.md) first** before planning or modifying code. Respect the package boundaries (`skylight/config.py`, `skylight/cli_helpers.py`, `skylight/db/`, `skylight/audio/`, `skylight/services/`, `skylight/commands/`, `skylight/app.py`) and keep [The_Skylight.py](The_Skylight.py) as a thin entry point.
- **Command Registry**: Add or modify CLI commands using `@registry.command(...)` in `skylight/commands/` rather than branching logic in a single loop.
- **Database & Timestamps**: All timestamps stored in `songs.db` must use **UTC** formatted as `%Y-%m-%d %H:%M:%S` via `utc_now_str()` in `skylight/db/database.py`.

## 2. Required Workflow for Any Feature or Bug Fix
Every code change must follow this checklist before completion:

1. **Check Architecture**: Consult `Documentation/ARCHITECTURE.md` to place new code in the right layer and verify existing patterns.
2. **Add Test Cases**: Create or update unit tests in `tests/` covering the new feature or bug fix (use `tempfile.TemporaryDirectory` for SQLite/files and mock external I/O such as `pygame`, `yt_dlp`, HTTP requests, and `input()` so `songs.db` and `music/` are not mutated during tests).
3. **Run New Tests**: Execute the new/updated test file(s) and confirm all new cases pass.
4. **Run Full Regression Suite**: Execute the entire test suite after your final code edit and verify all tests pass:
   ```bash
   .venv/bin/python -m unittest discover -s tests -v
   ```
5. **Update `Documentation/ARCHITECTURE.md`**: If modules, commands, database schema, or known edge cases changed, update `Documentation/ARCHITECTURE.md` to stay accurate.
6. **Update `requirements.txt`**: If any Python dependencies were added, changed, or removed, update `requirements.txt`.
