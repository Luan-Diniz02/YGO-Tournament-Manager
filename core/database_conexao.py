import logging
import os
from dotenv import load_dotenv
import mysql.connector
from mysql.connector import errorcode
from mysql.connector.pooling import MySQLConnectionPool
from core.models import Duelistas

logger = logging.getLogger(__name__)

# Carrega as variáveis de ambiente do arquivo .env
load_dotenv()

class Conexao:
    @staticmethod
    def _parse_bool(value, default=False):
        if value is None:
            return default
        return str(value).strip().lower() in {"1", "true", "yes", "on"}

    def __init__(self):
        # Utiliza as variáveis de ambiente, com valores padrão caso não encontre
        self.host = os.getenv("DB_HOST", "127.0.0.1")
        self.port = int(os.getenv("DB_PORT", "3306"))
        self.user = os.getenv("DB_USER", "root")
        self.password = os.getenv("DB_PASSWORD", "root")
        self.database = os.getenv("DB_NAME", "torneio")
        self.ssl_disabled = self._parse_bool(os.getenv("DB_SSL_DISABLED"), default=False)
        self.ssl_ca = os.getenv("DB_SSL_CA", "").strip()
        self.ssl_verify_cert = self._parse_bool(os.getenv("DB_SSL_VERIFY_CERT"), default=False)
        self.ssl_verify_identity = self._parse_bool(os.getenv("DB_SSL_VERIFY_IDENTITY"), default=False)
        self._pool = None

    def _obter_conn_kwargs(self):
        conn_kwargs = dict(
            host=self.host,
            port=self.port,
            user=self.user,
            password=self.password,
            database=self.database
        )

        # Permite conexão com provedores MySQL gerenciados que exigem TLS.
        if self.ssl_disabled:
            conn_kwargs["ssl_disabled"] = True
        else:
            if self.ssl_ca:
                conn_kwargs["ssl_ca"] = self.ssl_ca
            if "DB_SSL_VERIFY_CERT" in os.environ:
                conn_kwargs["ssl_verify_cert"] = self.ssl_verify_cert
            if "DB_SSL_VERIFY_IDENTITY" in os.environ:
                conn_kwargs["ssl_verify_identity"] = self.ssl_verify_identity

        return conn_kwargs

    def _obter_pool(self):
        if self._pool is None:
            conn_kwargs = self._obter_conn_kwargs()
            try:
                pool_size = int(os.getenv("DB_POOL_SIZE", "5"))
            except (ValueError, TypeError):
                pool_size = 5

            self._pool = MySQLConnectionPool(
                pool_name="ygo_pool",
                pool_size=pool_size,
                pool_reset_session=True,
                **conn_kwargs
            )
        return self._pool

    def _coluna_existe(self, cursor, tabela, coluna):
        cursor.execute(
            """
            SELECT 1
            FROM INFORMATION_SCHEMA.COLUMNS
            WHERE TABLE_SCHEMA = %s AND TABLE_NAME = %s AND COLUMN_NAME = %s
            LIMIT 1
            """,
            (self.database, tabela, coluna),
        )
        return cursor.fetchone() is not None

    def conectar_bd(self):
        conn_kwargs = self._obter_conn_kwargs()
        try:
            pool = self._obter_pool()
            if pool is not None:
                return pool.get_connection()
        except Exception:
            pass

        return mysql.connector.connect(**conn_kwargs)

    def garantir_estrutura_bd(self):
        """Cria as tabelas necessárias caso ainda não existam (idempotente)."""
        conexao = self.conectar_bd()
        try:
            cursor = conexao.cursor()

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS duelistas (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    nome VARCHAR(120) NOT NULL UNIQUE,
                    vitorias INT NOT NULL DEFAULT 0,
                    derrotas INT NOT NULL DEFAULT 0,
                    empates INT NOT NULL DEFAULT 0,
                    participacao INT NOT NULL DEFAULT 0,
                    pontos INT NOT NULL DEFAULT 0,
                    ativo TINYINT(1) NOT NULL DEFAULT 1,
                    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                    INDEX idx_duelistas_ativo (ativo),
                    INDEX idx_duelistas_pontos (pontos)
                )
            """)

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS temporadas (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    nome VARCHAR(120) NOT NULL,
                    data_inicio DATE,
                    data_fim DATE,
                    ativa TINYINT(1) NOT NULL DEFAULT 0,
                    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                    INDEX idx_temporadas_ativa (ativa)
                )
            """)

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS torneios (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    nome VARCHAR(120) NOT NULL,
                    temporada_id INT NULL,
                    rodadas INT NOT NULL,
                    quant_duelistas INT NOT NULL,
                    data DATE NOT NULL,
                    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                    CONSTRAINT fk_torneios_temporada FOREIGN KEY (temporada_id) REFERENCES temporadas(id) ON DELETE SET NULL,
                    INDEX idx_torneios_data (data),
                    INDEX idx_torneios_temporada (temporada_id)
                )
            """)

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS torneio_participantes (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    torneio_id INT NOT NULL,
                    duelista_id INT NOT NULL,
                    vitorias INT NOT NULL DEFAULT 0,
                    derrotas INT NOT NULL DEFAULT 0,
                    empates INT NOT NULL DEFAULT 0,
                    pontos_obtidos INT NOT NULL DEFAULT 0,
                    topou_torneio TINYINT(1) NOT NULL DEFAULT 0,
                    colocacao_top INT NULL,
                    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    CONSTRAINT fk_tp_torneio FOREIGN KEY (torneio_id)
                        REFERENCES torneios(id)
                        ON DELETE CASCADE,
                    CONSTRAINT fk_tp_duelista FOREIGN KEY (duelista_id)
                        REFERENCES duelistas(id)
                        ON DELETE RESTRICT,
                    UNIQUE KEY uk_tp_torneio_duelista (torneio_id, duelista_id),
                    INDEX idx_tp_torneio (torneio_id),
                    INDEX idx_tp_duelista (duelista_id)
                )
            """)

            # Migração leve para bases antigas que não possuem os novos campos.
            if not self._coluna_existe(cursor, 'torneio_participantes', 'topou_torneio'):
                cursor.execute(
                    "ALTER TABLE torneio_participantes ADD COLUMN topou_torneio TINYINT(1) NOT NULL DEFAULT 0"
                )
            if not self._coluna_existe(cursor, 'torneio_participantes', 'colocacao_top'):
                cursor.execute(
                    "ALTER TABLE torneio_participantes ADD COLUMN colocacao_top INT NULL"
                )

            # Migração de temporadas para bases antigas
            if not self._coluna_existe(cursor, 'torneios', 'temporada_id'):
                cursor.execute(
                    "ALTER TABLE torneios ADD COLUMN temporada_id INT NULL"
                )
                try:
                    cursor.execute(
                        "ALTER TABLE torneios ADD CONSTRAINT fk_torneios_temporada FOREIGN KEY (temporada_id) REFERENCES temporadas(id) ON DELETE SET NULL"
                    )
                except Exception as e:
                    # Ignore se a constraint já existir por algum motivo ou outro erro leve
                    print(f"Aviso ao adicionar constraint: {e}")
                
                # Criar Temporada 1 se não houver temporadas, e associar os torneios antigos a ela
                cursor.execute("SELECT COUNT(*) FROM temporadas")
                if cursor.fetchone()[0] == 0:
                    cursor.execute("INSERT INTO temporadas (nome, ativa) VALUES ('Temporada 1', 1)")
                    id_temp = cursor.lastrowid
                    cursor.execute("UPDATE torneios SET temporada_id = %s WHERE temporada_id IS NULL", (id_temp,))

            conexao.commit()
        except Exception:
            conexao.rollback()
            raise
        finally:
            conexao.close()

    def listar_duelistas(self, incluir_inativos=False):
        def executar_consulta():
            conexao = self.conectar_bd()
            try:
                cursor = conexao.cursor(dictionary=True)
                if incluir_inativos:
                    sql = "SELECT * FROM duelistas"
                else:
                    sql = "SELECT * FROM duelistas WHERE ativo = 1"
                cursor.execute(sql)
                return cursor.fetchall()
            finally:
                conexao.close()

        try:
            return executar_consulta()
        except mysql.connector.Error as e:
            # Primeira execução em produção pode chegar sem tabelas criadas.
            if e.errno == errorcode.ER_NO_SUCH_TABLE:
                self.garantir_estrutura_bd()
                return executar_consulta()
            raise

    def adicionar_pontos(self, nome, vitorias, derrotas, empates):
        conexao = self.conectar_bd()
        is_new = False
        try:
            cursor = conexao.cursor()

            # Verifica se o duelist já existe na tabela
            sql_select = "SELECT * FROM duelistas WHERE nome = %s"
            cursor.execute(sql_select, (nome,))
            duelistas = cursor.fetchall()

            if duelistas:  # Se o duelist já existir na tabela
                # Atualiza os valores de vitórias, derrotas e empates para o duelista, e volta a ficar ativo se não estiver
                sql_update = ("UPDATE duelistas SET vitorias = vitorias + %s, derrotas = derrotas + %s, empates = empates + %s,"
                              "participacao = participacao+1, pontos= (vitorias*3)+empates+participacao, ativo = 1 WHERE nome = %s")
                val = (vitorias, derrotas, empates, nome)
                cursor.execute(sql_update, val)
                is_new = False
            else:  # Se o duelist não existir na tabela, insere um novo registro
                sql_insert = "INSERT INTO duelistas (nome, vitorias, derrotas, empates, participacao, pontos, ativo) VALUES (%s, %s, %s, %s, %s, %s, 1)"
                val = (nome, vitorias, derrotas, empates, 1, (vitorias*3)+empates+1)
                cursor.execute(sql_insert, val)
                is_new = True

            conexao.commit()
            return is_new
        except Exception as e:
            conexao.rollback()
            print(f"Erro ao adicionar pontos: {e}")
            raise e
        finally:
            conexao.close()

    def carregar_duelistas(self, incluir_inativos=False):

        dados = self.listar_duelistas(incluir_inativos=incluir_inativos)
        
        lista_duelistas = []
        for data in dados:
            duelista = Duelistas(
                nome=data['nome'],
                vitorias=int(data['vitorias']),
                derrotas=int(data['derrotas']),
                empates=int(data['empates']),
                participacao=int(data['participacao']),
                ativo=int(data.get('ativo', 1)),
            )
            lista_duelistas.append(duelista)
        
        return lista_duelistas
    
    def atualizar_registro_duelista(self, nome_antigo, novo_nome, vitorias, derrotas, empates, pontos):
        conexao = self.conectar_bd()
        try:
            cursor = conexao.cursor()
            sql = """
                UPDATE duelistas 
                SET nome = %s, vitorias = %s, derrotas = %s, empates = %s, pontos = %s
                WHERE nome = %s
            """
            cursor.execute(sql, (novo_nome, vitorias, derrotas, empates, pontos, nome_antigo))
            conexao.commit()
        except Exception as e:
            conexao.rollback()
            raise e
        finally:
            if 'cursor' in locals():
                cursor.close()
            if 'conexao' in locals() and conexao.is_connected():
                conexao.close()

    def listar_torneios(self, temporada_id=None):
        """
        Retorna a lista de todos os torneios cadastrados no banco de dados.
        """
        conexao = self.conectar_bd()
        try:
            cursor = conexao.cursor(dictionary=True)
            if temporada_id:
                sql = """
                    SELECT t.*, COUNT(tp.duelista_id) as qtd_participantes,
                           MAX(temp.nome) as temporada_nome
                    FROM torneios t 
                    LEFT JOIN torneio_participantes tp ON t.id = tp.torneio_id
                    LEFT JOIN temporadas temp ON t.temporada_id = temp.id
                    WHERE t.temporada_id = %s
                    GROUP BY t.id 
                    ORDER BY t.data DESC, t.id DESC
                """
                cursor.execute(sql, (temporada_id,))
            else:
                sql = """
                    SELECT t.*, COUNT(tp.duelista_id) as qtd_participantes,
                           MAX(temp.nome) as temporada_nome
                    FROM torneios t 
                    LEFT JOIN torneio_participantes tp ON t.id = tp.torneio_id
                    LEFT JOIN temporadas temp ON t.temporada_id = temp.id
                    GROUP BY t.id 
                    ORDER BY t.data DESC, t.id DESC
                """
                cursor.execute(sql)
            torneios = cursor.fetchall()
            return torneios
        finally:
            conexao.close()

    def cadastrar_torneio(self, torneio):
        """
        Cadastra um novo torneio no banco de dados
        """
        conexao = self.conectar_bd()
        try:
            cursor = conexao.cursor()
            
            sql = """INSERT INTO torneios (nome, rodadas, quant_duelistas, data, temporada_id) 
                     VALUES (%s, %s, %s, %s, %s)"""
            val = (torneio.nome, torneio.rodadas, torneio.quant_duelistas, torneio.data, torneio.temporada_id)
            
            cursor.execute(sql, val)
            conexao.commit()
            
            print(f"Torneio '{torneio.nome}' cadastrado com sucesso!")
            return cursor.lastrowid
        except Exception as e:
            conexao.rollback()
            print(f"Erro ao cadastrar torneio: {e}")
            raise e
        finally:
            conexao.close()

    def get_torneio(self, torneio_id):
        conexao = self.conectar_bd()
        try:
            cursor = conexao.cursor(dictionary=True)
            cursor.execute("SELECT * FROM torneios WHERE id = %s", (torneio_id,))
            return cursor.fetchone()
        finally:
            conexao.close()
            
    def desativar_duelista(self, nome):
        """Inativa um duelista para não sumir do histórico em torneios passados"""
        conexao = self.conectar_bd()
        try:
            cursor = conexao.cursor()
            cursor.execute("UPDATE duelistas SET ativo = 0 WHERE nome = %s", (nome,))
            conexao.commit()
        except Exception as e:
            conexao.rollback()
            raise e
        finally:
            conexao.close()

    def reativar_duelista(self, nome):
        """Reativa um duelista previamente inativado"""
        conexao = self.conectar_bd()
        try:
            cursor = conexao.cursor()
            cursor.execute("UPDATE duelistas SET ativo = 1 WHERE nome = %s", (nome,))
            conexao.commit()
        except Exception as e:
            conexao.rollback()
            raise e
        finally:
            conexao.close()

    def excluir_duelista_definitivo(self, nome):
        """Exclui duelista de forma definitiva apenas se não houver histórico em torneios."""
        conexao = self.conectar_bd()
        try:
            cursor = conexao.cursor(dictionary=True)

            cursor.execute("SELECT id FROM duelistas WHERE nome = %s", (nome,))
            duelista = cursor.fetchone()

            if not duelista:
                return False, "nao_encontrado"

            cursor.execute(
                "SELECT COUNT(*) AS total FROM torneio_participantes WHERE duelista_id = %s",
                (duelista['id'],)
            )
            total_participacoes = cursor.fetchone()['total']

            if total_participacoes > 0:
                return False, total_participacoes

            cursor.execute("DELETE FROM duelistas WHERE id = %s", (duelista['id'],))
            conexao.commit()
            return True, 0
        except Exception as e:
            conexao.rollback()
            raise e
        finally:
            conexao.close()

    def excluir_torneio(self, torneio_id):
        """Exclui um torneio e reverte atomicamente os acumulados dos participantes em `duelistas`."""
        conexao = self.conectar_bd()
        try:
            cursor = conexao.cursor(dictionary=True)
            cursor.execute(
                """
                SELECT duelista_id, vitorias, derrotas, empates, pontos_obtidos
                FROM torneio_participantes
                WHERE torneio_id = %s
                """,
                (torneio_id,),
            )
            participantes = cursor.fetchall() or []

            cursor.execute("DELETE FROM torneios WHERE id = %s", (torneio_id,))

            for p in participantes:
                cursor.execute(
                    """
                    UPDATE duelistas
                    SET vitorias = GREATEST(vitorias - %s, 0),
                        derrotas = GREATEST(derrotas - %s, 0),
                        empates = GREATEST(empates - %s, 0),
                        participacao = GREATEST(participacao - 1, 0),
                        pontos = GREATEST(pontos - %s, 0)
                    WHERE id = %s
                    """,
                    (
                        int(p['vitorias']),
                        int(p['derrotas']),
                        int(p['empates']),
                        int(p['pontos_obtidos']),
                        int(p['duelista_id']),
                    ),
                )

            conexao.commit()
        except Exception as e:
            conexao.rollback()
            raise e
        finally:
            conexao.close()

    def listar_participantes_torneio(self, torneio_id):
        def executar_consulta():
            conexao = self.conectar_bd()
            try:
                cursor = conexao.cursor(dictionary=True)
                sql = """
                    SELECT tp.id as tp_id, d.nome, d.ativo, tp.vitorias, tp.derrotas, tp.empates, tp.pontos_obtidos,
                           tp.topou_torneio, tp.colocacao_top
                    FROM torneio_participantes tp
                    JOIN duelistas d ON tp.duelista_id = d.id
                    WHERE tp.torneio_id = %s
                    ORDER BY
                        CASE WHEN tp.topou_torneio = 1 AND tp.colocacao_top IS NOT NULL THEN 0 ELSE 1 END,
                        CASE WHEN tp.topou_torneio = 1 AND tp.colocacao_top IS NOT NULL THEN tp.colocacao_top ELSE 9999 END,
                        tp.pontos_obtidos DESC,
                        tp.vitorias DESC,
                        tp.derrotas ASC,
                        d.nome ASC
                """
                cursor.execute(sql, (torneio_id,))
                return cursor.fetchall()
            finally:
                conexao.close()

        try:
            return executar_consulta()
        except mysql.connector.Error as e:
            if e.errno in (errorcode.ER_NO_SUCH_TABLE, errorcode.ER_BAD_FIELD_ERROR):
                self.garantir_estrutura_bd()
                return executar_consulta()
            raise
            
    def adicionar_participante_torneio(self, torneio_id, nome, vitorias, derrotas, empates, topou_torneio=False, colocacao_top=None):
        """
        Registra ou atualiza a participação e desempenho de um duelista em um torneio específico.

        Arquitetura de Dados e Cálculo de Pontos:
        - Granularidade Primária (`torneio_participantes`): Cada registro nesta tabela representa
          o histórico detalhado do duelista em um evento específico, com a pontuação calculada por:
              pontos_torneio = (vitorias * 3) + empates + 1
          onde cada vitória concede 3 pontos, empates concedem 1 ponto e +1 ponto representa
          o incentivo de participação no torneio.
        - Snapshot Agregado (`duelistas`): A tabela `duelistas` atua como uma visão materializada
          consolidada com o somatório de vitórias, derrotas, empates, participações e pontos totais:
              pontos = (vitorias * 3) + empates + participacao
        - Sincronização Incremental:
          * Novo participante no torneio: insere em `torneio_participantes` e incrementa
            os totais na tabela `duelistas` (+vitorias, +derrotas, +empates, +1 participacao, +pontos_torneio).
          * Atualização/Edição de participante existente: atualiza `torneio_participantes` e reflete
            apenas o delta/diferença na tabela `duelistas`, preservando a consistência dos dados
            sem necessidade de recálculo em massa de todo o histórico.
        """
        def executar_operacao():
            conexao = self.conectar_bd()
            try:
                cursor = conexao.cursor(dictionary=True)

                # Garante que o duelista existe na base global
                cursor.execute("SELECT * FROM duelistas WHERE nome = %s", (nome,))
                duelista = cursor.fetchone()

                if not duelista:
                    # Insere caso não exista, com 0 em tudo, na mesma transação para garantir atomicidade
                    cursor.execute(
                        "INSERT INTO duelistas (nome, vitorias, derrotas, empates, participacao, pontos, ativo) VALUES (%s, 0, 0, 0, 0, 0, 1)",
                        (nome,)
                    )
                    cursor.execute("SELECT * FROM duelistas WHERE nome = %s", (nome,))
                    duelista = cursor.fetchone()

                    # Nao tem histórico nesse torneio pq acabou de ser criado
                    hist_torneio = None
                else:
                    # Verifica se o jogador já estava nesse torneio
                    cursor.execute("SELECT * FROM torneio_participantes WHERE torneio_id = %s AND duelista_id = %s", (torneio_id, duelista['id']))
                    hist_torneio = cursor.fetchone()

                pontos_torneio_novos = (vitorias * 3) + empates + 1

                if hist_torneio:
                    # O cara já estava nesse torneio, então queremos SUBSTITUIR/EDITAR o placar dele.
                    # Para não inflar os pontos globais, calculamos a diferença:
                    diff_v = vitorias - hist_torneio['vitorias']
                    diff_d = derrotas - hist_torneio['derrotas']
                    diff_e = empates - hist_torneio['empates']
                    diff_p = (diff_v * 3) + diff_e # A participacao nao muda
                    # Participação global não muda, porque ele já participava desse torneio.

                    # 1. Update no torneio (substituindo pontos e placar)
                    cursor.execute("""
                        UPDATE torneio_participantes
                        SET vitorias = %s,
                            derrotas = %s,
                            empates = %s,
                            pontos_obtidos = %s,
                            topou_torneio = %s,
                            colocacao_top = %s
                        WHERE id = %s
                    """, (vitorias, derrotas, empates, pontos_torneio_novos, int(bool(topou_torneio)), colocacao_top, hist_torneio['id']))

                    # 2. Update global do duelista com as diferenças (recálculo dos pontos totais)
                    # reativando o duelista caso estivesse inativo
                    cursor.execute("""
                        UPDATE duelistas
                        SET vitorias = vitorias + %s,
                            derrotas = derrotas + %s,
                            empates = empates + %s,
                            pontos = pontos + %s,
                            ativo = 1
                        WHERE id = %s
                    """, (diff_v, diff_d, diff_e, diff_p, duelista['id']))
                else:
                    # O cara já existia no BD (ou acabou de ser criado vazio) mas é NOVO nesse torneio
                    # 1. Insert no torneio
                    cursor.execute("""
                        INSERT INTO torneio_participantes (
                            torneio_id, duelista_id, vitorias, derrotas, empates, pontos_obtidos, topou_torneio, colocacao_top
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    """, (torneio_id, duelista['id'], vitorias, derrotas, empates, pontos_torneio_novos, int(bool(topou_torneio)), colocacao_top))

                    # 2. Update global do duelista adicionando os novos stats e +1 participacao
                    cursor.execute("""
                        UPDATE duelistas
                        SET vitorias = vitorias + %s,
                            derrotas = derrotas + %s,
                            empates = empates + %s,
                            participacao = participacao + 1,
                            pontos = pontos + %s,
                            ativo = 1
                        WHERE id = %s
                    """, (vitorias, derrotas, empates, pontos_torneio_novos, duelista['id']))

                conexao.commit()
            except Exception:
                conexao.rollback()
                raise
            finally:
                conexao.close()

        try:
            executar_operacao()
        except mysql.connector.Error as e:
            if e.errno in (errorcode.ER_NO_SUCH_TABLE, errorcode.ER_BAD_FIELD_ERROR):
                self.garantir_estrutura_bd()
                executar_operacao()
                return
            raise

    def obter_estatisticas_dashboard(self, incluir_inativos=False, temporada_id=None, data_inicio=None, data_fim=None):
        """
        Retorna estatísticas consolidadas e o ranking para exibição no dashboard principal.

        Arquitetura de Dados e Cálculo de Pontos:
        - Visão Geral (`is_geral`):
          Utiliza a tabela `duelistas` como snapshot agregado pré-calculado
          (pontos = (vitorias * 3) + empates + participacao), otimizando a performance
          de consultas globais sem a necessidade de agregação dinâmica de todos os eventos.
        - Visão Filtrada (por Temporada ou Intervalo de Datas):
          Recorre à granularidade primária `torneio_participantes`, agrupando os torneios
          do filtro correspondente. Os pontos são calculados dinamicamente via
          `COALESCE(SUM(tp_f.pontos_obtidos), 0) AS pontos`, onde cada evento segue rigorosamente
          a fórmula oficial `pontos_torneio = (vitorias * 3) + empates + 1`.
        - Critérios de Desempate no Ranking:
          1º Pontos (decrescente)
          2º Derrotas (crescente)
          3º Nome (alfabético/case-insensitive)
        """
        def percentual(numerador, denominador):
            if not denominador:
                return 0.0
            return round((numerador / denominador) * 100, 2)

        min_participacoes_win_rate = 2

        def executar_consulta():
            conexao = self.conectar_bd()
            try:
                cursor = conexao.cursor(dictionary=True)

                filtro_status = "" if incluir_inativos else "WHERE d.ativo = 1"
                
                is_geral = temporada_id == 'geral' or (not temporada_id and not data_inicio and not data_fim)

                if is_geral:
                    resumo_sql = f"""
                        SELECT
                            COUNT(*) AS total_duelistas,
                            COALESCE(SUM(d.vitorias), 0) AS total_vitorias,
                            COALESCE(SUM(d.derrotas), 0) AS total_derrotas,
                            COALESCE(SUM(d.empates), 0) AS total_empates,
                            COALESCE(SUM(tp.tops), 0) AS total_tops,
                            COALESCE(SUM(tp.campeonatos), 0) AS total_campeonatos
                        FROM duelistas d
                        LEFT JOIN (
                            SELECT
                                duelista_id,
                                SUM(CASE WHEN topou_torneio = 1 THEN 1 ELSE 0 END) AS tops,
                                SUM(CASE WHEN colocacao_top = 1 THEN 1 ELSE 0 END) AS campeonatos
                            FROM torneio_participantes
                            GROUP BY duelista_id
                        ) tp ON tp.duelista_id = d.id
                        {filtro_status}
                    """
                    cursor.execute(resumo_sql)
                    resumo = cursor.fetchone() or {}

                    duelistas_sql = f"""
                        SELECT
                            d.id,
                            d.nome,
                            d.vitorias,
                            d.derrotas,
                            d.empates,
                            d.participacao,
                            d.pontos,
                            d.ativo,
                            COALESCE(tp.tops, 0) AS tops,
                            COALESCE(tp.campeonatos, 0) AS campeonatos
                        FROM duelistas d
                        LEFT JOIN (
                            SELECT
                                duelista_id,
                                SUM(CASE WHEN topou_torneio = 1 THEN 1 ELSE 0 END) AS tops,
                                SUM(CASE WHEN colocacao_top = 1 THEN 1 ELSE 0 END) AS campeonatos
                            FROM torneio_participantes
                            GROUP BY duelista_id
                        ) tp ON tp.duelista_id = d.id
                        {filtro_status}
                        ORDER BY d.pontos DESC, d.derrotas ASC, d.nome ASC
                    """
                    cursor.execute(duelistas_sql)
                    duelistas = cursor.fetchall()
                else:
                    filtro_torneio = []
                    params_torneio = []
                    if temporada_id and temporada_id != 'geral':
                        filtro_torneio.append("t.temporada_id = %s")
                        params_torneio.append(temporada_id)
                    if data_inicio:
                        filtro_torneio.append("t.data >= %s")
                        params_torneio.append(data_inicio)
                    if data_fim:
                        filtro_torneio.append("t.data <= %s")
                        params_torneio.append(data_fim)
                        
                    where_torneio = " AND ".join(filtro_torneio) if filtro_torneio else "1=1"
                    
                    resumo_sql = f"""
                        SELECT
                            COUNT(DISTINCT tp.duelista_id) AS total_duelistas,
                            COALESCE(SUM(tp.vitorias), 0) AS total_vitorias,
                            COALESCE(SUM(tp.derrotas), 0) AS total_derrotas,
                            COALESCE(SUM(tp.empates), 0) AS total_empates,
                            COALESCE(SUM(CASE WHEN tp.topou_torneio = 1 THEN 1 ELSE 0 END), 0) AS total_tops,
                            COALESCE(SUM(CASE WHEN tp.colocacao_top = 1 THEN 1 ELSE 0 END), 0) AS total_campeonatos
                        FROM torneio_participantes tp
                        JOIN torneios t ON t.id = tp.torneio_id
                        JOIN duelistas d ON d.id = tp.duelista_id
                        WHERE {where_torneio} {"AND d.ativo = 1" if not incluir_inativos else ""}
                    """
                    cursor.execute(resumo_sql, params_torneio)
                    resumo = cursor.fetchone() or {}
                    
                    # Subquery garante que apenas as participações do filtro entrem nos SUM()
                    duelistas_sql = f"""
                        SELECT
                            d.id,
                            d.nome,
                            COALESCE(SUM(tp_f.vitorias), 0) AS vitorias,
                            COALESCE(SUM(tp_f.derrotas), 0) AS derrotas,
                            COALESCE(SUM(tp_f.empates), 0) AS empates,
                            COUNT(tp_f.torneio_id) AS participacao,
                            COALESCE(SUM(tp_f.pontos_obtidos), 0) AS pontos,
                            d.ativo,
                            COALESCE(SUM(CASE WHEN tp_f.topou_torneio = 1 THEN 1 ELSE 0 END), 0) AS tops,
                            COALESCE(SUM(CASE WHEN tp_f.colocacao_top = 1 THEN 1 ELSE 0 END), 0) AS campeonatos
                        FROM duelistas d
                        LEFT JOIN (
                            SELECT tp.*
                            FROM torneio_participantes tp
                            JOIN torneios t ON t.id = tp.torneio_id
                            WHERE {where_torneio}
                        ) tp_f ON tp_f.duelista_id = d.id
                        {filtro_status}
                        GROUP BY d.id, d.nome, d.ativo
                        ORDER BY pontos DESC, derrotas ASC, d.nome ASC
                    """
                    cursor.execute(duelistas_sql, params_torneio)
                    duelistas = cursor.fetchall()

                # Apenas duelistas que participaram de ao menos um torneio no filtro
                duelistas = [d for d in duelistas if int(d.get('participacao', 0)) > 0]

                for idx, duelista in enumerate(duelistas, start=1):
                    partidas = int(duelista['vitorias']) + int(duelista['derrotas']) + int(duelista['empates'])
                    duelista['partidas'] = partidas
                    duelista['win_rate'] = percentual(int(duelista['vitorias']), partidas)
                    duelista['taxa_conversao_top_titulo'] = percentual(int(duelista['campeonatos']), int(duelista['tops']))
                    duelista['posicao_ranking'] = idx

                total_vitorias = int(resumo.get('total_vitorias', 0) or 0)
                total_derrotas = int(resumo.get('total_derrotas', 0) or 0)
                total_empates = int(resumo.get('total_empates', 0) or 0)
                total_tops = int(resumo.get('total_tops', 0) or 0)
                total_campeonatos = int(resumo.get('total_campeonatos', 0) or 0)
                total_partidas = total_vitorias + total_derrotas + total_empates

                resumo_formatado = {
                    'total_duelistas': len(duelistas),
                    'total_partidas': total_partidas,
                    'total_vitorias': total_vitorias,
                    'total_derrotas': total_derrotas,
                    'total_empates': total_empates,
                    'total_tops': total_tops,
                    'total_campeonatos': total_campeonatos,
                    'win_rate_geral': percentual(total_vitorias, total_partidas),
                    'taxa_conversao_top_titulo_geral': percentual(total_campeonatos, total_tops),
                    'min_participacoes_win_rate': min_participacoes_win_rate,
                }

                lider_maior_win_rate = None
                duelistas_com_partidas = [
                    d for d in duelistas
                    if d['partidas'] > 0 and int(d.get('participacao', 0)) >= min_participacoes_win_rate
                ]
                if duelistas_com_partidas:
                    lider_maior_win_rate = max(
                        duelistas_com_partidas,
                        key=lambda d: (d['win_rate'], d['partidas'], d['vitorias'])
                    )

                lider_mais_tops = max(duelistas, key=lambda d: (d['tops'], d['campeonatos'], d['pontos']), default=None)
                lider_mais_campeonatos = max(duelistas, key=lambda d: (d['campeonatos'], d['tops'], d['pontos']), default=None)

                return {
                    'resumo': resumo_formatado,
                    'lideres': {
                        'maior_win_rate': lider_maior_win_rate,
                        'mais_tops': lider_mais_tops,
                        'mais_campeonatos': lider_mais_campeonatos,
                    },
                    'duelistas': duelistas,
                }
            finally:
                conexao.close()

        try:
            return executar_consulta()
        except mysql.connector.Error as e:
            if e.errno in (errorcode.ER_NO_SUCH_TABLE, errorcode.ER_BAD_FIELD_ERROR):
                self.garantir_estrutura_bd()
                return executar_consulta()
            raise

    def obter_estatisticas_duelista(self, nome_duelista, temporada_id=None, data_inicio=None, data_fim=None):
        """
        Retorna as métricas detalhadas, ranking relativo e histórico cronológico de um duelista.

        Arquitetura de Dados e Cálculo de Pontos:
        - Granularidade Primária e Histórico:
          O histórico detalhado de participações é recuperado a partir de `torneio_participantes`,
          onde cada evento reflete o desempenho e a pontuação obtida:
              pontos_torneio = (vitorias * 3) + empates + 1
        - Métricas Globais vs Filtradas:
          * No modo geral (`is_geral`), as estatísticas consolidadas e a pontuação do duelista
            provêm do snapshot agregado da tabela `duelistas` (pontos = vitorias * 3 + empates + participacao).
          * No modo filtrado (por temporada ou período), os dados são totalizados via
            `COALESCE(SUM(tp_f.pontos_obtidos), 0) AS pontos` sobre os eventos pertinentes.
        - Posição no Ranking da Liga:
          A colocação do duelista é determinada ordenando os concorrentes sob as mesmas regras:
          1º Pontos (decrescente)
          2º Derrotas (crescente)
          3º Nome (alfabético/case-insensitive)
        """
        def percentual(numerador, denominador):
            if not denominador:
                return 0.0
            return round((numerador / denominador) * 100, 2)

        def executar_consulta():
            conexao = self.conectar_bd()
            try:
                cursor = conexao.cursor(dictionary=True)
                
                is_geral = temporada_id == 'geral' or (not temporada_id and not data_inicio and not data_fim)
                
                filtro_torneio = []
                params_torneio = []
                if not is_geral:
                    if temporada_id and temporada_id != 'geral':
                        filtro_torneio.append("t.temporada_id = %s")
                        params_torneio.append(temporada_id)
                    if data_inicio:
                        filtro_torneio.append("t.data >= %s")
                        params_torneio.append(data_inicio)
                    if data_fim:
                        filtro_torneio.append("t.data <= %s")
                        params_torneio.append(data_fim)
                
                where_torneio = " AND ".join(filtro_torneio) if filtro_torneio else "1=1"

                if is_geral:
                    cursor.execute(
                        """
                        SELECT
                            d.id,
                            d.nome,
                            d.vitorias,
                            d.derrotas,
                            d.empates,
                            d.participacao,
                            d.pontos,
                            d.ativo,
                            COALESCE(tp.tops, 0) AS tops,
                            COALESCE(tp.campeonatos, 0) AS campeonatos
                        FROM duelistas d
                        LEFT JOIN (
                            SELECT
                                duelista_id,
                                SUM(CASE WHEN topou_torneio = 1 THEN 1 ELSE 0 END) AS tops,
                                SUM(CASE WHEN colocacao_top = 1 THEN 1 ELSE 0 END) AS campeonatos
                            FROM torneio_participantes
                            GROUP BY duelista_id
                        ) tp ON tp.duelista_id = d.id
                        WHERE LOWER(d.nome) = LOWER(%s)
                        LIMIT 1
                        """,
                        (nome_duelista,),
                    )
                    duelista = cursor.fetchone()
                else:
                    cursor.execute(
                        f"""
                        SELECT
                            d.id,
                            d.nome,
                            COALESCE(SUM(tp_f.vitorias), 0) AS vitorias,
                            COALESCE(SUM(tp_f.derrotas), 0) AS derrotas,
                            COALESCE(SUM(tp_f.empates), 0) AS empates,
                            COUNT(tp_f.torneio_id) AS participacao,
                            COALESCE(SUM(tp_f.pontos_obtidos), 0) AS pontos,
                            d.ativo,
                            COALESCE(SUM(CASE WHEN tp_f.topou_torneio = 1 THEN 1 ELSE 0 END), 0) AS tops,
                            COALESCE(SUM(CASE WHEN tp_f.colocacao_top = 1 THEN 1 ELSE 0 END), 0) AS campeonatos
                        FROM duelistas d
                        LEFT JOIN (
                            SELECT tp.*
                            FROM torneio_participantes tp
                            JOIN torneios t ON t.id = tp.torneio_id
                            WHERE {where_torneio}
                        ) tp_f ON tp_f.duelista_id = d.id
                        WHERE LOWER(d.nome) = LOWER(%s)
                        GROUP BY d.id, d.nome, d.ativo
                        LIMIT 1
                        """,
                        tuple(params_torneio + [nome_duelista]),
                    )
                    duelista = cursor.fetchone()

                if not duelista:
                    return None

                hist_params = [duelista['id']]
                hist_where = ""
                if not is_geral:
                    hist_where = f" AND {where_torneio}"
                    hist_params = [duelista['id']] + params_torneio

                cursor.execute(
                    f"""
                    SELECT
                        t.id AS torneio_id,
                        t.nome AS torneio_nome,
                        t.data AS torneio_data,
                        t.rodadas,
                        tp.vitorias,
                        tp.derrotas,
                        tp.empates,
                        tp.pontos_obtidos,
                        tp.topou_torneio,
                        tp.colocacao_top
                    FROM torneio_participantes tp
                    JOIN torneios t ON t.id = tp.torneio_id
                    WHERE tp.duelista_id = %s {hist_where}
                    ORDER BY t.data DESC, t.id DESC
                    """,
                    tuple(hist_params),
                )
                historico = cursor.fetchall()

                posicoes_por_torneio = {}
                if historico:
                    torneio_ids = [int(ev['torneio_id']) for ev in historico]
                    placeholders = ", ".join(["%s"] * len(torneio_ids))
                    cursor.execute(
                        f"""
                        SELECT tp.torneio_id, d.nome
                        FROM torneio_participantes tp
                        JOIN duelistas d ON tp.duelista_id = d.id
                        WHERE tp.torneio_id IN ({placeholders})
                        ORDER BY
                            tp.torneio_id ASC,
                            CASE WHEN tp.topou_torneio = 1 AND tp.colocacao_top IS NOT NULL THEN 0 ELSE 1 END,
                            CASE WHEN tp.topou_torneio = 1 AND tp.colocacao_top IS NOT NULL THEN tp.colocacao_top ELSE 9999 END,
                            tp.pontos_obtidos DESC,
                            tp.vitorias DESC,
                            tp.derrotas ASC,
                            d.nome ASC
                        """,
                        tuple(torneio_ids),
                    )
                    linhas_ranking_torneios = cursor.fetchall() or []
                    contadores_torneio = {}
                    for linha in linhas_ranking_torneios:
                        tid = int(linha['torneio_id'])
                        contadores_torneio[tid] = contadores_torneio.get(tid, 0) + 1
                        posicoes_por_torneio[(tid, str(linha['nome']).casefold())] = contadores_torneio[tid]

                for evento in historico:
                    partidas_evento = int(evento['vitorias']) + int(evento['derrotas']) + int(evento['empates'])
                    evento['partidas'] = partidas_evento
                    evento['win_rate_evento'] = percentual(int(evento['vitorias']), partidas_evento)
                    evento['posicao_geral'] = posicoes_por_torneio.get(
                        (int(evento['torneio_id']), str(duelista['nome']).casefold())
                    )

                partidas_total = int(duelista['vitorias']) + int(duelista['derrotas']) + int(duelista['empates'])

                resumo = {
                    'partidas_total': partidas_total,
                    'win_rate_geral': percentual(int(duelista['vitorias']), partidas_total),
                    'tops': int(duelista['tops']),
                    'campeonatos': int(duelista['campeonatos']),
                    'taxa_conversao_top_titulo': percentual(int(duelista['campeonatos']), int(duelista['tops'])),
                    'qtd_torneios_historico': len(historico),
                }

                min_participacoes_win_rate = 2
                
                if is_geral:
                    cursor.execute(
                        """
                        SELECT
                            d.nome,
                            d.pontos,
                            d.derrotas,
                            d.participacao,
                            d.vitorias,
                            d.empates,
                            COALESCE(tp.tops, 0) AS tops,
                            COALESCE(tp.campeonatos, 0) AS campeonatos
                        FROM duelistas d
                        LEFT JOIN (
                            SELECT
                                duelista_id,
                                SUM(CASE WHEN topou_torneio = 1 THEN 1 ELSE 0 END) AS tops,
                                SUM(CASE WHEN colocacao_top = 1 THEN 1 ELSE 0 END) AS campeonatos
                            FROM torneio_participantes
                            GROUP BY duelista_id
                        ) tp ON tp.duelista_id = d.id
                        WHERE d.ativo = 1
                        """
                    )
                    liga_duelistas = cursor.fetchall()
                else:
                    cursor.execute(
                        f"""
                        SELECT
                            d.nome,
                            COALESCE(SUM(tp_f.vitorias), 0) AS vitorias,
                            COALESCE(SUM(tp_f.derrotas), 0) AS derrotas,
                            COALESCE(SUM(tp_f.empates), 0) AS empates,
                            COUNT(tp_f.torneio_id) AS participacao,
                            COALESCE(SUM(tp_f.pontos_obtidos), 0) AS pontos,
                            COALESCE(SUM(CASE WHEN tp_f.topou_torneio = 1 THEN 1 ELSE 0 END), 0) AS tops,
                            COALESCE(SUM(CASE WHEN tp_f.colocacao_top = 1 THEN 1 ELSE 0 END), 0) AS campeonatos
                        FROM duelistas d
                        LEFT JOIN (
                            SELECT tp.*
                            FROM torneio_participantes tp
                            JOIN torneios t ON t.id = tp.torneio_id
                            WHERE {where_torneio}
                        ) tp_f ON tp_f.duelista_id = d.id
                        WHERE d.ativo = 1
                        GROUP BY d.id, d.nome
                        """,
                        tuple(params_torneio)
                    )
                    liga_duelistas = cursor.fetchall()

                for item in liga_duelistas:
                    partidas_item = int(item['vitorias']) + int(item['derrotas']) + int(item['empates'])
                    item['partidas'] = partidas_item
                    item['win_rate'] = percentual(int(item['vitorias']), partidas_item)

                ranking_ordenado = sorted(
                    liga_duelistas,
                    key=lambda d: (-int(d['pontos']), int(d['derrotas']), str(d['nome']).casefold())
                )
                posicao_ranking = None
                for idx, item in enumerate(ranking_ordenado, start=1):
                    if str(item['nome']).casefold() == str(duelista['nome']).casefold():
                        posicao_ranking = idx
                        break

                resumo['posicao_ranking'] = posicao_ranking

                conquistas = []
                max_tops = max((int(d['tops']) for d in liga_duelistas), default=0)
                max_campeonatos = max((int(d['campeonatos']) for d in liga_duelistas), default=0)

                elegiveis_wr = [
                    d for d in liga_duelistas
                    if int(d.get('participacao', 0)) >= min_participacoes_win_rate and int(d.get('partidas', 0)) > 0
                ]
                max_win_rate = max((float(d['win_rate']) for d in elegiveis_wr), default=None)

                if posicao_ranking == 1:
                    conquistas.append({'rotulo': 'Líder do Ranking', 'icone': 'fa-crown', 'classe': 'bg-warning text-dark'})

                if int(duelista['tops']) > 0 and int(duelista['tops']) == max_tops:
                    conquistas.append({'rotulo': 'Rei do Top Cut', 'icone': 'fa-layer-group', 'classe': 'bg-info text-dark'})

                if int(duelista['campeonatos']) > 0 and int(duelista['campeonatos']) == max_campeonatos:
                    conquistas.append({'rotulo': 'Maior Campeão', 'icone': 'fa-trophy', 'classe': 'bg-primary'})

                elegivel_duelista_wr = (
                    int(duelista['participacao']) >= min_participacoes_win_rate and partidas_total > 0
                )
                if max_win_rate is not None and elegivel_duelista_wr and resumo['win_rate_geral'] == max_win_rate:
                    conquistas.append({
                        'rotulo': 'Elite Win Rate',
                        'icone': 'fa-bolt',
                        'classe': 'bg-success'
                    })

                return {
                    'duelista': duelista,
                    'resumo': resumo,
                    'historico': historico,
                    'conquistas': conquistas,
                }
            finally:
                conexao.close()

        try:
            return executar_consulta()
        except mysql.connector.Error as e:
            if e.errno in (errorcode.ER_NO_SUCH_TABLE, errorcode.ER_BAD_FIELD_ERROR):
                self.garantir_estrutura_bd()
                return executar_consulta()
            raise

    # ==========================

    # GERENCIAMENTO DE TEMPORADAS
    # ==========================

    def listar_temporadas(self):
        conexao = self.conectar_bd()
        try:
            cursor = conexao.cursor(dictionary=True)
            cursor.execute("SELECT * FROM temporadas ORDER BY data_inicio DESC, id DESC")
            return cursor.fetchall()
        finally:
            conexao.close()

    def obter_temporada_ativa(self):
        conexao = self.conectar_bd()
        try:
            cursor = conexao.cursor(dictionary=True)
            cursor.execute("SELECT * FROM temporadas WHERE ativa = 1 LIMIT 1")
            return cursor.fetchone()
        finally:
            conexao.close()

    def criar_temporada(self, nome, data_inicio, data_fim, ativa=False):
        conexao = self.conectar_bd()
        try:
            cursor = conexao.cursor()
            if ativa:
                # Desativa todas as outras
                cursor.execute("UPDATE temporadas SET ativa = 0")
            
            sql = "INSERT INTO temporadas (nome, data_inicio, data_fim, ativa) VALUES (%s, %s, %s, %s)"
            cursor.execute(sql, (nome, data_inicio or None, data_fim or None, int(ativa)))
            conexao.commit()
            return cursor.lastrowid
        except Exception as e:
            conexao.rollback()
            raise e
        finally:
            conexao.close()

    def atualizar_temporada(self, id, nome, data_inicio, data_fim, ativa=False):
        conexao = self.conectar_bd()
        try:
            cursor = conexao.cursor()
            if ativa:
                cursor.execute("UPDATE temporadas SET ativa = 0")
            
            sql = "UPDATE temporadas SET nome = %s, data_inicio = %s, data_fim = %s, ativa = %s WHERE id = %s"
            cursor.execute(sql, (nome, data_inicio or None, data_fim or None, int(ativa), id))
            conexao.commit()
        except Exception as e:
            conexao.rollback()
            raise e
        finally:
            conexao.close()

    def definir_temporada_ativa(self, id):
        conexao = self.conectar_bd()
        try:
            cursor = conexao.cursor()
            cursor.execute("UPDATE temporadas SET ativa = 0")
            cursor.execute("UPDATE temporadas SET ativa = 1 WHERE id = %s", (id,))
            conexao.commit()
        except Exception as e:
            conexao.rollback()
            raise e
        finally:
            conexao.close()

    def excluir_temporada(self, id):
        """Exclui uma temporada. Os torneios vinculados ficam com temporada_id = NULL (FK ON DELETE SET NULL)."""
        conexao = self.conectar_bd()
        try:
            cursor = conexao.cursor()
            cursor.execute("DELETE FROM temporadas WHERE id = %s", (id,))
            conexao.commit()
        except Exception as e:
            conexao.rollback()
            raise e
        finally:
            conexao.close()

    # ==========================

    # GERENCIAMENTO DE TORNEIOS (EDIÇÃO)
    # ==========================

    def atualizar_torneio(self, id, nome, rodadas, quant_duelistas, data, temporada_id):
        """Atualiza os metadados de um torneio existente."""
        conexao = self.conectar_bd()
        try:
            cursor = conexao.cursor()
            sql = """
                UPDATE torneios
                SET nome = %s,
                    rodadas = %s,
                    quant_duelistas = %s,
                    data = %s,
                    temporada_id = %s
                WHERE id = %s
            """
            cursor.execute(sql, (nome, rodadas, quant_duelistas, data, temporada_id, id))
            conexao.commit()
        except Exception as e:
            conexao.rollback()
            raise e
        finally:
            conexao.close()

    def recalcular_snapshots_duelistas(self):
        """
        Reconcilia atomicamente a tabela materializada `duelistas` a partir da fonte
        da verdade `torneio_participantes`, eliminando qualquer drift histórico.
        """
        conexao = self.conectar_bd()
        try:
            cursor = conexao.cursor()
            cursor.execute(
                """
                UPDATE duelistas d
                LEFT JOIN (
                    SELECT
                        duelista_id,
                        COALESCE(SUM(vitorias), 0) AS total_vitorias,
                        COALESCE(SUM(derrotas), 0) AS total_derrotas,
                        COALESCE(SUM(empates), 0) AS total_empates,
                        COUNT(torneio_id) AS total_participacao,
                        COALESCE(SUM(pontos_obtidos), 0) AS total_pontos
                    FROM torneio_participantes
                    GROUP BY duelista_id
                ) agg ON agg.duelista_id = d.id
                SET
                    d.vitorias = COALESCE(agg.total_vitorias, 0),
                    d.derrotas = COALESCE(agg.total_derrotas, 0),
                    d.empates = COALESCE(agg.total_empates, 0),
                    d.participacao = COALESCE(agg.total_participacao, 0),
                    d.pontos = COALESCE(agg.total_pontos, 0)
                """
            )
            afetados = cursor.rowcount if cursor.rowcount is not None and cursor.rowcount >= 0 else 0
            conexao.commit()
            return afetados
        except Exception as e:
            conexao.rollback()
            raise e
        finally:
            conexao.close()

