"""Keep every test away from the Windows under this WSL.

Under WSL the inherited ``PATH`` reaches ``/mnt/c/WINDOWS/system32``, so a test
that forgets the fake process would run the real ``shutdown.exe``.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

POWER_BINARIES: tuple[str, ...] = ("shutdown.exe", "rundll32.exe")
"""What the power actions run by name, whatever the config says."""

WINDOWS_BINARIES: tuple[str, ...] = (*POWER_BINARIES, "powershell.exe", "cmd.exe")
"""Every Windows program the package starts with the default config."""

WINDOWS_MOUNT: str = "/mnt/"
"""Where WSL mounts the Windows drives."""


@pytest.fixture(autouse=True)
def fake_windows_binaries(
    request: pytest.FixtureRequest,
    tmp_path_factory: pytest.TempPathFactory,
    monkeypatch: pytest.MonkeyPatch,
) -> Path:
    """Put stand-ins that exit 99 on ``PATH`` and take the Windows drives off it.

    A subprocess the test starts inherits this ``PATH``. A test marked
    ``live_windows`` keeps the drives and the real interpreters, and still gets
    the stand-ins of :data:`POWER_BINARIES`.

    Blind spot: a Windows program started by its full path.

    Args:
        request (pytest.FixtureRequest): Tells whether the test is marked.
        tmp_path_factory (pytest.TempPathFactory): Makes the folder.
        monkeypatch (pytest.MonkeyPatch): Restores ``PATH`` afterwards.

    Returns:
        Path: The folder with the stand-ins.
    """
    live = request.node.get_closest_marker("live_windows") is not None
    folder = tmp_path_factory.mktemp("windows")
    for binary in POWER_BINARIES if live else WINDOWS_BINARIES:
        script = folder / binary
        script.write_text("#!/bin/sh\nexit 99\n", encoding="utf-8")
        script.chmod(0o755)
    inherited = os.environ.get("PATH", "").split(os.pathsep)
    kept = [entry for entry in inherited if live or not entry.startswith(WINDOWS_MOUNT)]
    monkeypatch.setenv("PATH", os.pathsep.join([str(folder), *kept]))
    return folder
