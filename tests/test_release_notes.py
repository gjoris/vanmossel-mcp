"""The release helper checks the tag and extracts the changelog section (#9)."""

import importlib.util
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location("release_notes", Path(__file__).parents[1] / "scripts" / "release_notes.py")
release_notes = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release_notes)

CHANGELOG = """# Changelog

## [Unreleased]

## [1.0.0] - 2026-12-28

### Added
- First stable release.

## [0.1.0] - 2026-12-28

- Prototype.

[1.0.0]: https://example/1.0.0
"""


def test_extracts_the_section_for_a_version():
    assert release_notes.section(CHANGELOG, "1.0.0") == "### Added\n- First stable release."
    assert release_notes.section(CHANGELOG, "0.1.0") == "- Prototype."


def test_missing_or_empty_section_is_an_error():
    with pytest.raises(SystemExit, match="no changelog entry for 2.0.0"):
        release_notes.section(CHANGELOG, "2.0.0")
    with pytest.raises(SystemExit, match="no changelog entry for Unreleased"):
        release_notes.section(CHANGELOG, "Unreleased")


def test_tag_must_match_project_version():
    assert release_notes.check_tag("v1.0.0", "1.0.0") == "1.0.0"
    with pytest.raises(SystemExit, match="does not match"):
        release_notes.check_tag("v1.0.1", "1.0.0")
    with pytest.raises(SystemExit, match="not a release tag"):
        release_notes.check_tag("1.0.0", "1.0.0")


def test_main_writes_notes_for_the_tag(tmp_path, capsys):
    (tmp_path / "CHANGELOG.md").write_text(CHANGELOG)
    (tmp_path / "pyproject.toml").write_text('[project]\nname = "x"\nversion = "1.0.0"\n')
    release_notes.main(["v1.0.0", str(tmp_path)])
    assert capsys.readouterr().out.strip() == "### Added\n- First stable release."


def test_runs_as_a_script(tmp_path, capsys, monkeypatch):
    import runpy

    (tmp_path / "CHANGELOG.md").write_text(CHANGELOG)
    (tmp_path / "pyproject.toml").write_text('[project]\nname = "x"\nversion = "0.1.0"\n')
    monkeypatch.setattr("sys.argv", ["release_notes.py", "v0.1.0", str(tmp_path)])
    runpy.run_path(str(Path(__file__).parents[1] / "scripts" / "release_notes.py"), run_name="__main__")
    assert capsys.readouterr().out.strip() == "- Prototype."


def test_defaults_to_the_current_directory(tmp_path, capsys, monkeypatch):
    (tmp_path / "CHANGELOG.md").write_text(CHANGELOG)
    (tmp_path / "pyproject.toml").write_text('[project]\nname = "x"\nversion = "1.0.0"\n')
    monkeypatch.chdir(tmp_path)
    release_notes.main(["v1.0.0"])
    assert "First stable release." in capsys.readouterr().out
