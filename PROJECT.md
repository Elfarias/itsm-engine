# PROJECT — Plataforma de Triagem Inteligente de Incidentes de TI

**Nome do projeto:** ITSM Agent
**Versão do documento:** 1.0
**Status:** Fase v0.1 concluída e verificada. A evolução está planejada no [ROADMAP.md](ROADMAP.md).
**Idioma:** Português (Brasil)

## 1. Visão geral

O ITSM Agent é uma aplicação de triagem inteligente de incidentes de TI.
A arquitetura combina interpretação de texto, dados operacionais e
regras determinísticas. A aplicação recebe chamados pela API, mantém
catálogos versionados, classifica fatos estruturados e oferece uma rota
local que propõe uma interpretação da descrição salva do chamado. A
proposta não altera o chamado; a triagem determinística permanece uma
operação explícita e separada.

Integração ITSM externa permanece no roadmap. A API local não
requer autenticação e só fica disponível no servidor ligado a
`127.0.0.1`; acesso por rede pública ou remota está fora do escopo.

**Princípio central:** o LLM propõe fatos para revisão; a aplicação
continua validando os dados e executando regras de negócio e operações
autorizadas.

## 2. Problema

Processos de triagem manual podem gerar atrasos, classificações
inconsistentes e encaminhamento incorreto de incidentes. O projeto
pretende demonstrar como automatizar parte desse processo sem transferir
decisões críticas e controles operacionais integralmente ao modelo de
IA.

## 3. Objetivos

- Receber e persistir chamados por API REST.
- Interpretar descrições não estruturadas usando LLM.
- Extrair serviço candidato, sintomas, evidências de impacto e
    urgência e informações ausentes.
- Consultar CMDB e base de erros conhecidos (KEDB).
- Calcular prioridade por regras determinísticas.
- Determinar a equipe responsável por mapeamento controlado.
- Controlar o ciclo de vida dos chamados por máquina de estados.
- Garantir operações idempotentes na integração simulada.
- Registrar eventos relevantes para auditoria.
- Testar comportamento sob falhas e entradas maliciosas.

## 4. Escopo do projeto

### Fatia implementada

| Entrega | Status | Escopo entregue | Especificação | Tarefas | Verificação |
| --- | --- | --- | --- | --- | --- |
| API básica de chamados | Concluída e verificada | Criar e consultar chamados com persistência PostgreSQL e auditoria. | [Spec](.specs/features/ticket-api/spec.md) | [Tarefas](.specs/features/ticket-api/tasks.md) | [Verificação](.specs/features/ticket-api/verification.md) |
| Triagem determinística | Concluída e verificada | Catálogos versionados, regras de prioridade e roteamento, controle de revisão, estados e auditoria transacional. | [Spec](.specs/features/ticket-triage/spec.md) | [Tarefas](.specs/features/ticket-triage/tasks.md) | [Verificação](.specs/features/ticket-triage/verification.md) |
| API local de triagem determinística | Concluída e verificada | Avaliar chamados existentes por fatos estruturados na rota local. | [Spec](.specs/features/ticket-triage-api/spec.md) | [Tarefas](.specs/features/ticket-triage-api/tasks.md) | [Verificação](.specs/features/ticket-triage-api/verification.md) |
| Interpretação de descrições em texto livre por LLM | Concluída e verificada | OpenRouter propõe fatos estruturados a partir da descrição salva, sem alterar o chamado. | [Spec](.specs/features/llm-ticket-interpretation/spec.md) | [Tarefas](.specs/features/llm-ticket-interpretation/tasks.md) | [Verificação](.specs/features/llm-ticket-interpretation/verification.md) |
| Consultas à KEDB | Concluída e verificada | Base local de erros conhecidos com matching determinístico e orientações de contorno para o operador. | [Spec](.specs/features/kedb-lookup/spec.md) | [Tarefas](.specs/features/kedb-lookup/tasks.md) | [Verificação](.specs/features/kedb-lookup/verification.md) |

**Em andamento:** nenhuma entrega. A fase v0.1 está encerrada; a próxima evolução está descrita no [ROADMAP.md](ROADMAP.md).

**Regra de atualização:** ao concluir cada entrega ou alterar seu status, atualize esta tabela e o backlog no `PROJECT.md` no mesmo commit da entrega.

### Backlog planejado, sem prioridade

| Frente futura | Status |
| --- | --- |
| Acesso remoto à API com autenticação e autorização | Planejada, sem prioridade |
| Orquestrador e canal remoto de complementação de chamados | Planejada, sem prioridade |
| Integração ITSM externa com retry, timeout e idempotência remota | Planejada, sem prioridade |
| Interface gráfica completa para operadores | Planejada, sem prioridade |
| Plataforma com microsserviços, Kubernetes, broker, Redis, PGVector ou alta disponibilidade multi-região | Planejada, sem prioridade |
| Execução automática de procedimentos de correção em infraestrutura | Planejada, sem prioridade |

Esses itens poderão ser reconsiderados somente quando houver requisito
concreto que os justifique. A ordem sugerida, a arquitetura e as
instruções de cada evolução estão no [ROADMAP.md](ROADMAP.md).

## 5. Usuários e atores

- **Solicitante:** registra o incidente e pode fornecer informações
    complementares.
- **Agente de triagem:** componente lógico que futuramente poderá
    coordenar interpretação e consultas.
- **Analista de suporte:** recebe chamados classificados ou pendentes
    de análise manual.
- **Equipe técnica:** grupo responsável pelo serviço ou componente
    afetado.
- **Administrador:** mantém configurações do ambiente; publicação de
    catálogos ocorrerá por versões controladas, sem CRUD administrativo
    nesta fatia.

## 6. Fluxo da fatia implementada

1. A API recebe um chamado, valida o contrato e persiste o estado `NOVO`.
2. Um cliente local envia `POST /tickets/{ticket_id}/triage` com
   `expected_revision` e `facts`, o snapshot completo. Os campos de fatos
   omitidos substituem valores anteriores por `NULL`.
3. A rota delega a avaliação ao serviço, que bloqueia o chamado, verifica
   estado e revisão e carrega a versão ativa do catálogo.
4. As regras validam referências e consistência do ativo, calculam a
   prioridade pela matriz aprovada e obtêm a equipe pelo mapeamento do
   serviço.
5. O serviço grava snapshot, resultado, estado e auditoria na mesma
   transação.
6. Dados completos deixam o chamado em `EM_TRIAGEM`. Fatos ausentes ou
   conflitantes deixam-no em `PENDENTE_INFORMACAO`, sem prioridade ou
   equipe.
7. Uma repetição pendente idêntica com o mesmo catálogo não duplica
   efeitos; com uma nova versão ativa e a revisão atual, reavalia o
   snapshot. Uma repetição idêntica em `EM_TRIAGEM` retorna o resultado
   e a versão persistidos, mesmo após mudança do catálogo ativo.
   Revisões concorrentes desatualizadas geram conflito explícito.

Em uma operação separada, `POST /tickets/{ticket_id}/interpretation`
pede ao LLM uma proposta de fatos a partir da descrição salva e consulta a
KEDB local. A proposta não altera o chamado: uma pessoa ou sistema revisa
os fatos e só então chama a triagem. A fase v0.1 não envia atualizações a
um sistema ITSM externo; isso está no [ROADMAP.md](ROADMAP.md).

## 7. Requisitos funcionais

Os requisitos descrevem o produto-alvo. Na fase v0.1 estão atendidos
RF-01, RF-02, RF-03, RF-05 (correspondência exata), RF-07, RF-08, RF-09
(para os estados usados) e RF-11. RF-04, RF-06, RF-10 e RF-12 dependem
das próximas fases do [ROADMAP.md](ROADMAP.md).

  -----------------------------------------------------------------------
  ID                                  Requisito
  ----------------------------------- -----------------------------------
  RF-01                               Criar e consultar chamados por API
                                      REST.

  RF-02                               Validar entradas e contratos com
                                      Pydantic.

  RF-03                               Solicitar interpretação estruturada
                                      ao LLM.

  RF-04                               Validar serviço candidato contra o
                                      CMDB.

  RF-05                               Consultar conhecimento operacional
                                      na KEDB.

  RF-06                               Solicitar informações adicionais
                                      quando dados essenciais estiverem
                                      ausentes.

  RF-07                               Calcular prioridade pela matriz
                                      aprovada de impacto e urgência.

  RF-08                               Determinar equipe por mapeamento
                                      versionado de serviço para equipe.

  RF-09                               Validar transições da máquina de
                                      estados.

  RF-10                               Executar atualizações idempotentes
                                      na API simulada.

  RF-11                               Registrar eventos de auditoria.

  RF-12                               Permitir reprocessamento controlado
                                      após falha de integração.
  -----------------------------------------------------------------------

## 8. Requisitos não funcionais

- **Confiabilidade:** falhas temporárias não devem provocar operações
    duplicadas.
- **Segurança:** o LLM não terá acesso direto ao banco nem autoridade
    para executar ações arbitrárias.
- **Rastreabilidade:** decisões, transições e integrações relevantes
    devem gerar eventos auditáveis.
- **Manutenibilidade:** aplicação modular, com responsabilidades
    internas bem definidas.
- **Portabilidade:** execução conteinerizada e dependências externas
    limitadas.
- **Testabilidade:** regras de negócio e cenários de falha devem
    possuir testes automatizados.
- **Proporcionalidade:** não introduzir infraestrutura adicional sem
    necessidade demonstrada.

## 9. Regras de negócio principais

### 9.1 Prioridade

A prioridade será calculada pela aplicação a partir de impacto e
urgência. A criticidade e as dependências cadastradas no CMDB fornecem
contexto, mas não substituem esses critérios.

A matriz aprovada para esta fatia é:

| Impacto | Alta | Média | Baixa |
| --- | --- | --- | --- |
| Alto | P1 | P2 | P2 |
| Médio | P2 | P3 | P3 |
| Baixo | P3 | P4 | P4 |

O serviço valida impacto e urgência por valores fechados. Na v0.1, o
LLM apenas sugere impacto e urgência a partir do texto; quem chama a
triagem confirma os valores. Critérios objetivos (criticidade do serviço,
número de afetados) estão planejados no [ROADMAP.md](ROADMAP.md).

### 9.2 Roteamento

O roteamento usa o mapeamento versionado `service_id` para `target_team`
do catálogo ativo. A equipe não é escolhida pelo chamador.

### 9.3 Dados insuficientes

Quando faltarem fatos obrigatórios, quando o serviço não tiver equipe
mapeada ou quando o ativo não corresponder ao serviço, o sistema persiste
os fatos válidos e deixa o chamado `PENDENTE_INFORMACAO`, sem prioridade
ou equipe. Referências desconhecidas são rejeitadas sem alterar o
chamado.

## 10. Critérios de aceite

A fatia determinística é funcional quando demonstra:

- Criação e consulta de chamados.
- Catálogo versionado com relações válidas entre serviços, ativos e
  equipes.
- Matriz de prioridade aprovada e roteamento pelo catálogo.
- Persistência completa de avaliações, estados pendentes e reavaliações.
- Retry idempotente, conflito de revisão e auditoria transacional.
- Avaliação de chamados existentes pela API local restrita a
  `127.0.0.1`.
- Proposta de fatos por LLM e consulta consultiva à KEDB, sem alterar o
  chamado.
- Execução local por Docker Compose, migrações controladas
  (`python -m app.migrate`) e testes automatizados.

## 11. Premissas e decisões pendentes

As decisões abaixo precisam ser confirmadas antes ou durante a
implementação:

- Provedor, modelo e política de uso do LLM.
- Critérios objetivos para classificar impacto e urgência.
- Contrato da API simulada e formato dos erros.
- Autenticação e autorização antes de qualquer acesso remoto à API.
- Serviço de gerenciamento de segredos para o ambiente de produção.
- Política de retenção dos eventos de auditoria.
- Critérios de revisão humana e autorização de reprocessamento.

## 12. Diretriz de evolução

A evolução deverá ocorrer por necessidade comprovada. Busca vetorial,
mensageria, cache, microsserviços e orquestração de containers não fazem
parte da primeira versão. Qualquer inclusão deverá apresentar o problema
que resolve, o custo operacional e a razão pela qual a solução atual é
insuficiente.
