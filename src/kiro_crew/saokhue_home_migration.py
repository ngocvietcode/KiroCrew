"""Move a data home left by the MyIQ-named builds to the Sao Khuê one, once.

Builds named MyIQ kept their data in ``~/.myiq`` and their sign-in in
``~/.myiq-cli``. Sao Khuê keeps them in ``~/.vpbank/saokhue`` and
``~/.saokhue-cli``, so the first process to resolve a home after the upgrade
moves the MyIQ directory into place:

* a Sao Khuê directory already there is kept beside it as
  ``<name>.pre-myiq`` (an empty one is simply removed), so nothing is deleted;
* a move that fails (a file still open in a running MyIQ app, a permission)
  leaves both directories as they are and this process uses the MyIQ one, where
  the data still is. The next start tries again.

Electron's ``saokhue-home-migration.js`` applies the same rule before it reads
the data home. A moved data home carries :data:`MOVED_MARKER` naming where it
came from; :func:`finish_moved_home` then rewrites what inside it still names the
old home or the ``myiq`` ids, and removes the marker.

Stdlib only: ``kiro_crew.saokhue_cli`` imports it from a server that runs as a
standalone script.
"""

from __future__ import annotations

import logging
import os
import re
from pathlib import Path

logger = logging.getLogger(__name__)

LEGACY_DATA_HOME = ".myiq"
LEGACY_CLI_HOME = ".myiq-cli"
#: Written into a data home moved from ``~/.myiq``; holds the old absolute path.
MOVED_MARKER = ".moved-from-myiq"
BACKUP_SUFFIX = ".pre-myiq"

#: Files larger than this are left as they are: state files are small, and a big
#: JSON file is a transcript or a cache whose old paths are history, not state.
_MAX_REWRITE_BYTES = 4 * 1024 * 1024
#: Directories never walked: user work trees and installed environments.
_SKIPPED_DIRS = frozenset({".git", "node_modules", "venv", ".venv", "bg-runtime", "workspace"})
#: ``"myiq"`` and its derived ids (``"myiq-cli"``, ``"myiq-light"``) as whole JSON strings.
_ID_TOKEN = re.compile(r'"myiq((?:-[a-z]+)?)"')
_SESSIONS_DIR = ("myiq_sessions", "saokhue_sessions")
_ENV_KEY = re.compile(r"(?m)^(\s*(?:export\s+)?)MYIQ_")


def settle_data_home(target: Path) -> Path:
    """The data home to use: *target*, after moving ``~/.myiq`` into it if it is there."""
    return _settle(target.parent.parent / LEGACY_DATA_HOME, target, mark=True)


def settle_cli_home(target: Path) -> Path:
    """The sign-in home to use: *target*, after moving ``~/.myiq-cli`` into it if it is there."""
    return _settle(target.parent / LEGACY_CLI_HOME, target, mark=False)


def _settle(legacy: Path, target: Path, *, mark: bool) -> Path:
    if not legacy.is_dir():
        return target
    try:
        if target.exists():
            _clear(target)
        target.parent.mkdir(parents=True, exist_ok=True)
        legacy.rename(target)
    except OSError as exc:
        if not legacy.exists() and target.is_dir():
            return target  # another process moved it first
        logger.warning("Could not move %s to %s (%s); using %s", legacy, target, exc, legacy)
        return legacy
    if mark:
        try:
            (target / MOVED_MARKER).write_text(str(legacy), encoding="utf-8")
        except OSError:
            logger.warning("Could not mark %s as moved from %s", target, legacy, exc_info=True)
    logger.warning("Moved %s to %s", legacy, target)
    return target


def _clear(target: Path) -> None:
    """Take *target* out of the way: remove it if empty, else keep it as a backup."""
    try:
        target.rmdir()
        return
    except OSError:
        pass
    backup = target.with_name(target.name + BACKUP_SUFFIX)
    n = 1
    while backup.exists():
        backup = target.with_name(f"{target.name}{BACKUP_SUFFIX}-{n}")
        n += 1
    target.rename(backup)
    logger.warning("Kept the earlier %s as %s", target, backup)


def finish_moved_home(home: Path) -> None:
    """Rewrite a data home moved from ``~/.myiq``, once; never raises.

    The first process to claim the marker does it. Old absolute paths of the home
    become the new ones and the ``myiq`` ids become ``saokhue`` in the home's
    JSON state; ``myiq_sessions`` becomes ``saokhue_sessions``.
    """
    marker = home / MOVED_MARKER
    claimed = home / (MOVED_MARKER + ".working")
    try:
        marker.rename(claimed)
    except OSError:
        return
    try:
        old = Path(claimed.read_text(encoding="utf-8").strip())
        _rename_sessions_dir(home)
        replacements = _path_replacements(old, home)
        for path in _json_files(home):
            _rewrite(path, replacements)
        _rename_env_keys(home / ".env")
    except Exception:  # noqa: BLE001 - a half-finished rewrite must not stop startup
        logger.warning("Could not finish moving the data home to %s", home, exc_info=True)
    try:
        claimed.unlink()
    except OSError:
        pass


def _rename_sessions_dir(home: Path) -> None:
    old, new = (home / name for name in _SESSIONS_DIR)
    if old.is_dir() and not new.exists():
        old.rename(new)


def _rename_env_keys(dotenv: Path) -> None:
    """``MYIQ_*`` settings in the home's ``.env`` become the ``SAOKHUE_*`` the code reads."""
    try:
        text = dotenv.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return
    updated = _ENV_KEY.sub(r"\1SAOKHUE_", text)
    if updated != text:
        _replace_text(dotenv, updated)


def _path_replacements(old: Path, new: Path) -> list[tuple[re.Pattern[str], str]]:
    """Patterns for *old* as a JSON string holds it, each mapped to *new*'s spelling."""
    spellings = {
        str(old): str(new),
        old.as_posix(): new.as_posix(),
        "~/" + LEGACY_DATA_HOME: "~/" + new.relative_to(new.parent.parent).as_posix(),
    }
    out = []
    for before, after in spellings.items():
        escaped_before = before.replace("\\", "\\\\")
        escaped_after = after.replace("\\", "\\\\")
        # Not followed by a name character: ``~/.myiq-cli`` is another home.
        pattern = re.compile(re.escape(escaped_before) + r"(?![\w-])", re.IGNORECASE)
        out.append((pattern, escaped_after.replace("\\", "\\\\")))
    return out


def _json_files(home: Path):
    for root, dirs, files in os.walk(home):
        dirs[:] = [d for d in dirs if d not in _SKIPPED_DIRS and not d.startswith("workspace")]
        for name in files:
            if name.endswith(".json"):
                yield Path(root) / name


def _rewrite(path: Path, replacements: list[tuple[re.Pattern[str], str]]) -> None:
    try:
        if path.stat().st_size > _MAX_REWRITE_BYTES:
            return
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return
    updated = text
    for pattern, replacement in replacements:
        updated = pattern.sub(replacement, updated)
    updated = _ID_TOKEN.sub(r'"saokhue\1"', updated)
    if updated != text:
        _replace_text(path, updated)


def _replace_text(path: Path, updated: str) -> None:
    tmp = path.with_name(path.name + ".saokhue-tmp")
    try:
        tmp.write_text(updated, encoding="utf-8")
        os.replace(tmp, path)
    except OSError:
        logger.warning("Could not rewrite %s", path, exc_info=True)
        try:
            tmp.unlink()
        except OSError:
            pass
