from types import SimpleNamespace

from web.services.admin_service import AdminService


class DuelistaFake:
    def __init__(self, nome, vitorias=0, derrotas=0, empates=0, participacao=1, ativo=1):
        self.nome = nome
        self.vitorias = vitorias
        self.derrotas = derrotas
        self.empates = empates
        self.participacao = participacao
        self.ativo = ativo

    @property
    def pontos(self):
        return (self.vitorias * 3) + self.empates + self.participacao


class ConexaoFakeAdmin:
    def __init__(self):
        self.torneio_cadastrado = None
        self.duelistas = [
            DuelistaFake('Yugi', 3, 0, 0, 1, 1),
            DuelistaFake('Kaiba', 2, 1, 0, 1, 0),
        ]
        self.atualizacao_args = None
        self.participacao_args = None

    def cadastrar_torneio(self, torneio):
        self.torneio_cadastrado = torneio
        return 42

    def carregar_duelistas(self, incluir_inativos=False):
        if incluir_inativos:
            return self.duelistas
        return [d for d in self.duelistas if d.ativo == 1]

    def atualizar_registro_duelista(self, *args):
        self.atualizacao_args = args

    def adicionar_participante_torneio(self, *args, **kwargs):
        self.participacao_args = (args, kwargs)

    def desativar_duelista(self, nome):
        return nome

    def reativar_duelista(self, nome):
        return nome

    def excluir_duelista_definitivo(self, nome):
        if nome == 'inexistente':
            return False, 'nao_encontrado'
        if nome == 'com_historico':
            return False, 3
        return True, 0

    def excluir_torneio(self, torneio_id):
        return torneio_id

    def get_torneio(self, torneio_id):
        if torneio_id == 999:
            return None
        return {'id': torneio_id, 'nome': 'Torneio Teste', 'rodadas': 4, 'quant_duelistas': 16}

    def listar_temporadas(self):
        return [{'id': 1, 'nome': 'Temporada 1', 'ativa': 1}]

    def obter_temporada_ativa(self):
        return {'id': 1, 'nome': 'Temporada 1', 'ativa': 1}

    def criar_temporada(self, nome, data_inicio, data_fim, ativa=False):
        self.temporada_criada = (nome, data_inicio, data_fim, ativa)
        return 10

    def atualizar_temporada(self, id, nome, data_inicio, data_fim, ativa=False):
        self.temporada_atualizada = (id, nome, data_inicio, data_fim, ativa)

    def definir_temporada_ativa(self, id):
        self.temporada_ativada = id

    def excluir_temporada(self, id):
        self.temporada_excluida = id

    def atualizar_torneio(self, id, nome, rodadas, quant_duelistas, data, temporada_id):
        self.torneio_atualizado = (id, nome, rodadas, quant_duelistas, data, temporada_id)


def ordenar_duelistas(duelistas):
    return sorted(duelistas, key=lambda d: (-d.pontos, d.derrotas, d.nome.casefold()))


def test_autenticar_admin_sucesso(monkeypatch):
    monkeypatch.setenv('ADMIN_USERNAME', 'admin')
    monkeypatch.setenv('ADMIN_PASSWORD', 'segredo')
    service = AdminService(ConexaoFakeAdmin(), ordenar_duelistas)

    ok, mensagem = service.autenticar_admin('admin', 'segredo')

    assert ok is True
    assert mensagem == ''


def test_autenticar_admin_sem_senha_configurada(monkeypatch):
    monkeypatch.setenv('ADMIN_PASSWORD', '')
    service = AdminService(ConexaoFakeAdmin(), ordenar_duelistas)

    ok, mensagem = service.autenticar_admin('admin', 'qualquer')

    assert ok is False
    assert 'ADMIN_PASSWORD' in mensagem


def test_cadastrar_torneio_com_dados_validos():
    conexao = ConexaoFakeAdmin()
    service = AdminService(conexao, ordenar_duelistas)

    ok, torneio_id, mensagem = service.cadastrar_torneio('Etapa 1', '4', '16', '2026-03-25')

    assert ok is True
    assert torneio_id == 42
    assert 'sucesso' in mensagem.lower()
    assert conexao.torneio_cadastrado.nome == 'Etapa 1'


def test_cadastrar_torneio_com_valor_invalido():
    service = AdminService(ConexaoFakeAdmin(), ordenar_duelistas)

    ok, torneio_id, mensagem = service.cadastrar_torneio('Etapa', 'x', '16', '2026-03-25')

    assert ok is False
    assert torneio_id is None
    assert 'inteiros' in mensagem


def test_buscar_duelistas_filtra_ativos_e_localiza_nome():
    service = AdminService(ConexaoFakeAdmin(), ordenar_duelistas)

    resultado = service.buscar_duelistas(status_filtro='ativos', nome_busca='yugi')

    assert len(resultado['duelistas']) == 1
    assert resultado['duelista_encontrado'] is not None
    assert resultado['duelista_encontrado'].nome == 'Yugi'
    assert resultado['posicao_encontrada'] == 1


def test_atualizar_duelista_valido_persiste():
    conexao = ConexaoFakeAdmin()
    service = AdminService(conexao, ordenar_duelistas)
    duelista = conexao.duelistas[0]

    ok, mensagem = service.atualizar_duelista(duelista, 'Yami Yugi', '5', '1', '0')

    assert ok is True
    assert 'sucesso' in mensagem.lower()
    assert duelista.nome == 'Yami Yugi'
    assert conexao.atualizacao_args is not None


def test_validar_payload_participacao_com_top_cut_invalido():
    service = AdminService(ConexaoFakeAdmin(), ordenar_duelistas)

    ok, payload, mensagem = service.validar_payload_participacao('Yugi', '3', '1', '0', True, '')

    assert ok is False
    assert payload is None
    assert 'Top Cut' in mensagem


def test_excluir_duelista_definitivo_retorna_mensagem_historico():
    service = AdminService(ConexaoFakeAdmin(), ordenar_duelistas)

    ok, mensagem = service.excluir_duelista_definitivo('com_historico')

    assert ok is False
    assert 'participacoes' in mensagem


def test_validar_payload_participacao_sem_empates_moderno():
    service = AdminService(ConexaoFakeAdmin(), ordenar_duelistas)

    # Modern YGO: empates_raw is not passed or None
    ok, payload, mensagem = service.validar_payload_participacao('Yugi', '3', '1')

    assert ok is True
    assert payload['vitorias'] == 3
    assert payload['derrotas'] == 1
    assert payload['empates'] == 0


def test_atualizar_duelista_sem_empates_moderno():
    conexao = ConexaoFakeAdmin()
    service = AdminService(conexao, ordenar_duelistas)
    duelista = conexao.duelistas[0]

    # Modern YGO: empates omitted or None
    ok, mensagem = service.atualizar_duelista(duelista, 'Yugi Muto', '4', '2')

    assert ok is True
    assert duelista.vitorias == 4
    assert duelista.derrotas == 2
    assert duelista.empates == 0


def test_obter_duelista_por_nome_inclui_inativos():
    service = AdminService(ConexaoFakeAdmin(), ordenar_duelistas)
    yugi = service.obter_duelista_por_nome('Yugi')
    assert yugi is not None
    assert yugi.nome == 'Yugi'

    kaiba = service.obter_duelista_por_nome('Kaiba')
    assert kaiba is not None
    assert kaiba.nome == 'Kaiba'
    assert kaiba.ativo == 0

    inexistente = service.obter_duelista_por_nome('Inexistente')
    assert inexistente is None


def test_cadastrar_torneio_rejeita_data_invalida():
    service = AdminService(ConexaoFakeAdmin(), ordenar_duelistas)

    ok, torneio_id, msg = service.cadastrar_torneio('Etapa 1', '4', '16', '25/03/2026')
    assert ok is False
    assert torneio_id is None
    assert 'AAAA-MM-DD' in msg


def test_crud_temporadas_e_validacao_intervalo_datas():
    conexao = ConexaoFakeAdmin()
    service = AdminService(conexao, ordenar_duelistas)

    ok_vazio, msg_vazio = service.criar_temporada('', '2026-01-01', '2026-06-30', True)
    assert ok_vazio is False
    assert 'obrigatório' in msg_vazio

    ok_inv, msg_inv = service.criar_temporada('T2', '2026-06-30', '2026-01-01', True)
    assert ok_inv is False
    assert 'anterior' in msg_inv

    ok_cria, _ = service.criar_temporada('T2', '2026-01-01', '2026-06-30', True)
    assert ok_cria is True
    assert conexao.temporada_criada == ('T2', '2026-01-01', '2026-06-30', True)

    ok_edit, _ = service.atualizar_temporada(1, 'T2 Edit', '2026-01-01', '2026-12-31', False)
    assert ok_edit is True
    assert conexao.temporada_atualizada[0] == 1

    ok_ativ, _ = service.definir_temporada_ativa(1)
    assert ok_ativ is True
    assert conexao.temporada_ativada == 1

    ok_exc, _ = service.excluir_temporada(1)
    assert ok_exc is True
    assert conexao.temporada_excluida == 1


def test_atualizar_torneio_e_obter_torneio():
    conexao = ConexaoFakeAdmin()
    service = AdminService(conexao, ordenar_duelistas)

    assert service.obter_torneio(1)['id'] == 1
    assert service.obter_torneio(999) is None

    ok_data_inv, msg = service.atualizar_torneio(1, 'Torneio', '4', '16', 'invalida', None)
    assert ok_data_inv is False
    assert 'AAAA-MM-DD' in msg

    ok_upd, _ = service.atualizar_torneio(1, 'Torneio Edit', '5', '32', '2026-08-20', '2')
    assert ok_upd is True
    assert conexao.torneio_atualizado == (1, 'Torneio Edit', 5, 32, '2026-08-20', 2)



