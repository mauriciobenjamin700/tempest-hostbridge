---
description: "Leia antes de expor o tempest-hostbridge: o que ele permite, o que recusa sozinho, os limites que ele não cobre e a lista do que o operador precisa restringir."
---

# Segurança

O `tempest-hostbridge` entrega execução de comando, escrita em disco e um botão
de desligar. Esta página diz o que ele recusa sozinho, o que ele **não** cobre e
o que você precisa restringir. Cada comportamento citado tem um teste em
`tests/hostbridge/`, a maioria em `test_security_posture.py`.

## O que ele permite

Quem consegue chamar os métodos do bridge pode, como o usuário do host:

- rodar **qualquer comando** em `powershell.exe` ou `cmd.exe` (`run_command`);
- ler, escrever e apagar arquivos dentro de `allowed_base_paths`;
- desligar, reiniciar, bloquear e encerrar a sessão;
- abrir uma janela na tela de quem está usando a máquina (`pick_file`).

No WSL, o comando roda na conta do **Windows** da sessão, não na conta Linux do
processo. Trocar a conta Linux não limita o que um comando faz.

!!! danger "O pacote não autentica ninguém"
    Não existe usuário, papel nem permissão aqui. Um método do bridge ligado a
    uma rota sem autenticação é execução remota de código.

## O que ele recusa sozinho

| Regra | Efeito |
| --- | --- |
| `allowed_base_paths` vazio | nega **todo** caminho; não há default permissivo |
| `allowed_base_paths="/srv/a"` (string) ou com uma entrada vazia | `HostBridgeConfig` levanta erro: a string seria lida letra a letra, e `/` viraria base |
| resolver antes de conferir | `..` e link simbólico que saem da base são recusados em toda operação de arquivo |
| a pasta inicial do seletor | passa pela mesma conferência |
| `max_file_read_bytes` (10 MiB) | texto ou PDF maior é recusado antes de ser lido |
| arquivo comum apenas | FIFO e diretório são `HostFileNotFoundError` na leitura; FIFO, socket e dispositivo são `InvalidHostPathError` na escrita |
| `delete` | apaga um arquivo, um link (nunca o alvo dele) ou um diretório **vazio**, nunca uma árvore |
| tempo limite nos schemas | comando de 1 a 600 s, seletor de 5 a 1800 s, energia de 0 a 86400 s |
| cancelar a chamada | mata o processo iniciado, como o tempo limite |
| argumentos em lista | nenhum shell intermediário interpreta o que você passa |
| `ps_single_quote` | dobra as cinco aspas simples que o PowerShell aceita, inclusive as tipográficas |
| `RemoteHostBridge` | recusa token vazio e não segue redirecionamento |

```python
import asyncio

from tempest_hostbridge import HostBridge, InvalidHostPathError


async def main() -> None:
    try:
        await HostBridge().list_dir("/tmp")
    except InvalidHostPathError as error:
        print(error.message_params["path"])  # /tmp


asyncio.run(main())
```

## O que ele não cobre

- **`allowed_base_paths` não limita comandos.** Ele vale para os métodos de
  arquivo. `run_command` lê e escreve o que o usuário do host puder.
- **O comando herda o ambiente do processo.** Uma senha que o serviço recebeu
  por variável de ambiente é visível para o comando. No WSL, um comando do
  Windows só enxerga as variáveis listadas em `WSLENV`.
- **O teto de 600 s é do `CommandSchema`.** `default_command_timeout`,
  `run_powershell`, `run_cmd` e `run_subprocess` aplicam o tempo que você der.
- **A saída do comando não tem teto.** `max_file_read_bytes` é só para arquivo;
  20 MB de saída voltam inteiros na memória.
- **Só o processo iniciado é morto no tempo limite.** Um filho que ele deixou
  em segundo plano continua rodando.
- **Conferir e abrir são dois passos.** Quem já escreve dentro da base pode
  trocar uma pasta por um link entre um e outro. Não libere pasta em que gente
  sem confiança escreve.
- **A listagem mostra tamanho e data do alvo de um link**, mesmo quando ele
  aponta para fora da base. O conteúdo continua recusado.
- **O `httpx` respeita `HTTP_PROXY`.** Com a variável definida, o token e os
  comandos do `RemoteHostBridge` passam pelo proxy.
- **A senha de um PDF remoto vai na URL.** `RemoteHostBridge.read_pdf` a manda
  na query, e o `httpx` registra a URL em `INFO`. Ponha o logger `httpx` em
  `WARNING` antes de mandar uma.

## O que o operador precisa restringir

1. **Quem chama.** Autentique antes do bridge. No FastAPI, use o
   `make_hostbridge_router` do `tempest-fastapi-sdk`: ele recusa montar sem
   dependência de autenticação e deixa a escrita desligada por padrão. Passe a
   ele o `HostBridge` do próprio SDK: enquanto o SDK não depender deste pacote,
   o router responde `500`, e não `400` ou `404`, às recusas do bridge daqui.
2. **O que uma pessoa confirma.** Segure `run_command`, `write_text`, `delete`
   e as ações de energia até alguém aprovar **aqueles** argumentos
   ([exemplo](commands.md#confirmacao-antes-de-agir)).
3. **As pastas.** Libere a menor pasta que resolve, nunca `/`, `/mnt/c` ou a
   home inteira: nela moram chaves SSH e cookies do navegador.
4. **O usuário.** Use uma conta sem privilégio: o bridge faz o que ela faz. No
   WSL, a que importa para os comandos é a do Windows.
5. **O ambiente.** Não rode o bridge no processo que guarda segredos; com o
   agente, os segredos do serviço ficam no container.
6. **A rede.** O agente fica em `127.0.0.1` ou no IP da `docker0`, nunca em
   `0.0.0.0` sem firewall. O transporte é HTTP: fora da mesma máquina, ponha
   TLS na frente.
7. **O proxy.** Inclua o host do agente em `NO_PROXY`.

!!! warning "Um agente de IA é um chamador sem confiança"
    Um modelo que lê páginas, e-mails ou PDFs pode ser instruído por eles. Não
    entregue `run_command` a um modelo sem a confirmação do item 2.

## Recapitulando

- Fechado por padrão nos arquivos; aberto por natureza nos comandos.
- Autenticação, confirmação, usuário e rede são seus.
- Na dúvida, exponha só os métodos de leitura.
