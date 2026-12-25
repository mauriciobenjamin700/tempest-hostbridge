---
description: "The errors of tempest-hostbridge: code, suggested HTTP status, message_params to localize, and how to register your framework's exception in their place."
---

# Errors

Every bridge failure inherits from `HostBridgeError`, which inherits from
`TempestError` in `tempest-common`. Each class has a stable `code` and a
`status_code` your framework may use:

| Class | `code` | Status | When |
| --- | --- | --- | --- |
| `InvalidHostPathError` | `HOST_INVALID_PATH` | 400 | outside the bases, or not translatable |
| `HostFileNotFoundError` | `HOST_FILE_NOT_FOUND` | 404 | there is no file there |
| `HostFileTooLargeError` | `HOST_FILE_TOO_LARGE` | 413 | above `max_file_read_bytes` |
| `HostFileDecodeError` | `HOST_FILE_DECODE_FAILED` | 400 | the bytes are not text in that encoding |
| `HostCommandError` | `HOST_COMMAND_FAILED` | 500 | a power action, `host_info` or the picker failed, or the system did not start the process |
| `HostCommandTimeoutError` | `HOST_COMMAND_TIMEOUT` | 504 | it ran past its time, on the host or waiting for the agent |
| `HostUnavailableError` | `HOST_UNAVAILABLE` | 503 | the executable is missing, or there is no connection to the agent |
| `HostBridgeUnauthorizedError` | `HOST_BRIDGE_UNAUTHORIZED` | 503 | the agent refused the token |
| `HostBridgeRemoteError` | `HOST_BRIDGE_REMOTE_ERROR` | 502 | the agent answered something unknown |

## What has a class of its own

Not everything inherits from `HostBridgeError`:

| Exception | When |
| --- | --- |
| `OSError` | the system refused the file: no permission, a full disk, a folder with content on `delete` |
| `UnicodeEncodeError`, `LookupError` | `write_text` with a character the encoding lacks, or with an encoding that does not exist; the file stays as it was |
| `PdfDecryptError`, `PdfExtractError` | a wrong password, or a PDF that does not open (`tempest_common.pdf`) |
| `ImportError` | `read_pdf` without the extra; the message says which one to install |

On `RemoteHostBridge`, the first two arrive as `HostBridgeRemoteError`.

## The message and its values

`message` is fixed, in English, without the path. The values are in
`message_params`, so you write the sentence in the reader's language:

```python
import asyncio

from tempest_hostbridge import HostBridge, HostBridgeConfig, HostFileNotFoundError

SENTENCES: dict[str, str] = {"HOST_FILE_NOT_FOUND": "Could not find {path}"}


async def main() -> None:
    bridge = HostBridge(HostBridgeConfig(allowed_base_paths=("/missing",)))
    try:
        await bridge.read_text("/missing/a.txt")
    except HostFileNotFoundError as error:
        print(error.message)  # File not found on host.
        sentence = SENTENCES[error.message_key or error.code]
        print(sentence.format(**error.message_params))  # Could not find /missing/a.txt


asyncio.run(main())
```

`message_key` is a key more specific than `code`; today they are
`HOST_WSLPATH_MISSING`, `HOST_PATH_TRANSLATION_FAILED` and
`HOST_BRIDGE_UNREACHABLE`.

## Your framework's exception

Register a subclass and the bridge raises yours, with `code`, `details` and
`message_params` filled in. An `except` on the original class still catches it:

```python
import asyncio

from tempest_common.errors import register_error_class

from tempest_hostbridge import HostBridge, InvalidHostPathError


class MyPathError(InvalidHostPathError):
    """The exception your project turns into a response."""


async def main() -> None:
    register_error_class(InvalidHostPathError, MyPathError)
    try:
        await HostBridge().read_text("/etc/passwd")
    except InvalidHostPathError as error:
        print(type(error).__name__)  # MyPathError


asyncio.run(main())
```

## Recap

- `except HostBridgeError` catches what the bridge refuses and what the host did
  not do; the system's `OSError` and the PDF errors have classes of their own.
- `code` is the contract; the sentence is yours.
