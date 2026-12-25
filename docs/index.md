---
description: "O que é o tempest-hostbridge: controlar o host de um processo (arquivos, PDF, comandos, energia) sem framework web, em processo no WSL ou por HTTP."
---

# tempest-hostbridge

**Controle a máquina em que o seu processo roda, sem framework web.**

Um assistente local em Python roda dentro do WSL e precisa agir no Windows que
o hospeda: ler um arquivo em `C:\Users\...`, rodar um comando PowerShell, abrir
o seletor de arquivos nativo, desligar o computador no fim do expediente. O
`tempest-hostbridge` é essa camada, para FastAPI, Django ou um script.

!!! danger "Isto é um shell naquela máquina"
    Quem alcança estes métodos roda comando como o usuário do host e desliga o
    computador. O pacote **não autentica ninguém**: decidir quem chama, e o que
    uma pessoa confirma antes, é do seu código. Leia
    [Segurança](security.md) antes de expor qualquer método.

```python
import asyncio
import tempfile
from pathlib import Path

from tempest_hostbridge import HostBridge, HostBridgeConfig, InvalidHostPathError


async def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        (Path(folder) / "notas.txt").write_text("comprar pão", encoding="utf-8")
        bridge = HostBridge(HostBridgeConfig(allowed_base_paths=(folder,)))

        file = await bridge.read_text(f"{folder}/notas.txt")
        print(file.content)  # comprar pão

        try:
            await bridge.read_text(f"{folder}/../../etc/passwd")
        except InvalidHostPathError as error:
            print(error.code)  # HOST_INVALID_PATH


asyncio.run(main())
```

O segundo caminho começa com a pasta liberada e termina fora dela. Ele é
resolvido **antes** de ser conferido, e por isso é recusado.

## Por onde começar

1. [Instalação](installation.md).
2. [Segurança](security.md) — o que o pacote permite e o que você restringe.
3. [Arquivos e PDF](files.md).
4. [Comandos e energia](commands.md).
5. [Serviço em container](remote.md) — o mesmo bridge, por HTTP.
6. [Erros](errors.md).

!!! info "Você vem do `tempest-fastapi-sdk`?"
    Veja [Vindo do tempest-fastapi-sdk](from-sdk.md): os nomes são os mesmos, e
    o router, o agente e o `tempest hostbridge serve` continuam lá.

## Recapitulando

- `HostBridge` age nesta máquina; `RemoteHostBridge` age em outra, pelo agente.
- Os dois cumprem o `HostBridgeProtocol`.
- Sem configuração, nenhum caminho é liberado.
