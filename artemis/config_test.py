"""Config-loader smoke-test — missing file → defaults; partial → merge; reload-without-restart.

Tests:
 1. Missing file → all defaults returned.
 2. Partial file → merge (file keys override; absent keys use defaults).
 3. Full file → all keys from file.
 4. artemis_config_reload re-reads a changed file WITHOUT daemon restart.
 5. get() returns a copy (mutations don't affect module state).

Run: .venv/bin/python argus/config_test.py
"""

import os
import tempfile
from pathlib import Path


def _write_yaml(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def test_missing_file_returns_defaults() -> None:
    """Cell 1: missing config file → all subsystem defaults returned."""
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["ARTEMIS_CONFIG_DIR"] = tmp
        try:
            # Force fresh module state
            import importlib

            import artemis.config as cfg_mod
            importlib.reload(cfg_mod)

            result = cfg_mod.get("sentinel")
            assert result["enabled"] is True, f"expected enabled=True; got {result['enabled']!r}"
            assert "check_interval_seconds" in result, "missing check_interval_seconds default"
            print(f"  missing-file sentinel: {result}")

            result_budget = cfg_mod.get("budget")
            assert "warn_threshold_pct" in result_budget
            assert "hard_threshold_pct" in result_budget
        finally:
            del os.environ["ARTEMIS_CONFIG_DIR"]
    print("PASS cell 1: missing file → defaults for all subsystems")


def test_partial_file_merges_with_defaults() -> None:
    """Cell 2: partial YAML (some keys) → file keys override; absent keys use defaults."""
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["ARTEMIS_CONFIG_DIR"] = tmp
        try:
            sentinel_path = Path(tmp) / "sentinel.yaml"
            _write_yaml(sentinel_path, "check_interval_seconds: 60\n")

            import importlib

            import artemis.config as cfg_mod
            importlib.reload(cfg_mod)

            result = cfg_mod.get("sentinel")
            # File-provided key overrides default
            assert result["check_interval_seconds"] == 60, (
                f"expected 60 from file; got {result['check_interval_seconds']!r}"
            )
            # Missing key falls back to default
            assert result["enabled"] is True, (
                f"expected enabled=True from default; got {result['enabled']!r}"
            )
        finally:
            del os.environ["ARTEMIS_CONFIG_DIR"]
    print("PASS cell 2: partial file → merge with defaults")


def test_full_file_overrides_defaults() -> None:
    """Cell 3: full YAML overrides all defaults."""
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["ARTEMIS_CONFIG_DIR"] = tmp
        try:
            bash_path = Path(tmp) / "bash.yaml"
            _write_yaml(
                bash_path,
                "enabled: false\ndefault_timeout_seconds: 60\nmax_output_lines: 200\n",
            )

            import importlib

            import artemis.config as cfg_mod
            importlib.reload(cfg_mod)

            result = cfg_mod.get("bash")
            assert result["enabled"] is False, f"expected enabled=False; got {result['enabled']!r}"
            assert result["default_timeout_seconds"] == 60
            assert result["max_output_lines"] == 200
        finally:
            del os.environ["ARTEMIS_CONFIG_DIR"]
    print("PASS cell 3: full file overrides all defaults")


def test_reload_reads_changed_file_no_restart() -> None:
    """Cell 4: reload_all() re-reads changed file without daemon restart."""
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["ARTEMIS_CONFIG_DIR"] = tmp
        try:
            import importlib

            import artemis.config as cfg_mod
            importlib.reload(cfg_mod)

            # Initial load — no file, gets default
            before = cfg_mod.get("budget")
            assert before["warn_threshold_pct"] == 80, "unexpected initial default"

            # Write a file with a different value
            budget_path = Path(tmp) / "budget.yaml"
            _write_yaml(budget_path, "warn_threshold_pct: 70\n")

            # Reload WITHOUT daemon restart
            cfg_mod.reload_all()
            after = cfg_mod.get("budget")
            assert after["warn_threshold_pct"] == 70, (
                f"expected 70 after reload; got {after['warn_threshold_pct']!r}"
            )
            # hard_threshold_pct not in file → still default
            assert after["hard_threshold_pct"] == 95, (
                f"expected default 95; got {after['hard_threshold_pct']!r}"
            )
        finally:
            del os.environ["ARTEMIS_CONFIG_DIR"]
    print("PASS cell 4: reload_all re-reads changed file without restart")


def test_get_returns_copy() -> None:
    """Cell 5: get() returns a copy — mutations don't affect module-level state."""
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["ARTEMIS_CONFIG_DIR"] = tmp
        try:
            import importlib

            import artemis.config as cfg_mod
            importlib.reload(cfg_mod)

            cfg1 = cfg_mod.get("sentinel")
            cfg1["enabled"] = False  # mutate the returned dict

            cfg2 = cfg_mod.get("sentinel")
            assert cfg2["enabled"] is True, (
                f"mutation of returned dict affected module state: {cfg2['enabled']!r}"
            )
        finally:
            del os.environ["ARTEMIS_CONFIG_DIR"]
    print("PASS cell 5: get() returns a defensive copy")


def main() -> int:
    test_missing_file_returns_defaults()
    test_partial_file_merges_with_defaults()
    test_full_file_overrides_defaults()
    test_reload_reads_changed_file_no_restart()
    test_get_returns_copy()
    print("\nPASS: all 5 config-loader cells")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
