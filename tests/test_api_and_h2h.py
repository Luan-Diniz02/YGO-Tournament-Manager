import datetime
import importlib
import re

import pytest

from core.database_conexao import Conexao
from web.blueprints.api import _sanitizar_celula_csv
from web.services.admin_service import AdminService
from web.services.public_service import PublicService


def _extrair_csrf(html):
    match = re.search(r'name="_csrf_token"\s+value="([^"]+)"', html)
    assert match is not None
    return match.group(1)


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv('FLASK_SECRET_KEY', 'test-secret-api')
    monkeypatch.setenv('AUTO_INIT_DB', '0')
    monkeypatch.setenv('ADMIN_USERNAME', 'admin')
    monkeypatch.setenv('ADMIN_PASSWORD', 'senha-forte')

    default_resumo = {
        'temporada_ativa': None,
        'metricas': {'total_torneios': 0, 'total_duelistas': 0, 'total_partidas': 0},
        'lider': None,
        'ultimo_torneio': None,
    }
    monkeypatch.setattr(PublicService, 'obter_resumo_home', lambda self: default_resumo)

    import web.app as app_module

    app_module = importlib.reload(app_module)
    app = app_module.app
    app.config.update(TESTING=True)
    return app.test_client()


def test_sanitizar_celula_csv_previne_formula_injection():
    assert _sanitizar_celula_csv('=SUM(A1:A2)') == "'=SUM(A1:A2)"
    assert _sanitizar_celula_csv('+1+1') == "'+1+1"
    assert _sanitizar_celula_csv('-cmd') == "'-cmd"
    assert _sanitizar_celula_csv('@risk') == "'@risk"
    assert _sanitizar_celula_csv('Yugi Muto') == 'Yugi Muto'


def test_api_v1_ranking_json_e_csv(client, monkeypatch):
    mock_dashboard = {
        'resumo': {'total_duelistas': 2, 'total_partidas': 10},
        'lideres': {'maior_win_rate': None, 'mais_tops': None, 'mais_campeonatos': None},
        'duelistas': [
            {
                'posicao_ranking': 1,
                'nome': 'Yugi Muto',
                'pontos': 16,
                'vitorias': 5,
                'derrotas': 1,
                'partidas': 6,
                'win_rate': 83.33,
                'participacao': 1,
                'tops': 1,
                'campeonatos': 1,
                'taxa_conversao_top_titulo': 100.0,
            },
            {
                'posicao_ranking': 2,
                'nome': '=EvilFormula',
                'pontos': 7,
                'vitorias': 2,
                'derrotas': 2,
                'partidas': 4,
                'win_rate': 50.0,
                'participacao': 1,
                'tops': 0,
                'campeonatos': 0,
                'taxa_conversao_top_titulo': 0.0,
            },
        ],
    }
    monkeypatch.setattr(PublicService, 'carregar_dashboard', lambda self, *a, **kw: mock_dashboard)
    monkeypatch.setattr(PublicService, 'listar_temporadas', lambda self: [{'id': 1, 'nome': 'T1', 'ativa': 1}])
    monkeypatch.setattr(PublicService, 'obter_temporada_ativa', lambda self: {'id': 1, 'nome': 'T1', 'ativa': 1})

    resp = client.get('/api/v1/ranking?temporada=1')
    assert resp.status_code == 200
    body = resp.get_json()
    assert body['filtro']['temporada_nome'] == 'T1'
    assert len(body['ranking']) == 2
    assert body['ranking'][0]['nome'] == 'Yugi Muto'

    resp_bad_date = client.get('/api/v1/ranking?data_inicio=25/03/2026')
    assert resp_bad_date.status_code == 400

    resp_csv = client.get('/api/v1/ranking.csv?temporada=1')
    assert resp_csv.status_code == 200
    assert 'text/csv' in resp_csv.content_type
    csv_text = resp_csv.get_data(as_text=True)
    assert 'Yugi Muto' in csv_text
    assert "'=EvilFormula" in csv_text


def test_api_v1_duelista_torneios_e_temporadas(client, monkeypatch):
    monkeypatch.setattr(PublicService, 'listar_temporadas', lambda self: [{'id': 1, 'nome': 'T1', 'ativa': 1}])
    monkeypatch.setattr(PublicService, 'obter_temporada_ativa', lambda self: {'id': 1, 'nome': 'T1', 'ativa': 1})

    def _mock_duelista(self, nome, *a, **kw):
        if nome == 'Fantasma':
            return None
        return {
            'duelista': {'nome': nome, 'pontos': 10, 'vitorias': 3, 'derrotas': 1, 'participacao': 1},
            'resumo': {'win_rate_geral': 75.0, 'tops': 1, 'campeonatos': 0, 'taxa_conversao_top_titulo': 0.0},
            'historico': [{'torneio_id': 1, 'torneio_data': datetime.date(2026, 5, 10)}],
            'conquistas': [],
        }

    monkeypatch.setattr(PublicService, 'carregar_dashboard_duelista', _mock_duelista)
    monkeypatch.setattr(
        PublicService,
        'listar_torneios',
        lambda self, temporada_id=None: [{'id': 1, 'nome': 'Etapa 1', 'data': datetime.date(2026, 5, 10)}],
    )
    monkeypatch.setattr(
        PublicService,
        'carregar_painel_torneio',
        lambda self, tid: None if tid == 999 else {'torneio': {'id': tid, 'nome': 'Etapa 1'}, 'participantes': []},
    )

    assert client.get('/api/v1/duelistas/Yugi').status_code == 200
    assert client.get('/api/v1/duelistas/Fantasma').status_code == 404
    assert client.get('/api/v1/torneios').status_code == 200
    assert client.get('/api/v1/torneios?temporada=abc').status_code == 400
    assert client.get('/api/v1/torneios/1').status_code == 200
    assert client.get('/api/v1/torneios/999').status_code == 404

    resp_temp = client.get('/api/v1/temporadas')
    assert resp_temp.status_code == 200
    assert resp_temp.get_json()['total'] == 1


def test_comparador_h2h_html_e_api(client, monkeypatch):
    perfis = {
        'yugi': {
            'duelista': {'nome': 'Yugi', 'pontos': 25, 'vitorias': 8, 'derrotas': 2, 'participacao': 2},
            'resumo': {'win_rate_geral': 80.0, 'tops': 2, 'campeonatos': 1, 'taxa_conversao_top_titulo': 50.0},
            'historico': [
                {
                    'torneio_id': 10,
                    'torneio_nome': 'Etapa 1',
                    'torneio_data': datetime.date(2026, 6, 1),
                    'vitorias': 4,
                    'derrotas': 0,
                    'pontos_obtidos': 13,
                    'posicao_geral': 1,
                    'topou_torneio': 1,
                }
            ],
            'conquistas': [],
        },
        'kaiba': {
            'duelista': {'nome': 'Kaiba', 'pontos': 19, 'vitorias': 6, 'derrotas': 4, 'participacao': 2},
            'resumo': {'win_rate_geral': 60.0, 'tops': 1, 'campeonatos': 0, 'taxa_conversao_top_titulo': 0.0},
            'historico': [
                {
                    'torneio_id': 10,
                    'torneio_nome': 'Etapa 1',
                    'torneio_data': datetime.date(2026, 6, 1),
                    'vitorias': 3,
                    'derrotas': 1,
                    'pontos_obtidos': 10,
                    'posicao_geral': 2,
                    'topou_torneio': 1,
                }
            ],
            'conquistas': [],
        },
    }

    monkeypatch.setattr(PublicService, 'listar_temporadas', lambda self: [])
    monkeypatch.setattr(PublicService, 'obter_temporada_ativa', lambda self: None)
    monkeypatch.setattr(PublicService, 'listar_nomes_duelistas_ativos', lambda self: ['Kaiba', 'Yugi'])
    monkeypatch.setattr(
        PublicService,
        'carregar_dashboard_duelista',
        lambda self, nome, *a, **kw: perfis.get(nome.casefold()),
    )

    resp_api = client.get('/api/v1/comparar?duelista_a=Yugi&duelista_b=Kaiba')
    assert resp_api.status_code == 200
    data = resp_api.get_json()
    assert data['deltas']['pontos'] == 6
    assert data['confronto_torneios']['total_comuns'] == 1
    assert data['confronto_torneios']['vantagem_a'] == 1
    assert data['confronto_torneios']['vantagem_b'] == 0

    assert client.get('/api/v1/comparar?duelista_a=Yugi&duelista_b=Yugi').status_code == 400
    assert client.get('/api/v1/comparar?duelista_a=Yugi&duelista_b=Inexistente').status_code == 404

    resp_html = client.get('/comparar?duelista_a=Yugi&duelista_b=Kaiba')
    assert resp_html.status_code == 200
    html = resp_html.get_data(as_text=True)
    assert 'Comparador Frente a Frente' in html
    assert 'Etapa 1' in html


def test_recalcular_snapshots_duelistas_e_rota_admin(client, monkeypatch):
    class _Cursor:
        def __init__(self):
            self.rowcount = 12
            self.sql = None

        def execute(self, sql):
            self.sql = sql

    class _Conn:
        def __init__(self):
            self.cur = _Cursor()
            self.committed = 0

        def cursor(self):
            return self.cur

        def commit(self):
            self.committed += 1

        def rollback(self):
            pass

        def close(self):
            pass

    conn = _Conn()
    db = Conexao()
    monkeypatch.setattr(db, 'conectar_bd', lambda: conn)
    afetados = db.recalcular_snapshots_duelistas()
    assert afetados == 12
    assert conn.committed == 1
    assert 'UPDATE duelistas d' in conn.cur.sql

    # Testa rota protegida POST /admin/reconciliar_ranking
    login_page = client.get('/admin/login')
    csrf = _extrair_csrf(login_page.get_data(as_text=True))
    client.post('/admin/login', data={'_csrf_token': csrf, 'username': 'admin', 'password': 'senha-forte'})

    monkeypatch.setattr(
        AdminService,
        'recalcular_snapshots_duelistas',
        lambda self: (True, 'Ranking reconciliado com sucesso (12 registro(s) atualizado(s)).'),
    )
    home_csrf = _extrair_csrf(client.get('/').get_data(as_text=True))
    resp = client.post('/admin/reconciliar_ranking', data={'_csrf_token': home_csrf}, follow_redirects=False)
    assert resp.status_code == 302
    assert resp.headers['Location'].endswith('/buscar_duelista')
