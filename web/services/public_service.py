import logging

logger = logging.getLogger(__name__)


class PublicService:
    def __init__(self, conexao, ordenar_duelistas_para_rank):
        self.conexao = conexao
        self.ordenar_duelistas_para_rank = ordenar_duelistas_para_rank

    def health_status(self):
        conexao_bd = None
        cursor = None
        try:
            conexao_bd = self.conexao.conectar_bd()
            cursor = conexao_bd.cursor()
            cursor.execute('SELECT 1')
            cursor.fetchone()
            return {'status': 'ok', 'database': 'up'}, 200
        except Exception:
            logger.exception('Falha na verificação de saúde do banco de dados')
            return {'status': 'degraded', 'database': 'down'}, 503
        finally:
            if cursor:
                cursor.close()
            if conexao_bd:
                conexao_bd.close()

    def dashboard_default(self):
        return {
            'resumo': {
                'total_duelistas': 0,
                'total_partidas': 0,
                'total_vitorias': 0,
                'total_derrotas': 0,
                'total_empates': 0,
                'total_tops': 0,
                'total_campeonatos': 0,
                'win_rate_geral': 0.0,
                'taxa_conversao_top_titulo_geral': 0.0,
            },
            'lideres': {
                'maior_win_rate': None,
                'mais_tops': None,
                'mais_campeonatos': None,
            },
            'duelistas': [],
        }

    def carregar_dashboard(self, temporada_id=None, data_inicio=None, data_fim=None):
        return self.conexao.obter_estatisticas_dashboard(
            temporada_id=temporada_id, data_inicio=data_inicio, data_fim=data_fim
        )

    def carregar_dashboard_duelista(self, nome, temporada_id=None, data_inicio=None, data_fim=None):
        return self.conexao.obter_estatisticas_duelista(
            nome, temporada_id=temporada_id, data_inicio=data_inicio, data_fim=data_fim
        )

    def listar_temporadas(self):
        return self.conexao.listar_temporadas()
        
    def obter_temporada_ativa(self):
        return self.conexao.obter_temporada_ativa()

    def listar_torneios(self, temporada_id=None):
        return self.conexao.listar_torneios(temporada_id=temporada_id)

    def carregar_painel_torneio(self, torneio_id):
        torneio = self.conexao.get_torneio(torneio_id)
        if not torneio:
            return None

        return {
            'torneio': torneio,
            'participantes': self.conexao.listar_participantes_torneio(torneio_id),
            'todos_duelistas': self.conexao.carregar_duelistas(),
        }

    def obter_resumo_home(self):
        temp_ativa = self.obter_temporada_ativa()
        temporada_id = temp_ativa['id'] if temp_ativa else None

        try:
            dashboard = self.carregar_dashboard(temporada_id=temporada_id)
        except Exception:
            dashboard = self.dashboard_default()

        resumo = dashboard.get('resumo', {})
        duelistas = dashboard.get('duelistas', [])
        lider = duelistas[0] if duelistas else None

        torneios = self.listar_torneios(temporada_id=temporada_id) if temporada_id else self.listar_torneios()
        total_torneios = len(torneios) if torneios else 0

        ultimo_torneio = None
        if torneios:
            t = torneios[0]
            campeao = None
            try:
                participantes = self.conexao.listar_participantes_torneio(t['id'])
                if participantes:
                    campeao = participantes[0]
            except Exception:
                campeao = None

            ultimo_torneio = {
                'id': t['id'],
                'nome': t['nome'],
                'data': t.get('data'),
                'qtd_participantes': t.get('qtd_participantes', 0),
                'campeao_nome': campeao['nome'] if campeao else None,
                'campeao_vitorias': campeao['vitorias'] if campeao else None,
                'campeao_derrotas': campeao['derrotas'] if campeao else None,
            }

        return {
            'temporada_ativa': temp_ativa,
            'metricas': {
                'total_torneios': total_torneios,
                'total_duelistas': resumo.get('total_duelistas', 0),
                'total_partidas': resumo.get('total_partidas', 0),
            },
            'lider': lider,
            'ultimo_torneio': ultimo_torneio,
        }

    def listar_nomes_duelistas_ativos(self):
        duelistas = self.conexao.carregar_duelistas(incluir_inativos=False) or []
        return sorted((d.nome for d in duelistas), key=lambda nome: nome.casefold())

    def comparar_duelistas(self, nome_a, nome_b, temporada_id=None, data_inicio=None, data_fim=None):
        """Compara dois duelistas lado a lado (métricas agregadas, deltas e torneios em comum)."""
        if not nome_a or not nome_b:
            return None, 'Selecione dois duelistas para comparar.'
        if nome_a.strip().casefold() == nome_b.strip().casefold():
            return None, 'Selecione dois duelistas diferentes para comparar.'

        dados_a = self.carregar_dashboard_duelista(
            nome_a.strip(), temporada_id=temporada_id, data_inicio=data_inicio, data_fim=data_fim
        )
        if not dados_a:
            return None, f'Duelista "{nome_a}" não encontrado.'

        dados_b = self.carregar_dashboard_duelista(
            nome_b.strip(), temporada_id=temporada_id, data_inicio=data_inicio, data_fim=data_fim
        )
        if not dados_b:
            return None, f'Duelista "{nome_b}" não encontrado.'

        hist_a = {int(ev['torneio_id']): ev for ev in dados_a.get('historico', [])}
        hist_b = {int(ev['torneio_id']): ev for ev in dados_b.get('historico', [])}
        ids_comuns = set(hist_a.keys()) & set(hist_b.keys())

        torneios_comuns = []
        melhor_colocacao_a = 0
        melhor_colocacao_b = 0
        empates_colocacao = 0

        for tid in ids_comuns:
            ev_a = hist_a[tid]
            ev_b = hist_b[tid]
            pos_a = ev_a.get('posicao_geral')
            pos_b = ev_b.get('posicao_geral')

            vencedor = 'empate'
            if pos_a is not None and pos_b is not None:
                if pos_a < pos_b:
                    vencedor = 'a'
                    melhor_colocacao_a += 1
                elif pos_b < pos_a:
                    vencedor = 'b'
                    melhor_colocacao_b += 1
                else:
                    empates_colocacao += 1
            else:
                pts_a = int(ev_a.get('pontos_obtidos', 0))
                pts_b = int(ev_b.get('pontos_obtidos', 0))
                if pts_a > pts_b:
                    vencedor = 'a'
                    melhor_colocacao_a += 1
                elif pts_b > pts_a:
                    vencedor = 'b'
                    melhor_colocacao_b += 1
                else:
                    empates_colocacao += 1

            torneios_comuns.append({
                'torneio_id': tid,
                'torneio_nome': ev_a.get('torneio_nome'),
                'torneio_data': ev_a.get('torneio_data'),
                'a': {
                    'posicao_geral': pos_a,
                    'vitorias': int(ev_a.get('vitorias', 0)),
                    'derrotas': int(ev_a.get('derrotas', 0)),
                    'pontos_obtidos': int(ev_a.get('pontos_obtidos', 0)),
                    'topou_torneio': bool(ev_a.get('topou_torneio')),
                },
                'b': {
                    'posicao_geral': pos_b,
                    'vitorias': int(ev_b.get('vitorias', 0)),
                    'derrotas': int(ev_b.get('derrotas', 0)),
                    'pontos_obtidos': int(ev_b.get('pontos_obtidos', 0)),
                    'topou_torneio': bool(ev_b.get('topou_torneio')),
                },
                'vencedor': vencedor,
            })

        torneios_comuns.sort(
            key=lambda item: (str(item.get('torneio_data') or ''), int(item['torneio_id'])),
            reverse=True,
        )

        da = dados_a['duelista']
        db = dados_b['duelista']
        ra = dados_a['resumo']
        rb = dados_b['resumo']

        deltas = {
            'pontos': int(da['pontos']) - int(db['pontos']),
            'vitorias': int(da['vitorias']) - int(db['vitorias']),
            'derrotas': int(da['derrotas']) - int(db['derrotas']),
            'participacao': int(da['participacao']) - int(db['participacao']),
            'win_rate_geral': round(float(ra['win_rate_geral']) - float(rb['win_rate_geral']), 2),
            'tops': int(ra['tops']) - int(rb['tops']),
            'campeonatos': int(ra['campeonatos']) - int(rb['campeonatos']),
            'taxa_conversao_top_titulo': round(
                float(ra['taxa_conversao_top_titulo']) - float(rb['taxa_conversao_top_titulo']), 2
            ),
        }

        return {
            'duelista_a': dados_a,
            'duelista_b': dados_b,
            'deltas': deltas,
            'confronto_torneios': {
                'total_comuns': len(torneios_comuns),
                'vantagem_a': melhor_colocacao_a,
                'vantagem_b': melhor_colocacao_b,
                'empates': empates_colocacao,
                'eventos': torneios_comuns,
            },
        }, ''
