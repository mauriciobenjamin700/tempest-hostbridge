"""Defects the review before 0.1.0 found, each pinned by its own test."""

from __future__ import annotations

import asyncio
import os
import sys
import time
from pathlib import Path

import httpx
import pytest

from tempest_hostbridge import (
    FileDeleteSchema,
    FileWriteSchema,
    HostBridge,
    HostBridgeConfig,
    HostBridgeRemoteError,
    InvalidHostPathError,
    RemoteHostBridge,
    ensure_path_allowed,
    run_subprocess,
)
from tests.hostbridge.agent_helpers import TOKEN


def _bridge(base: Path) -> HostBridge:
    """Build a bridge confined to one directory.

    Args:
        base (Path): The allowed directory.

    Returns:
        HostBridge: The bridge.
    """
    return HostBridge(HostBridgeConfig(allowed_base_paths=(str(base),)))


def test_one_string_is_not_a_list_of_bases() -> None:
    """A string iterates by letter, and its first letter is the root."""
    with pytest.raises(TypeError, match="not one string"):
        HostBridgeConfig(allowed_base_paths="/srv/files")  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="not one string"):
        ensure_path_allowed(Path("/etc/passwd"), "/srv/files")  # type: ignore[arg-type]


@pytest.mark.parametrize("entry", ["", "  "])
def test_an_empty_base_is_refused(entry: str) -> None:
    """An empty entry resolves to the current directory."""
    with pytest.raises(ValueError, match="empty entry"):
        HostBridgeConfig(allowed_base_paths=(entry,))


def test_limits_below_one_are_refused() -> None:
    """A zero timeout or ceiling is a mistake, not a configuration."""
    with pytest.raises(ValueError, match="default_command_timeout"):
        HostBridgeConfig(default_command_timeout=0)
    with pytest.raises(ValueError, match="max_file_read_bytes"):
        HostBridgeConfig(max_file_read_bytes=0)


async def test_a_failed_encoding_leaves_the_file_as_it_was(tmp_path: Path) -> None:
    """The text is encoded before the file is truncated."""
    target = tmp_path / "a.txt"
    target.write_text("before", encoding="utf-8")
    with pytest.raises(UnicodeEncodeError):
        await _bridge(tmp_path).write_text(
            FileWriteSchema(path=str(target), content="\u20ac", encoding="ascii")
        )
    assert target.read_text(encoding="utf-8") == "before"


async def test_windows_line_endings_survive_a_read(tmp_path: Path) -> None:
    """A read followed by a write does not change the file."""
    target = tmp_path / "a.txt"
    target.write_bytes(b"one\r\ntwo\r\n")
    content = (await _bridge(tmp_path).read_text(str(target))).content
    assert content == "one\r\ntwo\r\n"


async def test_writing_to_a_fifo_is_refused(tmp_path: Path) -> None:
    """Opening a pipe nobody reads would wait forever."""
    os.mkfifo(tmp_path / "pipe")
    with pytest.raises(InvalidHostPathError):
        await asyncio.wait_for(
            _bridge(tmp_path).write_text(
                FileWriteSchema(path=str(tmp_path / "pipe"), content="x")
            ),
            timeout=5,
        )


async def test_delete_removes_the_link_and_keeps_its_target(tmp_path: Path) -> None:
    """Deleting a link never deletes the file it points at."""
    target = tmp_path / "real.txt"
    target.write_text("kept", encoding="utf-8")
    link = tmp_path / "link.txt"
    link.symlink_to(target)
    await _bridge(tmp_path).delete(FileDeleteSchema(path=str(link)))
    assert not link.is_symlink()
    assert target.read_text(encoding="utf-8") == "kept"


async def test_a_path_keeps_its_trailing_space(tmp_path: Path) -> None:
    """``"a "`` and ``"a"`` are two files."""
    (tmp_path / "a").write_text("other", encoding="utf-8")
    (tmp_path / "a ").write_text("mine", encoding="utf-8")
    await _bridge(tmp_path).delete(FileDeleteSchema(path=str(tmp_path / "a ")))
    assert (tmp_path / "a").exists()
    assert not (tmp_path / "a ").exists()


async def test_a_nul_byte_is_an_invalid_path(tmp_path: Path) -> None:
    """The caller gets the bridge's error, not a bare ``ValueError``."""
    with pytest.raises(InvalidHostPathError):
        await _bridge(tmp_path).read_text(f"{tmp_path}/a\x00b")


async def test_a_cancelled_call_kills_the_process(tmp_path: Path) -> None:
    """The command does not outlive the task that asked for it."""
    marker = tmp_path / "marker"
    code = (
        f"import time, pathlib; time.sleep(1.5); pathlib.Path({str(marker)!r}).touch()"
    )
    task = asyncio.create_task(run_subprocess([sys.executable, "-c", code]))
    await asyncio.sleep(0.3)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    deadline = time.monotonic() + 2
    while time.monotonic() < deadline:
        await asyncio.sleep(0.1)
    assert not marker.exists()


async def test_a_page_that_is_not_the_agent_is_a_remote_error() -> None:
    """A proxy answering 200 with HTML is named, not a decoding traceback."""
    async with RemoteHostBridge(
        "http://agent",
        token=TOKEN,
        transport=httpx.MockTransport(lambda _: httpx.Response(200, text="<html>")),
    ) as bridge:
        with pytest.raises(HostBridgeRemoteError):
            await bridge.host_info()
