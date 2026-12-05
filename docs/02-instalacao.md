# 2. Instalação passo a passo

> Tempo estimado: 20 a 30 minutos na primeira vez. Cada passo mostra **o
> comando**, **o que deve aparecer** e **o que fazer se der diferente**.
> Se travar, consulte [problemas-comuns.md](problemas-comuns.md).

## 2.0 O que vai rodar no seu computador

```text
 Seu computador
 ┌──────────────────────────────────────────────────────────────┐
 │                                                              │
 │   Navegador ──► API do ITSM Agent (Python)  ──► OpenRouter    │
 │                 127.0.0.1:8000                (IA, opcional,  │
 │                      │                         pela internet) │
 │                      ▼                                        │
 │   Docker ──► PostgreSQL (banco de dados)                      │
 │              127.0.0.1:55432                                  │
 └──────────────────────────────────────────────────────────────┘
```

- O **banco de dados** roda dentro do Docker, sem instalar o PostgreSQL
  no seu sistema.
- A **API** roda com Python.
- Tudo fica acessível **apenas no seu computador** (`127.0.0.1`). Ninguém
  na rede consegue acessar.

## 2.1 Pré-requisitos

| Programa | Para quê | Onde baixar |
| --- | --- | --- |
| Docker Desktop | Rodar o banco de dados | <https://www.docker.com/products/docker-desktop/> |
| Python 3.12 ou mais novo | Rodar a API | <https://www.python.org/downloads/> |
| Git | Baixar o projeto | <https://git-scm.com/downloads> |

**Windows:** durante a instalação do Python, marque **"Add python.exe to
PATH"**. O Docker Desktop pode pedir para ativar o WSL 2. Aceite e
reinicie o computador.

### Confira se está tudo instalado

Abra o **PowerShell** (Windows) ou o **Terminal** (Linux/Mac) e rode:

```powershell
docker --version
docker compose version
python --version      # no Linux/Mac: python3 --version
git --version
```

**Esperado:** cada comando mostra um número de versão, e o Python mostra
`3.12` ou maior.

**Se der diferente:**

- *"docker não é reconhecido"*: o Docker Desktop não está instalado ou
  não foi aberto. Abra o Docker Desktop e espere o ícone da baleia ficar
  estável.
- *Python 3.11 ou menor*: instale uma versão mais nova.
- *"python não é reconhecido"* (Windows): reinstale o Python marcando
  "Add to PATH", ou use `py` no lugar de `python`.

## 2.2 Baixar o projeto

```powershell
git clone <url-do-repositório> itsm-engine
cd itsm-engine
```

**Esperado:** uma pasta `itsm-engine` com `README.md`, `app/`, `docs/` etc.
Todos os próximos comandos são executados **dentro dessa pasta**.

## 2.3 Criar o arquivo de configuração (`.env`)

O `.env` guarda as senhas locais. Ele nunca vai para o Git.

```powershell
Copy-Item .env.example .env      # Linux/Mac: cp .env.example .env
notepad .env                     # Linux/Mac: nano .env  (ou outro editor)
```

Troque os três valores `replace-with-...` por senhas suas:

```ini
POSTGRES_OWNER_PASSWORD=troque-senha-do-dono
POSTGRES_RUNTIME_PASSWORD=troque-senha-da-app
POSTGRES_PORT=55432
DATABASE_URL=host=127.0.0.1 port=55432 dbname=itsm user=itsm_runtime password=troque-senha-da-app
```

**Atenção, este é o erro mais comum:**

1. A senha no fim de `DATABASE_URL` precisa ser **igual** a
   `POSTGRES_RUNTIME_PASSWORD`.
2. A porta em `DATABASE_URL` precisa ser **igual** a `POSTGRES_PORT`.
3. Use **só letras e números** nas senhas, sem espaços nem aspas.

Para gerar uma senha aleatória:

```powershell
[guid]::NewGuid().ToString("N")    # Linux/Mac: openssl rand -hex 16
```

Deixe `OPENROUTER_API_KEY` e `OPENROUTER_MODEL` vazios por enquanto. A IA
é opcional (seção 2.7).

## 2.4 Preparar o Python

Crie um ambiente isolado só para o projeto e instale as dependências:

**Windows (PowerShell):**

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -e ".[test]"
```

**Linux/Mac:**

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e ".[test]"
```

**Esperado:** termina com `Successfully installed ...`.

**Se der diferente:** a mensagem *"requires a different Python"* indica
um Python menor que 3.12. Veja a seção 2.1.

## 2.5 Iniciar tudo

Abra o **Docker Desktop** antes e espere ele ficar pronto.

### Windows: um comando

```powershell
.\start-dev.ps1
```

**Esperado:**

```text
=== Iniciando o ITSM Agent ===
[1/3] Subindo o PostgreSQL e aguardando ficar pronto...
[2/3] Aplicando migracoes pendentes...
Aplicada: 001_tickets_and_audit.sql
Aplicada: 002_ticket_triage_catalogs.sql
Aplicada: 003_kedb_knowledge_base.sql
[3/3] Iniciando a API em uma nova janela...
=== Pronto! Abra http://127.0.0.1:8000/docs no navegador. ===
```

Uma segunda janela do PowerShell abre com a API rodando. **Não feche essa
janela** enquanto estiver usando o sistema.

Se o Windows bloquear o script (*"a execução de scripts foi
desabilitada"*), rode uma vez:

```powershell
powershell -ExecutionPolicy Bypass -File .\start-dev.ps1
```

### Linux/Mac, ou se preferir fazer manualmente

São três comandos. O último ocupa o terminal enquanto a API roda:

```bash
docker compose up -d --wait            # 1. banco de dados
.venv/bin/python -m app.migrate        # 2. cria as tabelas (Windows: .venv\Scripts\python.exe)
.venv/bin/python -m app.main           # 3. API
```

O passo 2 pode ser repetido sem problema. Na segunda vez ele responde
`Banco já está atualizado. Nenhuma migração pendente.`

## 2.6 Verificar se funcionou

1. Abra **<http://127.0.0.1:8000/docs>** no navegador.
2. Clique em **POST /tickets** → **Try it out**.
3. No corpo, escreva `{"description": "Teste de instalação"}` e clique
   em **Execute**.

**Esperado:** a resposta `201` com um `id` e `"status": "NOVO"`.

Pronto, o sistema está funcionando. Siga para o [tutorial](03-tutorial.md).

## 2.7 (Opcional) Ativar a sugestão por IA

Sem esta etapa, a rota `/interpretation` responde `503`, e todo o resto
funciona.

1. Crie uma conta em <https://openrouter.ai> e gere uma **API key**.
2. Escolha um modelo que suporte **saída estruturada (JSON Schema /
   structured outputs)**. A página de cada modelo no OpenRouter informa
   isso. Copie o identificador do modelo (formato `fornecedor/modelo`).
3. No `.env`:

   ```ini
   OPENROUTER_API_KEY=sk-or-...
   OPENROUTER_MODEL=fornecedor/modelo
   ```

4. Reinicie a API: feche a janela dela e rode `.\start-dev.ps1` de novo.

**Custo e privacidade:** cada chamada à rota `/interpretation` envia **a
descrição do chamado** ao OpenRouter e consome créditos da sua conta. Não
use descrições com dados pessoais reais.

## 2.8 Rodar os testes automatizados

```powershell
.venv\Scripts\python.exe -m pytest      # Linux/Mac: .venv/bin/python -m pytest
```

**Esperado:** `102 passed` (o número pode crescer com novas versões), em
menos de um minuto.

Os testes de integração sobem **um banco temporário próprio** no Docker,
numa porta aleatória, e o apagam no final. Eles não tocam no seu banco
de desenvolvimento, mas precisam do Docker Desktop aberto. Nenhum teste
chama a IA de verdade.

## 2.9 Parar e limpar

| Quero... | Comando |
| --- | --- |
| Parar tudo e manter os dados | `.\stop-dev.ps1` (Linux/Mac: `Ctrl+C` na API e `docker compose stop`) |
| Apagar o banco e começar do zero | `docker compose down -v`, depois inicie de novo (2.5) |

`down -v` apaga **todos** os chamados criados localmente. Use quando
mudar as senhas do `.env` ou quando algo estiver inconsistente.
