# ROADMAP — evolução do ITSM Agent

**Versão do documento:** 2.0 · **Data:** 2026-12-05 · **Ponto de partida:** v0.1 (concluída)

Este documento é o **guia de evolução** do projeto. Ele foi escrito para
quem vai retomar o trabalho no futuro, mesmo sem ter participado da
v0.1. Cada fase traz:

- **o problema que resolve**, em linguagem simples;
- **o desenho**: diagrama, mudanças no banco e componentes novos;
- **o passo a passo**: tarefas em ordem, com os arquivos envolvidos;
- **os testes** que provam que funciona;
- **o critério de pronto**.

> Antes de começar qualquer fase, leia [docs/01-o-problema.md](docs/01-o-problema.md)
> e [docs/04-como-funciona.md](docs/04-como-funciona.md). Eles explicam a v0.1,
> que é a base de tudo o que vem aqui.

---

## Sumário

1. [Ponto de partida: o que a v0.1 entrega](#1-ponto-de-partida-o-que-a-v01-entrega)
2. [Para onde vamos: o fluxo completo](#2-para-onde-vamos-o-fluxo-completo)
3. [Arquitetura-alvo](#3-arquitetura-alvo)
4. [Princípios que não mudam](#4-princípios-que-não-mudam)
5. [Mapa das fases](#5-mapa-das-fases)
6. [Fase 1 — Instalação com um comando](#fase-1--instalação-com-um-comando)
7. [Fase 2 — Triagem assistida](#fase-2--triagem-assistida)
8. [Fase 3 — Base de integração](#fase-3--base-de-integração)
9. [Fase 4 — Conectores GLPI e ServiceNow](#fase-4--conectores-glpi-e-servicenow)
10. [Fase 5 — Ciclo operacional](#fase-5--ciclo-operacional)
11. [Fase 6 — Autoatendimento e lições aprendidas](#fase-6--autoatendimento-e-lições-aprendidas)
12. [Fase 7 — Pronto para um ambiente real](#fase-7--pronto-para-um-ambiente-real)
13. [Como executar uma fase](#13-como-executar-uma-fase)
14. [Decisões tomadas e em aberto](#14-decisões-tomadas-e-em-aberto)
15. [Fora do escopo](#15-fora-do-escopo)

---

## 1. Ponto de partida: o que a v0.1 entrega

| Capacidade | Situação |
| --- | --- |
| Criar e consultar chamados, com auditoria | ✅ |
| Sugestão de fatos por IA (OpenRouter), sem gravar nada | ✅ |
| Consulta à KEDB (correspondência exata) | ✅ |
| Triagem por regras: prioridade (matriz) + equipe (catálogo) | ✅ |
| Catálogo versionado, revisões, travas, retry seguro | ✅ |
| Migrações controladas (`python -m app.migrate`) | ✅ |
| Validação de configuração na inicialização | ✅ |
| Documentação didática (`docs/`) | ✅ |
| 102 testes automatizados (unitários + PostgreSQL real) | ✅ |

**Limitações conhecidas** (cada uma é resolvida por uma fase abaixo):

| Limitação | Resolvida na |
| --- | --- |
| A instalação exige Python e alguns passos manuais | Fase 1 |
| A KEDB só encontra texto idêntico | Fase 2 |
| A sugestão da IA não vira ID do catálogo automaticamente | Fase 2 |
| A equipe vem só do serviço; não há CMDB por ativo nem criticidade | Fase 2 |
| Não há integração com ferramentas ITSM | Fases 3 e 4 |
| Ninguém é avisado quando faltam dados | Fase 5 |
| Não há medição de acerto | Fase 5 |
| Não detecta vários chamados sobre a mesma falha | Fase 5 |
| Não há autoatendimento | Fase 6 |
| API sem autenticação, apenas local | Fase 7 |

---

## 2. Para onde vamos: o fluxo completo

O destino é um **assistente plugado na ferramenta de chamados da empresa**
(GLPI primeiro, ServiceNow depois). A ferramenta continua sendo o sistema
principal, e o ITSM Agent lê, tria e devolve o resultado.

```text
 SOLICITANTE        FERRAMENTA ITSM            ITSM AGENT                              TÉCNICO
 ───────────        ───────────────            ──────────                              ───────
 0. Tenta resolver ─► (portal)                 Autoatendimento: KB + IA      [F6]
    sozinho
 1. Abre chamado  ─► 2. Grava "Novo"
                       └─(polling/webhook)──► 3. Captura e vincula          [F3]
                                              4. Enriquece pelo CMDB        [F2]
                                              5. IA sugere fatos            [v0.1]
                                              6. KEDB + correlação          [F2/F5]
                                              7. Traduz para IDs            [F2]
                                              8. Automático ou revisão?     [F5]
                                              9. Regras: prioridade+grupo   [v0.1/F2]
                    ◄──────(fila de envio)──── 10. Devolve o resultado        [F3/F4]
 11. Responde ao   ◄─ pedido de informação ◄── (se faltar dado)             [F5]
     que faltou
                       12. Calcula prioridade,
                           inicia SLA, fila ─────────────────────────────────► 13. Atende com
                                                                                   resumo + solução
                                              14. Lê correções humanas  ◄──── 13b. Corrige se errado
                                                  → métricas de acerto      [F5]
                       15. Resolve e fecha
                                              16. Rascunho de lição
                                                  aprendida / KEDB          [F6]
```

---

## 3. Arquitetura-alvo

Continua sendo **uma aplicação modular única**, com o mesmo banco e
alguns processos auxiliares. Não há microsserviços nem filas externas:
a fila é uma tabela do PostgreSQL.

```mermaid
flowchart TB
    subgraph EXT[Sistemas externos]
      ITSM[(GLPI / ServiceNow)]
      LLM[(Provedor de IA)]
    end

    subgraph AGENT[ITSM Agent - mesma base de código]
      direction TB
      API[API FastAPI<br/>rotas atuais + revisão + autoatendimento]
      POLL[Poller<br/>busca chamados novos]
      WORK[Worker<br/>envia da fila com retry]

      subgraph CORE[Núcleo - app/triage]
        INT[Interpretação IA]
        RES[Resolução de IDs<br/>similaridade]
        KEDB[KEDB + correlação]
        ROUTE[Roteamento CMDB<br/>+ criticidade]
        RULES[Regras de prioridade]
        GATE[Portão: auto ou revisão]
      end

      subgraph INTEG[app/integrations]
        IFACE[Interface ItsmConnector]
        GLPI[Adaptador GLPI]
        SNOW[Adaptador ServiceNow]
        FAKE[ITSM simulado - testes]
      end
    end

    DB[(PostgreSQL<br/>chamados, catálogo/CMDB, KEDB,<br/>auditoria, fila de envio, métricas)]

    ITSM -- chamados novos --> POLL --> CORE
    API --> CORE
    CORE --> DB
    CORE -- operações --> DB
    DB -- fila --> WORK --> IFACE
    IFACE --> GLPI & SNOW --> ITSM
    INT --> LLM
```

**Processos em execução** (todos com a mesma imagem Docker a partir da Fase 1):

| Processo | Comando | Função |
| --- | --- | --- |
| `api` | `python -m app.main` | Rotas HTTP (já existe) |
| `migrate` | `python -m app.migrate` | Aplica migrações e encerra (já existe) |
| `poller` | `python -m app.integrations.poller` | Busca chamados novos no ITSM (Fase 3) |
| `worker` | `python -m app.integrations.worker` | Envia a fila ao ITSM com retry (Fase 3) |

---

## 4. Princípios que não mudam

Valem para todas as fases. Se uma proposta violar um deles, ela precisa
de justificativa escrita em `.specs/`.

1. **A IA sugere; regras e pessoas decidem.** Nenhuma resposta de IA
   grava prioridade, equipe ou estado diretamente.
2. **Toda decisão é auditável:** quem decidiu, com quais dados, com
   qual versão das regras e de qual fonte (IA, CMDB, catálogo, humano).
3. **Repetir é seguro.** Toda operação que sai do sistema tem uma chave
   de idempotência.
4. **Não adivinhar.** Dado faltando gera pendência; dado inválido gera
   erro. Nenhum dos dois gera um valor inventado.
5. **Privilégio mínimo:** no banco, na ferramenta ITSM e no provedor de
   IA, que recebe o mínimo de dados.
6. **Simplicidade primeiro.** PostgreSQL faz o papel de fila, de busca e
   de cache até prova em contrário (seção 15).
7. **Cada fase termina utilizável.** Dá para parar ao fim de qualquer uma.

---

## 5. Mapa das fases

```mermaid
flowchart LR
    V01([v0.1 ✅]) --> F1[F1 Instalação<br/>um comando]
    F1 --> F2[F2 Triagem<br/>assistida]
    F2 --> F3[F3 Base de<br/>integração]
    F3 --> F4[F4 Conectores<br/>GLPI → ServiceNow]
    F4 --> F5[F5 Ciclo<br/>operacional]
    F4 --> F6[F6 Autoatendimento<br/>e lições]
    F5 --> F7[F7 Ambiente<br/>real]
    F6 --> F7
```

| Fase | Resultado em uma frase | Tamanho* | Depende de |
| --- | --- | --- | --- |
| 1 | `docker compose up` e tudo funciona, sem instalar Python | P | v0.1 |
| 2 | Do texto do chamado a uma proposta pronta com IDs, grupo do CMDB e criticidade | G | 1 |
| 3 | Encanamento de integração testado contra um ITSM falso que falha de propósito | G | 2 |
| 4 | Fluxo completo com GLPI; ServiceNow pela mesma receita | G cada | 3 |
| 5 | O sistema pede o que falta, decide quando é automático, detecta incidentes em massa e mede o acerto | G | 4 |
| 6 | O usuário resolve sozinho com a KB; o time transforma chamados resolvidos em conhecimento | G | 4 |
| 7 | Autenticação, HTTPS, privacidade, observabilidade e backup | M | 5 e 6 |

\* P = poucos dias · M = 1–2 semanas · G = 2–4 semanas, para uma pessoa em meio período.

---

## Fase 1 — Instalação com um comando

### Problema que resolve

Hoje a instalação exige Python, um ambiente virtual e três comandos em
ordem. Cada passo manual é um ponto onde alguém iniciante desiste.

### Desenho

```mermaid
flowchart LR
    U[docker compose up] --> PG[postgres<br/>healthcheck]
    PG -->|healthy| MIG[migrate<br/>roda e encerra]
    MIG -->|completed| API[api<br/>127.0.0.1:8000]
```

### Passo a passo

1. **`Dockerfile`** na raiz, multi-stage, baseado em `python:3.12-slim`:
   instala com `pip install .` e roda como usuário não-root, com o
   comando padrão `python -m app.main`.
2. **Escutar dentro do container:** hoje `HOST` é fixo em `127.0.0.1`
   em `app/main.py`. Torne-o configurável por variável (`APP_HOST`,
   padrão `127.0.0.1`). No container use `0.0.0.0`, e no `compose.yaml`
   publique **só** em `127.0.0.1:8000:8000`. A segurança continua no
   mapeamento de porta.
   *Atenção:* `tests/integration/test_app_runtime.py` exige que o padrão
   continue sendo loopback.
3. **`compose.yaml`** com os serviços `migrate` (mesma imagem, comando
   `python -m app.migrate`, `depends_on: postgres: service_healthy`) e
   `api` (`depends_on: migrate: service_completed_successfully`). Dentro
   da rede do compose, o host do banco é `postgres`, não `127.0.0.1`.
   Use variáveis próprias (`DATABASE_URL` com `host=postgres`) no bloco
   `environment` dos serviços.
4. **Perfil para os testes:** os testes de integração usam
   `docker compose up --wait`, que subiria tudo. Coloque `migrate` e
   `api` num perfil (`profiles: ["app"]`) e documente
   `docker compose --profile app up`.
5. **`GET /health`**: responde `200` com `{"database": "ok", "llm": "configured" | "not_configured"}`
   e `503` se o banco cair. Use-o no `healthcheck` do serviço `api`.
6. **Script de configuração** (`scripts/setup.ps1` e `scripts/setup.sh`):
   cria o `.env` a partir do `.env.example` gerando senhas aleatórias
   coerentes entre si, o que elimina o erro mais comum da instalação.
7. Atualizar `docs/02-instalacao.md`: o caminho Docker vira o principal,
   e o caminho Python fica como alternativa para quem vai programar.

### Testes

- `GET /health` com banco ok e com banco indisponível (padrão do teste
  `test_read_ticket_returns_503_when_database_is_unreachable`).
- O padrão de `HOST` continua `127.0.0.1` (teste já existente).
- Teste manual guiado, numa máquina limpa, só com Docker Desktop.

### Pronto quando

Uma pessoa **de fora do projeto**, numa máquina só com Docker Desktop,
chega ao primeiro chamado triado em menos de 15 minutos, sem ajuda.

---

## Fase 2 — Triagem assistida

### Problema que resolve

Entre a sugestão da IA e a triagem existe um "buraco" que hoje é
manual: a IA diz "VPN corporativa", e alguém precisa saber que isso é
`svc-vpn`, descobrir quem cuida do equipamento e avaliar se o impacto
faz sentido para aquele serviço. Além disso, a KEDB quase nunca encontra
nada com texto real.

### Desenho

```mermaid
flowchart TB
    D[Descrição] --> IA[IA: candidatos em texto]
    IA --> RES[Resolução de IDs<br/>pg_trgm sobre nomes e apelidos]
    RES --> CAND[service_id / asset_id candidatos<br/>com pontuação]
    IA --> KS[KEDB por similaridade<br/>full-text + trigram, top 5]
    CAND --> ROUTE{Roteamento}
    ROUTE -->|1º| A[Grupo do ATIVO]
    ROUTE -->|2º| S[Grupo do SERVIÇO]
    ROUTE -->|3º| M[Mapeamento serviço→equipe atual]
    ROUTE -->|nenhum| P[PENDENTE]
    CAND --> CRIT[Faixa de impacto<br/>pela criticidade]
    CRIT --> PROP[Proposta pronta para confirmar]
    KS --> PROP
    A & S & M --> PROP
```

### Mudanças no banco (nova migração `004_assisted_triage.sql`)

```sql
-- Similaridade de texto (o dono do banco é superusuário no container)
CREATE EXTENSION IF NOT EXISTS pg_trgm;

-- CMDB: criticidade e grupo de suporte
ALTER TABLE cmdb_services
    ADD COLUMN business_criticality SMALLINT NOT NULL DEFAULT 3
        CHECK (business_criticality BETWEEN 1 AND 4),   -- 1 = mais crítico
    ADD COLUMN support_team_id VARCHAR(64),             -- grupo de suporte do serviço
    ADD COLUMN aliases TEXT[] NOT NULL DEFAULT '{}';    -- "vpn", "acesso remoto"...
ALTER TABLE cmdb_assets
    ADD COLUMN support_team_id VARCHAR(64),             -- grupo responsável pelo ativo
    ADD COLUMN aliases TEXT[] NOT NULL DEFAULT '{}';
-- (chaves estrangeiras compostas (version_id, support_team_id) → support_teams)

-- Matriz de prioridade e faixas de impacto por versão de catálogo
CREATE TABLE priority_matrix (
    version_id VARCHAR(32) REFERENCES catalog_versions,
    impact VARCHAR(8), urgency VARCHAR(8), priority VARCHAR(2),
    PRIMARY KEY (version_id, impact, urgency)
);
CREATE TABLE criticality_impact_bounds (
    version_id VARCHAR(32) REFERENCES catalog_versions,
    business_criticality SMALLINT,
    min_impact VARCHAR(8), max_impact VARCHAR(8),
    PRIMARY KEY (version_id, business_criticality)
);

-- Rastreio da origem do roteamento
ALTER TABLE tickets ADD COLUMN routing_source VARCHAR(16)
    CHECK (routing_source IN ('ASSET', 'SERVICE', 'CATALOG'));

-- KEDB: busca por semelhança
CREATE INDEX kedb_entries_search_trgm ON kedb_entries
    USING gin ((title || ' ' || summary || ' ' || array_to_string(symptoms, ' ')) gin_trgm_ops);
```

Inserir na mesma migração a matriz atual (`catalog-v1`) em
`priority_matrix`, para que nada mude de comportamento.

### Componentes

| Arquivo | Responsabilidade |
| --- | --- |
| `app/triage/resolution.py` | `resolve_candidates(texto, catálogo) -> [Candidate(id, score, motivo)]` usando `similarity()` do `pg_trgm` sobre nome + apelidos. Nunca escolhe sozinho: devolve no máximo 3 candidatos. |
| `app/triage/routing.py` | Função pura `route(facts, catalog) -> (team_id, source)` com a ordem ativo → serviço → mapeamento. Grupo inexistente é ignorado. |
| `app/triage/rules.py` | Passa a ler a matriz do catálogo (`CatalogSnapshot.priority_matrix`) em vez da constante, e a validar a faixa de impacto. |
| `app/triage/kedb_repository.py` | Busca por similaridade com `LIMIT 5`, ordenada por pontuação, mantendo a busca exata como primeira tentativa. |
| `app/catalog_import.py` | `python -m app.catalog_import <pasta>` lê `services.csv`, `teams.csv`, `assets.csv` e `kedb.csv`, valida e cria uma **nova versão inativa**; `--activate` troca a versão ativa. |
| Rota `POST /tickets/{id}/assisted-triage` | Interpreta + resolve + roteia + consulta a KEDB e devolve a proposta **sem gravar**. A confirmação continua em `/triage`. |

### Regras de decisão

```text
impacto sugerido fora da faixa da criticidade? → ajusta para o limite mais próximo
                                                  E registra em "uncertainties"
candidato com score < 0,3                     → não sugere (fica em missing_information)
dois candidatos com scores próximos (< 0,1)   → sugere os dois e marca a ambiguidade
```

### Passo a passo

1. Migração 004 com valores padrão que preservam o comportamento atual
   (todos os testes existentes continuam passando).
2. `routing.py` e testes unitários com a tabela de casos: ativo com
   grupo, ativo sem grupo, serviço com grupo, nenhum.
3. Matriz e faixas lidas do catálogo, com testes.
4. KEDB por similaridade, com testes de variações ("VPN da empresa",
   "timeout na vpn").
5. `resolution.py` com testes.
6. Rota `assisted-triage` com testes de integração (IA simulada, como
   nos testes atuais de interpretação).
7. `catalog_import.py` com CSVs de exemplo em `examples/catalog/`.
8. Atualizar `docs/04`, `docs/05` e o tutorial (novo cenário).

### Pronto quando

Com o catálogo de exemplo, **8 de 10** chamados de teste escritos em
linguagem natural recebem a proposta correta (serviço, grupo e faixa de
impacto), e a KEDB encontra o erro conhecido em pelo menos 7 de 10.

---

## Fase 3 — Base de integração

### Problema que resolve

Integrar com sistemas externos é a parte mais arriscada: redes caem,
respostas se perdem e APIs limitam requisições. Antes de tocar num GLPI
de verdade, construímos o encanamento e o testamos contra um **ITSM
falso** que controlamos e que falha de propósito.

### Conceitos (explicados)

- **Adaptador:** uma "tomada" padrão. O núcleo conhece só a interface;
  cada ferramenta tem seu adaptador.
- **Fila de envio (outbox):** a triagem não chama o ITSM diretamente.
  Ela grava "precisa enviar X" numa tabela **na mesma transação**, e um
  processo separado envia. Se a rede cair, nada se perde.
- **Chave de idempotência:** cada envio tem uma chave única e estável.
  Se o envio se repetir, o efeito acontece uma vez só.
- **Reconciliação:** quando não se sabe se o envio funcionou (a resposta
  se perdeu), o sistema **pergunta à ferramenta** antes de reenviar.

### Desenho

```mermaid
sequenceDiagram
    participant P as Poller
    participant ITSM as ITSM (GLPI/fake)
    participant S as Núcleo (triagem)
    participant DB as PostgreSQL
    participant W as Worker
    P->>ITSM: fetch_new_tickets(desde o cursor)
    P->>DB: INSERT tickets (external_system, external_id) ON CONFLICT DO NOTHING
    Note over S: triagem (manual ou automática)
    S->>DB: UPDATE tickets + INSERT audit + INSERT integration_operations
    Note over S,DB: uma única transação
    loop a cada N segundos
      W->>DB: SELECT ... FOR UPDATE SKIP LOCKED (pendentes vencidos)
      W->>ITSM: já existe a chave? (reconciliação)
      alt ainda não aplicada
        W->>ITSM: update_classification(..., chave)
      end
      alt sucesso
        W->>DB: ENVIADO + chamado CLASSIFICADO + auditoria
      else erro temporário (timeout, 5xx, 429)
        W->>DB: attempts+1, next_attempt_at = agora + backoff
      else erro permanente ou tentativas esgotadas
        W->>DB: FALHOU + chamado ERRO_INTEGRACAO + auditoria
      end
    end
```

### Mudanças no banco (`005_integration_base.sql`)

```sql
ALTER TABLE tickets
    ADD COLUMN external_system VARCHAR(32),
    ADD COLUMN external_id VARCHAR(128),
    ADD CONSTRAINT tickets_external_unique UNIQUE (external_system, external_id);

CREATE TABLE integration_operations (
    id UUID PRIMARY KEY,
    ticket_id UUID NOT NULL REFERENCES tickets ON DELETE RESTRICT,
    connector VARCHAR(32) NOT NULL,                 -- 'glpi', 'servicenow', 'fake'
    operation VARCHAR(32) NOT NULL,                 -- 'CLASSIFY', 'ADD_NOTE', 'ASK_REQUESTER'
    idempotency_key VARCHAR(128) NOT NULL UNIQUE,   -- ex.: <ticket>-classify-r<revisão>
    payload JSONB NOT NULL,
    status VARCHAR(16) NOT NULL DEFAULT 'PENDENTE'
        CHECK (status IN ('PENDENTE', 'ENVIADO', 'FALHOU')),
    attempts INTEGER NOT NULL DEFAULT 0,
    next_attempt_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_error TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    sent_at TIMESTAMPTZ
);
CREATE INDEX integration_operations_due ON integration_operations (next_attempt_at)
    WHERE status = 'PENDENTE';

CREATE TABLE poll_cursors (
    connector VARCHAR(32) PRIMARY KEY,
    cursor_value TEXT NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
-- GRANTs mínimos para itsm_runtime (SELECT/INSERT/UPDATE das colunas de controle)
```

### Interface do conector

```python
# app/integrations/connector.py
class ItsmConnector(Protocol):
    name: str

    def fetch_new_tickets(self, cursor: str | None) -> FetchResult: ...
    def get_ticket(self, external_id: str) -> ExternalTicket: ...
    def get_asset(self, external_id: str) -> ExternalAsset | None: ...
    def find_applied_operation(self, external_id: str, key: str) -> bool: ...
    def update_classification(self, external_id: str, impact: Impact,
                              urgency: Urgency, team_external_id: str,
                              key: str) -> None: ...
    def add_private_note(self, external_id: str, text: str, key: str) -> None: ...
    def add_public_reply(self, external_id: str, text: str, key: str) -> None: ...

# Erros que o worker sabe tratar
class TransientError(Exception): retry_after: float | None   # timeout, 5xx, 429
class PermanentError(Exception): ...                          # 400, 401, 403, 404
```

### Política de retry

| Parâmetro | Valor inicial | Configurável por |
| --- | --- | --- |
| Tentativas máximas | 8 | `INTEGRATION_MAX_ATTEMPTS` |
| Espera | `min(2^tentativa × 5 s, 15 min)` + variação aleatória de ±20% | `INTEGRATION_BACKOFF_*` |
| `429` com `Retry-After` | Espera o tempo indicado, sem contar como falha | — |
| Timeout por chamada | 15 s | `INTEGRATION_TIMEOUT_SECONDS` |

### ITSM simulado (`tests/fakes/fake_itsm.py`)

Um pequeno FastAPI que guarda chamados em memória e aceita "comandos de
falha" para os testes: `fail_next(n, status=500)`, `delay_next(segundos)`,
`drop_response_next()` (aplica a mudança, mas não responde) e
`rate_limit_next(retry_after=2)`.

### Passo a passo

1. Migração 005 e GRANTs.
2. `connector.py` (interface e erros) e o adaptador `fake`.
3. Mudança em `service.py`: ao concluir em `EM_TRIAGEM` com
   `external_id`, inserir `CLASSIFY` em `integration_operations` na
   mesma transação.
4. `worker.py` com `FOR UPDATE SKIP LOCKED`, o que permite rodar mais de
   um worker sem envio duplicado.
5. `poller.py` com cursor persistido.
6. Rota `POST /tickets/{id}/reprocess` (`ERRO_INTEGRACAO` → nova
   tentativa **com a mesma chave**).
7. Serviços `poller` e `worker` no `compose.yaml` (perfil `integration`).
8. Documentar em `docs/04` (novo fluxo) e no tutorial (cenário com o fake).

### Testes (todos contra o ITSM simulado)

| Cenário | Esperado |
| --- | --- |
| Envio normal | `ENVIADO`, chamado `CLASSIFICADO`, 1 atualização no fake |
| 3 falhas 500 e depois sucesso | 4 tentativas, 1 atualização |
| Resposta perdida (aplicou, mas não respondeu) | A reconciliação detecta e não reenvia: 1 atualização |
| 429 com `Retry-After` | Respeita a espera; não conta como falha |
| 401 | `FALHOU` na 1ª tentativa; `ERRO_INTEGRACAO` |
| Dois workers em paralelo | Cada operação é enviada uma única vez |
| Worker morto no meio do envio | Outro worker retoma; 1 atualização |
| Mesmo chamado capturado duas vezes pelo poller | 1 chamado local (restrição `UNIQUE`) |

### Pronto quando

Todos os cenários acima passam, e o fluxo "chamado no fake → triagem →
resultado de volta no fake" funciona por `docker compose --profile integration up`.

---

## Fase 4 — Conectores GLPI e ServiceNow

### Problema que resolve

Ligar o ITSM Agent às ferramentas reais. A **ordem está decidida**:
GLPI primeiro (open source, roda em Docker, sem conta externa) e
ServiceNow depois, pela mesma receita.

### Guias de preparação (já verificados na documentação oficial)

- [docs/integracoes/glpi.md](docs/integracoes/glpi.md): API v2 com OAuth
  (*grant* `password`), matriz de prioridade, grupo responsável do ativo,
  webhooks e checklist.
- [docs/integracoes/servicenow.md](docs/integracoes/servicenow.md): Table
  API, OAuth, rate limit (429 + `Retry-After`), CSDM (`support_group`),
  idempotência por `correlation_id` e checklist da PDI.

### Regras comuns a todos os conectores

1. **Enviar impacto e urgência, nunca a prioridade.** As duas ferramentas
   calculam a prioridade pela própria matriz. Depois do envio, reler o
   chamado e comparar: se a prioridade diferir da nossa, registrar
   `PRIORITY_DIVERGENCE` na auditoria. Isso não é erro.
2. **Roteamento pelo grupo de suporte do item de configuração**, na ordem
   ativo → serviço → catálogo (Fase 2). "Dono" (*owned by*) e
   "gerenciado por" são informativos e não roteiam.
3. **Mapeamento em arquivo:** `config/connectors/<ferramenta>.yaml`
   traduz os níveis de impacto e urgência e os IDs de equipe para IDs da
   ferramenta. O conector valida os IDs na inicialização.
4. **Idempotência na ferramenta:** GLPI: marcador `[itsm-agent:<chave>]`
   no acompanhamento privado; ServiceNow: `correlation_id`.
5. **Usuário técnico com permissão mínima**, nunca a conta de um
   administrador.

### Receita por ferramenta

1. Subir o ambiente de teste (GLPI: perfil `glpi` no compose;
   ServiceNow: PDI gratuita).
2. Seguir o checklist do guia correspondente e anotar os achados no
   próprio guia.
3. Escrever o YAML de mapeamento.
4. Implementar o adaptador (`app/integrations/glpi.py` ou `servicenow.py`)
   seguindo `ItsmConnector`.
5. Gravar respostas reais (sem dados pessoais) em
   `tests/contract/<ferramenta>/fixtures/` e escrever testes de contrato
   que rodam sem rede.
6. Rodar os **mesmos cenários de falha da Fase 3** contra o adaptador,
   com o servidor HTTP simulado reproduzindo as respostas gravadas.
7. Teste manual guiado de ponta a ponta no ambiente de teste.
8. Documentar a configuração em `docs/integracoes/<ferramenta>.md`.

### Pronto quando

GLPI: um chamado aberto no portal do GLPI recebe automaticamente
impacto, urgência, grupo e uma nota privada com o resumo e o paliativo
da KEDB, sem duplicar nada mesmo com falhas de rede simuladas.

---

## Fase 5 — Ciclo operacional

Quatro capacidades independentes. Podem ser feitas em qualquer ordem;
a sugerida é **5.4 → 5.1 → 5.3 → 5.2**, porque medir vem antes de
automatizar.

### 5.1 Pedir a informação que falta

**Problema:** um chamado em `PENDENTE_INFORMACAO` fica parado, e
ninguém avisa o solicitante.

**Desenho:**

```text
triagem → PENDENTE_INFORMACAO
   └─► operação ASK_REQUESTER na fila, com perguntas geradas a partir de
       missing_information (texto revisado por modelo fixo, não livre)
          └─► resposta pública no ITSM: "Para agilizar, informe: ..."
                 └─► poller detecta a resposta do solicitante
                        └─► nova interpretação (descrição + respostas) → nova proposta
```

- As perguntas vêm de **modelos de texto fixos** por tipo de dado
  faltante (equipamento, quantidade de afetados, desde quando). A IA
  escolhe quais perguntas fazer, mas não escreve livremente ao usuário.
- No máximo **1 pedido a cada 24 h** por chamado, e no máximo 2 no
  total. Depois disso, o chamado vai para a fila de revisão humana.

**Pronto quando:** o chamado pendente recebe o pedido, a resposta do
usuário gera uma nova proposta, e o limite de pedidos é respeitado.

### 5.2 Portão: automático ou revisão humana

**Problema:** hoje toda triagem precisa de uma pessoa, o que não escala.
Mas a automação total é arriscada.

**Desenho:** uma política explícita, versionada como o catálogo:

```text
AUTOMÁTICO somente se TODAS forem verdadeiras:
  ✓ serviço e ativo resolvidos com score ≥ 0,8 e sem ambiguidade
  ✓ ativo pertence ao serviço
  ✓ impacto dentro da faixa da criticidade
  ✓ "uncertainties" vazio
  ✓ criticidade do serviço ≥ 2 (serviços críticos sempre passam por humano)
  ✓ não faz parte de um incidente em massa suspeito (5.3)
caso contrário → fila de revisão (GET /review-queue)
```

**Implantação em 3 estágios:**
1. **Sombra:** calcula a decisão "seria automático?", mas sempre manda
   para revisão. Mede a concordância com o humano (5.4).
2. **Parcial:** automático só para criticidade 4 (baixa).
3. **Normal:** a política completa, se a concordância na sombra for ≥ 95%.

**Banco:** tabela `triage_policies` (versão, limites) e coluna
`tickets.decision_mode` (`AUTO`, `REVIEW`).

### 5.3 Correlação: incidentes em massa

**Problema:** quando a VPN cai, chegam 40 chamados. Cada um é triado
sozinho, vários técnicos investigam a mesma falha, e o impacto real
nunca aparece.

**Desenho (determinístico):**

```text
Ao triar um chamado do serviço S:
  conta chamados do serviço S (ou com o mesmo erro da KEDB) nos últimos 30 min
  ≥ 5  → cria ou atualiza um "cluster" (suspeita de incidente em massa)
         → todos do cluster ganham impacto ALTO (registro: origem = CORRELACAO)
         → nota no ITSM ligando ao chamado principal (o primeiro)
         → alerta para a equipe do serviço
```

**Banco:** `incident_clusters (id, service_id, kedb_error_id, opened_at, ticket_count, status)`
e `tickets.cluster_id`. Os limites (5 chamados, 30 min) ficam na política.

**Pronto quando:** num teste com 6 chamados do mesmo serviço em 10
minutos, o 5º cria o cluster, todos sobem para impacto ALTO e o 6º entra
no cluster existente.

### 5.4 Métricas de acerto

**Problema:** sem medir, não dá para saber se o sistema ajuda nem para
justificar a automação.

**Desenho:**
- O poller compara o estado do chamado no ITSM com o que enviamos. Se um
  humano mudou o grupo, o impacto ou a urgência, registra
  `CLASSIFICATION_OVERRIDDEN` com o antes e o depois.
- Visões SQL (`CREATE VIEW`) e a rota `GET /metrics/triage?from=&to=`:

| Indicador | Cálculo |
| --- | --- |
| Roteamento certo na 1ª vez | chamados sem mudança de grupo ÷ chamados enviados |
| Impacto/urgência mantidos | sem mudança ÷ enviados |
| Taxa de pendência | `PENDENTE_INFORMACAO` ÷ triados |
| Tempo até a triagem | mediana de (triagem − criação no ITSM) |
| Concordância do portão (sombra) | "seria automático" e humano não mudou ÷ "seria automático" |

- **Conjunto de avaliação da IA:** `tests/evals/cases.jsonl` com 50 a 100
  descrições e a resposta esperada, e o script `python -m app.evals` que
  mede o acerto da extração. Ele **não** roda no CI (custa créditos);
  roda manualmente a cada troca de modelo ou de prompt.

---

## Fase 6 — Autoatendimento e lições aprendidas

### Problema que resolve

Muitos chamados têm solução documentada. Se o usuário a encontra antes
de abrir o chamado, o problema é resolvido em minutos e a fila diminui.
E cada chamado resolvido pode virar conhecimento, em vez de se perder.

### Três fontes diferentes (não misturar)

| Fonte | Público | Exemplo | Quem aprova |
| --- | --- | --- | --- |
| Base de conhecimento (KB) | Usuário | "Como configurar a VPN no celular" | Equipe do serviço |
| KEDB | Técnico | "ERR-001: timeout na VPN → gateway 2" | Gestão de problemas |
| Lições aprendidas | Time | "Pool do banco esgota: verificar o job X" | Grupo que resolveu |

### Desenho

```mermaid
flowchart TB
    subgraph USUARIO[Antes do chamado]
      Q[Usuário descreve o problema] --> SR[Busca só em artigos APROVADOS<br/>e públicos]
      SR --> ANS[IA responde citando as fontes]
      ANS -->|resolveu| DEF[Registra: evitado]
      ANS -->|não resolveu| OPEN[Abre chamado já preenchido:<br/>descrição + o que tentou + artigos vistos]
    end
    subgraph TIME[Depois do chamado]
      CLOSED[Chamado resolvido] --> TRIG{Gatilho?<br/>3+ iguais em 30 dias,<br/>P1/P2, ou técnico marcou}
      TRIG -->|sim| EXT[IA extrai sintoma, causa e solução<br/>sem dados pessoais]
      EXT --> DUP{Já existe parecido?}
      DUP -->|sim| UPD[Sugere ATUALIZAR o existente]
      DUP -->|não| DRAFT[RASCUNHO: KB, KEDB ou lição]
      UPD & DRAFT --> REV[Grupo responsável revisa]
      REV -->|aprova| PUB[Publica com versão, dono e data de revisão]
    end
    PUB --> SR
```

### Regras de segurança

- Responder **somente** com conteúdo aprovado. Se nada relevante for
  encontrado, o sistema diz que não encontrou e oferece abrir o chamado.
- Mostrar sempre a fonte (link e data de revisão).
- Artigos têm público-alvo (`USUARIO`, `TECNICO`); o usuário nunca vê
  procedimentos técnicos ou que exigem privilégio.
- Artigo com revisão vencida sai da busca do usuário.
- Nada é publicado sem aprovação humana, o que também protege contra
  textos maliciosos vindos de chamados.

### Decisões técnicas

1. **Repositório da KB:** usar a base de conhecimento **do GLPI** (o
   ITSM Agent busca e redige; o GLPI guarda). 🔲 Verificar a API da KB
   no checklist do GLPI.
2. **Busca:** começar com a busca textual do PostgreSQL (full-text em
   português + `pg_trgm`). O autoatendimento é onde a busca por
   **significado** (embeddings, PGVector) mais ajuda. Adote-a apenas se o
   conjunto de perguntas de teste mostrar acerto < 70% com a busca
   textual. Esse é o critério da seção 15.

### Etapas

1. **KB e busca** (sem IA gerando texto): importar e organizar os
   artigos; a busca responde com links.
2. **Resposta com IA e fontes** + abertura do chamado pré-preenchido +
   indicadores.
3. **Lições aprendidas:** rascunhos a partir de chamados resolvidos e
   fila de aprovação.

**Banco:** `kb_articles` (se não usar a KB do GLPI), `knowledge_drafts
(id, source_ticket_id, kind, content, status RASCUNHO|APROVADO|DESCARTADO,
reviewer, reviewed_at)`, `self_service_sessions (id, query, articles_shown,
outcome EVITADO|CHAMADO_ABERTO, created_at)`.

### Indicadores

| Indicador | Por que importa |
| --- | --- |
| Taxa de resolução sem chamado | O ganho principal |
| Falsa resolução (chamado sobre o mesmo assunto em até 48 h) | Mostra se o número anterior é real |
| Utilidade por artigo | Quais artigos ajudam e quais confundem |
| Tempo do rascunho até a publicação | Se for alto, a revisão virou gargalo |
| Assuntos sem artigo | O que escrever primeiro |

### Pronto quando

Etapa 1: 20 artigos reais cadastrados, e a busca acerta o artigo certo
nas 3 primeiras posições em 80% das perguntas de teste.

---

## Fase 7 — Pronto para um ambiente real

| Tema | Entrega | Detalhe |
| --- | --- | --- |
| Autenticação | Chaves de API com papéis `OPERADOR`, `INTEGRACAO`, `ADMIN` | Tabela `api_keys` com **hash** da chave; dependência FastAPI que valida e registra o autor na auditoria |
| HTTPS | Proxy reverso (Caddy) com certificado automático | A API continua escutando só localmente; o proxy é a única porta exposta |
| Segredos | Fora do `.env` em produção | Cofre do provedor de nuvem ou variáveis protegidas da plataforma |
| Privacidade (LGPD) | Mascaramento antes da IA | Substituir e-mails, CPFs, telefones e nomes conhecidos por marcadores; testes com exemplos reais anonimizados |
| Custo de IA | Teto diário e alerta | Contador por dia na tabela `llm_usage`; acima do teto, a interpretação responde `503` e a triagem segue manual |
| Observabilidade | Logs estruturados (JSON) com `correlation_id` por requisição e por operação | Métricas: chamados triados, falhas de integração, latência da IA |
| Backup | `pg_dump` agendado + **teste de restauração** mensal | Documentado em `docs/06-operacao.md` |
| Implantação | Guia "VM Linux com Docker, do zero" | `docs/06-operacao.md`: instalar, atualizar, fazer backup e restaurar |
| Retenção | Política para `audit_events` e dados de chamados | Decisão do dono do projeto (seção 14) |

### Pronto quando

O sistema roda numa VM com HTTPS e autenticação, conectado a um GLPI de
teste, por **uma semana sem intervenção manual**, e uma restauração de
backup é feita com sucesso.

---

## 13. Como executar uma fase

O projeto usa um processo de especificação já testado na v0.1 (pasta
`.specs/`). Para cada fase, ou para cada item grande de uma fase:

1. **Especificar:** criar `.specs/features/<nome>/spec.md` com os
   requisitos em formato testável ("Quando X, o sistema deve Y"),
   copiando a seção da fase deste ROADMAP como ponto de partida.
2. **Desenhar:** `design.md` com o diagrama e as mudanças no banco. Este
   ROADMAP já traz o rascunho.
3. **Quebrar em tarefas:** `tasks.md` com tarefas pequenas, cada uma com
   teste e commit próprios.
4. **Implementar:** um commit por tarefa, com testes verdes a cada
   commit.
5. **Provar e verificar:** `proofs.md` liga cada requisito ao teste que
   o prova; `verification.md` registra o veredito de quem **não**
   escreveu o código.
6. **Atualizar a documentação no mesmo commit da entrega:** o painel do
   `PROJECT.md` (há um teste que verifica isso), `docs/` e este ROADMAP
   (marcar ✅).

**Checklist de "fase concluída":**

- [ ] Todos os testes passando (`python -m pytest`).
- [ ] Nenhum teste existente foi apagado ou enfraquecido sem justificativa na spec.
- [ ] `README.md` e `docs/` descrevem o novo comportamento.
- [ ] O tutorial tem um cenário novo que demonstra a fase.
- [ ] `PROJECT.md` atualizado; `verification.md` com `**Verdict**: PASS`.
- [ ] Limitações novas registradas no `ARCHITECTURE.md` §12.

---

## 14. Decisões tomadas e em aberto

| Decisão | Situação |
| --- | --- |
| Primeira ferramenta ITSM | ✅ **GLPI** (2026-12-05); ServiceNow em seguida, guia pronto |
| Fonte do roteamento | ✅ **Grupo de suporte do CMDB** (ativo → serviço), com o catálogo como reserva |
| Prioridade na ferramenta ITSM | ✅ Enviar impacto e urgência; a ferramenta calcula; divergência auditada |
| Entrada de chamados | ✅ **Polling** primeiro; webhooks depois |
| Fila de envio | ✅ Tabela no PostgreSQL (outbox), sem broker |
| Ambiente de implantação | Em aberto. Recomendação: VM Linux com Docker |
| Provedor de IA | OpenRouter (atual). Avaliar modelo local se a privacidade exigir |
| Tela para o operador | Em aberto. Recomendação: página HTML simples servida pela API (Fase 5.2) |
| Retenção da auditoria | Em aberto (Fase 7) |
| Busca semântica (PGVector) | Condicionada ao critério da Fase 6 |

---

## 15. Fora do escopo

Permanecem fora até existir uma necessidade **medida**: microsserviços,
Kubernetes, Kafka ou outro broker, Redis, banco vetorial (exceto pelo
critério da Fase 6) e execução automática de correções na
infraestrutura.

Para incluir qualquer um deles, registre em `.specs/`: o problema, a
medição que mostra que a solução atual não atende, o custo de operação e
quem vai manter. Um sistema que uma pessoa consegue entender e operar
vale mais que uma arquitetura impressionante.
