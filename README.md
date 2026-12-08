<p align="center">
  <a href="https://ygo-tournament-manager.onrender.com" target="_blank" rel="noopener noreferrer">
    <img src="web/static/icons/puzzle-transparent.png" alt="Logo Liga YGO Marabá - Enigma do Milênio" width="96" height="96">
  </a>
</p>

<h1 align="center">Liga YGO Marabá — Tournament Manager</h1>

<p align="center">
  <strong>Plataforma web determinística para gestão de torneios competitivos de Yu-Gi-Oh! TCG, com ranking dinâmico por temporada, comparador Head-to-Head, API REST v1, exportação CSV/PNG e design mobile-first.</strong>
</p>

<p align="center">
  <a href="https://ygo-tournament-manager.onrender.com"><img src="https://img.shields.io/badge/Render-Production%20Live-brightgreen?logo=render&logoColor=white&style=flat-square" alt="Render Production"></a>
  <img src="https://img.shields.io/badge/Python-3.10%2B-blue?logo=python&logoColor=white&style=flat-square" alt="Python 3.10+">
  <img src="https://img.shields.io/badge/Flask-3.0-000000?logo=flask&logoColor=white&style=flat-square" alt="Flask">
  <img src="https://img.shields.io/badge/Database-MySQL%208.0%20%7C%20TiDB-00758F?logo=mysql&logoColor=white&style=flat-square" alt="MySQL / TiDB">
  <img src="https://img.shields.io/badge/Tests-70%20Passed%20(Pytest)-yellowgreen?logo=pytest&logoColor=white&style=flat-square" alt="Pytest">
  <img src="https://img.shields.io/badge/API-REST%20v1%20%2B%20CSV-orange?style=flat-square" alt="REST API v1">
  <img src="https://img.shields.io/badge/License-MIT-green?style=flat-square" alt="MIT License">
</p>

<p align="center">
  <a href="https://ygo-tournament-manager.onrender.com">
    <img src="https://img.shields.io/badge/ACESSE%20A%20DEMO%20AO%20VIVO-ONLINE%20NO%20RENDER-blue?style=for-the-badge&logo=googlechrome&logoColor=white" alt="Demo ao Vivo">
  </a>
</p>

<p align="center">
  <sub>Monitoramento de infraestrutura: <a href="https://ygo-tournament-manager.onrender.com/health"><code>/health</code></a> (Health Check JSON &mdash; HTTP 200 / 503)</sub>
</p>

---

## 🎯 Problema Resolvido & Decisões de Engenharia

Lojas e comunidades locais de TCG costumam gerenciar torneios com planilhas manuais sujeitas a erros de desempate, perda de histórico entre temporadas e ausência de consulta móvel. O **Liga YGO Marabá — Tournament Manager** resolve isso com:

- **Regras oficiais da Konami (Double Loss):** partidas sem resolução no tempo limite resultam em *Double Loss* (`0` pontos e `+1` derrota para ambos). Pontuação por torneio: `(Vitórias × 3) + 1 (presença)`; desempate determinístico: `(-pontos, derrotas, nome.casefold())`.
- **Consistência transacional & Anti-Drift:** o registro de participantes, a exclusão de torneios (com reversão atômica dos acumulados em `duelistas`) e a rotina administrativa de **Reconciliação de Snapshots** (`POST /admin/reconciliar_ranking`) mantêm a visão materializada sincronizada com a tabela fonte `torneio_participantes`.
- **Consultas otimizadas (Anti-N+1):** agregações de ranking filtradas por temporada via subquery em `torneio_participantes` e cálculo de posições no histórico de duelistas em consulta *batch* única (`WHERE torneio_id IN (...)`).
- **Defesa em profundidade:** proteção CSRF com `hmac.compare_digest` (retornando `403 JSON` em chamadas API e bloqueando *Open Redirect* em `Referer`), autenticação administrativa com comparação *timing-safe*, allowlist opcional de IPs (`ADMIN_ALLOWED_IPS`), sanitização contra *CSV Formula Injection* e headers HTTP de segurança (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`).

---

## 🎬 Demonstração Visual

### Fluxo Principal (Hub → Alternância de Tema → Ranking & Pódio → Comparador H2H → Perfil)

<p align="center">
  <img src="docs/images/demo.gif" alt="Demonstração interativa do Liga YGO Marabá Tournament Manager" width="94%">
</p>

### Hub da Liga (Modo Escuro Padrão vs Modo Claro)

<p align="center">
  <img src="docs/images/hub-home.png" alt="Hub da Liga - Modo Escuro Padrão" width="48%">
  &nbsp;
  <img src="docs/images/hub-home-modoclaro.png" alt="Hub da Liga - Modo Claro" width="48%">
</p>

### Ranking & Pódio Top 3 + Comparador Frente a Frente (Head-to-Head)

<p align="center">
  <img src="docs/images/ranking-podio.png" alt="Ranking Unificado e Pódio Top 3" width="48%">
  &nbsp;
  <img src="docs/images/comparador-h2h.png" alt="Comparador Frente a Frente entre Duelistas" width="48%">
</p>

### Perfil Analítico do Duelista & Experiência Mobile-First

<p align="center">
  <img src="docs/images/perfil-duelista.png" alt="Perfil Individual do Duelista" width="54%">
  &nbsp;
  <img src="docs/images/ranking-mobile.png" alt="Ranking em Dispositivo Móvel" width="21%">
  &nbsp;
  <img src="docs/images/admin-mobile.png" alt="Menu Administrativo Mobile" width="21%">
</p>

> As capturas principais e o GIF acima são gerados de forma determinística pelo script [`scripts/capture_showcase.py`](scripts/capture_showcase.py) usando Playwright + Pillow.

---

## 🏛️ Arquitetura & Stack

```text
ygo-tournament-manager/
├── core/
│   ├── database_conexao.py     # Pool MySQL (mysql-connector-python), queries agregadas e reconciliação
│   └── models.py               # Entidades de domínio (Duelistas, Torneio)
├── web/
│   ├── app.py                  # Bootstrap Flask, handlers 404/500 e registro de rotas
│   ├── routes.py               # Registro modular dos blueprints (public, admin, api)
│   ├── auth.py                 # Guard @admin_required e IP allowlist (X-Forwarded-For)
│   ├── security.py             # CSRF timing-safe, anti-open redirect e security headers
│   ├── blueprints/
│   │   ├── public.py           # Rotas HTML públicas (Hub, Ranking, Perfil, Comparador, Torneios)
│   │   ├── admin.py            # Rotas protegidas (Torneios, Temporadas, Duelistas, Reconciliação)
│   │   └── api.py              # API REST pública /api/v1/* e exportação CSV segura
│   ├── services/
│   │   ├── public_service.py   # Orquestração analítica, resumo da home e comparador H2H
│   │   └── admin_service.py    # Validação de entradas/datas, autenticação e mutações
│   ├── templates/              # Templates Jinja2 (desktop + mobile-first + PWA)
│   └── static/                 # Design System CSS (Dark padrão/Light), JS, ícones e Service Worker
├── docs/
│   ├── CONTEXT.md              # Mapa completo de rotas, regras de negócio e padrões de UI
│   └── images/                 # GIF demonstrativo e capturas de tela
├── scripts/
│   ├── capture_showcase.py     # Automação Playwright + Pillow para gerar GIF e screenshots
│   ├── run.bat / run.ps1       # Inicialização rápida no Windows
├── tests/                      # Suíte Pytest isolada de banco (unitários, integração, API e segurança)
├── schema.sql                  # DDL declarativo MySQL 8.0 / TiDB Cloud
├── .github/workflows/ci.yml    # CI com py_compile + pytest + cobertura
├── render.yaml / Procfile      # Deploy contínuo no Render com Gunicorn
└── LICENSE                     # Licença MIT
```

| Camada | Tecnologias |
|---|---|
| **Back-end** | Python 3.10+, Flask 3.0, Gunicorn, Blueprints & Service Layer |
| **Banco de Dados** | MySQL 8.0 / TiDB Cloud via `mysql-connector-python` (`MySQLConnectionPool`, TLS/SSL) |
| **Front-end** | Jinja2, Bootstrap 5, Vanilla JS (ES6+), CSS Custom Properties (Dark padrão / Light), Chart.js, `html2canvas`, Web Share API, PWA |
| **Qualidade & CI** | Pytest, pytest-cov, GitHub Actions |

---

## 🔌 API REST Pública (`/api/v1`)

| Método | Endpoint | Descrição |
|---|---|---|
| `GET` | `/api/v1/ranking` | Ranking filtrado (`temporada`, `data_inicio`, `data_fim`) com resumo e líderes em JSON |
| `GET` | `/api/v1/ranking.csv` | Exportação CSV UTF-8 do ranking filtrado com proteção contra *CSV Formula Injection* |
| `GET` | `/api/v1/duelistas/<nome>` | Perfil completo, métricas, conquistas e histórico do duelista (`404` se inexistente) |
| `GET` | `/api/v1/comparar` | Comparador Head-to-Head (`?duelista_a=...&duelista_b=...&temporada=...`) com deltas e torneios em comum |
| `GET` | `/api/v1/torneios` | Lista de torneios cadastrados (filtro opcional `temporada`) |
| `GET` | `/api/v1/torneios/<id>` | Metadados e classificação completa do torneio (`404` se inexistente) |
| `GET` | `/api/v1/temporadas` | Temporada ativa e histórico de temporadas |
| `GET` | `/health` | Health check de conectividade com o banco (`200 ok` / `503 degraded`) |

---

## ⌨️ Produtividade & Atalhos de UI

- **Modo Escuro Padrão** com alternador Claro/Escuro persistido em `localStorage` (`ygo-theme`).
- **`/`**: foca instantaneamente o campo de busca de duelista no Ranking ou painel administrativo.
- **`Alt + T`**: alterna entre Modo Escuro e Modo Claro com notificação via toast.
- **Exportação rápida**: botões de **CSV**, **Copiar Link** e **Compartilhar Imagem (PNG 2x)** no Ranking e no Perfil.

---

## 🚀 Instalação, Execução e Testes

### 1. Clonar e configurar o ambiente virtual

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

Principais variáveis no `.env`:

| Variável | Descrição | Obrigatória |
|---|---|:---:|
| `FLASK_SECRET_KEY` | Chave secreta para assinatura de sessão e tokens CSRF | Sim |
| `DB_HOST` / `DB_PORT` / `DB_NAME` | Endereço, porta (`3306`/`4000`) e schema MySQL/TiDB | Sim |
| `DB_USER` / `DB_PASSWORD` | Credenciais de acesso ao banco | Sim |
| `DB_SSL_DISABLED` | `0` para conexões TLS/TiDB ou `1` para MySQL local sem SSL | Não |
| `AUTO_INIT_DB` | `1` para criar/migrar tabelas automaticamente no boot | Não |
| `ADMIN_USERNAME` / `ADMIN_PASSWORD` | Credenciais do painel administrativo | Sim |
| `ADMIN_ALLOWED_IPS` | Lista de IPs autorizados (separados por vírgula) para área admin | Não |
| `FLASK_DEBUG` | `1` apenas em desenvolvimento local (padrão: `0`) | Não |

### 3. Executar a aplicação

```bash
# Modo desenvolvimento
python -m web.app

# Produção (WSGI)
gunicorn web.app:app --bind 0.0.0.0:$PORT --workers 2 --threads 4 --timeout 120
```

Acesse em `http://localhost:5000`.

### 4. Executar a suíte de testes automatizados

Os testes são totalmente isolados de banco de dados externo:

```bash
python -m pytest -v --cov=web --cov=core --cov-report=term-missing
```

### 5. Regerar as capturas de tela e o GIF demonstrativo

```bash
pip install playwright pillow
python scripts/capture_showcase.py
```

---

## ⚖️ Aviso Legal & Licença

Este é um projeto independente e de código aberto para a comunidade de jogadores de TCG, sem afiliação ou patrocínio da Konami Digital Entertainment Inc.

Distribuído sob a licença **[MIT](LICENSE)**.
