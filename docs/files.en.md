---
description: "Use to read, write, list and delete files on the host and to extract PDFs, with Windows or WSL paths confined to allowed_base_paths."
---

# Files and PDF

Every file method takes the path the way a person writes it — `C:\Users\me` or
`/mnt/c/Users/me` — and goes through the same two steps: it converts it to the
local form (with `wslpath`, only when there is a drive letter) and checks that
the **resolved** path is under `allowed_base_paths`.

In the configuration, write the base in the local form:
`/mnt/c/Users/me/Documents`. A base written as `C:\...` refuses every path. The
check is case-sensitive: with the base `/mnt/c/Windows/Fonts`,
`c:\windows\fonts` is refused.

```python
import asyncio
import tempfile

from tempest_hostbridge import (
    FileDeleteSchema,
    FileWriteSchema,
    HostBridge,
    HostBridgeConfig,
)


async def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        bridge = HostBridge(HostBridgeConfig(allowed_base_paths=(folder,)))

        path = f"{folder}/2026/journal.txt"
        await bridge.write_text(FileWriteSchema(path=path, content="day 1\n"))
        await bridge.write_text(
            FileWriteSchema(path=path, content="day 2\n", append=True)
        )

        file = await bridge.read_text(path)
        print(file.size_bytes)  # 12
        print(file.content.splitlines())  # ['day 1', 'day 2']

        listing = await bridge.list_dir(folder)
        print([(entry.name, entry.is_dir) for entry in listing.entries])  # [('2026', True)]

        print(await bridge.delete(FileDeleteSchema(path=path)))  # File deleted.


asyncio.run(main())
```

- `write_text` creates the missing folders (`create_parents=False` turns that
  off) and writes the content byte for byte. `read_text` returns the line endings
  as they are on disk, `\r\n` included: reading and writing back changes nothing.
- `list_dir` puts folders first, then sorts by name. An empty folder is an
  empty list.
- `delete` does not remove a folder with content: the system's `OSError` is
  raised. On a link, it removes the link and leaves the target.

## Reading a PDF

`read_pdf` returns one entry per page. It needs the `[pdf-read]` extra, or
`[pdf-layout]` for columns and tables:

```python
import asyncio

from tempest_common.pdf import PdfExtractorEnum

from tempest_hostbridge import HostBridge, HostBridgeConfig, HostPdfSchema


async def tables(bridge: HostBridge, path: str) -> int:
    document: HostPdfSchema = await bridge.read_pdf(
        path, extractor=PdfExtractorEnum.LAYOUT
    )
    return sum(len(page.tables) for page in document.pages)


bridge = HostBridge(HostBridgeConfig(allowed_base_paths=("/mnt/c/Users/me/Documents",)))
print(asyncio.iscoroutinefunction(tables))  # True
```

!!! warning "There is no OCR here"
    A scanned page has no text layer: it comes back with `text=""`, in its own
    position. Check for it before handing the text to a model.

A wrong password raises `PdfDecryptError`; a PDF that does not open,
`PdfExtractError`. Both come from `tempest_common.pdf`.

## Recap

- Both path forms work, and the check is on the resolved path.
- A file larger than `max_file_read_bytes` is refused before it is read.
- What the confinement does not cover is in [Security](security.md#what-it-does-not-cover).
