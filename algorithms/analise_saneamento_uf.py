# -*- coding: utf-8 -*-
import os
import re
import glob
import zipfile
import tempfile
import urllib.request
from urllib.parse import urljoin, unquote
import pandas as pd

from qgis.PyQt.QtCore import QCoreApplication, QVariant
from qgis.PyQt.QtGui import QFont, QColor, QIcon, QPixmap, QPainter, QLinearGradient
from qgis.core import (
    QgsVectorLayer,
    QgsField,
    QgsFields,
    QgsFeature,
    QgsWkbTypes,
    QgsGraduatedSymbolRenderer,
    QgsClassificationJenks,
    QgsClassificationQuantile,
    QgsClassificationEqualInterval,
    QgsStyle,
    QgsPalLayerSettings,
    QgsTextFormat,
    QgsTextBufferSettings,
    QgsVectorLayerSimpleLabeling,
    QgsProcessing,
    QgsProcessingAlgorithm,
    QgsProcessingParameterEnum,
    QgsProcessingParameterNumber,
    QgsProcessingParameterBoolean,
    QgsProcessingParameterFeatureSink,
    QgsProcessingParameterFileDestination,
    QgsProcessingLayerPostProcessorInterface,
    QgsProcessingException
)


class EstilizadorCamadaSaneamentoPostProcessor(QgsProcessingLayerPostProcessorInterface):
    def __init__(self, campo_simbologia, idx_metodo, num_classes, nome_rampa, inverter_cores, nome_camada):
        super().__init__()
        self.campo_simbologia = campo_simbologia
        self.idx_metodo = idx_metodo
        self.num_classes = num_classes
        self.nome_rampa = nome_rampa
        self.inverter_cores = inverter_cores
        self.nome_camada = nome_camada

    def postProcessLayer(self, layer, context, feedback):
        if not isinstance(layer, QgsVectorLayer) or not layer.isValid():
            return

        layer.setName(self.nome_camada)
        renderizador = QgsGraduatedSymbolRenderer(self.campo_simbologia)

        if self.idx_metodo == 0:
            renderizador.setClassificationMethod(QgsClassificationJenks())
        elif self.idx_metodo == 1:
            renderizador.setClassificationMethod(QgsClassificationQuantile())
        else:
            renderizador.setClassificationMethod(QgsClassificationEqualInterval())

        rampa_cores = QgsStyle.defaultStyle().colorRamp(self.nome_rampa)
        if rampa_cores is None:
            rampa_cores = QgsStyle.defaultStyle().colorRamp("RdYlBu")
        if self.inverter_cores:
            rampa_cores.invert()

        renderizador.setSourceColorRamp(rampa_cores)
        renderizador.updateClasses(layer, self.num_classes)
        layer.setRenderer(renderizador)

        config_rotulo = QgsPalLayerSettings()
        config_rotulo.fieldName = "NM_MUN"
        config_rotulo.enabled = True

        formato_texto = QgsTextFormat()
        formato_texto.setFont(QFont("Arial", 9))
        formato_texto.setSize(9)
        formato_texto.setColor(QColor("white"))

        buffer_texto = QgsTextBufferSettings()
        buffer_texto.setEnabled(True)
        buffer_texto.setSize(1.0)
        buffer_texto.setColor(QColor("black"))

        formato_texto.setBuffer(buffer_texto)
        config_rotulo.setFormat(formato_texto)

        layer.setLabeling(QgsVectorLayerSimpleLabeling(config_rotulo))
        layer.setLabelsEnabled(True)
        layer.triggerRepaint()


class AnaliseSaneamentoIBGEAlgorithm(QgsProcessingAlgorithm):
    """
    Algoritmo de Processamento para download automático da malha municipal (2022)
    e das tabelas de Características dos Domicílios (Partes 1 e 2) do Censo 2022 (IBGE),
    calculando indicadores de abastecimento de água, esgotamento sanitário,
    coleta de lixo, banheiro exclusivo e déficit de saneamento básico.
    """

    INPUT_UF = "INPUT_UF"
    INPUT_INDICADOR = "INPUT_INDICADOR"
    INPUT_METODO = "INPUT_METODO"
    INPUT_CLASSES = "INPUT_CLASSES"
    INPUT_COLOR_RAMP = "INPUT_COLOR_RAMP"
    INPUT_INVERTER_CORES = "INPUT_INVERTER_CORES"
    OUTPUT = "OUTPUT"
    OUTPUT_HTML = "OUTPUT_HTML"

    ESTADOS = [
        ("AC", "Acre", "12"), ("AL", "Alagoas", "27"), ("AP", "Amapá", "16"),
        ("AM", "Amazonas", "13"), ("BA", "Bahia", "29"), ("CE", "Ceará", "23"),
        ("DF", "Distrito Federal", "53"), ("ES", "Espírito Santo", "32"), ("GO", "Goiás", "52"),
        ("MA", "Maranhão", "21"), ("MT", "Mato Grosso", "51"), ("MS", "Mato Grosso do Sul", "50"),
        ("MG", "Minas Gerais", "31"), ("PA", "Pará", "15"), ("PB", "Paraíba", "25"),
        ("PR", "Paraná", "41"), ("PE", "Pernambuco", "26"), ("PI", "Piauí", "22"),
        ("RJ", "Rio de Janeiro", "33"), ("RN", "Rio Grande do Norte", "24"), ("RS", "Rio Grande do Sul", "43"),
        ("RO", "Rondônia", "11"), ("RR", "Roraima", "14"), ("SC", "Santa Catarina", "42"),
        ("SP", "São Paulo", "35"), ("SE", "Sergipe", "28"), ("TO", "Tocantins", "17"),
    ]

    INDICADORES = [
        ("IND_SAN_AD", "Índice Geral de Saneamento Adequado (%)"),
        ("DEF_SAN_PC", "Déficit Sintético de Saneamento Básico (%)"),
        ("AGUA_RED_P", "Abastecimento de Água por Rede Geral (%)"),
        ("ESG_ADEQ_P", "Esgotamento Sanitário Adequado - Rede/Fossa Ligada (%)"),
        ("LIXO_COL_P", "Coleta Direta de Lixo por Serviço de Limpeza (%)"),
        ("BANH_EXC_P", "Domicílios com Banheiro de Uso Exclusivo (%)"),
        ("DIF_UF_PP", "Diferença do Saneamento Adequado vs. Média Estadual (p.p.)"),
    ]

    METODOS_CLASSIFICACAO = [
        "Quebras Naturais (Jenks)",
        "Quantil (Contagem Igual)",
        "Intervalo Igual",
    ]

    ESCALAS_CORES = [
        ("RdYlBu", "RdYlBu (Divergente: Vermelho -> Amarelo -> Azul)"),
        ("YlGnBu", "YlGnBu (Amarelo -> Verde -> Azul)"),
        ("Viridis", "Viridis (Roxo -> Verde -> Amarelo)"),
        ("Plasma", "Plasma (Roxo -> Rosa -> Amarelo)"),
        ("Blues", "Blues (Tons de Azul)"),
        ("Greens", "Greens (Tons de Verde)"),
        ("Oranges", "Oranges (Tons de Laranja)"),
        ("Reds", "Reds (Tons de Vermelho)"),
        ("YlOrRd", "YlOrRd (Amarelo -> Laranja -> Vermelho)"),
        ("PuBuGn", "PuBuGn (Roxo -> Azul -> Verde)"),
        ("Spectral", "Spectral (Divergente: Vermelho -> Amarelo -> Azul)"),
        ("RdYlGn", "RdYlGn (Divergente: Vermelho -> Amarelo -> Verde)"),
    ]

    def __init__(self):
        super().__init__()
        self.post_processor = None

    def tr(self, string):
        return QCoreApplication.translate("DadosIBGE", string)

    def createInstance(self):
        return AnaliseSaneamentoIBGEAlgorithm()

    def name(self):
        return "analise_saneamento_ibge_uf"

    def displayName(self):
        return self.tr("Análise de Saneamento Básico e Domicílios por UF (Censo 2022)")

    def group(self):
        return self.tr("Censo Demográfico 2022")

    def groupId(self):
        return "censo_2022"

    def icon(self):
        return QIcon(os.path.join(os.path.dirname(__file__), "icon_saneamento.png"))

    def shortHelpString(self):
        return self.tr(
            "<h3>O que a ferramenta faz</h3> "
            "<p>Compara a cobertura de serviços de saneamento e a presença de banheiro de uso exclusivo nos municípios de uma Unidade da Federação (UF), com dados do Censo Demográfico 2022.</p> "
            "<ol> "
            "<li>Localiza no servidor do IBGE as tabelas nacionais de Características dos Domicílios (Partes 1 e 2) e baixa os arquivos necessários junto com a malha municipal de 2022 da UF selecionada. Reaproveita arquivos ZIP válidos do cache temporário quando disponíveis.</li> "
            "<li>Reúne as variáveis das duas tabelas, filtra os registros da UF e calcula os indicadores municipais.</li> "
            "<li>Associa os indicadores aos polígonos da malha pelo código IBGE do município (<code>CD_MUN</code>). Os municípios sem correspondência nas tabelas permanecem na camada com os novos campos vazios.</li> "
            "</ol> "
            "<h3>Como configurar o mapa</h3> "
            "<ul> "
            "<li><b>Unidade da Federação.</b> Selecione o estado ou o Distrito Federal.</li> "
            "<li><b>Indicador para Simbologia Temática.</b> Escolha qual dos sete indicadores define as cores do mapa. Todos são incluídos na tabela de atributos.</li> "
            "<li><b>Método de Classificação das Classes.</b> Quebras Naturais (Jenks) procura agrupar valores semelhantes. Quantil procura distribuir os municípios em classes com contagens semelhantes. Intervalo Igual divide a faixa de valores em classes de mesma largura.</li> "
            "<li><b>Número de Classes.</b> Escolha de 2 a 12 classes. O padrão é 5.</li> "
            "<li><b>Escala de Cores.</b> Escolha a rampa e use a opção <b>Inverter escala de cores</b> para trocar a ordem das cores, se desejar.</li> "
            "</ul> "
            "<h3>Como interpretar os indicadores</h3> "
            "<p>Os quatro percentuais de cobertura usam como denominador o total de domicílios particulares permanentes ocupados, disponível no campo <code>DOM_OCUP</code>. O cálculo divide a contagem da categoria pelo total e multiplica por 100. Um campo vazio indica ausência de valor calculado.</p> "
            "<ul> "
            "<li><code>AGUA_RED_P</code> <b>Água por rede geral (%).</b> Parcela dos domicílios abastecidos pela rede geral de distribuição.</li> "
            "<li><code>ESG_ADEQ_P</code> <b>Esgotamento sanitário adequado segundo o critério da ferramenta (%).</b> Soma os domicílios com esgoto por rede geral ou pluvial e os domicílios com fossa séptica ligada à rede.</li> "
            "<li><code>LIXO_COL_P</code> <b>Coleta direta de lixo (%).</b> Parcela dos domicílios cujo lixo é coletado diretamente pelo serviço de limpeza.</li> "
            "<li><code>BANH_EXC_P</code> <b>Banheiro de uso exclusivo (%).</b> Parcela dos domicílios com banheiro de uso exclusivo, com chuveiro e vaso sanitário.</li> "
            "<li><code>IND_SAN_AD</code> <b>Índice Geral de Saneamento Adequado (%).</b> Média simples dos percentuais disponíveis de água por rede geral, esgotamento adequado e coleta direta de lixo. O índice resume coberturas individuais. A presença de banheiro é apresentada em campo próprio, e a cobertura simultânea dos três serviços exigiria dados sobre os mesmos domicílios.</li> "
            "<li><code>DEF_SAN_PC</code> <b>Déficit Sintético de Saneamento Básico (%).</b> Complemento do índice em relação a 100. Por exemplo, um índice de 80% corresponde a um déficit sintético de 20%.</li> "
            "<li><code>DIF_UF_PP</code> <b>Diferença em relação à média estadual (p.p.).</b> Subtrai do índice municipal a média da UF, ponderada pelo total de domicílios ocupados de cada município. Um índice municipal de 80% diante de uma média estadual de 70% equivale a 10 pontos percentuais acima da média.</li> "
            "</ul> "
            "<h3>Saídas</h3> "
            "<ul> "
            "<li><b>Camada de Municípios com Indicadores de Saneamento.</b> Pode ser temporária ou salva em arquivo. Preserva a geometria e os atributos da malha original. Ao carregar a camada no fim do processamento, o QGIS aplica a simbologia graduada e exibe os nomes dos municípios como rótulos.</li> "
            "<li><b>Relatório Estatístico de Saneamento (HTML), opcional.</b> Apresenta o total de municípios analisados, a média estadual ponderada, a mediana dos índices municipais e os municípios com o maior e o menor índice. Traz três tabelas com até cinco municípios cada, ordenadas pelos maiores índices, menores índices e maiores déficits sintéticos.</li> "
            "</ul> "
        )

    def _criar_icone_gradiente(self, nome_rampa):
        pixmap = QPixmap(64, 16)
        pixmap.fill(QColor("transparent"))
        rampa = QgsStyle.defaultStyle().colorRamp(nome_rampa)
        if rampa is not None:
            painter = QPainter(pixmap)
            gradiente = QLinearGradient(0, 0, 64, 0)
            for passo in [0.0, 0.25, 0.5, 0.75, 1.0]:
                gradiente.setColorAt(passo, rampa.color(passo))
            painter.fillRect(0, 0, 64, 16, gradiente)
            painter.end()
        return QIcon(pixmap)

    def initAlgorithm(self, config=None):
        opcoes_uf = [f"{sigla} - {nome}" for sigla, nome, _ in self.ESTADOS]
        self.addParameter(QgsProcessingParameterEnum(self.INPUT_UF, self.tr("Unidade da Federação (Estado)"), options=opcoes_uf, defaultValue=4))
        self.addParameter(QgsProcessingParameterEnum(self.INPUT_INDICADOR, self.tr("Indicador para Simbologia Temática"), options=[d for _, d in self.INDICADORES], defaultValue=0))
        self.addParameter(QgsProcessingParameterEnum(self.INPUT_METODO, self.tr("Método de Classificação das Classes"), options=self.METODOS_CLASSIFICACAO, defaultValue=0))
        self.addParameter(QgsProcessingParameterNumber(self.INPUT_CLASSES, self.tr("Número de Classes"), type=QgsProcessingParameterNumber.Integer, defaultValue=5, minValue=2, maxValue=12))

        param_cores = QgsProcessingParameterEnum(self.INPUT_COLOR_RAMP, self.tr("Escala de Cores"), options=[r for _, r in self.ESCALAS_CORES], defaultValue=0)
        try:
            param_cores.setMetadata({"widget_wrapper": {"icons": [self._criar_icone_gradiente(n) for n, _ in self.ESCALAS_CORES]}})
        except Exception:
            pass
        self.addParameter(param_cores)

        self.addParameter(QgsProcessingParameterBoolean(self.INPUT_INVERTER_CORES, self.tr("Inverter escala de cores"), defaultValue=False))
        self.addParameter(QgsProcessingParameterFeatureSink(self.OUTPUT, self.tr("Camada de Municípios com Indicadores de Saneamento"), type=QgsProcessing.TypeVectorPolygon))
        self.addParameter(QgsProcessingParameterFileDestination(self.OUTPUT_HTML, self.tr("Relatório Estatístico de Saneamento (HTML)"), fileFilter="Arquivos HTML (*.html)", optional=True))

    def _descobrir_urls_domicilios_ibge(self, feedback):
        """
        Consulta o índice do diretório oficial do IBGE para localizar dinamicamente
        os arquivos ZIP de Características dos Domicílios Parte 1 (total de domicílios V00001)
        e Parte 2 (água V00111, esgoto V00309/V00310, lixo V00397 e banheiro V00494).
        """
        base_url = "https://ftp.ibge.gov.br/Censos/Censo_Demografico_2022/Agregados_por_Setores_Censitarios/Agregados_por_Municipio_xlsx/"
        req = urllib.request.Request(base_url, headers={"User-Agent": "Mozilla/5.0 (QGIS Plugin Dados IBGE)"})
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                html_dir = resp.read().decode("utf-8", errors="ignore")

            hrefs = re.findall(r'href\s*=\s*["\']([^"\']+\.zip)["\']', html_dir, re.IGNORECASE)
            partes = {1: [], 2: []}
            for h in hrefs:
                nome_limpo = os.path.basename(unquote(h))
                nome_lower = nome_limpo.lower()
                if "caracteristicas_domicilio1" in nome_lower:
                    partes[1].append((urljoin(base_url, h), nome_limpo))
                elif "caracteristicas_domicilio2" in nome_lower:
                    partes[2].append((urljoin(base_url, h), nome_limpo))

            urls_selecionadas = []
            for p in (1, 2):
                if partes[p]:
                    partes[p].sort(key=lambda x: x[1])
                    urls_selecionadas.append(partes[p][-1])
                else:
                    nome_fb = (
                        "Agregados_por_municipios_caracteristicas_domicilio1_BR_20261021.zip"
                        if p == 1
                        else "Agregados_por_municipios_caracteristicas_domicilio2_BR_20250417.zip"
                    )
                    urls_selecionadas.append((urljoin(base_url, nome_fb), nome_fb))

            for _, nome_arq in urls_selecionadas:
                feedback.pushInfo(f"Tabela identificada no servidor do IBGE: {nome_arq}")

            return urls_selecionadas
        except Exception as e:
            feedback.pushWarning(f"Aviso ao listar diretório FTP ({str(e)}). Usando URLs diretas do IBGE...")
            return [
                (urljoin(base_url, "Agregados_por_municipios_caracteristicas_domicilio1_BR_20261021.zip"), "Agregados_por_municipios_caracteristicas_domicilio1_BR_20261021.zip"),
                (urljoin(base_url, "Agregados_por_municipios_caracteristicas_domicilio2_BR_20250417.zip"), "Agregados_por_municipios_caracteristicas_domicilio2_BR_20250417.zip"),
            ]

    def baixar_e_validar_zip(self, url, destino, feedback):
        nome_arq = os.path.basename(destino)
        if os.path.exists(destino) and zipfile.is_zipfile(destino):
            feedback.pushInfo(f"Reaproveitando ZIP em cache: {nome_arq}")
            return

        feedback.pushInfo(f"Baixando {nome_arq} do servidor do IBGE...")
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (QGIS Plugin Dados IBGE)"})
        try:
            with urllib.request.urlopen(req, timeout=180) as resposta:
                if resposta.status != 200:
                    raise QgsProcessingException(f"Falha HTTP {resposta.status} ao acessar {url}")
                with open(destino, "wb") as f:
                    f.write(resposta.read())
        except Exception as e:
            raise QgsProcessingException(f"Erro de conexão ao baixar {nome_arq}: {str(e)}")

        if not zipfile.is_zipfile(destino):
            if os.path.exists(destino):
                os.remove(destino)
            raise QgsProcessingException(f"O arquivo baixado ({nome_arq}) não é um ZIP válido.")

        feedback.pushInfo(f"Download validado com sucesso: {nome_arq}")

    def _carregar_dataframe_domicilios(self, pasta_extraida, feedback):
        """
        Lê apenas as planilhas de Características dos Domicílios (Partes 1 e 2)
        e consolida as variáveis necessárias pelo código municipal CD_MUN:
        - Parte 1: V00001 (Domicílios Particulares Permanentes Ocupados)
        - Parte 2: V00111 (Água rede geral), V00309 (Esgoto rede geral/pluvial),
                   V00310 (Fossa séptica ligada à rede), V00397 (Lixo coletado),
                   V00494 (Com banheiro de uso exclusivo com chuveiro e vaso sanitário)
        """
        todos_xlsx = sorted(glob.glob(os.path.join(pasta_extraida, "**", "*.xlsx"), recursive=True))
        arquivos_xlsx = [
            p for p in todos_xlsx
            if "caracteristicas_domicilio1" in os.path.basename(p).lower()
            or "caracteristicas_domicilio2" in os.path.basename(p).lower()
        ]
        if not arquivos_xlsx:
            arquivos_xlsx = todos_xlsx

        if not arquivos_xlsx:
            raise QgsProcessingException("Nenhum arquivo .xlsx encontrado após extração dos dados de domicílios.")

        vars_alvo = {"V00001", "V00111", "V00309", "V00310", "V00397", "V00494"}
        df_consolidado = None

        for arq in arquivos_xlsx:
            feedback.pushInfo(f"Lendo planilha: {os.path.basename(arq)}...")
            xl = pd.ExcelFile(arq)
            for aba in xl.sheet_names:
                df_aba = xl.parse(aba, dtype={"CD_MUN": str})
                if "CD_MUN" not in df_aba.columns:
                    continue
                df_aba["CD_MUN"] = df_aba["CD_MUN"].astype(str).str.strip()
                cols_encontradas = [c for c in df_aba.columns if c in vars_alvo]
                if not cols_encontradas:
                    continue

                cols_leitura = ["CD_MUN"] + (["NM_MUN"] if "NM_MUN" in df_aba.columns else []) + cols_encontradas
                sub = df_aba[cols_leitura].copy()
                if df_consolidado is None:
                    df_consolidado = sub
                else:
                    novas_cols = [c for c in cols_encontradas if c not in df_consolidado.columns]
                    if "NM_MUN" in sub.columns and "NM_MUN" not in df_consolidado.columns:
                        novas_cols = ["NM_MUN"] + novas_cols
                    if novas_cols:
                        df_consolidado = pd.merge(df_consolidado, sub[["CD_MUN"] + novas_cols], on="CD_MUN", how="outer")

        if df_consolidado is None or "V00001" not in df_consolidado.columns:
            raise QgsProcessingException("Não foi possível localizar as colunas de saneamento (V00001, V00111, V00309, V00310, V00397, V00494) nas planilhas do IBGE.")

        return df_consolidado

    def gerar_relatorio_html(self, caminho_html, sigla_uf, nome_uf, df_analise, media_san_uf):
        total_mun = len(df_analise)
        mediana_san = df_analise["IND_SAN_AD"].median()
        max_row = df_analise.loc[df_analise["IND_SAN_AD"].idxmax()]
        min_row = df_analise.loc[df_analise["IND_SAN_AD"].idxmin()]

        top5 = df_analise.nlargest(5, "IND_SAN_AD")[["NM_MUN", "IND_SAN_AD", "AGUA_RED_P", "ESG_ADEQ_P", "LIXO_COL_P"]]
        bot5 = df_analise.nsmallest(5, "IND_SAN_AD")[["NM_MUN", "IND_SAN_AD", "AGUA_RED_P", "ESG_ADEQ_P", "LIXO_COL_P"]]
        top_def = df_analise.nlargest(5, "DEF_SAN_PC")[["NM_MUN", "DEF_SAN_PC", "DOM_OCUP", "ESG_ADEQ_P", "LIXO_COL_P"]]

        def tabela_html(df_sub, colunas_fmt):
            linhas = ""
            for _, r in df_sub.iterrows():
                celulas = "".join(f"<td>{fmt(r[col])}</td>" for col, fmt in colunas_fmt)
                linhas += f"<tr>{celulas}</tr>"
            return linhas

        fmt_str = lambda v: str(v)
        fmt_pct = lambda v: f"{v:.2f}%".replace(".", ",") if pd.notna(v) else "-"
        fmt_int = lambda v: f"{int(v):,}".replace(",", ".") if pd.notna(v) else "-"

        cols_san = [("NM_MUN", fmt_str), ("IND_SAN_AD", fmt_pct), ("AGUA_RED_P", fmt_pct), ("ESG_ADEQ_P", fmt_pct), ("LIXO_COL_P", fmt_pct)]
        cols_def = [("NM_MUN", fmt_str), ("DEF_SAN_PC", fmt_pct), ("DOM_OCUP", fmt_int), ("ESG_ADEQ_P", fmt_pct), ("LIXO_COL_P", fmt_pct)]

        html = f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="UTF-8">
<title>Diagnóstico de Saneamento Básico - {sigla_uf}</title>
<style>
  body {{ font-family: Arial, sans-serif; margin: 24px; color: #222; background: #fafafa; }}
  h1 {{ color: #154360; border-bottom: 2px solid #154360; padding-bottom: 6px; }}
  h2 {{ color: #117864; margin-top: 26px; }}
  .cards {{ display: flex; gap: 16px; flex-wrap: wrap; margin: 16px 0; }}
  .card {{ background: #fff; border: 1px solid #ddd; border-left: 4px solid #117864; padding: 12px 16px; border-radius: 4px; min-width: 195px; }}
  .card small {{ color: #666; display: block; }}
  .card strong {{ font-size: 1.2em; color: #111; }}
  table {{ border-collapse: collapse; width: 100%; background: #fff; margin-top: 8px; }}
  th, td {{ border: 1px solid #ddd; padding: 8px 10px; text-align: left; }}
  th {{ background: #154360; color: #fff; }}
  tr:nth-child(even) {{ background: #f2f8fb; }}
</style>
</head>
<body>
  <h1>Diagnóstico de Saneamento Básico e Domicílios — {nome_uf} ({sigla_uf})</h1>
  <p>Fonte: IBGE — Censo Demográfico 2022 (Características dos Domicílios Particulares Permanentes Ocupados — Partes 1 e 2).</p>
  <div class="cards">
    <div class="card"><small>Municípios Analisados</small><strong>{total_mun}</strong></div>
    <div class="card"><small>Média Ponderada Estadual (Saneamento Adequado)</small><strong>{fmt_pct(media_san_uf)}</strong></div>
    <div class="card"><small>Mediana Municipal</small><strong>{fmt_pct(mediana_san)}</strong></div>
    <div class="card"><small>Melhor Cobertura</small><strong>{max_row['NM_MUN']} ({fmt_pct(max_row['IND_SAN_AD'])})</strong></div>
    <div class="card"><small>Menor Cobertura</small><strong>{min_row['NM_MUN']} ({fmt_pct(min_row['IND_SAN_AD'])})</strong></div>
  </div>
  <h2>Top 5 Municípios — Maior Índice de Saneamento Adequado</h2>
  <table>
    <tr><th>Município</th><th>Saneamento Adequado</th><th>Água (Rede Geral)</th><th>Esgoto Adequado</th><th>Coleta Direta de Lixo</th></tr>
    {tabela_html(top5, cols_san)}
  </table>
  <h2>5 Municípios — Menor Índice de Saneamento Adequado</h2>
  <table>
    <tr><th>Município</th><th>Saneamento Adequado</th><th>Água (Rede Geral)</th><th>Esgoto Adequado</th><th>Coleta Direta de Lixo</th></tr>
    {tabela_html(bot5, cols_san)}
  </table>
  <h2>Top 5 Municípios — Maior Déficit Sintético de Saneamento Básico</h2>
  <table>
    <tr><th>Município</th><th>Déficit Sintético</th><th>Domicílios Ocupados</th><th>Esgoto Adequado</th><th>Coleta Direta de Lixo</th></tr>
    {tabela_html(top_def, cols_def)}
  </table>
</body>
</html>"""
        with open(caminho_html, "w", encoding="utf-8") as f:
            f.write(html)

    def processAlgorithm(self, parameters, context, feedback):
        idx_uf = self.parameterAsEnum(parameters, self.INPUT_UF, context)
        idx_ind = self.parameterAsEnum(parameters, self.INPUT_INDICADOR, context)
        idx_metodo = self.parameterAsEnum(parameters, self.INPUT_METODO, context)
        num_classes = self.parameterAsInt(parameters, self.INPUT_CLASSES, context)
        idx_cor = self.parameterAsEnum(parameters, self.INPUT_COLOR_RAMP, context)
        inverter_cores = self.parameterAsBoolean(parameters, self.INPUT_INVERTER_CORES, context)
        caminho_html = self.parameterAsFileOutput(parameters, self.OUTPUT_HTML, context)

        sigla_uf, nome_uf, prefixo_ibge = self.ESTADOS[idx_uf]
        campo_simbologia, desc_indicador = self.INDICADORES[idx_ind]
        nome_rampa_cores, _ = self.ESCALAS_CORES[idx_cor]
        nome_camada_final = f"{sigla_uf}_Municipios_Saneamento_2022"

        feedback.pushInfo(f"Processando {sigla_uf} - {nome_uf} | Indicador: {desc_indicador}")

        pasta_cache = os.path.join(tempfile.gettempdir(), "qgis_ibge_censo_cache")
        pasta_extraida_shp = os.path.join(pasta_cache, f"extraidos_shp_{sigla_uf}")
        pasta_extraida_dom = os.path.join(pasta_cache, "extraidos_domicilios_br")
        os.makedirs(pasta_cache, exist_ok=True)
        os.makedirs(pasta_extraida_shp, exist_ok=True)
        os.makedirs(pasta_extraida_dom, exist_ok=True)

        nome_zip_shp = f"{sigla_uf}_Municipios_2022.zip"
        url_shp = f"https://geoftp.ibge.gov.br/organizacao_do_territorio/malhas_territoriais/malhas_municipais/municipio_2022/UFs/{sigla_uf}/{nome_zip_shp}"
        caminho_zip_shp = os.path.join(pasta_cache, nome_zip_shp)

        urls_dom = self._descobrir_urls_domicilios_ibge(feedback)

        feedback.setProgress(10)
        self.baixar_e_validar_zip(url_shp, caminho_zip_shp, feedback)
        if feedback.isCanceled():
            return {}

        caminhos_zips_dom = []
        for idx_z, (url_dom, nome_zip_dom) in enumerate(urls_dom):
            feedback.setProgress(20 + idx_z * 10)
            caminho_z = os.path.join(pasta_cache, nome_zip_dom)
            self.baixar_e_validar_zip(url_dom, caminho_z, feedback)
            caminhos_zips_dom.append(caminho_z)
            if feedback.isCanceled():
                return {}

        feedback.setProgress(40)
        with zipfile.ZipFile(caminho_zip_shp, "r") as z:
            z.extractall(pasta_extraida_shp)
        for caminho_z in caminhos_zips_dom:
            with zipfile.ZipFile(caminho_z, "r") as z:
                z.extractall(pasta_extraida_dom)

        caminho_shp = os.path.join(pasta_extraida_shp, f"{sigla_uf}_Municipios_2022.shp")

        feedback.setProgress(55)
        df = self._carregar_dataframe_domicilios(pasta_extraida_dom, feedback)
        df_uf = df[df["CD_MUN"].str.startswith(prefixo_ibge)].copy()
        if df_uf.empty:
            raise QgsProcessingException(f"Nenhum dado de domicílios encontrado para a UF {sigla_uf} ({prefixo_ibge}).")

        for col in ["V00001", "V00111", "V00309", "V00310", "V00397", "V00494"]:
            if col in df_uf.columns:
                df_uf[col] = pd.to_numeric(df_uf[col].astype(str).str.replace(",", "."), errors="coerce")
            else:
                df_uf[col] = 0.0

        dom_tot = df_uf["V00001"].replace(0, pd.NA)
        df_uf["AGUA_RED_P"] = ((df_uf["V00111"] / dom_tot) * 100).round(2)
        df_uf["BANH_EXC_P"] = ((df_uf["V00494"] / dom_tot) * 100).round(2)
        df_uf["ESG_ADEQ_P"] = (((df_uf["V00309"].fillna(0) + df_uf["V00310"].fillna(0)) / dom_tot) * 100).round(2)
        df_uf["LIXO_COL_P"] = ((df_uf["V00397"] / dom_tot) * 100).round(2)

        df_uf["IND_SAN_AD"] = df_uf[["AGUA_RED_P", "ESG_ADEQ_P", "LIXO_COL_P"]].mean(axis=1).round(2)
        df_uf["DEF_SAN_PC"] = (100.0 - df_uf["IND_SAN_AD"]).round(2)

        soma_dom_uf = df_uf["V00001"].sum()
        media_san_uf = ((df_uf["IND_SAN_AD"] * df_uf["V00001"]).sum() / soma_dom_uf) if soma_dom_uf > 0 else 0.0
        df_uf["DIF_UF_PP"] = (df_uf["IND_SAN_AD"] - media_san_uf).round(2)

        camada_shp = QgsVectorLayer(caminho_shp, "malha_ibge", "ogr")
        if not camada_shp.isValid():
            raise QgsProcessingException(f"Erro ao carregar shapefile: {caminho_shp}")

        # Garante o mapeamento oficial de CD_MUN -> NM_MUN a partir da malha do IBGE
        nomes_municipios = {}
        for f_mun in camada_shp.getFeatures():
            nomes_municipios[str(f_mun["CD_MUN"]).strip()] = str(f_mun["NM_MUN"]).strip()
        if "NM_MUN" not in df_uf.columns:
            df_uf["NM_MUN"] = df_uf["CD_MUN"].map(nomes_municipios).fillna(df_uf["CD_MUN"])

        dados_por_mun = {}
        for _, row in df_uf.iterrows():
            dados_por_mun[str(row["CD_MUN"])] = [
                int(row["V00001"]) if pd.notna(row["V00001"]) else None,
                float(row["AGUA_RED_P"]) if pd.notna(row["AGUA_RED_P"]) else None,
                float(row["ESG_ADEQ_P"]) if pd.notna(row["ESG_ADEQ_P"]) else None,
                float(row["LIXO_COL_P"]) if pd.notna(row["LIXO_COL_P"]) else None,
                float(row["BANH_EXC_P"]) if pd.notna(row["BANH_EXC_P"]) else None,
                float(row["IND_SAN_AD"]) if pd.notna(row["IND_SAN_AD"]) else None,
                float(row["DEF_SAN_PC"]) if pd.notna(row["DEF_SAN_PC"]) else None,
                float(row["DIF_UF_PP"]) if pd.notna(row["DIF_UF_PP"]) else None,
            ]

        feedback.setProgress(70)
        campos_saida = QgsFields()
        for campo_orig in camada_shp.fields():
            campos_saida.append(campo_orig)

        novos_campos = [
            QgsField("DOM_OCUP", QVariant.Int),
            QgsField("AGUA_RED_P", QVariant.Double),
            QgsField("ESG_ADEQ_P", QVariant.Double),
            QgsField("LIXO_COL_P", QVariant.Double),
            QgsField("BANH_EXC_P", QVariant.Double),
            QgsField("IND_SAN_AD", QVariant.Double),
            QgsField("DEF_SAN_PC", QVariant.Double),
            QgsField("DIF_UF_PP", QVariant.Double),
        ]
        for nc in novos_campos:
            campos_saida.append(nc)

        (sink, dest_id) = self.parameterAsSink(parameters, self.OUTPUT, context, campos_saida, QgsWkbTypes.MultiPolygon, camada_shp.crs())
        if sink is None:
            raise QgsProcessingException(self.invalidSinkError(parameters, self.OUTPUT))

        feedback.setProgress(80)
        total_feicoes = camada_shp.featureCount()
        for idx, feat_orig in enumerate(camada_shp.getFeatures()):
            if feedback.isCanceled():
                return {}
            cd_mun = str(feat_orig["CD_MUN"]).strip()
            atributos_extras = dados_por_mun.get(cd_mun, [None] * len(novos_campos))
            nova_feat = QgsFeature(campos_saida)
            nova_feat.setGeometry(feat_orig.geometry())
            nova_feat.setAttributes(feat_orig.attributes() + atributos_extras)
            sink.addFeature(nova_feat)

        del camada_shp

        if context.willLoadLayerOnCompletion(dest_id):
            self.post_processor = EstilizadorCamadaSaneamentoPostProcessor(
                campo_simbologia=campo_simbologia,
                idx_metodo=idx_metodo,
                num_classes=num_classes,
                nome_rampa=nome_rampa_cores,
                inverter_cores=inverter_cores,
                nome_camada=nome_camada_final
            )
            context.layerToLoadOnCompletionDetails(dest_id).setPostProcessor(self.post_processor)

        resultados = {self.OUTPUT: dest_id}
        if caminho_html:
            df_relatorio = df_uf.rename(columns={"V00001": "DOM_OCUP"})
            self.gerar_relatorio_html(caminho_html, sigla_uf, nome_uf, df_relatorio, media_san_uf)
            resultados[self.OUTPUT_HTML] = caminho_html
            feedback.pushInfo(f"Relatório HTML gerado em: {caminho_html}")

        feedback.pushInfo("-" * 55)
        feedback.pushInfo(f"Concluído para {sigla_uf}! {total_feicoes} municípios processados.")
        feedback.pushInfo(f"Média ponderada estadual de saneamento adequado: {media_san_uf:.2f}%")
        feedback.pushInfo("-" * 55)
        feedback.setProgress(100)
        return resultados
