import csv
import datetime
import io
import logging
from decimal import Decimal

from flask import Blueprint, Response, jsonify, request

from web.blueprints.public import _extrair_filtros_temporada
from web.services.public_service import PublicService

logger = logging.getLogger(__name__)

_CSV_FORMULA_PREFIXES = ('=', '+', '-', '@', '\t', '\r')


def _serializar_json(obj):
    if isinstance(obj, (datetime.date, datetime.datetime)):
        return obj.isoformat()
    if isinstance(obj, Decimal):
        return float(obj)
    if isinstance(obj, dict):
        return {k: _serializar_json(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_serializar_json(item) for item in obj]
    return obj


def _sanitizar_celula_csv(valor):
    texto = '' if valor is None else str(valor)
    if texto and texto[0] in _CSV_FORMULA_PREFIXES:
        return f"'{texto}"
    return texto


def _validar_filtro_data(valor):
    if not valor:
        return True
    try:
        datetime.date.fromisoformat(str(valor).strip())
        return True
    except ValueError:
        return False


def create_api_blueprint(conexao, ordenar_duelistas_para_rank):
    api_bp = Blueprint('api', __name__, url_prefix='/api/v1')
    public_service = PublicService(conexao, ordenar_duelistas_para_rank)

    @api_bp.route('/ranking', methods=['GET'])
    def api_ranking():
        data_inicio_raw = request.args.get('data_inicio', '').strip()
        data_fim_raw = request.args.get('data_fim', '').strip()
        if not _validar_filtro_data(data_inicio_raw) or not _validar_filtro_data(data_fim_raw):
            return jsonify({'error': 'Parâmetros de data inválidos. Use o formato AAAA-MM-DD.'}), 400

        temporadas = public_service.listar_temporadas()
        temp_ativa = public_service.obter_temporada_ativa()
        temporada_id, data_inicio, data_fim, nome_temporada = _extrair_filtros_temporada(
            request.args, temp_ativa, temporadas
        )

        try:
            dados = public_service.carregar_dashboard(
                temporada_id,
                data_inicio or None,
                data_fim or None,
            )
        except Exception:
            logger.exception('Erro ao consultar /api/v1/ranking')
            return jsonify({'error': 'Não foi possível carregar o ranking agora.'}), 503

        payload = _serializar_json({
            'filtro': {
                'temporada_id': temporada_id,
                'temporada_nome': nome_temporada,
                'data_inicio': data_inicio or None,
                'data_fim': data_fim or None,
            },
            'resumo': dados.get('resumo', {}),
            'lideres': dados.get('lideres', {}),
            'ranking': dados.get('duelistas', []),
        })
        resp = jsonify(payload)
        resp.headers['Cache-Control'] = 'public, max-age=30'
        return resp, 200

    @api_bp.route('/ranking.csv', methods=['GET'])
    def api_ranking_csv():
        data_inicio_raw = request.args.get('data_inicio', '').strip()
        data_fim_raw = request.args.get('data_fim', '').strip()
        if not _validar_filtro_data(data_inicio_raw) or not _validar_filtro_data(data_fim_raw):
            return jsonify({'error': 'Parâmetros de data inválidos. Use o formato AAAA-MM-DD.'}), 400

        temporadas = public_service.listar_temporadas()
        temp_ativa = public_service.obter_temporada_ativa()
        temporada_id, data_inicio, data_fim, _ = _extrair_filtros_temporada(
            request.args, temp_ativa, temporadas
        )

        try:
            dados = public_service.carregar_dashboard(
                temporada_id,
                data_inicio or None,
                data_fim or None,
            )
        except Exception:
            logger.exception('Erro ao exportar /api/v1/ranking.csv')
            return jsonify({'error': 'Não foi possível exportar o ranking agora.'}), 503

        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow([
            'Posicao', 'Duelista', 'Pontos', 'Vitorias', 'Derrotas',
            'Partidas', 'WinRate(%)', 'Participacoes', 'TopCuts', 'Titulos', 'ConversaoTop(%)'
        ])
        for d in dados.get('duelistas', []):
            writer.writerow([
                _sanitizar_celula_csv(d.get('posicao_ranking')),
                _sanitizar_celula_csv(d.get('nome')),
                _sanitizar_celula_csv(d.get('pontos')),
                _sanitizar_celula_csv(d.get('vitorias')),
                _sanitizar_celula_csv(d.get('derrotas')),
                _sanitizar_celula_csv(d.get('partidas')),
                _sanitizar_celula_csv(d.get('win_rate')),
                _sanitizar_celula_csv(d.get('participacao')),
                _sanitizar_celula_csv(d.get('tops')),
                _sanitizar_celula_csv(d.get('campeonatos')),
                _sanitizar_celula_csv(d.get('taxa_conversao_top_titulo') if d.get('tops', 0) else ''),
            ])

        csv_bytes = '\ufeff' + output.getvalue()
        return Response(
            csv_bytes,
            status=200,
            mimetype='text/csv; charset=utf-8',
            headers={'Content-Disposition': 'attachment; filename="ranking-ygo-maraba.csv"'},
        )

    @api_bp.route('/duelistas/<path:nome>', methods=['GET'])
    def api_duelista(nome):
        temporadas = public_service.listar_temporadas()
        temp_ativa = public_service.obter_temporada_ativa()
        temporada_id, data_inicio, data_fim, nome_temporada = _extrair_filtros_temporada(
            request.args, temp_ativa, temporadas
        )

        try:
            dados = public_service.carregar_dashboard_duelista(
                nome, temporada_id, data_inicio or None, data_fim or None
            )
        except Exception:
            logger.exception('Erro ao consultar /api/v1/duelistas/%s', nome)
            return jsonify({'error': 'Não foi possível carregar o perfil do duelista.'}), 503

        if not dados:
            return jsonify({'error': 'Duelista não encontrado.'}), 404

        payload = _serializar_json({
            'filtro': {
                'temporada_id': temporada_id,
                'temporada_nome': nome_temporada,
                'data_inicio': data_inicio or None,
                'data_fim': data_fim or None,
            },
            **dados,
        })
        return jsonify(payload), 200

    @api_bp.route('/torneios', methods=['GET'])
    def api_torneios():
        temporada_param = request.args.get('temporada')
        temporada_id = None
        if temporada_param and temporada_param != 'geral':
            try:
                temporada_id = int(temporada_param)
            except ValueError:
                return jsonify({'error': 'Parâmetro temporada deve ser numérico ou "geral".'}), 400

        try:
            torneios = public_service.listar_torneios(temporada_id=temporada_id)
        except Exception:
            logger.exception('Erro ao consultar /api/v1/torneios')
            return jsonify({'error': 'Não foi possível listar os torneios.'}), 503

        return jsonify(_serializar_json({'torneios': torneios, 'total': len(torneios)})), 200

    @api_bp.route('/torneios/<int:torneio_id>', methods=['GET'])
    def api_torneio_detalhe(torneio_id):
        try:
            dados = public_service.carregar_painel_torneio(torneio_id)
        except Exception:
            logger.exception('Erro ao consultar /api/v1/torneios/%s', torneio_id)
            return jsonify({'error': 'Não foi possível carregar o torneio.'}), 503

        if not dados:
            return jsonify({'error': 'Torneio não encontrado.'}), 404

        return jsonify(_serializar_json({
            'torneio': dados['torneio'],
            'participantes': dados['participantes'],
        })), 200

    @api_bp.route('/temporadas', methods=['GET'])
    def api_temporadas():
        try:
            temporadas = public_service.listar_temporadas()
            ativa = public_service.obter_temporada_ativa()
        except Exception:
            logger.exception('Erro ao consultar /api/v1/temporadas')
            return jsonify({'error': 'Não foi possível listar as temporadas.'}), 503

        return jsonify(_serializar_json({
            'temporada_ativa': ativa,
            'temporadas': temporadas,
            'total': len(temporadas),
        })), 200

    @api_bp.route('/comparar', methods=['GET'])
    def api_comparar():
        nome_a = request.args.get('duelista_a', '').strip()
        nome_b = request.args.get('duelista_b', '').strip()
        if not nome_a or not nome_b:
            return jsonify({'error': 'Informe os parâmetros duelista_a e duelista_b.'}), 400
        if nome_a.casefold() == nome_b.casefold():
            return jsonify({'error': 'Os duelistas comparados devem ser diferentes.'}), 400

        temporadas = public_service.listar_temporadas()
        temp_ativa = public_service.obter_temporada_ativa()
        temporada_id, data_inicio, data_fim, nome_temporada = _extrair_filtros_temporada(
            request.args, temp_ativa, temporadas
        )

        resultado, erro = public_service.comparar_duelistas(
            nome_a, nome_b, temporada_id=temporada_id, data_inicio=data_inicio or None, data_fim=data_fim or None
        )
        if erro:
            return jsonify({'error': erro}), 404

        return jsonify(_serializar_json({
            'filtro': {
                'temporada_id': temporada_id,
                'temporada_nome': nome_temporada,
                'data_inicio': data_inicio or None,
                'data_fim': data_fim or None,
            },
            **resultado,
        })), 200

    return api_bp
