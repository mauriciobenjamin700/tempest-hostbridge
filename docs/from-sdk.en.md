---
description: "For users of tempest_fastapi_sdk.hostbridge: what lives here, what stayed in the SDK (router, agent, settings, CLI) and what changed in the exceptions."
---

# Coming from tempest-fastapi-sdk

The core of `tempest_fastapi_sdk.hostbridge` lives here. If your service is
FastAPI and uses the SDK, **change nothing**: the design is for the SDK to
depend on this package and keep exporting the same names. Install
`tempest-hostbridge` directly when the project is not FastAPI: Django, a
worker, a script.

| In the SDK | Here |
| --- | --- |
| `from tempest_fastapi_sdk.hostbridge import X` | `from tempest_hostbridge import X` |
| `tempest_fastapi_sdk.pdf.PdfExtractorEnum` | `tempest_common.pdf.PdfExtractorEnum` |
| extras `[pdf-read]`, `[pdf-layout]` | extras of the same name |

## What stayed in the SDK

| Stayed in the SDK | Why |
| --- | --- |
| `make_hostbridge_router` | a FastAPI router |
| `make_hostbridge_agent_app`, `validate_agent_token`, `MIN_AGENT_TOKEN_LENGTH` | the agent's FastAPI app |
| `hostbridge_from_settings`, `HostBridgeSettings` | they read the `HOST_*` variables through the SDK's settings |
| `tempest hostbridge serve` | the SDK's CLI |

## What changed

The exceptions no longer inherit from `AppException` or `HTTPException`: they
inherit from `HostBridgeError`. The `code`, the `status_code` and the message
are the same. Use `error.message` where you used `error.detail`, and
`status_code` to build the response — see [Errors](errors.md).

`HostBridge` here also behaves differently from the one in SDK 1.9.0:

| Call | SDK 1.9.0 | Here |
| --- | --- | --- |
| `HostBridgeConfig` with a limit below 1 | accepted | `ValueError` |
| `read_text` on a file with `\r\n` | returns `\n` | returns `\r\n` |
| `write_text` with a character the encoding lacks | empties the file and raises | raises and leaves the file as it was |
| `delete` on a link | deletes the target | deletes the link |
| `delete` with a trailing space in the path | the space is dropped | the space stays |
| a path with a NUL byte, or the `~` of an unknown user | `ValueError`, `RuntimeError` | `InvalidHostPathError` |
| cancelling a call | the process goes on | the process is killed |

## Recap

- In the SDK, nothing changes.
- Outside FastAPI, swap the import prefix.
- Router, agent, settings and CLI stay in the SDK.
