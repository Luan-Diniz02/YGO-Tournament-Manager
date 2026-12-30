# Context — Regras de Arquitetura e Revisão de Código

Invariantes de domínio, contratos de rotas, segurança e padrões verificáveis em revisão de código (PRs e novas implementações).

---

## Arquitetura e Contratos de Rotas

### Rotas públicas (HTML)

| Rota | Template | Contrato / Responsabilidade |
|---|---|---|
| `/` | `index.html` | Resumo geral, temporada ativa, líder e último torneio (sem replicar botões de login público) |
| `/dashboard` | `dashboard_estatisticas.html` | Única lista comparativa pública (filtrável por temporada e datas) |
| `/ranking` | — | **Redireciona para `/dashboard`** (sem template próprio; mantida por compatibilidade) |
| `/dashboard/duelista/<nome>` | `dashboard_duelista.html` | Drill-down individual (histórico por torneio, conquistas e win rate por evento; não duplicar tabela de ranking) |
| `/comparar` | `comparar_duelistas.html` | Comparador Head-to-Head entre dois duelistas e torneios em comum |
| `/visualizar_torneios` | `visualizar_torneios.html` | Lista de torneios cadastrados com coluna de temporada |
| `/torneio/<id>` | `painel_torneio.html` | Classificação de um torneio específico |
| `/health` | JSON | Health check de conectividade com o banco (`200` / `503`) |

### API REST Pública (`/api/v1/*`)

| Rota | Método | Contrato |
|---|---|---|
| `/api/v1/ranking` | GET | Ranking + resumo e líderes em JSON (`temporada`, `data_inicio`, `data_fim`) |
| `/api/v1/ranking.csv` | GET | Exportação CSV UTF-8 com sanitização obrigatória contra *CSV Formula Injection* |
| `/api/v1/duelistas/<nome>` | GET | Perfil, conquistas e histórico (`404` se inexistente) |
| `/api/v1/torneios` | GET | Listagem de torneios (filtro opcional `temporada`) |
| `/api/v1/torneios/<id>` | GET | Metadados e classificação completa (`404` se inexistente) |
| `/api/v1/temporadas` | GET | Temporada ativa e histórico |
| `/api/v1/comparar` | GET | Comparação Head-to-Head (`duelista_a`, `duelista_b`, filtros de temporada) |

### Rotas administrativas (sessão + `@admin_required` + CSRF)

| Rota | Método | Contrato |
|---|---|---|
| `/admin/login` | GET / POST | Autenticação *timing-safe* (`hmac.compare_digest`) + IP allowlist opcional |
| `/admin/logout` | POST | Encerramento de sessão administrativa |
| `/cadastrar_torneio` | GET / POST | Criação de torneio (vínculo de temporada opcional) |
| `/torneio/<id>/editar` | GET / POST | `GET` retorna JSON / `404`; `POST` aplica edição |
| `/torneio/<id>/adicionar_jogador` | POST | Registro/edição transacional em `torneio_participantes` + delta em `duelistas` |
| `/excluir_torneio/<id>` | POST | Exclusão de torneio com reversão atômica de acumulados em `duelistas` |
| `/buscar_duelista` | GET / POST | Busca e ações de gerenciamento de duelistas |
| `/alterar_duelista/<nome>` | GET / POST | Edição cadastral de duelista |
| `/desativar_duelista/<nome>` | POST | Inativação lógica (`ativo = 0`) preservando histórico |
| `/reativar_duelista/<nome>` | POST | Reativação lógica (`ativo = 1`) |
| `/excluir_duelista_definitivo/<nome>` | POST | Exclusão definitiva permitida **somente** com `0` participações |
| `/admin/reconciliar_ranking` | POST | Reconciliação transacional de `duelistas` a partir de `torneio_participantes` |
| `/temporadas` | GET | Listagem e gerenciamento de temporadas |
| `/temporadas/cadastrar` | POST | Criação de temporada |
| `/temporadas/<id>/ativar` | POST | Define temporada ativa (apenas uma pode ter `ativa = 1`) |
| `/temporadas/<id>/editar` | POST | Edição de nome, datas e status |
| `/temporadas/<id>/excluir` | POST | Exclusão de temporada sem apagar torneios (`ON DELETE SET NULL`) |

---

## Banco de Dados, SQL e Consistência

### Snapshot vs. Tabela Fonte
- `torneio_participantes` é a fonte de verdade por evento; `duelistas` atua como snapshot agregado.
- Toda escrita ou exclusão de participação/torneio deve atualizar `torneio_participantes` e `duelistas` **na mesma transação** (com `rollback` em exceção).
- `torneios.temporada_id` usa `ON DELETE SET NULL`: excluir uma temporada nunca deve apagar torneios.

### Filtro de ranking por temporada/datas (regra anti-bug)
Filtrar participações usando **subquery** — nunca `LEFT JOIN torneios ... AND t.temporada_id = %s` direto (isso não filtra as linhas de `torneio_participantes` antes do `SUM()`). Duelistas com `0` participações no filtro devem ser omitidos do resultado.

```sql
-- ✅ Correto — subquery pré-filtra as participações antes dos SUM()
FROM duelistas d
LEFT JOIN (
    SELECT tp.*
    FROM torneio_participantes tp
    JOIN torneios t ON t.id = tp.torneio_id
    WHERE t.temporada_id = %s
) tp_f ON tp_f.duelista_id = d.id
```

```sql
-- ❌ Errado — tp entra sem filtro e soma torneios de outras temporadas
FROM duelistas d
LEFT JOIN torneio_participantes tp ON tp.duelista_id = d.id
LEFT JOIN torneios t ON t.id = tp.torneio_id AND t.temporada_id = %s
```

### Contratos de dados para templates e deploy
- `temporada_atual` passado ao template deve ser **sempre `str`** para que `temporada_atual == temp.id|string` funcione no Jinja2.
- `dados.historico` (perfil individual) já fornece `partidas`, `win_rate_evento` e `posicao_geral` (calculado em consulta *batch* única anti-N+1) — **não recalcular no template**.
- Deploy serverless (`wsgi.py` + `vercel.json`): manter `AUTO_INIT_DB=0` e `DB_POOL_SIZE` reduzido (`1`) em produção; nunca assumir escrita em filesystem local ou estado em memória entre requisições.

---

## Regras de Domínio e Pontuação

- **Double Loss:** empates não existem no formato competitivo atual; o campo `empates` permanece no schema com default `0` apenas por retrocompatibilidade.
- **Fórmulas:**
  - `pontos_torneio = (vitorias * 3) + 1` (participação)
  - `win_rate = vitorias / (vitorias + derrotas) * 100`
  - `taxa_conversao_top_titulo = campeonatos / tops * 100` (renderizar `'—'` se `tops == 0`)
- **Critério determinístico de desempate:**
  ```python
  key=lambda d: (-d.pontos, d.derrotas, d.nome.casefold())
  ```
- **Conquistas contextuais** (exibidas apenas no perfil individual, comparando duelistas ativos):
  - Líder do Ranking: `posicao_ranking == 1`
  - Maior Campeão: `campeonatos == max_campeonatos` e `campeonatos > 0`
  - Rei do Top Cut: `tops == max_tops` e `tops > 0`
  - Elite Win Rate: `win_rate_geral == max_win_rate` (mínimo de 2 participações)

---

## Segurança (Checklist de Revisão)

- **CSRF obrigatório** em toda rota mutável (`POST`, `PUT`, `PATCH`, `DELETE`), validado com `hmac.compare_digest`. Requisições JSON/API inválidas devem retornar `403 JSON`; redirects devem passar por `is_safe_redirect_target` (anti-*Open Redirect*).
- **Área administrativa** protegida por `@admin_required` (`web/auth.py`), respeitando `X-Forwarded-For` quando `ADMIN_ALLOWED_IPS` estiver definido.
- **`FLASK_SECRET_KEY`** é obrigatória — a aplicação deve falhar no boot se ausente/vazia.
- **Headers de segurança** (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`) aplicados globalmente em `web/security.py`.
- **Exportação CSV** deve sanitizar células com prefixo potencial de fórmula (`=`, `+`, `-`, `@`, etc.).

---

## Padrões Verificáveis de UI / Front-end

- **Card headers:** usar `card-header bg-dark text-white` (não usar `bg-primary`, `bg-warning`, `bg-info`, `bg-secondary` ou `dashboard-hero-card`).
- **Botão de perfil individual:** usar ícone `fa-user` (não `fa-chart-line`).
- **Inputs e botões:** não definir `border-radius` inline; manter controle global via variáveis CSS (`style.css`).
- **Validação (`script.js`):** restrição "apenas letras e espaços" aplica-se **somente** a `input[name="nome_duelista"]` — nunca a `input[name="nome"]` (torneios e temporadas aceitam números e hífens).
- **Temas (Dark/Light):** controlados por `data-bs-theme` em `<html>` (`localStorage` `'ygo-theme'`). Usar variáveis CSS (`var(--ygo-border)`, etc.) em vez de cores hexadecimais fixas; gráficos Chart.js devem escutar `themeChanged`.
- **Alertas críticos:** avisos de confirmação destrutiva (exclusão/ativação) não devem sumir automaticamente.
- **Acessibilidade:** inputs de login devem manter atributos `autocomplete` (`username`, `current-password`); ações mobile devem respeitar área de toque mínima (`.btn-mobile-action` ≥ 44×44px).
- **Terminologia de interface:** usar **Torneio(s)** (evitar "etapas") e **Participações** (evitar "torneios disputados" ou "assiduidade").

---

## Convenções de Commit

Seguir Conventional Commits:

```
feat(escopo): descrição curta
fix(escopo): descrição curta
refactor(escopo): descrição curta
style: descrição de mudança visual
docs: descrição de atualização de documentação
chore(escopo): manutenção / infraestrutura
```
