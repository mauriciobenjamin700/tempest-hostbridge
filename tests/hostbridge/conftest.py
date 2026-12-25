"""Fixtures shared by the host bridge suite."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from tempest_hostbridge import HostBridge, HostBridgeConfig

POWER_BINARIES: tuple[str, ...] = ("shutdown.exe", "rundll32.exe")
"""What the power actions run by name, whatever the config says."""


@pytest.fixture(autouse=True)
def fake_power_binaries(
    tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> Path:
    """Put harmless stand-ins ahead of the binaries that turn Windows off.

    Under WSL the inherited ``PATH`` reaches ``/mnt/c/WINDOWS/system32``, so a
    test that forgets the fake process would run the real ``shutdown.exe``. The
    rest of ``PATH`` stays, because ``test_windows_live.py`` needs it.

    Args:
        tmp_path_factory (pytest.TempPathFactory): Makes the folder.
        monkeypatch (pytest.MonkeyPatch): Restores ``PATH`` afterwards.

    Returns:
        Path: The folder with the stand-ins.
    """
    folder = tmp_path_factory.mktemp("power")
    for binary in POWER_BINARIES:
        script = folder / binary
        script.write_text("#!/bin/sh\nexit 99\n", encoding="utf-8")
        script.chmod(0o755)
    monkeypatch.setenv("PATH", f"{folder}{os.pathsep}{os.environ.get('PATH', '')}")
    return folder


@pytest.fixture
def config(tmp_path: Path) -> HostBridgeConfig:
    """A config allowing exactly one writable directory.

    Args:
        tmp_path (Path): pytest's per-test temporary directory.

    Returns:
        HostBridgeConfig: Config whose only allowed base is ``tmp_path``.
    """
    return HostBridgeConfig(allowed_base_paths=(str(tmp_path),))


@pytest.fixture
def bridge(config: HostBridgeConfig) -> HostBridge:
    """A bridge over the temp-directory config.

    Args:
        config (HostBridgeConfig): The confined config.

    Returns:
        HostBridge: The bridge under test.
    """
    return HostBridge(config)
