"""A stand-in for the subprocess the bridge spawns."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock


def fake_process(
    return_code: int = 0,
    stdout: bytes = b"",
    stderr: bytes = b"",
    *,
    times_out: bool = False,
) -> MagicMock:
    """Build a stand-in for an ``asyncio`` subprocess.

    Args:
        return_code (int): Exit status the fake reports.
        stdout (bytes): Bytes ``communicate`` yields as stdout.
        stderr (bytes): Bytes ``communicate`` yields as stderr.
        times_out (bool): Make ``communicate`` raise ``TimeoutError``, which
            is what ``asyncio.wait_for`` raises on expiry.

    Returns:
        MagicMock: The fake process, with ``kill`` and ``wait`` recorded.
    """
    process = MagicMock()
    process.returncode = return_code
    process.communicate = (
        AsyncMock(side_effect=TimeoutError)
        if times_out
        else AsyncMock(return_value=(stdout, stderr))
    )
    process.kill = MagicMock()
    process.wait = AsyncMock()
    return process
