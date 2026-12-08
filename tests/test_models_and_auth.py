from flask import Flask

from core.models import Duelistas, Torneio
from web.auth import ip_admin_permitido, obter_ip_cliente
from web.security import configure_security


def test_duelistas_calculo_pontos_e_adicao():
    d = Duelistas('Yugi', vitorias=3, derrotas=1, empates=0, participacao='2', ativo='1')
    assert d.pontos == 11  # (3*3) + 0 + 2
    assert d.participacao == 2
    assert 'Yugi' in str(d)

    d.adicionar_pontos(vitorias=2, derrotas=1, empates=0)
    assert d.vitorias == 5
    assert d.derrotas == 2
    assert d.participacao == 3
    assert d.pontos == 18  # (5*3) + 0 + 3


def test_torneio_adiciona_participantes_e_str():
    t = Torneio('Regional Marabá', rodadas=5, quant_duelistas=32, data='2026-08-10', temporada_id=1)
    t.adicionar_participantes(Duelistas('Kaiba', vitorias=4, derrotas=1))
    assert len(t.participantes) == 1
    assert 'Regional Marabá' in str(t)
    assert 'Kaiba' in str(t)


def test_obter_ip_cliente_prioriza_x_forwarded_for():
    app = Flask(__name__)
    with app.test_request_context('/', headers={'X-Forwarded-For': '203.0.113.10, 10.0.0.1'}):
        assert obter_ip_cliente() == '203.0.113.10'


def test_ip_admin_permitido_com_allowlist(monkeypatch):
    app = Flask(__name__)
    monkeypatch.setenv('ADMIN_ALLOWED_IPS', '198.51.100.5, 203.0.113.10')

    with app.test_request_context('/', headers={'X-Forwarded-For': '203.0.113.10'}):
        assert ip_admin_permitido() is True

    with app.test_request_context('/', headers={'X-Forwarded-For': '192.0.2.99'}):
        assert ip_admin_permitido() is False


def test_csrf_rejeita_referrer_externo_e_aplica_security_headers(monkeypatch):
    monkeypatch.setenv('FLASK_SECRET_KEY', 'segredo-teste-headers')
    app = Flask(__name__)
    configure_security(app)

    @app.route('/', endpoint='public.index')
    def home():
        return 'ok'

    @app.route('/mutacao', methods=['POST'])
    def mutacao():
        return 'ok'

    client = app.test_client()

    resp_get = client.get('/')
    assert resp_get.headers['X-Content-Type-Options'] == 'nosniff'
    assert resp_get.headers['X-Frame-Options'] == 'SAMEORIGIN'
    assert resp_get.headers['Referrer-Policy'] == 'strict-origin-when-cross-origin'

    # Referer externo não pode causar Open Redirect ao falhar CSRF
    resp_post = client.post(
        '/mutacao',
        headers={'Referer': 'https://evil.example/ataque'},
        follow_redirects=False,
    )
    assert resp_post.status_code == 302
    assert resp_post.headers['Location'].endswith('/')

    # Requisição JSON sem CSRF deve retornar 403 JSON
    resp_json = client.post('/mutacao', json={'x': 1})
    assert resp_json.status_code == 403
    assert resp_json.is_json
