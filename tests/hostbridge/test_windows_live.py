"""What the docs state about Windows, measured on the Windows under this WSL.

Skipped unless ``TEMPEST_HOSTBRIDGE_LIVE_WINDOWS=1``, and anywhere without the
Windows interop, so that a plain ``make check`` starts no Windows program.
Nothing here changes the host: it lists a folder, reads an environment variable
and prints text.
"""

from __future__ import annotations

import base64
import os
import shutil

import pytest

from tempest_hostbridge import (
    HostBridge,
    HostBridgeConfig,
    InvalidHostPathError,
    run_cmd,
    run_powershell,
    run_subprocess,
)
from tempest_hostbridge.bridge import _WRITE_PAYLOAD_SCRIPT

pytestmark = [
    pytest.mark.live_windows,
    pytest.mark.skipif(
        os.environ.get("TEMPEST_HOSTBRIDGE_LIVE_WINDOWS") != "1"
        or shutil.which("powershell.exe") is None
        or shutil.which("wslpath") is None,
        reason="needs TEMPEST_HOSTBRIDGE_LIVE_WINDOWS=1 and WSL with Windows interop",
    ),
]

FONTS = "/mnt/c/Windows/Fonts"
UTF8 = "[Console]::OutputEncoding = [Text.Encoding]::UTF8; "


async def test_the_picker_script_keeps_accents() -> None:
    """A chosen path with an accent comes back usable."""
    script = "$payload = @{ paths = @('C:\\ação.pdf') };" + _WRITE_PAYLOAD_SCRIPT
    encoded = base64.b64encode(script.encode("utf-16-le")).decode()
    result = await run_subprocess(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded]
    )
    assert result.stdout == '{"paths":["C:\\\\ação.pdf"]}'


async def test_a_command_keeps_accents_when_it_asks_for_utf_8() -> None:
    """The prefix the commands page gives is what makes it work."""
    assert (await run_powershell(UTF8 + "'ação'")).stdout.strip() == "ação"


async def test_a_windows_command_sees_only_what_wslenv_lists(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The process environment stops at the WSL border."""
    monkeypatch.setenv("HOSTBRIDGE_PROBE", "secret")
    monkeypatch.delenv("WSLENV", raising=False)
    command = "$env:HOSTBRIDGE_PROBE"
    assert (await run_powershell(command)).stdout.strip() == ""
    monkeypatch.setenv("WSLENV", "HOSTBRIDGE_PROBE")
    assert (await run_powershell(command)).stdout.strip() == "secret"


async def test_a_command_runs_as_a_windows_account() -> None:
    """``whoami`` answers ``machine\\account``, not the Linux user."""
    assert "\\" in (await run_cmd("whoami")).stdout


async def test_the_base_is_written_in_the_local_form() -> None:
    """A ``C:`` base denies everything, and the check is case-sensitive."""
    local = HostBridge(HostBridgeConfig(allowed_base_paths=(FONTS,)))
    assert (await local.list_dir("C:\\Windows\\Fonts")).path == FONTS
    with pytest.raises(InvalidHostPathError):
        await local.list_dir("c:\\windows\\fonts")
    drive = HostBridge(HostBridgeConfig(allowed_base_paths=("C:\\Windows\\Fonts",)))
    with pytest.raises(InvalidHostPathError):
        await drive.list_dir("C:\\Windows\\Fonts")
