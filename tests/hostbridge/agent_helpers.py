"""The other end of the wire: a recording bridge behind a framework-free agent.

``tempest-fastapi-sdk`` tests :class:`~tempest_hostbridge.RemoteHostBridge`
against its real FastAPI agent. This package cannot import FastAPI, so
:func:`agent_transport` answers the same contract over ``httpx.MockTransport``:
the routes of ``make_hostbridge_router``, the ``X-Token`` check, the write side
absent unless ``destructive``, and the ``{detail, code, details}`` envelope.
"""

from __future__ import annotations

import json
from collections.abc import Awaitable, Callable
from typing import Final

import httpx
from pydantic import BaseModel
from tempest_common.errors import TempestError
from tempest_common.pdf import PdfExtractorEnum, PdfPage

from tempest_hostbridge import (
    CommandResultSchema,
    CommandSchema,
    DirectoryListingSchema,
    FileContentSchema,
    FileDeleteSchema,
    FileInfoSchema,
    FilePickResultSchema,
    FilePickSchema,
    FileWriteSchema,
    HostInfoSchema,
    HostPdfSchema,
    PowerActionSchema,
    RemoteHostBridge,
)

TOKEN: str = "t" * 40
"""A shared secret long enough for the agent."""

INFO: HostInfoSchema = HostInfoSchema(
    computer_name="PC", user_name="me", os_version="Windows 11", uptime_seconds=12.5
)
RESULT: CommandResultSchema = CommandResultSchema(
    return_code=3, stdout="out\n", stderr="  err\n", duration_seconds=0.25
)
CONTENT: FileContentSchema = FileContentSchema(
    path="/mnt/c/notes.txt", encoding="latin-1", size_bytes=6, content="olá\n\n"
)
LISTING: DirectoryListingSchema = DirectoryListingSchema(
    path="/mnt/c",
    entries=[
        FileInfoSchema(
            name="a", path="/mnt/c/a", is_dir=True, size_bytes=0, modified_at=1.0
        )
    ],
)
PDF: HostPdfSchema = HostPdfSchema(
    path="/mnt/c/a.pdf",
    extractor=PdfExtractorEnum.LAYOUT,
    page_count=1,
    size_bytes=10,
    pages=[PdfPage(page_number=1, text="hello")],
)
PICKED: FilePickResultSchema = FilePickResultSchema(
    cancelled=False, paths=["C:\\a.txt", "C:\\b.txt"]
)


class RecordingBridge:
    """A host bridge that records each call and answers canned values.

    Attributes:
        calls (list[tuple[str, tuple[object, ...]]]): ``(method, args)`` in
            call order.
        error (Exception | None): Raised by every method when set.
    """

    def __init__(self, error: Exception | None = None) -> None:
        """Start with no calls.

        Args:
            error (Exception | None): Raised by every method when set.
        """
        self.calls: list[tuple[str, tuple[object, ...]]] = []
        self.error: Exception | None = error

    def _record(self, method: str, *args: object) -> None:
        """Record one call, then raise the configured error if any.

        Args:
            method (str): The method's name.
            *args (object): The arguments it received.

        Raises:
            Exception: The configured error.
        """
        self.calls.append((method, args))
        if self.error is not None:
            raise self.error

    async def shutdown(self, payload: PowerActionSchema | None = None) -> str:
        """Record a shutdown.

        Args:
            payload (PowerActionSchema | None): The power action.

        Returns:
            str: A sentence.
        """
        self._record("shutdown", payload)
        return "Shutdown scheduled."

    async def restart(self, payload: PowerActionSchema | None = None) -> str:
        """Record a restart.

        Args:
            payload (PowerActionSchema | None): The power action.

        Returns:
            str: A sentence.
        """
        self._record("restart", payload)
        return "Restart scheduled."

    async def abort_shutdown(self) -> str:
        """Record an abort.

        Returns:
            str: A sentence.
        """
        self._record("abort_shutdown")
        return "Shutdown aborted."

    async def lock(self) -> str:
        """Record a lock.

        Returns:
            str: A sentence.
        """
        self._record("lock")
        return "Workstation locked."

    async def logoff(self) -> str:
        """Record a logoff.

        Returns:
            str: A sentence.
        """
        self._record("logoff")
        return "User logoff triggered."

    async def host_info(self) -> HostInfoSchema:
        """Record a host-info call.

        Returns:
            HostInfoSchema: The canned info.
        """
        self._record("host_info")
        return INFO

    async def run_command(self, payload: CommandSchema, /) -> CommandResultSchema:
        """Record a command.

        Args:
            payload (CommandSchema): The command.

        Returns:
            CommandResultSchema: The canned result.
        """
        self._record("run_command", payload)
        return RESULT

    async def read_text(
        self, raw_path: str, /, encoding: str = "utf-8"
    ) -> FileContentSchema:
        """Record a read.

        Args:
            raw_path (str): The path.
            encoding (str): The encoding.

        Returns:
            FileContentSchema: The canned content.
        """
        self._record("read_text", raw_path, encoding)
        return CONTENT

    async def write_text(self, payload: FileWriteSchema, /) -> str:
        """Record a write.

        Args:
            payload (FileWriteSchema): The write.

        Returns:
            str: A sentence.
        """
        self._record("write_text", payload)
        return "File written."

    async def list_dir(self, raw_path: str, /) -> DirectoryListingSchema:
        """Record a listing.

        Args:
            raw_path (str): The path.

        Returns:
            DirectoryListingSchema: The canned listing.
        """
        self._record("list_dir", raw_path)
        return LISTING

    async def delete(self, payload: FileDeleteSchema, /) -> str:
        """Record a delete.

        Args:
            payload (FileDeleteSchema): The delete.

        Returns:
            str: A sentence.
        """
        self._record("delete", payload)
        return "File deleted."

    async def read_pdf(
        self,
        raw_path: str,
        /,
        extractor: PdfExtractorEnum = PdfExtractorEnum.TEXT,
        password: str | None = None,
    ) -> HostPdfSchema:
        """Record a PDF read.

        Args:
            raw_path (str): The path.
            extractor (PdfExtractorEnum): The extractor.
            password (str | None): The password.

        Returns:
            HostPdfSchema: The canned document.
        """
        self._record("read_pdf", raw_path, extractor, password)
        return PDF

    async def pick_file(self, payload: FilePickSchema, /) -> FilePickResultSchema:
        """Record a pick.

        Args:
            payload (FilePickSchema): The picker options.

        Returns:
            FilePickResultSchema: The canned choice.
        """
        self._record("pick_file", payload)
        return PICKED


Handler = Callable[[RecordingBridge, httpx.Request], Awaitable[BaseModel | str]]
"""Answers one route: a schema, or a confirmation sentence."""


def _read_text(fake: RecordingBridge, request: httpx.Request) -> Awaitable[BaseModel]:
    """Answer ``GET /files``.

    Args:
        fake (RecordingBridge): The bridge served.
        request (httpx.Request): The request.

    Returns:
        Awaitable[BaseModel]: The file.
    """
    query = request.url.params
    return fake.read_text(query["path"], encoding=query["encoding"])


def _read_pdf(fake: RecordingBridge, request: httpx.Request) -> Awaitable[BaseModel]:
    """Answer ``GET /files/pdf``.

    Args:
        fake (RecordingBridge): The bridge served.
        request (httpx.Request): The request.

    Returns:
        Awaitable[BaseModel]: The document.
    """
    query = request.url.params
    return fake.read_pdf(
        query["path"],
        extractor=PdfExtractorEnum(query["extractor"]),
        password=query.get("password"),
    )


def _delete(fake: RecordingBridge, request: httpx.Request) -> Awaitable[str]:
    """Answer ``DELETE /files``.

    Args:
        fake (RecordingBridge): The bridge served.
        request (httpx.Request): The request.

    Returns:
        Awaitable[str]: The sentence.
    """
    query = request.url.params
    return fake.delete(
        FileDeleteSchema(path=query["path"], missing_ok=query["missing_ok"] == "true")
    )


READ_ROUTES: Final[dict[tuple[str, str], Handler]] = {
    ("GET", "/info"): lambda fake, request: fake.host_info(),
    ("GET", "/files"): _read_text,
    ("GET", "/files/list"): lambda fake, request: fake.list_dir(
        request.url.params["path"]
    ),
    ("GET", "/files/pdf"): _read_pdf,
    ("POST", "/files/pick"): lambda fake, request: fake.pick_file(
        FilePickSchema.model_validate_json(request.content)
    ),
}
"""The read side of ``make_hostbridge_router``."""

WRITE_ROUTES: Final[dict[tuple[str, str], Handler]] = {
    ("POST", "/exec"): lambda fake, request: fake.run_command(
        CommandSchema.model_validate_json(request.content)
    ),
    ("POST", "/files"): lambda fake, request: fake.write_text(
        FileWriteSchema.model_validate_json(request.content)
    ),
    ("DELETE", "/files"): _delete,
    ("POST", "/shutdown"): lambda fake, request: fake.shutdown(
        PowerActionSchema.model_validate_json(request.content)
    ),
    ("POST", "/restart"): lambda fake, request: fake.restart(
        PowerActionSchema.model_validate_json(request.content)
    ),
    ("POST", "/abort"): lambda fake, request: fake.abort_shutdown(),
    ("POST", "/lock"): lambda fake, request: fake.lock(),
    ("POST", "/logoff"): lambda fake, request: fake.logoff(),
}
"""The write side, mounted only with ``destructive=True``."""


def envelope(status: int, code: str, detail: str, **details: object) -> httpx.Response:
    """Build a failure in the shape the agent answers.

    Args:
        status (int): HTTP status.
        code (str): Machine code.
        detail (str): The sentence.
        **details (object): The ``details`` object.

    Returns:
        httpx.Response: The response.
    """
    return httpx.Response(
        status, json={"detail": detail, "code": code, "details": details}
    )


def agent_transport(
    fake: RecordingBridge, *, destructive: bool
) -> httpx.AsyncBaseTransport:
    """Serve ``fake`` the way the agent does.

    Args:
        fake (RecordingBridge): The bridge every route calls.
        destructive (bool): Whether the write side exists.

    Returns:
        httpx.AsyncBaseTransport: The transport.
    """
    routes = {**READ_ROUTES, **(WRITE_ROUTES if destructive else {})}

    async def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path.removeprefix("/system")
        route = routes.get((request.method, path))
        if route is None and any(served == path for _, served in routes):
            return httpx.Response(405, json={"detail": "Method Not Allowed"})
        if route is None:
            return envelope(404, "NOT_FOUND", "Not Found")
        if request.headers.get("X-Token") != TOKEN:
            return envelope(401, "UNAUTHORIZED", "Unauthorized")
        try:
            answer = await route(fake, request)
        except TempestError as error:
            return envelope(
                error.status_code, error.code, error.message, **error.details
            )
        except Exception:
            return envelope(500, "INTERNAL_SERVER_ERROR", "Internal server error")
        if isinstance(answer, str):
            return httpx.Response(200, json={"message": answer})
        return httpx.Response(200, json=json.loads(answer.model_dump_json()))

    return httpx.MockTransport(handler)


def remote_over(
    fake: RecordingBridge,
    *,
    destructive: bool = True,
    token: str = TOKEN,
) -> RemoteHostBridge:
    """Build a remote bridge whose requests reach the stand-in agent.

    Args:
        fake (RecordingBridge): The bridge the agent serves.
        destructive (bool): Whether the agent mounts the write side.
        token (str): The token the remote sends.

    Returns:
        RemoteHostBridge: The bridge under test.
    """
    return RemoteHostBridge(
        "http://agent",
        token=token,
        transport=agent_transport(fake, destructive=destructive),
    )
