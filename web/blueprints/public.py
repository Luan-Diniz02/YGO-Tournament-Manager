import logging

from flask import Blueprint, current_app, flash, jsonify, redirect, render_template, request, send_from_directory, url_for
from web.services.public_service import PublicService

logger = logging.getLogger(__name__)


def _extrair_filtros_temporada(request_args, temp_ativa, temporadas):
    """Extrai temporada_id, data_inicio, data_fim e nome_temporada_atual dos argumentos da requisicao."""
    temporada_id = request_args.get('temporada')
    if temporada_id is None:
        if temp_ativa:
            temporada_id = str(temp_ativa['id'] if isinstance(temp_ativa, dict) else getattr(temp_ativa, 'id', 'geral'))
        else:
            temporada_id = 'geral'

    # Converte para int quando for numerico (garante branch correto no banco)
    if temporada_id and temporada_id != 'geral':
        try:
            temporada_id = int(temporada_id)
        except (ValueError, TypeError):
            temporada_id = 'geral'

    data_inicio = request_args.get('data_inicio') or ''
    data_fim = request_args.get('data_fim') or ''

    nome_temporada_atual = 'Geral (All-time)'
    if temporada_id != 'geral':
        str_temp_id = str(temporada_id)
        for temp in (temporadas or []):
            temp_id = temp['id'] if isinstance(temp, dict) else getattr(temp, 'id', None)
            if str(temp_id) == str_temp_id:
                nome_temporada_atual = temp['nome'] if isinstance(temp, dict) else getattr(temp, 'nome', 'Geral (All-time)')
                break

    return temporada_id, data_inicio, data_fim, nome_temporada_atual


def create_public_blueprint(conexao, ordenar_duelistas_para_rank):
    public_bp = Blueprint('public', __name__)
    public_service = PublicService(conexao, ordenar_duelistas_para_rank)

    @public_bp.route('/')
    def index():
        resumo_home = public_service.obter_resumo_home()
        return render_template(
            'index.html',
            temporada_ativa=resumo_home['temporada_ativa'],
            resumo_home=resumo_home
        )

    @public_bp.route('/health')
    def healthcheck():
        payload, status_code = public_service.health_status()
        return jsonify(payload), status_code

    @public_bp.route('/sw.js')
    def service_worker():
        response = send_from_directory(current_app.static_folder, 'sw.js')
        response.headers['Content-Type'] = 'application/javascript'
        response.headers['Service-Worker-Allowed'] = '/'
        return response

    @public_bp.route('/favicon.ico')
    def favicon():
        return send_from_directory(
            current_app.static_folder,
            'icons/favicon.ico',
            mimetype='image/x-icon'
        )

    @public_bp.route('/ranking')
    def ranking():
        return redirect(url_for('public.dashboard_estatisticas'))

    @public_bp.route('/dashboard')
    def dashboard_estatisticas():
        temporadas = public_service.listar_temporadas()
        temp_ativa = public_service.obter_temporada_ativa()

        temporada_id, data_inicio, data_fim, nome_temporada_atual = _extrair_filtros_temporada(
            request.args, temp_ativa, temporadas
        )

        dados_dashboard = public_service.dashboard_default()
        try:
            dados_dashboard = public_service.carregar_dashboard(
                temporada_id,
                data_inicio or None,
                data_fim or None
            )
        except Exception:
            logger.exception('Erro ao carregar dashboard de estatísticas')
            flash('Nao foi possivel carregar o dashboard agora.', 'error')

        # temporada_atual sempre como str para a comparação Jinja2 no dropdown
        return render_template(
            'dashboard_estatisticas.html', 
            dashboard=dados_dashboard,
            temporadas=temporadas,
            temporada_atual=str(temporada_id),
            nome_temporada_atual=nome_temporada_atual,
            data_inicio=data_inicio,
            data_fim=data_fim
        )

    @public_bp.route('/dashboard/duelista/<path:nome>')
    def dashboard_duelista(nome):
        temporadas = public_service.listar_temporadas()
        temp_ativa = public_service.obter_temporada_ativa()

        temporada_id, data_inicio, data_fim, nome_temporada_atual = _extrair_filtros_temporada(
            request.args, temp_ativa, temporadas
        )

        try:
            dados_duelista = public_service.carregar_dashboard_duelista(
                nome, temporada_id, data_inicio or None, data_fim or None
            )
        except Exception:
            dados_duelista = None
            flash('Nao foi possivel carregar as estatisticas deste duelista agora.', 'error')

        if not dados_duelista:
            flash('Duelista nao encontrado para visualizacao de estatisticas.', 'error')
            return redirect(url_for('public.dashboard_estatisticas'))

        # temporada_atual sempre como str para a comparação Jinja2 no dropdown
        return render_template(
            'dashboard_duelista.html', 
            dados=dados_duelista,
            temporadas=temporadas,
            temporada_atual=str(temporada_id),
            nome_temporada_atual=nome_temporada_atual,
            data_inicio=data_inicio,
            data_fim=data_fim
        )

    @public_bp.route('/visualizar_torneios')
    def visualizar_torneios():
        torneios_bd = public_service.listar_torneios()
        temporadas = public_service.listar_temporadas()
        return render_template('visualizar_torneios.html', torneios=torneios_bd, temporadas=temporadas)

    @public_bp.route('/torneio/<int:id>')
    def painel_torneio(id):
        dados_painel = public_service.carregar_painel_torneio(id)
        if not dados_painel:
            flash('Torneio nao encontrado!', 'error')
            return redirect(url_for('public.visualizar_torneios'))

        return render_template(
            'painel_torneio.html',
            torneio=dados_painel['torneio'],
            participantes=dados_painel['participantes'],
            todos_duelistas=dados_painel['todos_duelistas'],
        )

    @public_bp.route('/comparar')
    def comparar_duelistas():
        temporadas = public_service.listar_temporadas()
        temp_ativa = public_service.obter_temporada_ativa()
        temporada_id, data_inicio, data_fim, nome_temporada_atual = _extrair_filtros_temporada(
            request.args, temp_ativa, temporadas
        )

        duelistas_nomes = public_service.listar_nomes_duelistas_ativos()
        duelista_a = request.args.get('duelista_a', '').strip()
        duelista_b = request.args.get('duelista_b', '').strip()

        comparacao = None
        if duelista_a and duelista_b:
            comparacao, erro = public_service.comparar_duelistas(
                duelista_a,
                duelista_b,
                temporada_id=temporada_id,
                data_inicio=data_inicio or None,
                data_fim=data_fim or None,
            )
            if erro:
                flash(erro, 'error')

        return render_template(
            'comparar_duelistas.html',
            duelistas_nomes=duelistas_nomes,
            duelista_a=duelista_a,
            duelista_b=duelista_b,
            comparacao=comparacao,
            temporadas=temporadas,
            temporada_atual=str(temporada_id),
            nome_temporada_atual=nome_temporada_atual,
            data_inicio=data_inicio,
            data_fim=data_fim,
        )

    return public_bp
