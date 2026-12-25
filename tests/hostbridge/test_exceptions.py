"""The error family: categories, catalog values and a web layer's subclass."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from tempest_common.errors import (
    InvalidInputError,
    NotFoundError,
    PayloadTooLargeError,
    TempestError,
    register_error_class,
)

from tempest_hostbridge import (
    HostBridge,
    HostBridgeConfig,
    HostBridgeError,
    HostBridgeRemoteError,
    HostBridgeUnauthorizedError,
    HostCommandError,
    HostCommandTimeoutError,
    HostFileDecodeError,
    HostFileNotFoundError,
    HostFileTooLargeError,
    HostUnavailableError,
    InvalidHostPathError,
    ensure_path_allowed,
)

SDK_CONTRACT: list[tuple[type[HostBridgeError], str, int, str]] = [
    (InvalidHostPathError, "HOST_INVALID_PATH", 400, "Path is not allowed."),
    (HostFileNotFoundError, "HOST_FILE_NOT_FOUND", 404, "File not found on host."),
    (
        HostFileTooLargeError,
        "HOST_FILE_TOO_LARGE",
        413,
        "File exceeds maximum allowed size.",
    ),
    (
        HostFileDecodeError,
        "HOST_FILE_DECODE_FAILED",
        400,
        "File is not decodable as text with the requested encoding. "
        "Read PDFs through the PDF reader, or pass the file's real encoding.",
    ),
    (HostCommandError, "HOST_COMMAND_FAILED", 500, "Command execution failed."),
    (
        HostCommandTimeoutError,
        "HOST_COMMAND_TIMEOUT",
        504,
        "Command execution timed out.",
    ),
    (
        HostUnavailableError,
        "HOST_UNAVAILABLE",
        503,
        "Host control is not available in this environment.",
    ),
    (
        HostBridgeUnauthorizedError,
        "HOST_BRIDGE_UNAUTHORIZED",
        503,
        "The host agent refused this service's token.",
    ),
    (
        HostBridgeRemoteError,
        "HOST_BRIDGE_REMOTE_ERROR",
        502,
        "The host agent answered with an unexpected failure.",
    ),
]
"""Class, ``code``, status and message of ``tempest-fastapi-sdk`` 1.9.0."""


class WebNotFoundError(HostFileNotFoundError):
    """What a web layer registers: its own subclass."""


@pytest.fixture
def web_layer() -> Iterator[None]:
    """Register :class:`WebNotFoundError` for one test.

    Yields:
        None: While the registration holds.
    """
    previous = register_error_class(HostFileNotFoundError, WebNotFoundError)
    yield
    register_error_class(HostFileNotFoundError, previous)


@pytest.mark.parametrize(
    ("error", "code", "status", "message"),
    SDK_CONTRACT,
    ids=lambda value: value.__name__ if isinstance(value, type) else "",
)
def test_every_error_answers_like_its_sdk_namesake(
    error: type[HostBridgeError], code: str, status: int, message: str
) -> None:
    """Moving house changed no ``code``, status or sentence."""
    raised = error()
    assert (raised.code, raised.status_code, raised.message) == (code, status, message)
    assert isinstance(raised, HostBridgeError)
    assert isinstance(raised, TempestError)


def test_errors_belong_to_their_category() -> None:
    """``except NotFoundError`` catches the bridge's not-found too."""
    assert issubclass(InvalidHostPathError, InvalidInputError)
    assert issubclass(HostFileDecodeError, InvalidInputError)
    assert issubclass(HostFileNotFoundError, NotFoundError)
    assert issubclass(HostFileTooLargeError, PayloadTooLargeError)
    assert issubclass(HostBridgeUnauthorizedError, HostUnavailableError)


async def test_a_registered_subclass_is_what_gets_raised(
    web_layer: None, tmp_path: Path
) -> None:
    """A web layer's class arrives, with the path its catalog interpolates."""
    bridge = HostBridge(HostBridgeConfig(allowed_base_paths=(str(tmp_path),)))
    with pytest.raises(HostFileNotFoundError) as caught:
        await bridge.read_text(str(tmp_path / "gone"))
    assert type(caught.value) is WebNotFoundError
    assert caught.value.message_params == {"path": str(tmp_path / "gone")}
    assert caught.value.code == "HOST_FILE_NOT_FOUND"


def test_an_instance_shares_no_state_with_another(tmp_path: Path) -> None:
    """``message_params`` and ``details`` belong to the instance."""
    with pytest.raises(InvalidHostPathError) as caught:
        ensure_path_allowed(tmp_path, ())
    assert caught.value.message_params == {"path": str(tmp_path.resolve())}
    assert InvalidHostPathError().message_params == {}
    assert InvalidHostPathError.message_key is None
