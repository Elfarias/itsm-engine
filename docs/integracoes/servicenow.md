# Integração com ServiceNow — guia de preparação

**Status:** preparado, aguardando implementação (Fase 4 do [ROADMAP](../../ROADMAP.md)).
**Primeiro conector:** GLPI ([glpi.md](glpi.md)). O ServiceNow vem depois, com
a mesma interface `ItsmConnector`.
**Verificado em:** 2026-12-05, com base na documentação da release Yokohama.

> **Como ler este documento.** Cada fato traz um selo de confiança:
>
> - ✅ **Oficial** — confirmado em página da documentação oficial da ServiceNow.
> - 🟡 **Comunidade** — consenso na ServiceNow Community; falta confirmação oficial.
> - 🔲 **Verificar na instância** — conferir na PDI antes de codificar.
>
> Parte da documentação oficial é carregada por JavaScript e não abriu na
> verificação automática. Por isso existe o passo 1 da seção 6: conferir
> esses itens na própria instância, que é a fonte definitiva.

---

## 1. Visão em uma frase

O ITSM Agent **lê** incidentes novos do ServiceNow, faz a triagem e
**devolve** impacto, urgência, grupo de atribuição e uma nota de trabalho
com o resumo da IA e a solução da KEDB. A prioridade **é calculada pelo
próprio ServiceNow**.

## 2. API: Table API

| Operação | Chamada | Confiança |
| --- | --- | --- |
| Listar incidentes novos | `GET /api/now/table/incident?sysparm_query=...&sysparm_fields=...&sysparm_limit=...` | ✅ |
| Ler um incidente | `GET /api/now/table/incident/{sys_id}` | ✅ |
| Atualizar classificação e nota | `PATCH /api/now/table/incident/{sys_id}` com JSON nome→valor | ✅ |
| Ler o item de configuração (CI) | `GET /api/now/table/cmdb_ci/{sys_id}` | ✅ (endpoint genérico) |
| Paginação | `sysparm_offset` + `sysparm_limit` | ✅ |
| Valores legíveis | `sysparm_display_value=true\|false\|all` | ✅ |
| Ordenação | `ORDERBY` / `ORDERBYDESC` dentro de `sysparm_query` | ✅ |

Observações oficiais ✅:

- O usuário que chama a API precisa ter papéis suficientes para acessar a
  tabela. ACLs, regras de negócio e políticas de dados podem gerar **403**,
  e uma ACL pode gerar **404**.
- Nem todos os campos aceitam atualização. Campos `sys_*` normalmente não
  podem ser alterados.
- Valores muito grandes em `sysparm_limit` prejudicam o desempenho. Use
  páginas de 100 a 200 registros.

Consulta de polling sugerida (🔲 validar os nomes de campo na instância):

```text
sysparm_query=active=true^stateIN1,2^sys_updated_on>javascript:gs.dateGenerate('<data>','<hora>')^ORDERBYsys_updated_on
sysparm_fields=sys_id,number,short_description,description,cmdb_ci,business_service,impact,urgency,priority,assignment_group,correlation_id,sys_updated_on
```

## 3. Autenticação

| Método | Uso | Confiança |
| --- | --- | --- |
| OAuth 2.0 | **Recomendado.** Requer o plugin OAuth 2.0 e a propriedade `com.snc.platform.security.oauth.is.active=true` | ✅ |
| Basic auth (usuário técnico) | Só para a PDI e testes | ✅ (aparece nos exemplos oficiais) |

**Usuário técnico:** crie um usuário exclusivo para a integração, marcado
como *Web service access only*, com o mínimo de papéis para ler `incident`
e `cmdb_ci` e atualizar campos de `incident`. 🔲 O papel exato (por
exemplo, `itil`) não foi confirmado em página oficial. Teste com ACLs na
PDI.

## 4. Limites de taxa ✅

- O administrador pode criar *rate limit rules* por usuário, por papel ou
  para todos. A regra de usuário prevalece sobre a de papel, que prevalece
  sobre a geral.
- A contagem é por hora, e as regras podem levar até 30 s para valer.
- Uma requisição negada recebe **`429 Too Many Requests`** com o cabeçalho
  **`Retry-After`**. Os cabeçalhos `X-RateLimit-Limit`, `X-RateLimit-Reset`
  e `X-RateLimit-Rule` informam o limite em vigor.
- **No conector:** tratar 429 como erro temporário e esperar `Retry-After`
  antes de tentar de novo, sem contar a espera como falha definitiva.

## 5. Mapeamento de campos

### 5.1 Prioridade: o ServiceNow calcula, nós não enviamos

| Fato | Confiança |
| --- | --- |
| A prioridade é derivada de **impacto × urgência** por *Priority Lookup Rules* (tabela `dl_u_priority`) | 🟡 (página oficial antiga, hoje redirecionada) |
| No formulário, a prioridade é somente leitura por padrão (UI policy "Priority is managed by Data Lookup") | 🟡 |
| Escalas padrão: impacto e urgência 1-Alto, 2-Médio, 3-Baixo; prioridade 1-Crítica … 5-Planejamento | 🟡 / 🔲 |

**Decisão de projeto:** o conector envia **impacto e urgência**, nunca a
prioridade. Depois da atualização, relê o incidente e **compara** a
prioridade calculada pelo ServiceNow com a da nossa matriz. Se forem
diferentes, registra na auditoria (`PRIORITY_DIVERGENCE`) para que alguém
alinhe as duas matrizes. Uma divergência não é erro de integração.

```yaml
# config/connectors/servicenow.yaml (proposta)
impact:   { ALTO: "1", MEDIO: "2", BAIXO: "3" }
urgency:  { ALTA: "1", MEDIA: "2", BAIXA: "3" }
expected_priority: { P1: "1", P2: "2", P3: "3", P4: "4" }  # só para comparação
```

### 5.2 Equipe → `assignment_group`

`assignment_group` referencia a tabela de grupos (`sys_user_group`) 🟡.
Enviamos o `sys_id` do grupo, nunca o nome. O mapeamento é
`team_id → sys_id`, e o conector valida na inicialização se cada grupo
existe e está ativo.

### 5.3 Roteamento pelo CMDB ([seção 7](#7-roteamento-pelo-cmdb))

| Campo no CI (`cmdb_ci`) | Significado (CSDM) | Uso no ITSM Agent | Confiança |
| --- | --- | --- | --- |
| `support_group` | Grupo que **atende incidentes** do CI | **Fonte principal do roteamento** | 🟡 |
| `assignment_group` (rótulo "Change group") | Grupo que implementa **mudanças** | Não usar para incidentes | 🟡 |
| `managed_by_group` | Grupo que **gerencia os dados** do CI | Não usar para roteamento | 🟡 |
| `owned_by`, `managed_by` | **Pessoas** (`sys_user`), não grupos | Só informativo | 🟡 |

O ServiceNow já tem uma regra de negócio padrão, "Populate Assignment
Group based on CI/SO", que preenche o grupo a partir do CI ou da *service
offering* 🟡. **Precisamos saber se ela está ativa na instância do
cliente.** Se estiver, nossa atualização pode ser sobrescrita, ou pode
sobrescrever a dela. Veja o passo 1 da seção 6.

### 5.4 Criticidade do serviço

Os serviços e *offerings* têm um campo de **criticidade de negócio**
(rótulos como "1 - most critical"), e os valores mudam conforme o tipo de
registro 🟡. Na instância, o nome do campo pode aparecer com a grafia
`busines_criticality` 🔲. Ele pode **limitar ou elevar o impacto**
sugerido (seção 8).

### 5.5 Nota de trabalho e idempotência

| Necessidade | Campo | Confiança |
| --- | --- | --- |
| Registrar o resumo da IA e o paliativo da KEDB | `work_notes` (campo de diário: escrever **acrescenta** uma entrada) | 🟡 existência ✅ |
| Marcar que o incidente já foi triado por nós | `correlation_id` = nossa chave idempotente; `correlation_display` = `ITSM Agent` | campos existem ✅, finalidade 🟡 |

**Estratégia de idempotência:** antes de cada `PATCH`, o conector lê
`correlation_id`. Se a chave da operação já estiver lá, a atualização já
aconteceu (por exemplo, a resposta se perdeu no caminho) e o conector só
marca a operação como `ENVIADO`. Isso é importante porque `work_notes`
**acrescenta** uma entrada a cada escrita, e um retry ingênuo duplicaria
a nota.

## 6. Ambiente de teste e checklist "pronto para codificar"

**Instância de teste:** *Personal Developer Instance* (PDI) gratuita,
solicitada em developer.servicenow.com 🟡. Política atual, segundo a
Community e o título do artigo de suporte KB3140725: a PDI é **recuperada
pela ServiceNow após cerca de 10 dias sem login direto na instância**, e
os dados **não são recuperáveis**. Chamadas de API **não contam** como
atividade. **Na prática:** mantenha os scripts de seed e de configuração
no repositório (`scripts/servicenow/`), para recriar a PDI em minutos.

Checklist (marque na PDI antes de começar a Fase 4):

- [ ] 1. Abrir **System Policy > Rules > Priority Lookup Rules** e anotar
      a matriz real. Comparar com a nossa (P1 a P4).
- [ ] 2. Confirmar os valores de impacto e urgência no dicionário de
      `incident`.
- [ ] 3. Verificar se a regra "Populate Assignment Group based on CI/SO"
      está ativa e o que ela faz.
- [ ] 4. Confirmar os campos `support_group`, `managed_by_group` e
      `assignment_group` em `cmdb_ci`, e o campo de criticidade em
      `cmdb_ci_service` e na service offering.
- [ ] 5. Criar o usuário técnico, conceder os papéis mínimos e provar
      via ACL que ele **não** consegue fazer o que não deve.
- [ ] 6. Ativar OAuth 2.0 e registrar o cliente da integração.
- [ ] 7. Fazer um `PATCH` manual com `work_notes` e `correlation_id` e
      conferir o resultado no formulário.
- [ ] 8. Criar uma *rate limit rule* baixa para o usuário técnico e
      provar que o conector respeita o 429 e o `Retry-After`.
- [ ] 9. Gravar respostas reais em `tests/contract/servicenow/fixtures/`
      (sem dados pessoais), para os testes de contrato rodarem sem rede.

## 7. Roteamento pelo CMDB

Ordem de decisão para escolher o grupo (igual em todos os conectores):

1. **Grupo de suporte do CI afetado** (`support_group`), se o CI estiver
   identificado, ativo e com grupo ativo.
2. **Grupo de suporte do serviço ou offering** afetado.
3. **Mapeamento serviço → equipe do catálogo do ITSM Agent** (o que
   existe hoje).
4. Nenhum dos anteriores → **não atribuir**: o chamado fica em
   `PENDENTE_INFORMACAO` (ou na fila do service desk) com o motivo na
   auditoria.

A auditoria registra **de qual fonte** veio o grupo (`CI`, `SERVICE`,
`CATALOG`), para que seja possível explicar cada roteamento.

## 8. Criticidade × impacto

O impacto sugerido pela IA é limitado pela criticidade do serviço,
segundo uma regra configurável. Exemplo:

| Criticidade do serviço | Impacto mínimo | Impacto máximo |
| --- | --- | --- |
| 1 - mais crítico | MÉDIO | ALTO |
| 2 | BAIXO | ALTO |
| 3 ou 4 | BAIXO | MÉDIO |

## 9. Saída do ServiceNow para o ITSM Agent (webhook, depois do polling)

Para a fase de webhooks: uma *Business Rule* (*after insert*) com
`RESTMessageV2` chamando o ITSM Agent está na referência oficial de API
✅. Pelo *Flow Designer*, o passo REST do IntegrationHub pode exigir
licença 🔲. **Recomendação:** começar por polling, que não exige nada
instalado no ServiceNow do cliente.

## 10. Fontes

Oficiais (Yokohama):

- Table API — <https://www.servicenow.com/docs/bundle/yokohama-api-reference/page/integrate/inbound-rest/concept/c_TableAPI.html>
- OAuth com REST — <https://www.servicenow.com/docs/r/yokohama/api-reference/rest-api-explorer/t_EnableOAuthWithREST.html>
- Rate limiting — <https://www.servicenow.com/docs/r/yokohama/api-reference/rest-api-explorer/inbound-REST-API-rate-limiting.html>
- Códigos HTTP — <https://www.servicenow.com/docs/r/yokohama/api-reference/rest-api-explorer/r_RESTAPIHTTPResponseCodes.html>
- RESTMessageV2 — <https://www.servicenow.com/docs/r/yokohama/api-reference/web-services/r_DirectRESTMessageV2Example.html>
- Reclamação de PDI (KB3140725; o corpo não abriu na leitura automática) — <https://support.servicenow.com/kb?id=kb_article_view&sysparm_article=KB3140725>

Comunidade (🟡):

- Gerenciamento de prioridade — <https://www.servicenow.com/community/itsm-blog/managing-incident-priority/ba-p/2294101>
- Support group × Managed by group — <https://www.servicenow.com/community/cmdb-forum/support-group-vs-manage-by-group/m-p/2840779>
- Atribuição com CSDM — <https://www.servicenow.com/community/common-service-data-model-forum/any-csdm-experts-issue-in-determining-the-assignment-group-on/td-p/3286392>
- Criticidade × impacto — <https://www.servicenow.com/community/it-service-management-forum/how-do-i-set-the-impact-of-an-incident-based-upon-a-business/m-p/612846>
- Mudanças na reclamação de PDI — <https://www.servicenow.com/community/developer-blog/keeping-pdis-available-for-active-builders-upcoming-pdi/ba-p/3572058>
