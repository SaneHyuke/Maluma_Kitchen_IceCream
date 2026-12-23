# Plugins do Maluma Kitchen IceCream

Cada plugin vive em `plugins/<nome>/` com dois arquivos:

- `plugin.json` — metadados e permissões;
- `plugin.py` — entrada opcional com `register(api)` e hooks.

## `plugin.json`

```json
{
  "name": "meu-plugin",
  "version": "0.1.0",
  "description": "Descrição curta",
  "author": "Seu Nome",
  "entry": "plugin.py",
  "enabled": true,
  "permissions": ["api.read", "filesystem.read_project"]
}
```

| Campo        | Tipo    | Padrão        | Observação |
|--------------|---------|---------------|------------|
| `name`       | string  | nome da pasta | Identificador único do plugin. |
| `version`    | string  | `"0.0.0"`    | Sem semântica rígida hoje. |
| `description`| string  | `""`          | Exibida no painel de plugins. |
| `author`     | string  | `""`          | — |
| `entry`      | string  | `"plugin.py"` | Arquivo Python carregado. |
| `enabled`    | bool    | `true`        | `false` desabilita sem apagar. |
| `permissions`| array   | `[]`          | Ver lista abaixo. |

## Permissões declaráveis

| Permissão                  | Risco | Significado |
|----------------------------|-------|-------------|
| `api.read`                 | baixo | Lê o dicionário de API do aplicativo. |
| `api.register_helpers`     | baixo | Adiciona funções auxiliares no dicionário de API. |
| `filesystem.read_project`  | baixo | Lê arquivos do projeto aberto. |
| `filesystem.write_project` | **elevado** | Escreve/altera arquivos do projeto. |
| `shell.run`                | **elevado** | Pode executar comandos externos. |
| `network.requests`         | **elevado** | Pode fazer requisições de rede. |

Permissões desconhecidas são descartadas e geram aviso no log. Permissões
elevadas (`filesystem.write_project`, `shell.run`, `network.requests`) são
registradas no carregamento e devem ser revisadas antes de habilitar o
plugin; a confirmação explícita na UI está planejada na rodada P3.

## Hooks suportados

Em `plugin.py` você pode definir:

```python
def register(api: dict) -> None:
    api["minha_funcao"] = lambda x: x

def on_project_open(project) -> None: ...
def on_before_build(context) -> None: ...
def on_after_extract(context) -> None: ...
def on_after_build(context) -> None: ...
```

O carregador descobre automaticamente quais existem (sem importar o módulo
na listagem) e chama os que foram registrados via `PluginManager.call_hook`.

## Segurança

- Plugins são carregados com `importlib.util` a partir de um caminho local;
  não há execução de código remoto automática.
- Não adicione `shell.run` ou `network.requests` sem necessidade: eles são
  as permissões que mais ampliam a superfície de ataque.
- Um plugin com erro de importação é logado e não derruba o aplicativo; os
  demais continuam carregando.
