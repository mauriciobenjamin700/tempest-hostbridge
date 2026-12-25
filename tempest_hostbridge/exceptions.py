"""The errors a host bridge raises, without a web framework.

Each class carries the ``code``, the default message and the HTTP
``status_code`` its namesake in ``tempest-fastapi-sdk`` has, and inherits
from the matching category of :mod:`tempest_common.errors`
(:class:`~tempest_common.errors.NotFoundError`,
:class:`~tempest_common.errors.PayloadTooLargeError`...), so a caller can
catch one class, every bridge failure (:class:`HostBridgeError`) or every
error of the Tempest packages (:class:`~tempest_common.errors.TempestError`).

``status_code`` is informational here: nothing in this package answers HTTP.
A Django view or any other web layer reads it to build its response.

The modules of this package never instantiate these classes at a raise site.
They call :func:`make_host_error`, which goes through
:func:`tempest_common.errors.make_error`: a web layer that registered its own
subclass (:func:`tempest_common.errors.register_error_class`) gets that
subclass, and ``except <the class here>`` still catches it.
"""

from __future__ import annotations

from collections.abc import Mapping

from tempest_common.errors import (
    InvalidInputError,
    NotFoundError,
    PayloadTooLargeError,
    TempestError,
    make_error,
)


class HostBridgeError(TempestError):
    """Base of every error this package raises.

    On top of :class:`~tempest_common.errors.TempestError` it carries what a
    message catalog needs to write the sentence in the reader's language: the
    key of the sentence and the values interpolated in it. The default
    ``message`` never contains those values, so read ``message_params`` when
    the path, the size or the timeout matters.

    Attributes:
        message_key (str | None): Catalog key of a sentence more specific
            than the one of ``code``; ``None`` means "use ``code``".
        message_params (dict[str, object]): Values the sentence interpolates.
    """

    message: str = "The host bridge failed."
    code: str = "HOST_BRIDGE_ERROR"
    message_key: str | None = None

    def __init__(
        self,
        message: str | None = None,
        *,
        code: str | None = None,
        details: Mapping[str, object] | None = None,
        message_key: str | None = None,
        message_params: Mapping[str, object] | None = None,
    ) -> None:
        """Initialize the error.

        Args:
            message (str | None): Human-readable explanation; ``None`` keeps
                the class-level ``message``.
            code (str | None): Override the class-level ``code`` on this
                instance only.
            details (Mapping[str, object] | None): Context for the caller,
                copied.
            message_key (str | None): Catalog key; ``None`` keeps the
                class-level one.
            message_params (Mapping[str, object] | None): Values the localized
                sentence interpolates, copied.
        """
        super().__init__(message, code=code, details=dict(details or {}))
        if message_key is not None:
            self.message_key = message_key
        self.message_params: dict[str, object] = dict(message_params or {})


class InvalidHostPathError(HostBridgeError, InvalidInputError):
    """Path resolves outside every allowed base path, or cannot be translated."""

    message: str = "Path is not allowed."
    code: str = "HOST_INVALID_PATH"
    status_code: int = 400


class HostFileNotFoundError(HostBridgeError, NotFoundError):
    """Target does not exist on the host filesystem."""

    message: str = "File not found on host."
    code: str = "HOST_FILE_NOT_FOUND"
    status_code: int = 404


class HostFileTooLargeError(HostBridgeError, PayloadTooLargeError):
    """File is larger than the configured read ceiling."""

    message: str = "File exceeds maximum allowed size."
    code: str = "HOST_FILE_TOO_LARGE"
    status_code: int = 413


class HostFileDecodeError(HostBridgeError, InvalidInputError):
    """File bytes do not decode with the requested text encoding.

    This is what pointing the text reader at a PDF or an image looks like.
    Left to propagate as a ``UnicodeDecodeError`` it would surface as an
    opaque 500, when it is a client error the caller can act on.
    """

    message: str = (
        "File is not decodable as text with the requested encoding. "
        "Read PDFs through the PDF reader, or pass the file's real encoding."
    )
    code: str = "HOST_FILE_DECODE_FAILED"
    status_code: int = 400


class HostCommandError(HostBridgeError):
    """A host command exited with a non-zero status."""

    message: str = "Command execution failed."
    code: str = "HOST_COMMAND_FAILED"
    status_code: int = 500


class HostCommandTimeoutError(HostBridgeError):
    """A host command outlived its timeout and was killed."""

    message: str = "Command execution timed out."
    code: str = "HOST_COMMAND_TIMEOUT"
    status_code: int = 504


class HostUnavailableError(HostBridgeError):
    """The host control surface is not reachable from this process.

    Raised when the configured shell or ``wslpath`` is missing — which is
    what this package looks like on a plain Linux box, or on a Windows host
    whose PowerShell is not on ``PATH``. It is distinct from
    :class:`HostCommandError` on purpose: the command never ran, so a
    caller can degrade instead of reporting a failed action.
    """

    message: str = "Host control is not available in this environment."
    code: str = "HOST_UNAVAILABLE"
    status_code: int = 503


class HostBridgeUnauthorizedError(HostUnavailableError):
    """The host agent refused this service's token.

    A :class:`~tempest_hostbridge.RemoteHostBridge` raises it
    when the agent answers ``401`` or ``403``. It is a configuration fault
    between two processes the operator owns — the token on one side does
    not match the other — so it answers ``503`` like
    :class:`HostUnavailableError`, which it extends: forwarding the agent's
    ``401`` would tell the *end user* their own session expired.
    """

    message: str = "The host agent refused this service's token."
    code: str = "HOST_BRIDGE_UNAUTHORIZED"
    status_code: int = 503


class HostBridgeRemoteError(HostBridgeError):
    """The host agent answered with a failure this package does not know.

    Raised by :class:`~tempest_hostbridge.RemoteHostBridge` for a
    response whose ``code`` maps to no host bridge exception — an unhandled
    error on the agent (a full disk on a write is the usual one), a request
    the agent refused as invalid, a proxy in between answering on its own.
    ``details`` carries the agent's ``status`` and ``code``.
    """

    message: str = "The host agent answered with an unexpected failure."
    code: str = "HOST_BRIDGE_REMOTE_ERROR"
    status_code: int = 502


def make_host_error[E: HostBridgeError](
    error_class: type[E],
    *,
    details: Mapping[str, object] | None = None,
    message_key: str | None = None,
    message_params: Mapping[str, object] | None = None,
) -> E:
    """Build the error a raise site of this package raises.

    :func:`tempest_common.errors.make_error` hands a registered replacement
    ``message``, ``code`` and ``details`` only. The catalog key and its values
    are set on the instance it returns, so a web layer's subclass still
    localizes the sentence with the path, the size or the timeout in it.

    Args:
        error_class (type[E]): The class the raise site names.
        details (Mapping[str, object] | None): Context for the caller.
        message_key (str | None): Catalog key of a more specific sentence.
        message_params (Mapping[str, object] | None): Values it interpolates.

    Returns:
        E: ``error_class``, or the subclass registered for it.
    """
    error: E = make_error(error_class, details=dict(details or {}))
    if message_key is not None:
        error.message_key = message_key
    if message_params is not None:
        error.message_params = dict(message_params)
    return error


__all__: list[str] = [
    "HostBridgeError",
    "HostBridgeRemoteError",
    "HostBridgeUnauthorizedError",
    "HostCommandError",
    "HostCommandTimeoutError",
    "HostFileDecodeError",
    "HostFileNotFoundError",
    "HostFileTooLargeError",
    "HostUnavailableError",
    "InvalidHostPathError",
    "make_host_error",
]
