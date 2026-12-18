<p align="center">
  <a href="https://ygo-tournament-manager.onrender.com" target="_blank" rel="noopener noreferrer">
    <img src="web/static/icons/puzzle-transparent.png" alt="Logo Liga YGO Marabá - Enigma do Milênio" width="88" height="88">
  </a>
</p>

<h1 align="center">Liga YGO Marabá — Tournament Manager</h1>

<p align="center">
  <a href="https://ygo-tournament-manager.onrender.com"><img src="https://img.shields.io/badge/Demo%20ao%20Vivo-Render-brightgreen?logo=render&logoColor=white&style=flat-square" alt="Demo ao Vivo no Render"></a>
  <img src="https://img.shields.io/badge/Python-3.10%2B-blue?logo=python&logoColor=white&style=flat-square" alt="Python 3.10+">
  <img src="https://img.shields.io/badge/Database-MySQL%208.0%20%7C%20TiDB-00758F?logo=mysql&logoColor=white&style=flat-square" alt="MySQL 8.0 / TiDB">
  <img src="https://img.shields.io/badge/License-MIT-green?style=flat-square" alt="Licença MIT">
</p>

<p align="center">
  <img src="docs/images/demo.gif" alt="Demonstração do Liga YGO Marabá Tournament Manager" width="92%">
</p>

---

## Sobre o Projeto

Plataforma web para lojas e comunidades competitivas de Yu-Gi-Oh! TCG gerenciarem torneios, temporadas e classificações sem depender de planilhas manuais. Elimina erros de desempate, preserva o histórico entre temporadas e oferece consulta móvel em tempo real — disponível em produção no [Render](https://ygo-tournament-manager.onrender.com) (status da infraestrutura em [`/health`](https://ygo-tournament-manager.onrender.com/health)).

## Funcionalidades

- **Regras oficiais da Konami:** suporte a *Double Loss* (`0` pontos e `+1` derrota para ambos no tempo limite), pontuação por torneio `(Vitórias × 3) + 1` (presença) e critério de desempate determinístico por pontos, menor número de derrotas e ordem alfabética.
- **Ranking dinâmico e pódio:** classificação geral com pódio Top 3 e filtros por temporada ou intervalo de datas.
- **Perfil analítico e comparador Head-to-Head:** histórico completo, métricas e conquistas individuais, além de comparação frente a frente entre dois duelistas com torneios em comum.
- **Painel administrativo:** gestão de torneios, temporadas, duelistas e reconciliação de classificação.
- **Experiência mobile-first (PWA) e produtividade:** modo escuro padrão com alternância para modo claro, atalhos de teclado (`/` para buscar duelista, `Alt + T` para alternar tema) e exportação em CSV, link direto ou imagem PNG (2x).
- **API REST pública:** endpoints JSON e CSV em `/api/v1` para integração externa.

## Capturas de Tela

<table>
  <tr>
    <td width="50%"><img src="docs/images/hub-home.png" alt="Hub da Liga - Modo Escuro"></td>
    <td width="50%"><img src="docs/images/ranking-podio.png" alt="Ranking Unificado e Pódio Top 3"></td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/images/comparador-h2h.png" alt="Comparador Frente a Frente entre Duelistas"></td>
    <td width="50%"><img src="docs/images/perfil-duelista.png" alt="Perfil Individual do Duelista"></td>
  </tr>
</table>

<details>
<summary>Ver variações visuais (Modo Claro e Mobile)</summary>

<p align="center">
  <img src="docs/images/hub-home-modoclaro.png" alt="Hub da Liga - Modo Claro" width="52%">
  &nbsp;
  <img src="docs/images/ranking-mobile.png" alt="Ranking em Dispositivo Móvel" width="21%">
  &nbsp;
  <img src="docs/images/admin-mobile.png" alt="Menu Administrativo Mobile" width="21%">
</p>

</details>

## Arquitetura e Destaques Técnicos

### Stack

| Camada | Tecnologias |
|---|---|
| **Back-end** | Python 3.10+, Flask (Blueprints + Service Layer), Gunicorn |
| **Banco de Dados** | MySQL 8.0 / TiDB Cloud via `mysql-connector-python` (connection pool com TLS/SSL) |
| **Front-end** | Jinja2, Bootstrap 5, Vanilla JS (ES6+), CSS Custom Properties, Chart.js, `html2canvas`, Web Share API, PWA |
| **Qualidade & CI** | Pytest, pytest-cov, GitHub Actions (`py_compile` + testes + cobertura) |

### Decisões de Engenharia

- **Separação em Blueprints e Service Layer:** rotas públicas, administrativas e da API REST ficam isoladas em módulos independentes, delegando regras de negócio e validação à camada de serviços (mapa completo de rotas e padrões em [`docs/CONTEXT.md`](docs/CONTEXT.md)).
- **Consistência transacional e anti-drift:** operações de registro e exclusão de torneios revertem atomicamente os acumulados em `duelistas`; a rotina `POST /admin/reconciliar_ranking` sincroniza snapshots materializados com a tabela fonte `torneio_participantes`.
- **Consultas otimizadas (anti-N+1):** agregações por temporada usam subqueries em `torneio_participantes` e o cálculo de posições no histórico do duelista executa em consulta *batch* única (`WHERE torneio_id IN (...)`).
- **Defesa em profundidade:** CSRF com `hmac.compare_digest` (retornando `403 JSON` na API e bloqueando *Open Redirect* em `Referer`), autenticação administrativa *timing-safe*, allowlist opcional de IPs (`ADMIN_ALLOWED_IPS`), sanitização contra *CSV Formula Injection* e headers de segurança (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`).
- **Testes isolados de banco:** suíte Pytest cobre regras de domínio, rotas, API e controles de segurança sem depender de instância externa de MySQL/TiDB.

### API REST Pública (`/api/v1`)

| Método | Endpoint | Descrição |
|---|---|---|
| `GET` | `/api/v1/ranking` | Ranking filtrado (`temporada`, `data_inicio`, `data_fim`) com resumo e líderes em JSON |
| `GET` | `/api/v1/ranking.csv` | Exportação CSV UTF-8 do ranking com proteção contra *CSV Formula Injection* |
| `GET` | `/api/v1/duelistas/<nome>` | Perfil, métricas, conquistas e histórico do duelista (`404` se inexistente) |
| `GET` | `/api/v1/comparar` | Comparador Head-to-Head (`?duelista_a=...&duelista_b=...&temporada=...`) |
| `GET` | `/api/v1/torneios` | Lista de torneios cadastrados (filtro opcional `temporada`) |
| `GET` | `/api/v1/torneios/<id>` | Metadados e classificação completa do torneio (`404` se inexistente) |
| `GET` | `/api/v1/temporadas` | Temporada ativa e histórico de temporadas |
| `GET` | `/health` | Health check de conectividade com o banco (`200 ok` / `503 degraded`) |

## Como Executar

**Pré-requisitos:** Python 3.10+ e acesso a um banco MySQL 8.0 ou TiDB Cloud.

### 1. Instalar dependências

```bash
git clone https://github.com/Luan-Diniz02/ygo-tournament-manager.git
cd ygo-tournament-manager

python -m venv .venv
# Linux / macOS:
source .venv/bin/activate
# Windows (PowerShell):
.\.venv\Scripts\Activate.ps1

pip install -r requirements.txt
pip install -r requirements-dev.txt
```

### 2. Configurar variáveis de ambiente

```bash
cp .env.example .env
```

| Variável | Descrição | Obrigatória |
|---|---|:---:|
| `FLASK_SECRET_KEY` | Chave secreta para assinatura de sessão e tokens CSRF | Sim |
| `DB_HOST` / `DB_PORT` / `DB_NAME` | Endereço, porta (`3306`/`4000`) e schema MySQL/TiDB | Sim |
| `DB_USER` / `DB_PASSWORD` | Credenciais de acesso ao banco | Sim |
| `ADMIN_USERNAME` / `ADMIN_PASSWORD` | Credenciais do painel administrativo | Sim |
| `DB_SSL_DISABLED` | `0` para TLS/TiDB ou `1` para MySQL local sem SSL | Não |
| `AUTO_INIT_DB` | `1` para criar/migrar tabelas automaticamente no boot | Não |
| `ADMIN_ALLOWED_IPS` | IPs autorizados para área admin (separados por vírgula) | Não |
| `FLASK_DEBUG` | `1` apenas em desenvolvimento local (padrão: `0`) | Não |

### 3. Executar a aplicação

```bash
# Desenvolvimento (http://localhost:5000)
python -m web.app

# Produção (WSGI)
gunicorn web.app:app --bind 0.0.0.0:$PORT --workers 2 --threads 4 --timeout 120
```

### 4. Testes e geração de mídia

```bash
# Suíte de testes automatizados com cobertura
python -m pytest -v --cov=web --cov=core --cov-report=term-missing

# Regerar screenshots e GIF demonstrativo (Playwright + Pillow)
pip install playwright pillow
python scripts/capture_showcase.py
```

## Licença

Projeto independente e de código aberto para a comunidade de TCG, sem afiliação ou patrocínio da Konami Digital Entertainment Inc. Distribuído sob a licença **[MIT](LICENSE)**.
