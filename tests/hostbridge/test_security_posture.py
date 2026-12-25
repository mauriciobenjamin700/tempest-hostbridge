"""What the bridge refuses, and what it leaves to the operator.

Every sentence of ``docs/security.md`` that states a behaviour is pinned here,
the refusals and the limits alike: a limit the page names stops being true the
day the code changes, and then this file fails.
"""

from __future__ import annotations

import asyncio
import logging
import os
import signal
import sys
import time
from pathlib import Path

import httpx
import pytest
from pydantic import ValidationError

from tempest_hostbridge import (
    CommandSchema,
    FileDeleteSchema,
    FilePickSchema,
    FileWriteSchema,
    HostBridge,
    HostBridgeConfig,
    HostBridgeRemoteError,
    HostCommandTimeoutError,
    HostFileNotFoundError,
    HostFileTooLargeError,
    InvalidHostPathError,
    PowerActionSchema,
    RemoteHostBridge,
    run_subprocess,
)
from tests.hostbridge.agent_helpers import TOKEN


@pytest.fixture
def base(tmp_path: Path) -> Path:
    """The allowed directory, next to one that is not.

    Args:
        tmp_path (Path): pytest's per-test temporary directory.

    Returns:
        Path: ``tmp_path / "base"``; ``tmp_path / "secret"`` holds ``key``.
    """
    (tmp_path / "secret").mkdir()
    (tmp_path / "secret" / "key").write_text("s3cret", encoding="utf-8")
    allowed = tmp_path / "base"
    allowed.mkdir()
    return allowed


@pytest.fixture
def confined(base: Path) -> HostBridge:
    """A bridge that may touch ``base`` only.

    Args:
        base (Path): The allowed directory.

    Returns:
        HostBridge: The bridge.
    """
    return HostBridge(HostBridgeConfig(allowed_base_paths=(str(base),)))


class TestRefusals:
    """The file surface never leaves the allowed directories."""

    async def test_an_unconfigured_bridge_denies_every_file_method(
        self, base: Path
    ) -> None:
        """No ``allowed_base_paths`` means no path at all, not every path."""
        bridge = HostBridge()
        target = str(base / "a.txt")
        for call in (
            bridge.read_text(target),
            bridge.read_pdf(target),
            bridge.list_dir(str(base)),
            bridge.write_text(FileWriteSchema(path=target, content="x")),
            bridge.delete(FileDeleteSchema(path=target, missing_ok=True)),
            bridge.pick_file(FilePickSchema(initial_dir=str(base))),
        ):
            with pytest.raises(InvalidHostPathError):
                await call
        assert not (base / "a.txt").exists()

    async def test_a_symlink_out_of_the_base_is_refused_by_every_method(
        self, confined: HostBridge, base: Path
    ) -> None:
        """The link lives inside the base; what it names does not."""
        (base / "link").symlink_to(base.parent / "secret")
        inside = str(base / "link" / "key")
        for call in (
            confined.read_text(inside),
            confined.read_pdf(inside),
            confined.list_dir(str(base / "link")),
            confined.write_text(FileWriteSchema(path=inside, content="x")),
            confined.delete(FileDeleteSchema(path=inside)),
            confined.pick_file(FilePickSchema(initial_dir=str(base / "link"))),
        ):
            with pytest.raises(InvalidHostPathError):
                await call
        assert (base.parent / "secret" / "key").read_text() == "s3cret"

    async def test_a_refused_write_creates_no_parent_directory(
        self, confined: HostBridge, base: Path
    ) -> None:
        """``create_parents`` runs after the check, never before it."""
        outside = base.parent / "new" / "deep" / "a.txt"
        with pytest.raises(InvalidHostPathError):
            await confined.write_text(FileWriteSchema(path=str(outside), content="x"))
        assert not (base.parent / "new").exists()

    async def test_the_read_ceiling_covers_pdfs(self, base: Path) -> None:
        """A PDF over ``max_file_read_bytes`` is refused before it is parsed."""
        (base / "a.pdf").write_bytes(b"%PDF-" + b"0" * 100)
        bridge = HostBridge(
            HostBridgeConfig(allowed_base_paths=(str(base),), max_file_read_bytes=10)
        )
        with pytest.raises(HostFileTooLargeError):
            await bridge.read_pdf(str(base / "a.pdf"))

    async def test_a_fifo_is_not_a_file(self, confined: HostBridge, base: Path) -> None:
        """A named pipe would block the read for ever; it is a not-found."""
        os.mkfifo(base / "pipe")
        with pytest.raises(HostFileNotFoundError):
            await confined.read_text(str(base / "pipe"))

    @pytest.mark.parametrize("timeout", [0, 601])
    def test_a_command_timeout_is_bounded(self, timeout: int) -> None:
        """One second to ten minutes."""
        with pytest.raises(ValidationError):
            CommandSchema(command="x", timeout=timeout)

    def test_an_empty_command_is_refused(self) -> None:
        """There is nothing to run."""
        with pytest.raises(ValidationError):
            CommandSchema(command="")

    @pytest.mark.parametrize("wait", [4, 1801])
    def test_the_picker_wait_is_bounded(self, wait: int) -> None:
        """Five seconds to half an hour."""
        with pytest.raises(ValidationError):
            FilePickSchema(timeout_seconds=wait)

    @pytest.mark.parametrize("seconds", [-1, 86401])
    def test_a_power_delay_is_bounded(self, seconds: int) -> None:
        """Now to one day."""
        with pytest.raises(ValidationError):
            PowerActionSchema(seconds=seconds)


class TestLimits:
    """What the bridge does not do, so the operator has to."""

    async def test_a_command_is_not_confined_to_the_base(self, base: Path) -> None:
        """``allowed_base_paths`` rules the file methods, never a command."""
        shell = base.parent / "fake-cmd"
        shell.write_text('#!/bin/sh\nexec /bin/sh -c "$2"\n', encoding="utf-8")
        shell.chmod(0o755)
        bridge = HostBridge(
            HostBridgeConfig(allowed_base_paths=(str(base),), cmd_binary=str(shell))
        )
        secret = base.parent / "secret" / "key"
        result = await bridge.run_command(
            CommandSchema(command=f"cat '{secret}'", shell="cmd")
        )
        assert result.stdout == "s3cret"

    async def test_a_command_sees_the_environment_of_this_process(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A secret the service was started with is a secret a command reads."""
        monkeypatch.setenv("DATABASE_PASSWORD", "hunter2")
        result = await run_subprocess(["/bin/sh", "-c", "echo $DATABASE_PASSWORD"])
        assert result.stdout == "hunter2\n"

    async def test_the_600_second_ceiling_is_the_schema_s_alone(self) -> None:
        """The configuration and the functions apply the time they are given."""
        config = HostBridgeConfig(default_command_timeout=86_400)
        result = await run_subprocess([sys.executable, "-c", ""], config=config)
        assert result.return_code == 0
        with pytest.raises(ValidationError):
            CommandSchema(command="x", timeout=86_400)

    async def test_command_output_has_no_ceiling(self) -> None:
        """``max_file_read_bytes`` is for files: 20 MB of output is returned."""
        result = await run_subprocess(
            [sys.executable, "-c", "print('x' * 20_000_000, end='')"]
        )
        assert len(result.stdout) == 20_000_000

    async def test_the_timeout_holds_when_a_child_keeps_the_pipe_open(
        self, tmp_path: Path
    ) -> None:
        """The call returns; the child it left behind is still running.

        ``Process.wait`` resolves once the pipes close, and a child inherits
        them: waiting for it without a bound turned a one-second timeout into
        however long the child lived.
        """
        pids = tmp_path / "pids"
        script = f"sleep 20 & echo $$ $! > '{pids}'; wait"
        started = time.perf_counter()
        with pytest.raises(HostCommandTimeoutError):
            await run_subprocess(["/bin/sh", "-c", script], timeout=1)
        elapsed = time.perf_counter() - started
        parent, child = (int(pid) for pid in pids.read_text().split())
        assert elapsed < 10
        with pytest.raises(ProcessLookupError):
            os.kill(parent, 0)
        os.kill(child, 0)
        os.kill(child, signal.SIGKILL)
        await asyncio.sleep(0.2)

    async def test_a_listing_reports_the_target_of_a_link_that_leaves(
        self, confined: HostBridge, base: Path
    ) -> None:
        """Size and date of the target are visible; its content is not."""
        (base / "link").symlink_to(base.parent / "secret" / "key")
        listing = await confined.list_dir(str(base))
        assert [(entry.name, entry.size_bytes) for entry in listing.entries] == [
            ("link", 6)
        ]
        with pytest.raises(InvalidHostPathError):
            await confined.read_text(str(base / "link"))

    async def test_the_check_and_the_open_are_two_steps(self, base: Path) -> None:
        """Whoever swaps a directory for a link in between redirects the write."""

        class Raced(HostBridge):
            """A bridge whose directory is swapped right after the check."""

            async def _resolve(self, raw_path: str) -> Path:
                """Resolve, then do what a concurrent local user could.

                Args:
                    raw_path (str): The path asked for.

                Returns:
                    Path: The path, checked before the swap.
                """
                resolved = await super()._resolve(raw_path)
                (base / "sub").rmdir()
                (base / "sub").symlink_to(base.parent / "secret")
                return resolved

        (base / "sub").mkdir()
        bridge = Raced(HostBridgeConfig(allowed_base_paths=(str(base),)))
        await bridge.write_text(
            FileWriteSchema(path=str(base / "sub" / "key"), content="overwritten")
        )
        assert (base.parent / "secret" / "key").read_text() == "overwritten"


class TestTheWire:
    """Where the token of a ``RemoteHostBridge`` goes."""

    async def test_a_redirect_is_not_followed(self) -> None:
        """A redirect would carry the token to whoever the answer names."""
        seen: list[str] = []

        def handler(request: httpx.Request) -> httpx.Response:
            seen.append(request.url.host)
            return httpx.Response(302, headers={"Location": "http://evil/system/info"})

        async with RemoteHostBridge(
            "http://agent", token=TOKEN, transport=httpx.MockTransport(handler)
        ) as remote:
            with pytest.raises(HostBridgeRemoteError):
                await remote.host_info()
        assert seen == ["agent"]

    async def test_a_proxy_from_the_environment_sees_the_token(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """``httpx`` honours ``HTTP_PROXY``; ``NO_PROXY`` keeps the agent off it."""
        received: list[bytes] = []

        async def proxy(
            reader: asyncio.StreamReader, writer: asyncio.StreamWriter
        ) -> None:
            received.append(await reader.readuntil(b"\r\n\r\n"))
            writer.write(b"HTTP/1.1 502 Bad Gateway\r\nContent-Length: 0\r\n\r\n")
            await writer.drain()
            writer.close()

        server = await asyncio.start_server(proxy, "127.0.0.1", 0)
        port: int = server.sockets[0].getsockname()[1]
        for name in ("NO_PROXY", "no_proxy", "ALL_PROXY", "all_proxy", "http_proxy"):
            monkeypatch.delenv(name, raising=False)
        monkeypatch.setenv("HTTP_PROXY", f"http://127.0.0.1:{port}")
        async with server:
            async with RemoteHostBridge("http://agent.invalid", token=TOKEN) as remote:
                with pytest.raises(HostBridgeRemoteError):
                    await remote.host_info()
            assert TOKEN.encode() in received[0]
            monkeypatch.setenv("NO_PROXY", "agent.invalid")
            direct = RemoteHostBridge("http://agent.invalid", token=TOKEN)
            with pytest.raises(Exception, match="not available"):
                await direct.host_info()
            await direct.aclose()
        assert len(received) == 1

    async def test_a_pdf_password_reaches_the_log_of_httpx(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        """The password is in the URL, and ``httpx`` logs URLs at ``INFO``."""
        agent = httpx.MockTransport(lambda _: httpx.Response(404, json={}))
        async with RemoteHostBridge("http://agent", token=TOKEN, transport=agent) as b:
            for level in (logging.INFO, logging.WARNING):
                caplog.clear()
                with (
                    caplog.at_level(level, logger="httpx"),
                    pytest.raises(HostBridgeRemoteError),
                ):
                    await b.read_pdf("/a.pdf", password="s3cret-pdf")
                assert ("s3cret-pdf" in caplog.text) is (level == logging.INFO)

    def test_the_token_is_not_in_the_repr(self) -> None:
        """A bridge that reaches a log line does not carry its secret there."""
        assert TOKEN not in repr(RemoteHostBridge("http://agent", token=TOKEN))
