"""``RemoteHostBridge`` against a stand-in agent speaking the router's contract.

Every call crosses ``httpx`` into :mod:`tests.hostbridge.agent_helpers` over a
recording fake bridge, so no PowerShell is needed and what is asserted is the
wire: the arguments that reach the host side, the schemas that come back and
the exception each failure turns into. The same assertions run against the
real FastAPI agent in ``tempest-fastapi-sdk`` (``tests/hostbridge/test_remote.py``
there).
"""

from __future__ import annotations

import inspect
import socket

import httpx
import pytest
from tempest_common.errors import TempestError
from tempest_common.pdf import PdfDecryptError, PdfExtractError, PdfExtractorEnum

from tempest_hostbridge import (
    CommandSchema,
    FileDeleteSchema,
    FilePickSchema,
    FileWriteSchema,
    HostBridge,
    HostBridgeProtocol,
    HostBridgeRemoteError,
    HostBridgeUnauthorizedError,
    HostCommandError,
    HostCommandTimeoutError,
    HostFileDecodeError,
    HostFileNotFoundError,
    HostFileTooLargeError,
    HostUnavailableError,
    InvalidHostPathError,
    PowerActionSchema,
    RemoteHostBridge,
)
from tests.hostbridge.agent_helpers import (
    CONTENT,
    INFO,
    LISTING,
    PDF,
    PICKED,
    RESULT,
    TOKEN,
    RecordingBridge,
    remote_over,
)


class TestRoundTrip:
    """Every method reaches the host side intact and returns its schema."""

    async def test_power_actions(self) -> None:
        """Payloads arrive equal, and the sentence comes back."""
        fake = RecordingBridge()
        action = PowerActionSchema(seconds=60, force=True, message="bye")
        async with remote_over(fake) as remote:
            assert await remote.shutdown(action) == "Shutdown scheduled."
            assert await remote.restart() == "Restart scheduled."
            assert await remote.abort_shutdown() == "Shutdown aborted."
            assert await remote.lock() == "Workstation locked."
            assert await remote.logoff() == "User logoff triggered."
        assert fake.calls == [
            ("shutdown", (action,)),
            ("restart", (PowerActionSchema(),)),
            ("abort_shutdown", ()),
            ("lock", ()),
            ("logoff", ()),
        ]

    async def test_host_info_and_command(self) -> None:
        """Whitespace in command output survives the wire."""
        fake = RecordingBridge()
        command = CommandSchema(command="dir", shell="cmd", timeout=5)
        async with remote_over(fake) as remote:
            assert await remote.host_info() == INFO
            assert await remote.run_command(command) == RESULT
        assert fake.calls == [("host_info", ()), ("run_command", (command,))]

    async def test_files(self) -> None:
        """Reads, writes, listings and deletes carry every argument."""
        fake = RecordingBridge()
        write = FileWriteSchema(
            path="C:\\a.txt", content="x\n", append=True, create_parents=True
        )
        delete = FileDeleteSchema(path="C:\\a.txt", missing_ok=True)
        async with remote_over(fake) as remote:
            assert await remote.read_text("C:\\notes.txt", encoding="latin-1") == (
                CONTENT
            )
            assert await remote.write_text(write) == "File written."
            assert await remote.list_dir("/mnt/c") == LISTING
            assert await remote.delete(delete) == "File deleted."
            assert await remote.delete(FileDeleteSchema(path="/mnt/c/b")) == (
                "File deleted."
            )
        assert fake.calls == [
            ("read_text", ("C:\\notes.txt", "latin-1")),
            ("write_text", (write,)),
            ("list_dir", ("/mnt/c",)),
            ("delete", (delete,)),
            ("delete", (FileDeleteSchema(path="/mnt/c/b", missing_ok=False),)),
        ]

    async def test_pdf_and_picker(self) -> None:
        """The extractor, the password and the picker options arrive."""
        fake = RecordingBridge()
        pick = FilePickSchema(title="Choose", multiselect=True, timeout_seconds=30)
        async with remote_over(fake) as remote:
            assert (
                await remote.read_pdf(
                    "/mnt/c/a.pdf", extractor=PdfExtractorEnum.LAYOUT, password="pw"
                )
                == PDF
            )
            assert await remote.read_pdf("/mnt/c/b.pdf") == PDF
            assert await remote.pick_file(pick) == PICKED
        assert fake.calls == [
            ("read_pdf", ("/mnt/c/a.pdf", PdfExtractorEnum.LAYOUT, "pw")),
            ("read_pdf", ("/mnt/c/b.pdf", PdfExtractorEnum.TEXT, None)),
            ("pick_file", (pick,)),
        ]


class TestErrorMapping:
    """A failure on the host is raised here as the same class, same code."""

    @pytest.mark.parametrize(
        "error",
        [
            InvalidHostPathError(message_params={"path": "/etc"}),
            HostFileNotFoundError(message_params={"path": "/mnt/c/x"}),
            HostFileTooLargeError(
                message_params={"path": "/mnt/c/x", "size": 2, "limit": 1}
            ),
            HostFileDecodeError(
                message_params={"path": "/mnt/c/x", "encoding": "utf-8"},
                details={"reason": "bad byte"},
            ),
            HostCommandError(details={"stderr": "boom"}),
            HostCommandTimeoutError(message_params={"seconds": 5}),
            HostUnavailableError(details={"reason": "no powershell"}),
            PdfDecryptError(),
            PdfExtractError(),
        ],
        ids=lambda error: type(error).__name__,
    )
    async def test_each_code_maps_back(self, error: TempestError) -> None:
        """Class, code, status and ``details`` survive; the sentence is the agent's."""
        async with remote_over(RecordingBridge(error)) as remote:
            with pytest.raises(type(error)) as caught:
                await remote.host_info()
        assert caught.value.code == error.code
        assert caught.value.status_code == error.status_code
        assert caught.value.details == error.details
        assert caught.value.message == error.message

    async def test_an_unhandled_host_failure_is_a_remote_error(self) -> None:
        """An ``OSError`` on the host has no code of ours: 502, upstream status kept."""
        async with remote_over(RecordingBridge(OSError("disk full"))) as remote:
            with pytest.raises(HostBridgeRemoteError) as caught:
                await remote.write_text(FileWriteSchema(path="/mnt/c/a", content="x"))
        assert caught.value.status_code == 502
        assert caught.value.details == {"status": 500, "code": "INTERNAL_SERVER_ERROR"}

    async def test_a_read_only_agent_refuses_the_write_side(self) -> None:
        """Without ``--destructive`` the route does not exist: a remote error."""
        fake = RecordingBridge()
        async with remote_over(fake, destructive=False) as remote:
            with pytest.raises(HostBridgeRemoteError) as caught:
                await remote.lock()
            assert await remote.host_info() == INFO
        assert caught.value.details["status"] == 404

        async with remote_over(fake, destructive=False) as remote:
            with pytest.raises(HostBridgeRemoteError) as caught:
                await remote.delete(FileDeleteSchema(path="/mnt/c/a"))
        assert caught.value.details == {"status": 405, "code": None}
        assert fake.calls == [("host_info", ())]

    async def test_a_wrong_token_is_unauthorized_not_a_401(self) -> None:
        """The end user's session is not what failed, so it is a 503."""
        fake = RecordingBridge()
        async with remote_over(fake, token="w" * 40) as remote:
            with pytest.raises(HostBridgeUnauthorizedError) as caught:
                await remote.host_info()
        assert isinstance(caught.value, HostUnavailableError)
        assert caught.value.status_code == 503
        assert caught.value.code == "HOST_BRIDGE_UNAUTHORIZED"
        assert caught.value.details == {"status": 401, "code": "UNAUTHORIZED"}
        assert fake.calls == []

    async def test_a_body_that_is_not_the_envelope_is_a_remote_error(self) -> None:
        """A proxy answering HTML in front of the agent still raises ours."""
        transport = httpx.MockTransport(
            lambda request: httpx.Response(502, text="<html>bad gateway</html>")
        )
        async with RemoteHostBridge(
            "http://agent", token=TOKEN, transport=transport
        ) as remote:
            with pytest.raises(HostBridgeRemoteError) as caught:
                await remote.host_info()
        assert caught.value.details == {"status": 502, "code": None}

    async def test_a_known_code_without_a_sentence_keeps_the_class_default(
        self,
    ) -> None:
        """An envelope with no ``detail`` falls back to the class message."""
        transport = httpx.MockTransport(
            lambda request: httpx.Response(404, json={"code": "HOST_FILE_NOT_FOUND"})
        )
        async with RemoteHostBridge(
            "http://agent", token=TOKEN, transport=transport
        ) as remote:
            with pytest.raises(HostFileNotFoundError) as caught:
                await remote.list_dir("/mnt/c")
        assert caught.value.message == HostFileNotFoundError.message


def _raising(error: Exception) -> httpx.MockTransport:
    """Build a transport whose every request fails with ``error``.

    Args:
        error (Exception): The transport failure to raise.

    Returns:
        httpx.MockTransport: The transport.
    """

    def handler(request: httpx.Request) -> httpx.Response:
        raise error

    return httpx.MockTransport(handler)


class TestTransportFailures:
    """An agent that does not answer is unavailable, not a crash."""

    async def test_connection_refused_is_unavailable(self) -> None:
        """A port nobody listens on raises ``HostUnavailableError``."""
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port: int = probe.getsockname()[1]
        async with RemoteHostBridge(f"http://127.0.0.1:{port}", token=TOKEN) as remote:
            with pytest.raises(HostUnavailableError) as caught:
                await remote.host_info()
        assert caught.value.code == "HOST_UNAVAILABLE"
        assert caught.value.message_key == "HOST_BRIDGE_UNREACHABLE"

    @pytest.mark.parametrize(
        "error",
        [
            httpx.ConnectError("refused"),
            httpx.ConnectTimeout("slow"),
            httpx.RemoteProtocolError("dropped"),
        ],
        ids=lambda error: type(error).__name__,
    )
    async def test_transport_errors_are_unavailable(self, error: Exception) -> None:
        """Every transport failure names its class and nothing else."""
        async with RemoteHostBridge(
            "http://agent", token=TOKEN, transport=_raising(error)
        ) as remote:
            with pytest.raises(HostUnavailableError) as caught:
                await remote.lock()
        assert caught.value.details == {"reason": type(error).__name__}

    async def test_a_read_timeout_is_a_command_timeout(self) -> None:
        """No answer within timeout plus margin is a timeout, with its seconds."""
        async with RemoteHostBridge(
            "http://agent",
            token=TOKEN,
            timeout_margin=2,
            transport=_raising(httpx.ReadTimeout("slow")),
        ) as remote:
            with pytest.raises(HostCommandTimeoutError) as caught:
                await remote.run_command(CommandSchema(command="x", timeout=8))
        assert caught.value.message_params == {"seconds": 10}


class TestTimeouts:
    """The HTTP timeout leaves room for the host-side one to answer first."""

    async def test_each_call_gets_its_own_timeout(self) -> None:
        """Commands and the picker add the margin; reads use the request timeout."""
        seen: list[float] = []

        def handler(request: httpx.Request) -> httpx.Response:
            seen.append(request.extensions["timeout"]["read"])
            return httpx.Response(200, json=RESULT.model_dump(mode="json"))

        async with RemoteHostBridge(
            "http://agent",
            token=TOKEN,
            default_command_timeout=20,
            timeout_margin=5,
            request_timeout=45,
            transport=httpx.MockTransport(handler),
        ) as remote:
            await remote.run_command(CommandSchema(command="x", timeout=100))
            await remote.run_command(CommandSchema(command="x"))
        assert seen == [105, 25]

        seen.clear()

        def picker(request: httpx.Request) -> httpx.Response:
            seen.append(request.extensions["timeout"]["read"])
            if request.url.path.endswith("/pick"):
                return httpx.Response(200, json=PICKED.model_dump(mode="json"))
            return httpx.Response(200, json=CONTENT.model_dump(mode="json"))

        async with RemoteHostBridge(
            "http://agent",
            token=TOKEN,
            timeout_margin=5,
            request_timeout=45,
            transport=httpx.MockTransport(picker),
        ) as remote:
            await remote.pick_file(FilePickSchema(timeout_seconds=600))
            await remote.read_text("/mnt/c/a")
        assert seen == [605, 45]


class TestConstruction:
    """The bridge refuses a configuration that could only fail."""

    def test_an_empty_token_is_refused(self) -> None:
        """No token is a guaranteed 401 on every call."""
        with pytest.raises(ValueError, match="requires a token"):
            RemoteHostBridge("http://agent", token="  ")

    async def test_the_prefix_and_header_are_configurable(self) -> None:
        """A router mounted elsewhere, behind another header, is reachable."""
        seen: list[tuple[str, str | None, str | None]] = []

        def handler(request: httpx.Request) -> httpx.Response:
            seen.append(
                (
                    request.url.path,
                    request.headers.get("Authorization"),
                    request.headers.get("X-Token"),
                )
            )
            return httpx.Response(200, json=INFO.model_dump(mode="json"))

        remote = RemoteHostBridge(
            "http://agent/",
            token=TOKEN,
            prefix="/api/host/",
            header_name="Authorization",
            transport=httpx.MockTransport(handler),
        )
        await remote.host_info()
        await remote.aclose()
        bare = RemoteHostBridge(
            "http://agent",
            token=TOKEN,
            prefix="",
            transport=httpx.MockTransport(handler),
        )
        await bare.host_info()
        await bare.aclose()
        assert seen == [("/api/host/info", TOKEN, None), ("/info", None, TOKEN)]


class TestProtocol:
    """Both bridges are the same surface, so callers never tell them apart."""

    def test_both_satisfy_the_protocol(self) -> None:
        """The router and a chat tool can take either one."""
        assert isinstance(HostBridge(), HostBridgeProtocol)
        assert isinstance(
            RemoteHostBridge("http://agent", token=TOKEN), HostBridgeProtocol
        )
        assert isinstance(RecordingBridge(), HostBridgeProtocol)

    @pytest.mark.parametrize("implementation", [HostBridge, RemoteHostBridge])
    def test_signatures_match_the_protocol(self, implementation: type) -> None:
        """Same parameter names, defaults and coroutine-ness on every method.

        Args:
            implementation (type): The bridge class checked.
        """
        members = {
            name
            for name, value in vars(HostBridgeProtocol).items()
            if inspect.iscoroutinefunction(value)
        }
        assert len(members) == 13
        for name in members:
            expected = inspect.signature(getattr(HostBridgeProtocol, name))
            actual = inspect.signature(getattr(implementation, name))
            assert inspect.iscoroutinefunction(getattr(implementation, name)), name
            assert [(p.name, p.default) for p in expected.parameters.values()] == [
                (p.name, p.default) for p in actual.parameters.values()
            ], name
            assert expected.return_annotation == actual.return_annotation, name

    async def test_the_local_bridge_closes_as_a_no_op(self) -> None:
        """``aclose`` exists on both, so a lifespan closes whichever it holds."""
        assert await HostBridge().aclose() is None
