"""The suite cannot reach, let alone turn off, the Windows that runs it."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from tempest_hostbridge import CommandSchema, HostBridge
from tests.conftest import POWER_BINARIES, WINDOWS_BINARIES, WINDOWS_MOUNT


@pytest.mark.parametrize("binary", WINDOWS_BINARIES)
def test_the_windows_binaries_are_stand_ins(
    binary: str, fake_windows_binaries: Path
) -> None:
    """The lookup a real spawn does finds the stand-in, not Windows."""
    assert shutil.which(binary) == str(fake_windows_binaries / binary)


def test_no_windows_drive_is_on_the_path() -> None:
    """A program without a stand-in is not found at all."""
    entries = os.environ["PATH"].split(os.pathsep)
    assert [entry for entry in entries if entry.startswith(WINDOWS_MOUNT)] == []


def test_a_subprocess_inherits_the_stand_ins(fake_windows_binaries: Path) -> None:
    """The documentation examples run in one, outside any monkeypatch."""
    result = subprocess.run(
        [sys.executable, "-c", "import shutil; print(shutil.which('shutdown.exe'))"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert result.stdout.strip() == str(fake_windows_binaries / "shutdown.exe")


@pytest.mark.parametrize("shell", ["cmd", "powershell"])
async def test_a_forgotten_fake_process_runs_the_stand_in(shell: str) -> None:
    """A command that was not faked ends in the stand-in, whose exit is 99."""
    command = CommandSchema.model_validate({"command": "ver", "shell": shell})
    assert (await HostBridge().run_command(command)).return_code == 99


@pytest.mark.live_windows
@pytest.mark.parametrize("binary", POWER_BINARIES)
def test_a_live_test_still_gets_the_power_stand_ins(
    binary: str, fake_windows_binaries: Path
) -> None:
    """The marker brings PowerShell back, never the power actions."""
    assert shutil.which(binary) == str(fake_windows_binaries / binary)
