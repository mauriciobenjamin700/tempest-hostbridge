---
description: "Use para ler, escrever, listar e apagar arquivos do host e extrair PDF, com caminho Windows ou WSL e confinamento em allowed_base_paths."
---

# Arquivos e PDF

Todo método de arquivo recebe o caminho como a pessoa escreve —
`C:\Users\me` ou `/mnt/c/Users/me` — e passa pelas mesmas duas etapas:
converte para a forma local (com `wslpath`, só quando há letra de drive) e
confere se o caminho **resolvido** está em `allowed_base_paths`.

A base, na configuração, vai na forma local: `/mnt/c/Users/me/Documents`. Uma
base escrita como `C:\...` recusa todo caminho. A conferência diferencia
maiúsculas: com a base `/mnt/c/Windows/Fonts`, `c:\windows\fonts` é recusado.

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

        path = f"{folder}/2026/diario.txt"
        await bridge.write_text(FileWriteSchema(path=path, content="dia 1\n"))
        await bridge.write_text(
            FileWriteSchema(path=path, content="dia 2\n", append=True)
        )

        file = await bridge.read_text(path)
        print(file.size_bytes)  # 12
        print(file.content.splitlines())  # ['dia 1', 'dia 2']

        listing = await bridge.list_dir(folder)
        print([(entry.name, entry.is_dir) for entry in listing.entries])  # [('2026', True)]

        print(await bridge.delete(FileDeleteSchema(path=path)))  # File deleted.


asyncio.run(main())
```

- `write_text` cria as pastas que faltam (`create_parents=False` desliga) e
  grava o conteúdo byte a byte. `read_text` devolve a quebra de linha como está
  no disco, `\r\n` inclusive: ler e regravar não muda o arquivo.
- `list_dir` traz pastas primeiro, depois por nome. Pasta vazia é lista vazia.
- `delete` não apaga pasta com conteúdo: sobe o `OSError` do sistema. Num link,
  apaga o link e deixa o alvo.

## Lendo um PDF

`read_pdf` devolve uma entrada por página. Precisa do extra `[pdf-read]`, ou de
`[pdf-layout]` para colunas e tabelas:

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

!!! warning "Não há OCR aqui"
    Página escaneada não tem camada de texto: volta com `text=""`, na posição
    dela. Confira isso antes de mandar o texto para um modelo.

Senha errada levanta `PdfDecryptError`; PDF que não abre, `PdfExtractError`. As
duas vêm de `tempest_common.pdf`.

## Recapitulando

- As duas formas de caminho servem, e a conferência é sobre o caminho resolvido.
- Arquivo maior que `max_file_read_bytes` é recusado antes da leitura.
- O que o confinamento não cobre está em [Segurança](security.md#o-que-ele-nao-cobre).
