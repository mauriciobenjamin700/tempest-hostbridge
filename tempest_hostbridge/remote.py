"""A host bridge that forwards every call to an agent over HTTP.

A service inside a Docker container cannot run ``powershell.exe`` or read
``/mnt/c``: those live on the machine the container runs on. That machine
runs the agent — ``tempest hostbridge serve`` from ``tempest-fastapi-sdk``,
which serves a real :class:`~tempest_hostbridge.HostBridge` behind a shared
secret — and the service holds a :class:`RemoteHostBridge` pointed at it:

    from tempest_hostbridge import RemoteHostBridge

    bridge = RemoteHostBridge(
        "http://host.docker.internal:8765",
        token="the-same-secret-the-agent-was-started-with",
    )
    info = await bridge.host_info()
    await bridge.aclose()

The methods, their arguments, their return schemas and the exceptions they
raise are the ones :class:`~tempest_hostbridge.HostBridge` has,
so code typed against
:class:`~tempest_hostbridge.HostBridgeProtocol` — the router, a
chat tool — takes either one without noticing.

**What changes across the wire is the error sentence.** The agent's envelope
carries ``detail``, ``code`` and ``details`` but not the values a sentence
was built from (the path, the size, the timeout), so the exception rebuilt
here carries the agent's ``detail`` as its message. A service registering a
catalog still translates every code whose sentence has no placeholder; the
others keep the agent's wording, in the agent's language.
"""

from __future__ import annotations

from types import TracebackType
from typing import TYPE_CHECKING, Self

import httpx
from pydantic import ValidationError
from tempest_common.errors import TempestError, make_error
from tempest_common.pdf import (
    PdfDecryptError,
    PdfExtractError,
    PdfExtractorEnum,
)

from tempest_hostbridge.config import DEFAULT_COMMAND_TIMEOUT
from tempest_hostbridge.exceptions import (
    HostBridgeRemoteError,
    HostBridgeUnauthorizedError,
    HostCommandError,
    HostCommandTimeoutError,
    HostFileDecodeError,
    HostFileNotFoundError,
    HostFileTooLargeError,
    HostUnavailableError,
    InvalidHostPathError,
    make_host_error,
)
from tempest_hostbridge.schemas import (
    CommandResultSchema,
    CommandSchema,
    DirectoryListingSchema,
    FileContentSchema,
    FileDeleteSchema,
    FilePickResultSchema,
    FilePickSchema,
    FileWriteSchema,
    HostInfoSchema,
    HostMessageSchema,
    HostPdfSchema,
    PowerActionSchema,
)

if TYPE_CHECKING:
    from collections.abc import Mapping

    from pydantic import BaseModel

DEFAULT_REMOTE_TIMEOUT_MARGIN: float = 10.0
"""Seconds added to a host-side timeout before the HTTP call gives up.

The agent kills a command at its own timeout and answers
``HOST_COMMAND_TIMEOUT``; the margin is what lets that answer arrive
instead of the client timing out first and reporting less.
"""

DEFAULT_REMOTE_REQUEST_TIMEOUT: float = 60.0
"""Seconds a read, a listing, a PDF, a write or a delete waits for the agent.

The clock is ``httpx``'s: it limits the silence between two pieces of the
answer, not the whole call. Power actions and host info run a host command, so
they wait ``default_command_timeout`` plus the margin instead.
"""

DEFAULT_REMOTE_CONNECT_TIMEOUT: float = 5.0
"""Seconds to establish the TCP connection to the agent.

Short on purpose: an agent that is not listening refuses at once, and one
that is unreachable should become ``HOST_UNAVAILABLE`` quickly rather than
hold the caller for the whole request timeout.
"""

_ERRORS_BY_CODE: dict[str, type[TempestError]] = {
    error.code: error
    for error in (
        InvalidHostPathError,
        HostFileNotFoundError,
        HostFileTooLargeError,
        HostFileDecodeError,
        HostCommandError,
        HostCommandTimeoutError,
        HostUnavailableError,
        PdfDecryptError,
        PdfExtractError,
    )
}
"""The exception each agent ``code`` is raised as on this side."""


class RemoteHostBridge:
    """Control a host through the agent running on it.

    Same methods, return schemas and exceptions as
    :class:`~tempest_hostbridge.HostBridge`. Failures map back by
    the envelope's ``code``; an agent that cannot be reached raises
    :class:`~tempest_hostbridge.HostUnavailableError`, one that
    refuses the token
    :class:`~tempest_hostbridge.HostBridgeUnauthorizedError`, and
    any other failure
    :class:`~tempest_hostbridge.HostBridgeRemoteError`.

    Which surface answers is the agent's decision: a method of the write
    side (commands, writes, deletes, power) against an agent started
    without ``--destructive`` gets a ``404`` — a ``405`` for a write or a
    delete, whose path the read side serves — and raises
    :class:`~tempest_hostbridge.HostBridgeRemoteError`.

    Holds one ``httpx.AsyncClient``; close it with :meth:`aclose` or use the
    bridge as an ``async with`` block.
    """

    def __init__(
        self,
        base_url: str,
        *,
        token: str,
        prefix: str = "/system",
        header_name: str = "X-Token",
        default_command_timeout: int = DEFAULT_COMMAND_TIMEOUT,
        timeout_margin: float = DEFAULT_REMOTE_TIMEOUT_MARGIN,
        request_timeout: float = DEFAULT_REMOTE_REQUEST_TIMEOUT,
        connect_timeout: float = DEFAULT_REMOTE_CONNECT_TIMEOUT,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        """Point the bridge at an agent.

        Args:
            base_url (str): The agent's origin, e.g.
                ``"http://host.docker.internal:8765"``.
            token (str): The shared secret the agent checks. Sent in
                ``header_name`` on every request.
            prefix (str): Where the agent mounted the router. Defaults to
                ``"/system"``, the router's own default.
            header_name (str): Header carrying the token. Defaults to
                ``"X-Token"``, what ``tempest hostbridge serve`` reads.
            default_command_timeout (int): The agent's default command
                timeout, used to size the HTTP timeout of a command that
                names none. Defaults to ``30``, the agent's default.
            timeout_margin (float): Seconds added to a host-side timeout
                before the HTTP call gives up.
            request_timeout (float): Seconds a file call waits for the
                agent. See :data:`DEFAULT_REMOTE_REQUEST_TIMEOUT`.
            connect_timeout (float): Seconds to establish the connection.
            transport (httpx.AsyncBaseTransport | None): Transport for the
                client — ``httpx.ASGITransport(app=...)`` in a test.

        Raises:
            ValueError: When ``token`` is empty: an agent never accepts a
                request without one, so the bridge could only fail.
        """
        if not token.strip():
            raise ValueError(
                "RemoteHostBridge requires a token: the agent refuses every "
                "request without the shared secret it was started with."
            )
        self.base_url: str = base_url.rstrip("/")
        self.prefix: str = "/" + prefix.strip("/") if prefix.strip("/") else ""
        self.default_command_timeout: int = default_command_timeout
        self.timeout_margin: float = timeout_margin
        self.request_timeout: float = request_timeout
        self._connect_timeout: float = connect_timeout
        self._client: httpx.AsyncClient = httpx.AsyncClient(
            base_url=self.base_url + self.prefix,
            headers={header_name: token},
            timeout=httpx.Timeout(request_timeout, connect=connect_timeout),
            transport=transport,
        )

    async def aclose(self) -> None:
        """Close the underlying HTTP client."""
        await self._client.aclose()

    async def __aenter__(self) -> Self:
        """Enter an ``async with`` block.

        Returns:
            Self: This bridge.
        """
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Close the client when the block ends.

        Args:
            exc_type (type[BaseException] | None): The exception type, if any.
            exc (BaseException | None): The exception, if any.
            traceback (TracebackType | None): Its traceback, if any.
        """
        await self.aclose()

    def _timeout(self, seconds: float | None) -> httpx.Timeout:
        """Build the HTTP timeout for one call.

        Args:
            seconds (float | None): The host-side timeout the agent enforces,
                or ``None`` for a call that has none of its own.

        Returns:
            httpx.Timeout: The timeout, with the margin added when the call
            has a host-side one.
        """
        total: float = (
            self.request_timeout if seconds is None else seconds + self.timeout_margin
        )
        return httpx.Timeout(total, connect=self._connect_timeout)

    async def _send(
        self,
        method: str,
        path: str,
        *,
        params: Mapping[str, str] | None = None,
        payload: BaseModel | None = None,
        timeout: float | None = None,
    ) -> httpx.Response:
        """Send one request and turn every failure into a bridge exception.

        Args:
            method (str): HTTP method.
            path (str): Route path below the prefix.
            params (Mapping[str, str] | None): Query parameters.
            payload (BaseModel | None): JSON body.
            timeout (float | None): Host-side timeout of the call, if any.

        Returns:
            httpx.Response: A successful response.

        Raises:
            HostUnavailableError: When the agent cannot be reached.
            HostCommandTimeoutError: When it does not answer in time.
            HostBridgeUnauthorizedError: When it refuses the token.
            HostBridgeRemoteError: For a failure with an unknown code.
            TempestError: The host bridge exception the agent's ``code``
                names.
        """
        effective: httpx.Timeout = self._timeout(timeout)
        try:
            response: httpx.Response = await self._client.request(
                method,
                path,
                params=dict(params) if params is not None else None,
                json=payload.model_dump(mode="json") if payload is not None else None,
                timeout=effective,
            )
        except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
            raise make_host_error(
                HostUnavailableError,
                message_key="HOST_BRIDGE_UNREACHABLE",
                details={"reason": type(exc).__name__},
            ) from exc
        except httpx.TimeoutException as exc:
            raise make_host_error(
                HostCommandTimeoutError,
                message_params={"seconds": round(effective.read or 0)},
                details={"reason": type(exc).__name__},
            ) from exc
        except httpx.TransportError as exc:
            raise make_host_error(
                HostUnavailableError,
                message_key="HOST_BRIDGE_UNREACHABLE",
                details={"reason": type(exc).__name__},
            ) from exc
        if response.is_success:
            return response
        raise self._error_from(response)

    @staticmethod
    def _error_from(response: httpx.Response) -> TempestError:
        """Rebuild the exception an agent's failure response stands for.

        Args:
            response (httpx.Response): A non-2xx response.

        Returns:
            TempestError: The exception to raise.
        """
        try:
            body: object = response.json()
        except ValueError:
            body = None
        envelope: dict[str, object] = body if isinstance(body, dict) else {}
        code: object = envelope.get("code")
        detail: object = envelope.get("detail")
        raw_details: object = envelope.get("details")
        details: dict[str, object] = (
            dict(raw_details) if isinstance(raw_details, dict) else {}
        )
        if response.status_code in (401, 403):
            return make_host_error(
                HostBridgeUnauthorizedError,
                details={"status": response.status_code, "code": code},
            )
        error: type[TempestError] | None = (
            _ERRORS_BY_CODE.get(code) if isinstance(code, str) else None
        )
        if error is None:
            return make_host_error(
                HostBridgeRemoteError,
                details={"status": response.status_code, "code": code},
            )
        if isinstance(detail, str) and detail:
            return make_error(error, detail, details=details)
        return make_error(error, details=details)

    @staticmethod
    def _parse[ModelT: BaseModel](
        response: httpx.Response, schema: type[ModelT]
    ) -> ModelT:
        """Read the body of a successful response.

        Args:
            response (httpx.Response): A 2xx response.
            schema (type[ModelT]): The shape the agent answers with.

        Returns:
            ModelT: The validated body.

        Raises:
            HostBridgeRemoteError: When the body is not that shape, which is
                what a proxy or another service at that address answers.
        """
        try:
            return schema.model_validate_json(response.content)
        except ValidationError as exc:
            raise make_host_error(
                HostBridgeRemoteError,
                details={
                    "status": response.status_code,
                    "reason": f"the body is not a {schema.__name__}",
                },
            ) from exc

    def _message(self, response: httpx.Response) -> str:
        """Read a confirmation sentence off a successful response.

        Args:
            response (httpx.Response): A response carrying a
                :class:`~tempest_hostbridge.HostMessageSchema`.

        Returns:
            str: The sentence.

        Raises:
            HostBridgeRemoteError: When the body is not that shape.
        """
        return self._parse(response, HostMessageSchema).message

    async def shutdown(self, payload: PowerActionSchema | None = None) -> str:
        """Schedule the host to power off.

        Args:
            payload (PowerActionSchema | None): Delay, force flag and message.
                ``None`` powers off immediately without forcing.

        Returns:
            str: The agent's confirmation sentence.
        """
        return self._message(
            await self._send(
                "POST",
                "/shutdown",
                payload=payload or PowerActionSchema(),
                timeout=self.default_command_timeout,
            )
        )

    async def restart(self, payload: PowerActionSchema | None = None) -> str:
        """Schedule the host to restart.

        Args:
            payload (PowerActionSchema | None): Delay, force flag and message.
                ``None`` restarts immediately without forcing.

        Returns:
            str: The agent's confirmation sentence.
        """
        return self._message(
            await self._send(
                "POST",
                "/restart",
                payload=payload or PowerActionSchema(),
                timeout=self.default_command_timeout,
            )
        )

    async def abort_shutdown(self) -> str:
        """Cancel a shutdown or restart that has not fired yet.

        Returns:
            str: The agent's confirmation sentence.
        """
        return self._message(
            await self._send("POST", "/abort", timeout=self.default_command_timeout)
        )

    async def lock(self) -> str:
        """Lock the host's active session.

        Returns:
            str: The agent's confirmation sentence.
        """
        return self._message(
            await self._send("POST", "/lock", timeout=self.default_command_timeout)
        )

    async def logoff(self) -> str:
        """Log the host's active user off, closing their session.

        Returns:
            str: The agent's confirmation sentence.
        """
        return self._message(
            await self._send("POST", "/logoff", timeout=self.default_command_timeout)
        )

    async def host_info(self) -> HostInfoSchema:
        """Report the host's name, user, OS version and uptime.

        Returns:
            HostInfoSchema: The collected host information.
        """
        response: httpx.Response = await self._send(
            "GET", "/info", timeout=self.default_command_timeout
        )
        return self._parse(response, HostInfoSchema)

    async def run_command(self, payload: CommandSchema) -> CommandResultSchema:
        """Run a command on the host and return everything it said.

        The HTTP timeout is the command's own (or the agent's default) plus
        ``timeout_margin``, so the agent's ``HOST_COMMAND_TIMEOUT`` arrives
        before the client gives up.

        Args:
            payload (CommandSchema): The command, its interpreter and an
                optional timeout.

        Returns:
            CommandResultSchema: Exit status, output and duration.
        """
        response: httpx.Response = await self._send(
            "POST",
            "/exec",
            payload=payload,
            timeout=payload.timeout or self.default_command_timeout,
        )
        return self._parse(response, CommandResultSchema)

    async def read_text(
        self, raw_path: str, encoding: str = "utf-8"
    ) -> FileContentSchema:
        """Read a text file from the host.

        Args:
            raw_path (str): The file's path, in WSL or Windows form.
            encoding (str): Encoding used to decode it.

        Returns:
            FileContentSchema: The resolved path, size and decoded text.
        """
        response: httpx.Response = await self._send(
            "GET", "/files", params={"path": raw_path, "encoding": encoding}
        )
        return self._parse(response, FileContentSchema)

    async def write_text(self, payload: FileWriteSchema) -> str:
        """Write text to a file on the host.

        Args:
            payload (FileWriteSchema): Path, content, encoding and whether to
                append and create parents.

        Returns:
            str: The agent's confirmation sentence.
        """
        return self._message(await self._send("POST", "/files", payload=payload))

    async def list_dir(self, raw_path: str) -> DirectoryListingSchema:
        """List a directory on the host.

        Args:
            raw_path (str): The directory's path, in WSL or Windows form.

        Returns:
            DirectoryListingSchema: Its entries, directories first.
        """
        response: httpx.Response = await self._send(
            "GET", "/files/list", params={"path": raw_path}
        )
        return self._parse(response, DirectoryListingSchema)

    async def delete(self, payload: FileDeleteSchema) -> str:
        """Delete a file, or an empty directory, on the host.

        Args:
            payload (FileDeleteSchema): The path and whether a missing one is
                acceptable.

        Returns:
            str: The agent's confirmation sentence.
        """
        return self._message(
            await self._send(
                "DELETE",
                "/files",
                params={
                    "path": payload.path,
                    "missing_ok": "true" if payload.missing_ok else "false",
                },
            )
        )

    async def read_pdf(
        self,
        raw_path: str,
        extractor: PdfExtractorEnum = PdfExtractorEnum.TEXT,
        password: str | None = None,
    ) -> HostPdfSchema:
        """Read a PDF on the host, page by page.

        The password travels as a query parameter, as the router declares
        it, and ``httpx`` logs the whole URL at ``INFO``: set that logger to
        ``WARNING`` before sending one. The agent belongs on loopback or a
        private bridge network, never behind a logging proxy.

        Args:
            raw_path (str): The file's path, in WSL or Windows form.
            extractor (PdfExtractorEnum): ``TEXT`` or ``LAYOUT``.
            password (str | None): Password for an encrypted document.

        Returns:
            HostPdfSchema: The path, size and one entry per page.
        """
        params: dict[str, str] = {"path": raw_path, "extractor": extractor.value}
        if password is not None:
            params["password"] = password
        response: httpx.Response = await self._send("GET", "/files/pdf", params=params)
        return self._parse(response, HostPdfSchema)

    async def pick_file(self, payload: FilePickSchema) -> FilePickResultSchema:
        """Open the host's native file-picker and return what was chosen.

        The HTTP timeout is the picker's own wait plus ``timeout_margin``:
        a person choosing a file takes as long as they take.

        Args:
            payload (FilePickSchema): Title, start directory, filter and how
                long to wait.

        Returns:
            FilePickResultSchema: What the person chose, or that they
            cancelled.
        """
        response: httpx.Response = await self._send(
            "POST", "/files/pick", payload=payload, timeout=payload.timeout_seconds
        )
        return self._parse(response, FilePickResultSchema)


__all__: list[str] = [
    "DEFAULT_REMOTE_CONNECT_TIMEOUT",
    "DEFAULT_REMOTE_REQUEST_TIMEOUT",
    "DEFAULT_REMOTE_TIMEOUT_MARGIN",
    "RemoteHostBridge",
]
