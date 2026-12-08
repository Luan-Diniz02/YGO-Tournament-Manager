"""
Script automatizado para captura de telas e geração do GIF demonstrativo (docs/images/demo.gif).

Sobe a aplicação Flask localmente com um conjunto de dados determinístico em memória
(sem necessidade de banco MySQL externo) e usa Playwright + Pillow para capturar:
  - docs/images/hub-home.png
  - docs/images/hub-home-modoclaro.png
  - docs/images/ranking-podio.png
  - docs/images/comparador-h2h.png
  - docs/images/perfil-duelista.png
  - docs/images/demo.gif
"""

import datetime
import io
import os
import socket
import sys
import threading
import time
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

os.environ.setdefault('FLASK_SECRET_KEY', 'showcase-capture-secret-key')
os.environ.setdefault('AUTO_INIT_DB', '0')

from PIL import Image
from playwright.sync_api import sync_playwright
from werkzeug.serving import make_server

from core.models import Duelistas
from web.services.public_service import PublicService


def _porta_livre():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


def _dados_demonstracao():
    temporada = {
        'id': 1,
        'nome': 'Temporada 1 — 2026',
        'data_inicio': datetime.date(2026, 1, 10),
        'data_fim': datetime.date(2026, 6, 30),
        'ativa': 1,
    }

    duelistas_ranking = [
        {
            'id': 1, 'posicao_ranking': 1, 'nome': 'Yugi Muto', 'pontos': 39,
            'vitorias': 12, 'derrotas': 2, 'empates': 0, 'partidas': 14,
            'win_rate': 85.71, 'participacao': 3, 'tops': 3, 'campeonatos': 2,
            'taxa_conversao_top_titulo': 66.67, 'ativo': 1,
        },
        {
            'id': 2, 'posicao_ranking': 2, 'nome': 'Seto Kaiba', 'pontos': 33,
            'vitorias': 10, 'derrotas': 4, 'empates': 0, 'partidas': 14,
            'win_rate': 71.43, 'participacao': 3, 'tops': 3, 'campeonatos': 1,
            'taxa_conversao_top_titulo': 33.33, 'ativo': 1,
        },
        {
            'id': 3, 'posicao_ranking': 3, 'nome': 'Joey Wheeler', 'pontos': 24,
            'vitorias': 7, 'derrotas': 6, 'empates': 0, 'partidas': 13,
            'win_rate': 53.85, 'participacao': 3, 'tops': 2, 'campeonatos': 0,
            'taxa_conversao_top_titulo': 0.0, 'ativo': 1,
        },
        {
            'id': 4, 'posicao_ranking': 4, 'nome': 'Mai Valentine', 'pontos': 20,
            'vitorias': 6, 'derrotas': 6, 'empates': 0, 'partidas': 12,
            'win_rate': 50.0, 'participacao': 2, 'tops': 1, 'campeonatos': 0,
            'taxa_conversao_top_titulo': 0.0, 'ativo': 1,
        },
        {
            'id': 5, 'posicao_ranking': 5, 'nome': 'Bakura Ryou', 'pontos': 14,
            'vitorias': 4, 'derrotas': 8, 'empates': 0, 'partidas': 12,
            'win_rate': 33.33, 'participacao': 2, 'tops': 0, 'campeonatos': 0,
            'taxa_conversao_top_titulo': 0.0, 'ativo': 1,
        },
    ]

    dashboard = {
        'resumo': {
            'total_duelistas': len(duelistas_ranking),
            'total_partidas': 65,
            'total_vitorias': 39,
            'total_derrotas': 26,
            'total_empates': 0,
            'total_tops': 9,
            'total_campeonatos': 3,
            'win_rate_geral': 60.0,
            'taxa_conversao_top_titulo_geral': 33.33,
            'min_participacoes_win_rate': 2,
        },
        'lideres': {
            'maior_win_rate': duelistas_ranking[0],
            'mais_tops': duelistas_ranking[0],
            'mais_campeonatos': duelistas_ranking[0],
        },
        'duelistas': duelistas_ranking,
    }

    historicos = {
        'yugi muto': [
            {
                'torneio_id': 3, 'torneio_nome': 'Regional Marabá — Etapa 3',
                'torneio_data': datetime.date(2026, 4, 18), 'rodadas': 5,
                'vitorias': 5, 'derrotas': 0, 'empates': 0, 'pontos_obtidos': 16,
                'topou_torneio': 1, 'colocacao_top': 1, 'partidas': 5,
                'win_rate_evento': 100.0, 'posicao_geral': 1,
            },
            {
                'torneio_id': 2, 'torneio_nome': 'OTS Championship — Etapa 2',
                'torneio_data': datetime.date(2026, 3, 21), 'rodadas': 5,
                'vitorias': 3, 'derrotas': 2, 'empates': 0, 'pontos_obtidos': 10,
                'topou_torneio': 1, 'colocacao_top': 2, 'partidas': 5,
                'win_rate_evento': 60.0, 'posicao_geral': 2,
            },
            {
                'torneio_id': 1, 'torneio_nome': 'Abertura da Liga — Etapa 1',
                'torneio_data': datetime.date(2026, 2, 14), 'rodadas': 4,
                'vitorias': 4, 'derrotas': 0, 'empates': 0, 'pontos_obtidos': 13,
                'topou_torneio': 1, 'colocacao_top': 1, 'partidas': 4,
                'win_rate_evento': 100.0, 'posicao_geral': 1,
            },
        ],
        'seto kaiba': [
            {
                'torneio_id': 3, 'torneio_nome': 'Regional Marabá — Etapa 3',
                'torneio_data': datetime.date(2026, 4, 18), 'rodadas': 5,
                'vitorias': 3, 'derrotas': 2, 'empates': 0, 'pontos_obtidos': 10,
                'topou_torneio': 1, 'colocacao_top': 2, 'partidas': 5,
                'win_rate_evento': 60.0, 'posicao_geral': 2,
            },
            {
                'torneio_id': 2, 'torneio_nome': 'OTS Championship — Etapa 2',
                'torneio_data': datetime.date(2026, 3, 21), 'rodadas': 5,
                'vitorias': 4, 'derrotas': 1, 'empates': 0, 'pontos_obtidos': 13,
                'topou_torneio': 1, 'colocacao_top': 1, 'partidas': 5,
                'win_rate_evento': 80.0, 'posicao_geral': 1,
            },
            {
                'torneio_id': 1, 'torneio_nome': 'Abertura da Liga — Etapa 1',
                'torneio_data': datetime.date(2026, 2, 14), 'rodadas': 4,
                'vitorias': 3, 'derrotas': 1, 'empates': 0, 'pontos_obtidos': 10,
                'topou_torneio': 1, 'colocacao_top': 2, 'partidas': 4,
                'win_rate_evento': 75.0, 'posicao_geral': 2,
            },
        ],
    }

    torneios = [
        {
            'id': 3, 'nome': 'Regional Marabá — Etapa 3', 'rodadas': 5,
            'quant_duelistas': 16, 'data': datetime.date(2026, 4, 18),
            'temporada_id': 1, 'temporada_nome': temporada['nome'], 'qtd_participantes': 16,
        },
        {
            'id': 2, 'nome': 'OTS Championship — Etapa 2', 'rodadas': 5,
            'quant_duelistas': 16, 'data': datetime.date(2026, 3, 21),
            'temporada_id': 1, 'temporada_nome': temporada['nome'], 'qtd_participantes': 14,
        },
        {
            'id': 1, 'nome': 'Abertura da Liga — Etapa 1', 'rodadas': 4,
            'quant_duelistas': 12, 'data': datetime.date(2026, 2, 14),
            'temporada_id': 1, 'temporada_nome': temporada['nome'], 'qtd_participantes': 12,
        },
    ]

    return temporada, dashboard, duelistas_ranking, historicos, torneios


def _iniciar_servidor_demo():
    temporada, dashboard, duelistas_ranking, historicos, torneios = _dados_demonstracao()

    PublicService.listar_temporadas = lambda self: [temporada]
    PublicService.obter_temporada_ativa = lambda self: temporada
    PublicService.carregar_dashboard = lambda self, *a, **kw: dashboard
    PublicService.listar_torneios = lambda self, temporada_id=None: torneios
    PublicService.listar_nomes_duelistas_ativos = lambda self: [d['nome'] for d in duelistas_ranking]

    def _mock_resumo_home(self):
        return {
            'temporada_ativa': temporada,
            'metricas': {'total_torneios': 3, 'total_duelistas': 5, 'total_partidas': 65},
            'lider': duelistas_ranking[0],
            'ultimo_torneio': {
                'id': 3, 'nome': 'Regional Marabá — Etapa 3',
                'data': datetime.date(2026, 4, 18), 'qtd_participantes': 16,
                'campeao_nome': 'Yugi Muto', 'campeao_vitorias': 5, 'campeao_derrotas': 0,
            },
        }

    def _mock_perfil(self, nome, *a, **kw):
        alvo = next((d for d in duelistas_ranking if d['nome'].casefold() == nome.casefold()), None)
        if not alvo:
            return None
        conquistas = []
        if alvo['posicao_ranking'] == 1:
            conquistas = [
                {'rotulo': 'Líder do Ranking', 'icone': 'fa-crown', 'classe': 'bg-warning text-dark'},
                {'rotulo': 'Maior Campeão', 'icone': 'fa-trophy', 'classe': 'bg-primary'},
                {'rotulo': 'Elite Win Rate', 'icone': 'fa-bolt', 'classe': 'bg-success'},
            ]
        return {
            'duelista': alvo,
            'resumo': {
                'partidas_total': alvo['partidas'],
                'win_rate_geral': alvo['win_rate'],
                'tops': alvo['tops'],
                'campeonatos': alvo['campeonatos'],
                'taxa_conversao_top_titulo': alvo['taxa_conversao_top_titulo'],
                'qtd_torneios_historico': len(historicos.get(alvo['nome'].casefold(), [])),
                'posicao_ranking': alvo['posicao_ranking'],
            },
            'historico': historicos.get(alvo['nome'].casefold(), []),
            'conquistas': conquistas,
        }

    PublicService.obter_resumo_home = _mock_resumo_home
    PublicService.carregar_dashboard_duelista = _mock_perfil

    from web.app import app

    porta = _porta_livre()
    servidor = make_server('127.0.0.1', porta, app)
    thread = threading.Thread(target=servidor.serve_forever, daemon=True)
    thread.start()
    return servidor, f'http://127.0.0.1:{porta}'


def _abrir_browser(p):
    for channel in ('msedge', 'chrome', None):
        try:
            kwargs = {'headless': True}
            if channel:
                kwargs['channel'] = channel
            return p.chromium.launch(**kwargs)
        except Exception:
            continue
    raise RuntimeError('Nenhum navegador Chromium/Edge/Chrome disponível para Playwright.')


def main():
    out_dir = ROOT_DIR / 'docs' / 'images'
    out_dir.mkdir(parents=True, exist_ok=True)

    servidor, base_url = _iniciar_servidor_demo()
    frames_gif = []

    try:
        with sync_playwright() as p:
            browser = _abrir_browser(p)
            page = browser.new_page(viewport={'width': 1280, 'height': 800})

            # 1. Hub Home (Modo Escuro padrão)
            page.goto(f'{base_url}/', wait_until='networkidle')
            page.wait_for_timeout(400)
            png_dark = page.screenshot(full_page=False)
            (out_dir / 'hub-home.png').write_bytes(png_dark)
            frames_gif.append(Image.open(io.BytesIO(png_dark)).convert('RGB'))

            # 2. Alternância para Modo Claro
            page.locator('.js-theme-toggle').first.click()
            page.wait_for_timeout(350)
            png_light = page.screenshot(full_page=False)
            (out_dir / 'hub-home-modoclaro.png').write_bytes(png_light)
            frames_gif.append(Image.open(io.BytesIO(png_light)).convert('RGB'))

            # Volta ao Modo Escuro para o restante do fluxo
            page.locator('.js-theme-toggle').first.click()
            page.wait_for_timeout(250)

            # 3. Ranking & Pódio Top 3
            page.goto(f'{base_url}/dashboard', wait_until='networkidle')
            page.wait_for_timeout(400)
            png_ranking = page.screenshot(full_page=False)
            (out_dir / 'ranking-podio.png').write_bytes(png_ranking)
            frames_gif.append(Image.open(io.BytesIO(png_ranking)).convert('RGB'))

            # 4. Comparador Head-to-Head
            page.goto(f'{base_url}/comparar?duelista_a=Yugi+Muto&duelista_b=Seto+Kaiba', wait_until='networkidle')
            page.wait_for_timeout(400)
            png_h2h = page.screenshot(full_page=False)
            (out_dir / 'comparador-h2h.png').write_bytes(png_h2h)
            frames_gif.append(Image.open(io.BytesIO(png_h2h)).convert('RGB'))

            # 5. Perfil do Duelista
            page.goto(f'{base_url}/dashboard/duelista/Yugi%20Muto', wait_until='networkidle')
            page.wait_for_timeout(500)
            png_perfil = page.screenshot(full_page=False)
            (out_dir / 'perfil-duelista.png').write_bytes(png_perfil)
            frames_gif.append(Image.open(io.BytesIO(png_perfil)).convert('RGB'))

            browser.close()

        # Gera GIF otimizado (960x600)
        gif_frames = [
            img.resize((960, 600), Image.Resampling.LANCZOS).convert('P', palette=Image.ADAPTIVE, colors=256)
            for img in frames_gif
        ]
        gif_path = out_dir / 'demo.gif'
        gif_frames[0].save(
            gif_path,
            save_all=True,
            append_images=gif_frames[1:],
            duration=1800,
            loop=0,
            optimize=True,
        )
        print(f'Capturas e GIF gerados com sucesso em {out_dir}')
    finally:
        servidor.shutdown()


if __name__ == '__main__':
    main()
