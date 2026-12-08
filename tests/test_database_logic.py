import pytest

from core.database_conexao import Conexao


class _FakeCursor:
    def __init__(self, script):
        self.script = list(script)
        self.executed = []
        self._current_result = None

    def execute(self, sql, params=None):
        self.executed.append((sql.strip(), params))
        if self.script:
            action = self.script.pop(0)
            if isinstance(action, Exception):
                raise action
            self._current_result = action
        else:
            self._current_result = None

    def fetchone(self):
        return self._current_result

    def fetchall(self):
        return self._current_result if self._current_result is not None else []

    def close(self):
        return None


class _FakeConn:
    def __init__(self, cursor):
        self._cursor = cursor
        self.committed = 0
        self.rolled_back = 0
        self.closed = 0

    def cursor(self, dictionary=False):
        return self._cursor

    def commit(self):
        self.committed += 1

    def rollback(self):
        self.rolled_back += 1

    def close(self):
        self.closed += 1


def test_excluir_torneio_reverte_acumulados_dos_participantes(monkeypatch):
    participantes_afetados = [
        {'duelista_id': 1, 'vitorias': 3, 'derrotas': 1, 'empates': 0, 'pontos_obtidos': 10},
        {'duelista_id': 2, 'vitorias': 1, 'derrotas': 3, 'empates': 0, 'pontos_obtidos': 4},
    ]
    cursor = _FakeCursor([participantes_afetados, None, None, None])
    conn = _FakeConn(cursor)

    db = Conexao()
    monkeypatch.setattr(db, 'conectar_bd', lambda: conn)

    db.excluir_torneio(42)

    assert conn.committed == 1
    assert conn.rolled_back == 0
    assert conn.closed == 1
    assert len(cursor.executed) == 4
    assert 'SELECT duelista_id' in cursor.executed[0][0]
    assert 'DELETE FROM torneios WHERE id = %s' in cursor.executed[1][0]
    assert 'UPDATE duelistas' in cursor.executed[2][0]
    assert cursor.executed[2][1] == (3, 1, 0, 10, 1)
    assert cursor.executed[3][1] == (1, 3, 0, 4, 2)


def test_adicionar_participante_faz_rollback_em_erro_sem_commit_parcial(monkeypatch):
    cursor = _FakeCursor([
        None,  # SELECT duelista -> não existe
        None,  # INSERT duelista
        {'id': 7, 'nome': 'Yugi'},  # SELECT duelista recém-criado
        RuntimeError('falha simulada no insert de torneio_participantes'),
    ])
    conn = _FakeConn(cursor)

    db = Conexao()
    monkeypatch.setattr(db, 'conectar_bd', lambda: conn)

    with pytest.raises(RuntimeError, match='falha simulada'):
        db.adicionar_participante_torneio(1, 'Yugi', 3, 1, 0)

    assert conn.committed == 0
    assert conn.rolled_back == 1
    assert conn.closed == 1


def test_obter_estatisticas_duelista_sem_n_plus_1_e_elite_win_rate_exige_min_participacoes(monkeypatch):
    duelista_row = {
        'id': 10,
        'nome': 'Novato',
        'vitorias': 3,
        'derrotas': 0,
        'empates': 0,
        'participacao': 1,  # Apenas 1 participação -> NÃO elegível a Elite Win Rate
        'pontos': 10,
        'ativo': 1,
        'tops': 0,
        'campeonatos': 0,
    }
    historico_rows = [
        {
            'torneio_id': 101,
            'torneio_nome': 'Etapa 1',
            'torneio_data': None,
            'rodadas': 3,
            'vitorias': 3,
            'derrotas': 0,
            'empates': 0,
            'pontos_obtidos': 10,
            'topou_torneio': 0,
            'colocacao_top': None,
        }
    ]
    ranking_torneios_batch = [
        {'torneio_id': 101, 'nome': 'Novato'},
        {'torneio_id': 101, 'nome': 'Veterano'},
    ]
    liga_duelistas = [
        {'nome': 'Novato', 'pontos': 10, 'derrotas': 0, 'participacao': 1, 'vitorias': 3, 'empates': 0, 'tops': 0, 'campeonatos': 0},
        {'nome': 'Veterano', 'pontos': 20, 'derrotas': 0, 'participacao': 2, 'vitorias': 6, 'empates': 0, 'tops': 1, 'campeonatos': 1},
    ]

    cursor = _FakeCursor([duelista_row, historico_rows, ranking_torneios_batch, liga_duelistas])
    conn = _FakeConn(cursor)

    db = Conexao()
    monkeypatch.setattr(db, 'conectar_bd', lambda: conn)
    # Garante que o método N+1 antigo não é chamado
    monkeypatch.setattr(
        db,
        'listar_participantes_torneio',
        lambda _tid: (_ for _ in ()).throw(AssertionError('Não deve disparar N+1')),
    )

    dados = db.obter_estatisticas_duelista('Novato')

    assert dados is not None
    assert dados['historico'][0]['posicao_geral'] == 1
    assert dados['resumo']['win_rate_geral'] == 100.0
    rotulos = [c['rotulo'] for c in dados['conquistas']]
    assert 'Elite Win Rate' not in rotulos
