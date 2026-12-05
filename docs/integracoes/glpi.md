# Integração com GLPI — primeiro conector

**Status:** escolhido como primeiro conector (Fase 4 do [ROADMAP](../../ROADMAP.md)).
**Verificado em:** 2026-12-05, contra a documentação oficial do GLPI 11 e o código-fonte.

> Selos: ✅ **Oficial** (documentação ou código-fonte do GLPI) ·
> 🔲 **Verificar no GLPI de teste** antes de codificar.

## 1. Por que o GLPI primeiro

- É open source, muito usado no Brasil, e tem **imagem Docker oficial**
  (`glpi/glpi`) ✅. Roda no mesmo `compose.yaml` do projeto, sem conta
  externa nem instância que expira.
- Tem ativos com **grupo responsável**, o que permite testar o roteamento
  pelo CMDB desde o início.

## 2. Qual API usar

O GLPI 11 tem duas APIs ✅:

| API | Caminho | Autenticação | Situação |
| --- | --- | --- | --- |
| **Legada (v1)** | `/apirest.php/...` | `App-Token` + `Authorization: user_token ...` → `Session-Token` | "Ainda disponível", descrita como versão antiga |
| **Alto nível (v2)** | `/api.php/v2/...` (com versão fixável, por exemplo `/api.php/v2.2`) | OAuth 2.0: `POST /api.php/token` | Atual; Swagger em `/api.php/doc` |

**Decisão:** usar a **API v2** como alvo, com o *grant* **password**, que
a documentação recomenda para scripts automatizados ✅. Atenção: o grant
*client credentials* só funciona com o escopo `inventory` ✅, então não
serve para chamados. Manter um adaptador v1 apenas se o GLPI do cliente
for anterior à versão 11.

Na v1, as sessões são **somente leitura por padrão**. Para escrever, é
preciso `session_write=true` ✅. Se o Apache não repassar o cabeçalho
`Authorization`, a documentação sugere um ajuste com `SetEnvIf` ✅.

## 3. Operações do conector

| Operação | API v2 | API v1 (alternativa) | Confiança |
| --- | --- | --- | --- |
| Ler um chamado | `GET /Assistance/Ticket/{id}` | `GET /Ticket/{id}` | ✅ |
| Listar chamados novos | `GET /Assistance/Ticket` com filtro (🔲 sintaxe no Swagger) | `GET /search/Ticket` com `criteria` | ✅ / 🔲 |
| Atualizar impacto e urgência | `PATCH /Assistance/Ticket/{id}` (🔲) | `PUT /Ticket/{id}` com `{"input": {...}}` | v1 ✅ |
| Atribuir grupo | 🔲 no Swagger | ator do tipo **ASSIGN = 2** (`CommonITILActor`) | constante ✅ |
| Acompanhamento privado | 🔲 no Swagger | `ITILFollowup` com visibilidade privada | 🔲 nome do campo |
| Ler ativo e grupo responsável | 🔲 | `GET /Computer/{id}` (`groups_id_tech`) | 🔲 |

## 4. Prioridade

- O GLPI **calcula a prioridade** a partir de uma matriz urgência ×
  impacto, configurada em **Configuração > Geral > aba Assistência** ✅.
- A prioridade **"Maior" (Major) fica fora da matriz** e exige permissão
  específica ✅.
- No código, urgência e impacto valem **3 por padrão** quando ausentes ✅.
- 🔲 A escala de 1 a 5 (Muito baixa … Muito alta) é a usual, mas não foi
  confirmada na documentação. Conferir no GLPI de teste.

**Decisão (igual à do ServiceNow):** enviar impacto e urgência, deixar o
GLPI calcular a prioridade e registrar a divergência se a matriz dele não
bater com a nossa. Mapeamento proposto (🔲 confirmar a escala):

```yaml
# config/connectors/glpi.yaml (proposta)
impact:  { ALTO: 4, MEDIO: 3, BAIXO: 2 }
urgency: { ALTA: 4, MEDIA: 3, BAIXA: 2 }
```

O ITSM Agent **nunca** envia "Muito alta" (5) nem "Maior" (6). Esses
níveis ficam reservados para decisão humana.

## 5. Roteamento pelo CMDB

Nos ativos do GLPI ✅:

- **Grupo responsável** ("Group in charge") e **Técnico responsável**
  ("Technician in charge"): quem cuida do equipamento.
- **Usuário** e **Grupo**: quem **usa** o equipamento. **Não** servem
  para roteamento.

A ordem de decisão é a mesma de todos os conectores (ver
[servicenow.md §7](servicenow.md#7-roteamento-pelo-cmdb)): grupo
responsável do ativo → grupo do serviço → catálogo do ITSM Agent →
pendente. 🔲 Confirmar se o GLPI 11 permite mais de um grupo responsável
por ativo. Se permitir, a regra precisa de um critério de desempate.

## 6. Webhooks (depois do polling)

O GLPI 11 tem webhooks nativos em **Administração > Configuração >
Webhooks** ✅:

- O evento é configurável por tipo de item, por exemplo criação de
  chamado ✅.
- O payload é personalizável (JSON e outros formatos), com variáveis como
  `{{item.id}}` ✅.
- Uma chave secreta **assina** as requisições (sha256 do payload) ✅. 🔲 O
  nome do cabeçalho da assinatura não está documentado; descobrir no
  GLPI de teste.
- Os envios vão para uma fila e saem pela ação automática
  `queuedwebhook`, com novas tentativas configuráveis ✅.

## 7. Checklist "pronto para codificar"

- [ ] 1. Adicionar o serviço `glpi` (imagem `glpi/glpi`) ao compose, num
      perfil opcional (`docker compose --profile glpi up`).
- [ ] 2. Concluir a instalação pelo navegador e anotar o login inicial
      (🔲 não confirmado na documentação). **Trocar a senha** do
      administrador.
- [ ] 3. Anotar a escala de urgência, impacto e prioridade e a matriz da
      aba Assistência.
- [ ] 4. Criar um cliente OAuth (escopo `api`) e um **usuário técnico**
      com perfil mínimo: ler chamados e ativos, atualizar chamados e
      adicionar acompanhamentos.
- [ ] 5. No Swagger (`/api.php/doc`), descobrir a sintaxe de filtro para
      listar chamados novos e o endpoint de atribuição de grupo.
- [ ] 6. Cadastrar 2 serviços, 3 ativos com grupo responsável e 5
      chamados de exemplo, num script `scripts/glpi/seed`.
- [ ] 7. Fazer à mão o ciclo ler → atualizar → acompanhamento privado e
      gravar as respostas em `tests/contract/glpi/fixtures/`.
- [ ] 8. Definir a idempotência: gravar a chave da operação no texto do
      acompanhamento privado (por exemplo `[itsm-agent:<chave>]`) e
      procurá-la antes de reenviar.

## 8. Fontes

- API v2 — <https://help.glpi-project.org/readme-1/api-v2>
- API RESTful v2 (grants, token, legado) — <https://help.glpi-project.org/documentation/modules/configuration/general/api/restful-api-v2>
- API v1 (legada) — <https://github.com/glpi-project/glpi/blob/11.0/bugfixes/apirest.md>
- Matriz de prioridade — <https://help.glpi-project.org/documentation/modules/assistance/prioritymatrix.md>
- Webhooks — <https://help.glpi-project.org/documentation/modules/configuration/webhook.md>
- Docker — <https://help.glpi-project.org/procedures/running_glpi_on_docker.md>
- Grupo responsável — <https://help.glpi-project.org/documentation/tabs/common_fields/group_in_charge.md>
- Técnico responsável — <https://help.glpi-project.org/documentation/tabs/common_fields/technician_in_charge.md>
- Acompanhamentos — <https://help.glpi-project.org/documentation/modules/assistance/tabs/followup.md>
- Constantes de atores (ASSIGN = 2) — <https://github.com/glpi-project/glpi/blob/11.0/bugfixes/src/CommonITILActor.php>
