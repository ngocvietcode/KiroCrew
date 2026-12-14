"""A MyIQ-era data home moves to the Sao Khuê one once, and nothing is deleted."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from kiro_crew import saokhue_home_migration as migration


@pytest.fixture
def home(tmp_path: Path) -> Path:
    return tmp_path


def _target(home: Path) -> Path:
    return home / ".vpbank" / "saokhue"


def test_no_legacy_home_changes_nothing(home: Path) -> None:
    assert migration.settle_data_home(_target(home)) == _target(home)
    assert not _target(home).exists()


def test_the_legacy_home_moves_into_place_and_is_marked(home: Path) -> None:
    (home / ".myiq").mkdir()
    (home / ".myiq" / "config.json").write_text("{}", encoding="utf-8")

    assert migration.settle_data_home(_target(home)) == _target(home)

    assert not (home / ".myiq").exists()
    assert (_target(home) / "config.json").is_file()
    assert (_target(home) / migration.MOVED_MARKER).read_text(encoding="utf-8") == str(
        home / ".myiq"
    )


def test_an_earlier_sao_khue_home_is_kept_as_a_backup(home: Path) -> None:
    (home / ".myiq").mkdir()
    _target(home).mkdir(parents=True)
    (_target(home) / "old.json").write_text("{}", encoding="utf-8")
    (home / ".vpbank" / ("saokhue" + migration.BACKUP_SUFFIX)).mkdir()

    migration.settle_data_home(_target(home))

    backup = home / ".vpbank" / ("saokhue" + migration.BACKUP_SUFFIX + "-1")
    assert (backup / "old.json").is_file()
    assert not (_target(home) / "old.json").exists()


def test_an_empty_sao_khue_home_is_replaced(home: Path) -> None:
    (home / ".myiq").mkdir()
    _target(home).mkdir(parents=True)

    migration.settle_data_home(_target(home))

    assert sorted(p.name for p in (home / ".vpbank").iterdir()) == ["saokhue"]


def test_a_failed_move_uses_the_legacy_home(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (home / ".myiq").mkdir()

    def _refuse(self: Path, target: Path) -> None:
        raise PermissionError("in use")

    monkeypatch.setattr(Path, "rename", _refuse)
    assert migration.settle_data_home(_target(home)) == home / ".myiq"
    assert (home / ".myiq").is_dir()


def test_the_cli_home_moves_without_a_marker(home: Path) -> None:
    (home / ".myiq-cli").mkdir()
    (home / ".myiq-cli" / "auth.json").write_text("{}", encoding="utf-8")

    target = home / ".saokhue-cli"
    assert migration.settle_cli_home(target) == target
    assert (target / "auth.json").is_file()
    assert not (target / migration.MOVED_MARKER).exists()


def test_finishing_rewrites_paths_ids_sessions_and_env(home: Path) -> None:
    legacy = home / ".myiq"
    legacy.mkdir()
    (legacy / "myiq_sessions").mkdir()
    (legacy / "config.json").write_text(
        json.dumps({"myiq": {"base_url": "u"}, "agent": {"acp_backend": "myiq"}}),
        encoding="utf-8",
    )
    (legacy / "session_map.json").write_text(
        json.dumps(
            {
                "cwd": str(legacy / "workspace"),
                "skill": "skill://~/.myiq/skills/x/SKILL.md",
                "cli": "~/.myiq-cli/auth.json",
                "theme": "myiq-dark",
            }
        ),
        encoding="utf-8",
    )
    (legacy / ".env").write_text(
        "MYIQ_BASE_URL=u\nexport MYIQ_MODEL=m\nOTHER=MYIQ_x\n", encoding="utf-8"
    )
    target = migration.settle_data_home(_target(home))

    migration.finish_moved_home(target)

    config = json.loads((target / "config.json").read_text(encoding="utf-8"))
    assert config == {"saokhue": {"base_url": "u"}, "agent": {"acp_backend": "saokhue"}}
    state = json.loads((target / "session_map.json").read_text(encoding="utf-8"))
    assert state == {
        "cwd": str(target / "workspace"),
        "skill": "skill://~/.vpbank/saokhue/skills/x/SKILL.md",
        "cli": "~/.myiq-cli/auth.json",
        "theme": "saokhue-dark",
    }
    assert (target / "saokhue_sessions").is_dir()
    assert (target / ".env").read_text(encoding="utf-8") == (
        "SAOKHUE_BASE_URL=u\nexport SAOKHUE_MODEL=m\nOTHER=MYIQ_x\n"
    )
    assert not (target / migration.MOVED_MARKER).exists()


def test_finishing_without_a_marker_does_nothing(home: Path) -> None:
    target = _target(home)
    target.mkdir(parents=True)
    (target / "config.json").write_text('{"myiq": {}}', encoding="utf-8")

    migration.finish_moved_home(target)

    assert (target / "config.json").read_text(encoding="utf-8") == '{"myiq": {}}'
