import datetime
import logging

from flask import Blueprint, flash, jsonify, redirect, render_template, request, session, url_for

from web.auth import admin_required, ip_admin_permitido
from web.security import is_safe_redirect_target
from web.services.admin_service import AdminService

logger = logging.getLogger(__name__)


def create_admin_blueprint(conexao, ordenar_duelistas_para_rank):
    admin_bp = Blueprint('admin', __name__)
    admin_service = AdminService(conexao, ordenar_duelistas_para_rank)

    @admin_bp.route('/admin/login', methods=['GET', 'POST'])
    def admin_login():
        if not ip_admin_permitido():
            flash('Login administrativo bloqueado para este IP.', 'error')
            return redirect(url_for('public.index'))

        if request.method == 'POST':
            username = request.form.get('username', '').strip()
            password = request.form.get('password', '').strip()

            autenticado, mensagem = admin_service.autenticar_admin(username, password)
            if autenticado:
                session['is_admin'] = True
                session['admin_username'] = username
                flash('Login de administrador realizado com sucesso.', 'success')

                next_url = request.args.get('next') or request.form.get('next')
                if next_url and is_safe_redirect_target(next_url):
                    return redirect(next_url)
                return redirect(url_for('public.index'))

            flash(mensagem, 'error')

        return render_template('admin_login.html')

    @admin_bp.route('/admin/logout', methods=['POST'])
    def admin_logout():
        session.pop('is_admin', None)
        session.pop('admin_username', None)
        flash('Logout realizado.', 'success')
        return redirect(url_for('public.index'))

    @admin_bp.route('/cadastrar_torneio', methods=['GET', 'POST'])
    @admin_required
    def cadastrar_torneio():
        temporadas = admin_service.listar_temporadas()
        temporada_ativa = admin_service.obter_temporada_ativa()
        
        if request.method == 'POST':
            ok, torneio_id, mensagem = admin_service.cadastrar_torneio(
                request.form.get('nome_torneio', '').strip(),
                request.form.get('rodadas'),
                request.form.get('duelistas'),
                request.form.get('data', '').strip(),
                request.form.get('temporada_id')
            )

            if ok:
                flash('Torneio cadastrado com sucesso!', 'success')
                return redirect(url_for('public.painel_torneio', id=torneio_id))

            flash(mensagem, 'error')
            return render_template('cadastrar_torneio.html', temporadas=temporadas, temporada_ativa=temporada_ativa)

        return render_template('cadastrar_torneio.html', temporadas=temporadas, temporada_ativa=temporada_ativa)

    @admin_bp.route('/buscar_duelista', methods=['GET', 'POST'])
    @admin_required
    def buscar_duelista():
        status_filtro = 'todos'
        nome_busca = ''

        if request.method == 'POST':
            status_filtro = request.form.get('status_filtro', 'todos')
            nome_busca = request.form.get('nome_busca', '').strip()

        resultado = admin_service.buscar_duelistas(status_filtro=status_filtro, nome_busca=nome_busca)

        if request.method == 'POST' and nome_busca and not resultado['duelista_encontrado']:
            flash('Duelista nao encontrado!', 'error')

        return render_template(
            'buscar_duelista.html',
            duelistas=resultado['duelistas'],
            duelista_encontrado=resultado['duelista_encontrado'],
            posicao_encontrada=resultado['posicao_encontrada'],
            status_filtro=resultado['status_filtro'],
        )

    @admin_bp.route('/alterar_duelista/<nome>', methods=['GET', 'POST'])
    @admin_required
    def alterar_duelista(nome):
        duelista = admin_service.obter_duelista_por_nome(nome)

        if not duelista:
            flash('Duelista nao encontrado!', 'error')
            return redirect(url_for('admin.buscar_duelista'))

        if request.method == 'POST':
            ok, mensagem = admin_service.atualizar_duelista(
                duelista,
                request.form.get('nome', '').strip(),
                request.form.get('vitorias'),
                request.form.get('derrotas'),
                request.form.get('empates'),
            )
            if ok:
                flash(mensagem, 'success')
                return redirect(url_for('admin.buscar_duelista'))

            flash(mensagem, 'error')
            return render_template('alterar_duelista.html', duelista=duelista)

        return render_template('alterar_duelista.html', duelista=duelista)

    @admin_bp.route('/torneio/<int:id>/adicionar_jogador', methods=['POST'])
    @admin_required
    def adicionar_jogador_torneio(id):
        nome = request.form.get('nome_duelista', '').strip()
        topou_torneio = request.form.get('topou_torneio') == 'on'
        ok, payload, mensagem = admin_service.validar_payload_participacao(
            nome,
            request.form.get('vitorias'),
            request.form.get('derrotas'),
            request.form.get('empates'),
            topou_torneio,
            request.form.get('colocacao_top', '').strip(),
        )

        if not ok:
            flash(mensagem, 'error')
            return redirect(url_for('public.painel_torneio', id=id))

        try:
            sucesso_msg = admin_service.registrar_participacao(id, payload)
            flash(sucesso_msg, 'success')
        except Exception:
            logger.exception('Erro ao registrar participante no torneio id=%s', id)
            flash('Erro ao registrar participante no torneio.', 'error')

        return redirect(url_for('public.painel_torneio', id=id))

    @admin_bp.route('/desativar_duelista/<nome>', methods=['POST'])
    @admin_required
    def desativar_duelista(nome):
        try:
            flash(admin_service.desativar_duelista(nome), 'success')
        except Exception:
            logger.exception('Erro ao inativar duelista %s', nome)
            flash(f'Erro ao inativar duelista {nome}.', 'error')

        return redirect(url_for('admin.buscar_duelista'))

    @admin_bp.route('/reativar_duelista/<nome>', methods=['POST'])
    @admin_required
    def reativar_duelista(nome):
        try:
            flash(admin_service.reativar_duelista(nome), 'success')
        except Exception:
            logger.exception('Erro ao reativar duelista %s', nome)
            flash(f'Erro ao reativar duelista {nome}.', 'error')

        return redirect(url_for('admin.buscar_duelista'))

    @admin_bp.route('/excluir_duelista_definitivo/<nome>', methods=['POST'])
    @admin_required
    def excluir_duelista_definitivo(nome):
        try:
            excluido, mensagem = admin_service.excluir_duelista_definitivo(nome)
            if excluido:
                flash(mensagem, 'success')
            else:
                flash(mensagem, 'error')
        except Exception:
            logger.exception('Erro ao excluir duelista %s', nome)
            flash(f'Erro ao excluir duelista {nome}.', 'error')

        return redirect(url_for('admin.buscar_duelista'))

    @admin_bp.route('/excluir_torneio/<int:id>', methods=['POST'])
    @admin_required
    def excluir_torneio(id):
        try:
            flash(admin_service.excluir_torneio(id), 'success')
        except Exception:
            logger.exception('Erro ao excluir torneio id=%s', id)
            flash('Erro ao excluir torneio.', 'error')

        return redirect(url_for('public.visualizar_torneios'))

    @admin_bp.route('/temporadas', methods=['GET'])
    @admin_required
    def gerenciar_temporadas():
        temporadas = admin_service.listar_temporadas()
        return render_template('gerenciar_temporadas.html', temporadas=temporadas)

    @admin_bp.route('/temporadas/cadastrar', methods=['POST'])
    @admin_required
    def cadastrar_temporada():
        nome = request.form.get('nome', '').strip()
        data_inicio = request.form.get('data_inicio') or None
        data_fim = request.form.get('data_fim') or None
        ativa = request.form.get('ativa') == 'on'

        ok, msg = admin_service.criar_temporada(nome, data_inicio, data_fim, ativa)
        if ok:
            flash(msg, 'success')
        else:
            flash(msg, 'error')
        
        return redirect(url_for('admin.gerenciar_temporadas'))

    @admin_bp.route('/temporadas/<int:id>/ativar', methods=['POST'])
    @admin_required
    def ativar_temporada(id):
        ok, msg = admin_service.definir_temporada_ativa(id)
        if ok:
            flash(msg, 'success')
        else:
            flash(msg, 'error')
        
        return redirect(url_for('admin.gerenciar_temporadas'))

    @admin_bp.route('/temporadas/<int:id>/editar', methods=['POST'])
    @admin_required
    def editar_temporada(id):
        nome = request.form.get('nome', '').strip()
        data_inicio = request.form.get('data_inicio') or None
        data_fim = request.form.get('data_fim') or None
        ativa = request.form.get('ativa') == 'on'

        ok, msg = admin_service.atualizar_temporada(id, nome, data_inicio, data_fim, ativa)
        if ok:
            flash(msg, 'success')
        else:
            flash(msg, 'error')

        return redirect(url_for('admin.gerenciar_temporadas'))

    @admin_bp.route('/temporadas/<int:id>/excluir', methods=['POST'])
    @admin_required
    def excluir_temporada(id):
        ok, msg = admin_service.excluir_temporada(id)
        if ok:
            flash(msg, 'success')
        else:
            flash(msg, 'error')

        return redirect(url_for('admin.gerenciar_temporadas'))

    @admin_bp.route('/torneio/<int:id>/editar', methods=['GET', 'POST'])
    @admin_required
    def editar_torneio(id):
        torneio = admin_service.obter_torneio(id)
        if not torneio:
            if request.method == 'GET':
                return jsonify({'error': 'Torneio não encontrado.'}), 404
            flash('Torneio não encontrado!', 'error')
            return redirect(url_for('public.visualizar_torneios'))

        if request.method == 'POST':
            ok, msg = admin_service.atualizar_torneio(
                id,
                request.form.get('nome_torneio', '').strip(),
                request.form.get('rodadas'),
                request.form.get('duelistas'),
                request.form.get('data', '').strip(),
                request.form.get('temporada_id'),
            )
            if ok:
                flash(msg, 'success')
            else:
                flash(msg, 'error')
            return redirect(url_for('public.visualizar_torneios'))

        # GET: retorna os dados do torneio como JSON (usado pelo modal via fetch)
        torneio_data = dict(torneio)
        for campo in ('data', 'created_at', 'updated_at'):
            if campo in torneio_data and isinstance(torneio_data[campo], (datetime.date, datetime.datetime)):
                torneio_data[campo] = torneio_data[campo].isoformat()
        return jsonify(torneio_data)

    @admin_bp.route('/admin/reconciliar_ranking', methods=['POST'])
    @admin_required
    def reconciliar_ranking():
        ok, msg = admin_service.recalcular_snapshots_duelistas()
        flash(msg, 'success' if ok else 'error')
        return redirect(url_for('admin.buscar_duelista'))

    return admin_bp
