# -*- coding: utf-8 -*-
import os
import math
import zipfile
import tempfile
import urllib.request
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


class EstilizadorCamadaRendaPostProcessor(QgsProcessingLayerPostProcessorInterface):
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
            rampa_cores = QgsStyle.defaultStyle().colorRamp("YlGnBu")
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


class AnaliseCompletaRendaIBGEAlgorithm(QgsProcessingAlgorithm):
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
        ("REND_MED_R", "Rendimento Nominal Médio do Responsável (R$)"),
        ("REND_MEDN", "Rendimento Nominal Mediano do Responsável (R$)"),
        ("REND_HAB", "Rendimento Médio Estimado por Morador (R$)"),
        ("ASSIMETRIA", "Índice de Desigualdade Interna (Média / Mediana)"),
        ("CV_RENDA", "Coeficiente de Variação da Renda (%)"),
        ("MOR_DOM", "Média de Moradores por Domicílio"),
        ("DIF_UF_PCT", "Diferença em Relação à Média Estadual (%)"),
        ("MASSA_KM2", "Massa Salarial dos Responsáveis por km² (R$/km²)"),
    ]

    METODOS_CLASSIFICACAO = [
        "Quebras Naturais (Jenks)",
        "Quantil (Contagem Igual)",
        "Intervalo Igual",
    ]

    ESCALAS_CORES = [
        ("YlGnBu", "YlGnBu (Amarelo -> Verde -> Azul)"),
        ("Viridis", "Viridis (Roxo -> Verde -> Amarelo)"),
        ("Plasma", "Plasma (Roxo -> Rosa -> Amarelo)"),
        ("Magma", "Magma (Preto -> Vermelho -> Creme)"),
        ("Blues", "Blues (Tons de Azul)"),
        ("Greens", "Greens (Tons de Verde)"),
        ("Oranges", "Oranges (Tons de Laranja)"),
        ("Reds", "Reds (Tons de Vermelho)"),
        ("YlOrRd", "YlOrRd (Amarelo -> Laranja -> Vermelho)"),
        ("PuBuGn", "PuBuGn (Roxo -> Azul -> Verde)"),
        ("Spectral", "Spectral (Divergente: Vermelho -> Amarelo -> Azul)"),
        ("RdYlGn", "RdYlGn (Divergente: Vermelho -> Amarelo -> Verde)"),
        ("RdBu", "RdBu (Divergente: Vermelho -> Branco -> Azul)"),
    ]

    def __init__(self):
        super().__init__()
        self.post_processor = None

    def tr(self, string):
        return QCoreApplication.translate("DadosIBGE", string)

    def createInstance(self):
        return AnaliseCompletaRendaIBGEAlgorithm()

    def name(self):
        return "analise_renda_ibge_uf"

    def displayName(self):
        return self.tr("Análise Socioeconômica de Renda por UF (Censo 2022)")

    def group(self):
        return self.tr("Censo Demográfico 2022")

    def groupId(self):
        return "censo_2022"

    def icon(self):
        return QIcon(os.path.join(os.path.dirname(__file__), "icon_renda.png"))

    def shortHelpString(self):
        return self.tr(
            "<h3>O que a ferramenta faz</h3> "
            "<p>Compara os municípios de uma Unidade da Federação (UF) com base no rendimento "
            "nominal mensal das pessoas responsáveis pelos domicílios no Censo Demográfico 2022.</p> "
            "<ol> "
            "<li>Baixa do IBGE a malha municipal de 2022 da UF escolhida e a planilha nacional "
            "de agregados municipais de rendimento. Os arquivos ZIP válidos são reaproveitados "
            "do cache temporário, quando disponíveis.</li> "
            "<li>Filtra a planilha pela UF, calcula os indicadores e associa os resultados aos "
            "polígonos pelo código IBGE do município (<code>CD_MUN</code>).</li> "
            "<li>Gera uma camada municipal com os atributos originais da malha e os novos "
            "campos. Municípios sem correspondência na planilha permanecem na camada com "
            "os novos campos vazios.</li> "
            "</ol> "
            "<h3>Como configurar o mapa</h3> "
            "<ul> "
            "<li><b>Unidade da Federação:</b> selecione o estado ou o Distrito Federal.</li> "
            "<li><b>Indicador para Simbologia Temática:</b> escolha qual dos oito indicadores "
            "vai definir as cores do mapa. Todos são incluídos na tabela de atributos.</li> "
            "<li><b>Método de Classificação:</b> Quebras Naturais (Jenks) agrupa valores "
            "semelhantes e procura separar grupos distintos. Quantil procura distribuir "
            "os municípios em grupos com contagens semelhantes. Intervalo Igual divide "
            "a faixa de valores em intervalos de mesma largura.</li> "
            "<li><b>Número de Classes:</b> escolha de 2 a 12 classes (padrão de 5).</li> "
            "<li><b>Escala de Cores:</b> escolha a rampa e, se desejar, inverta a ordem das cores.</li> "
            "</ul> "
            "<h3>Como interpretar os indicadores</h3> "
            "<p>A massa de rendimento dos responsáveis é estimada multiplicando o total de "
            "responsáveis (<code>RESP_TOT</code>) pelo rendimento médio do município. "
            "A média estadual ponderada é a soma dessas massas dividida pelo total de "
            "responsáveis da UF.</p> "
            "<ul> "
            "<li><code>REND_MED_R</code> <b>Rendimento médio (R$).</b> Média do rendimento "
            "nominal mensal dos responsáveis no município, fornecida pelo IBGE.</li> "
            "<li><code>REND_MEDN</code> <b>Rendimento mediano (R$).</b> Valor central da "
            "distribuição de rendimento dos responsáveis, fornecido pelo IBGE.</li> "
            "<li><code>REND_HAB</code> <b>Rendimento estimado por morador (R$).</b> Massa "
            "estimada de rendimento dos responsáveis dividida pelo total de moradores "
            "(<code>MORADORES</code>). A estimativa considera apenas os rendimentos "
            "dos responsáveis.</li> "
            "<li><code>ASSIMETRIA</code> <b>Razão entre média e mediana.</b> Um valor de 1,5 "
            "indica que a média é 50% maior que a mediana. A razão resume a diferença "
            "entre essas duas medidas.</li> "
            "<li><code>CV_RENDA</code> <b>Coeficiente de variação (%).</b> Desvio padrão "
            "(raiz quadrada da variância informada pelo IBGE) dividido pela média e "
            "multiplicado por 100. Valores maiores indicam maior dispersão relativa.</li> "
            "<li><code>MOR_DOM</code> <b>Moradores por domicílio.</b> Total de moradores "
            "dividido pelo total de responsáveis, usado como referência para o número "
            "de domicílios.</li> "
            "<li><code>DIF_UF_PCT</code> <b>Diferença em relação à média estadual (%).</b> "
            "Diferença entre o rendimento médio municipal e a média estadual ponderada, "
            "dividida pela média estadual e multiplicada por 100. Valores positivos "
            "indicam rendimento acima da referência estadual e valores negativos, abaixo.</li> "
            "<li><code>MASSA_KM2</code> <b>Massa de rendimento por área (R$/km²).</b> "
            "Massa estimada de rendimento dos responsáveis dividida pela área municipal "
            "em km², obtida do campo <code>AREA_KM2</code> da malha.</li> "
            "</ul> "
            "<h3>Saídas</h3> "
            "<ul> "
            "<li><b>Camada de Municípios com Indicadores de Renda.</b> Pode ser temporária "
            "ou salva em arquivo. Ao carregar a camada ao fim do processamento, o QGIS "
            "aplica a simbologia graduada e os rótulos com os nomes dos municípios.</li> "
            "<li><b>Relatório Estatístico (HTML), opcional.</b> Apresenta o total de "
            "municípios analisados, a média estadual ponderada, a mediana dos rendimentos "
            "médios municipais e os municípios com os rendimentos médios extremos. "
            "Inclui tabelas com até cinco municípios em cada grupo: maiores rendimentos "
            "médios, menores rendimentos médios e maiores razões entre média e mediana.</li> "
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
        self.addParameter(QgsProcessingParameterFeatureSink(self.OUTPUT, self.tr("Camada de Municípios com Indicadores de Renda"), type=QgsProcessing.TypeVectorPolygon))
        self.addParameter(QgsProcessingParameterFileDestination(self.OUTPUT_HTML, self.tr("Relatório Estatístico (HTML)"), fileFilter="Arquivos HTML (*.html)", optional=True))

    def baixar_e_validar_zip(self, url, destino, feedback):
        nome_arq = os.path.basename(destino)
        if os.path.exists(destino) and zipfile.is_zipfile(destino):
            feedback.pushInfo(f"Reaproveitando ZIP em cache: {nome_arq}")
            return

        feedback.pushInfo(f"Baixando {nome_arq} do servidor do IBGE...")
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (QGIS Plugin Dados IBGE)"})
        try:
            with urllib.request.urlopen(req, timeout=120) as resposta:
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

    def gerar_relatorio_html(self, caminho_html, sigla_uf, nome_uf, df_analise, media_uf):
        total_mun = len(df_analise)
        mediana_uf = df_analise["REND_MED_R"].median()
        min_row = df_analise.loc[df_analise["REND_MED_R"].idxmin()]
        max_row = df_analise.loc[df_analise["REND_MED_R"].idxmax()]

        top5 = df_analise.nlargest(5, "REND_MED_R")[["NM_MUN", "REND_MED_R", "REND_MEDN", "ASSIMETRIA", "MOR_DOM"]]
        bot5 = df_analise.nsmallest(5, "REND_MED_R")[["NM_MUN", "REND_MED_R", "REND_MEDN", "ASSIMETRIA", "MOR_DOM"]]
        top_desig = df_analise.nlargest(5, "ASSIMETRIA")[["NM_MUN", "ASSIMETRIA", "REND_MED_R", "REND_MEDN"]]

        def tabela_html(df_sub, colunas_fmt):
            linhas = ""
            for _, r in df_sub.iterrows():
                celulas = "".join(f"<td>{fmt(r[col])}</td>" for col, fmt in colunas_fmt)
                linhas += f"<tr>{celulas}</tr>"
            return linhas

        fmt_str = lambda v: str(v)
        fmt_rs = lambda v: f"R$ {v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".") if pd.notna(v) else "-"
        fmt_num = lambda v: f"{v:.2f}".replace(".", ",") if pd.notna(v) else "-"

        cols_renda = [("NM_MUN", fmt_str), ("REND_MED_R", fmt_rs), ("REND_MEDN", fmt_rs), ("ASSIMETRIA", fmt_num), ("MOR_DOM", fmt_num)]
        cols_desig = [("NM_MUN", fmt_str), ("ASSIMETRIA", fmt_num), ("REND_MED_R", fmt_rs), ("REND_MEDN", fmt_rs)]

        html = f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="UTF-8">
<title>Diagnóstico de Renda - {sigla_uf}</title>
<style>
  body {{ font-family: Arial, sans-serif; margin: 24px; color: #222; background: #fafafa; }}
  h1 {{ color: #1b4f72; border-bottom: 2px solid #1b4f72; padding-bottom: 6px; }}
  h2 {{ color: #2874a6; margin-top: 26px; }}
  .cards {{ display: flex; gap: 16px; flex-wrap: wrap; margin: 16px 0; }}
  .card {{ background: #fff; border: 1px solid #ddd; border-left: 4px solid #2874a6; padding: 12px 16px; border-radius: 4px; min-width: 190px; }}
  .card small {{ color: #666; display: block; }}
  .card strong {{ font-size: 1.2em; color: #111; }}
  table {{ border-collapse: collapse; width: 100%; background: #fff; margin-top: 8px; }}
  th, td {{ border: 1px solid #ddd; padding: 8px 10px; text-align: left; }}
  th {{ background: #2874a6; color: #fff; }}
  tr:nth-child(even) {{ background: #f4f8fb; }}
</style>
</head>
<body>
  <h1>Diagnóstico Socioeconômico de Renda — {nome_uf} ({sigla_uf})</h1>
  <p>Fonte: IBGE — Censo Demográfico 2022 (Rendimento Nominal Mensal das Pessoas Responsáveis).</p>
  <div class="cards">
    <div class="card"><small>Municípios Analisados</small><strong>{total_mun}</strong></div>
    <div class="card"><small>Média Ponderada Estadual</small><strong>{fmt_rs(media_uf)}</strong></div>
    <div class="card"><small>Mediana Municipal</small><strong>{fmt_rs(mediana_uf)}</strong></div>
    <div class="card"><small>Maior Rendimento Médio</small><strong>{max_row['NM_MUN']} ({fmt_rs(max_row['REND_MED_R'])})</strong></div>
    <div class="card"><small>Menor Rendimento Médio</small><strong>{min_row['NM_MUN']} ({fmt_rs(min_row['REND_MED_R'])})</strong></div>
  </div>
  <h2>Top 5 Municípios — Maior Rendimento Médio do Responsável</h2>
  <table>
    <tr><th>Município</th><th>Rendimento Médio</th><th>Rendimento Mediano</th><th>Assimetria (Méd/Medn)</th><th>Moradores/Domicílio</th></tr>
    {tabela_html(top5, cols_renda)}
  </table>
  <h2>5 Municípios — Menor Rendimento Médio do Responsável</h2>
  <table>
    <tr><th>Município</th><th>Rendimento Médio</th><th>Rendimento Mediano</th><th>Assimetria (Méd/Medn)</th><th>Moradores/Domicílio</th></tr>
    {tabela_html(bot5, cols_renda)}
  </table>
  <h2>Top 5 Municípios — Maior Desigualdade Interna (Razão Média / Mediana)</h2>
  <table>
    <tr><th>Município</th><th>Índice de Assimetria</th><th>Rendimento Médio</th><th>Rendimento Mediano</th></tr>
    {tabela_html(top_desig, cols_desig)}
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
        nome_camada_final = f"{sigla_uf}_Municipios_Renda_2022"

        feedback.pushInfo(f"Processando {sigla_uf} - {nome_uf} | Indicador: {desc_indicador}")

        pasta_cache = os.path.join(tempfile.gettempdir(), "qgis_ibge_censo_cache")
        pasta_extraida = os.path.join(pasta_cache, f"extraidos_renda_{sigla_uf}")
        os.makedirs(pasta_cache, exist_ok=True)
        os.makedirs(pasta_extraida, exist_ok=True)

        nome_zip_shp = f"{sigla_uf}_Municipios_2022.zip"
        url_shp = f"https://geoftp.ibge.gov.br/organizacao_do_territorio/malhas_territoriais/malhas_municipais/municipio_2022/UFs/{sigla_uf}/{nome_zip_shp}"
        caminho_zip_shp = os.path.join(pasta_cache, nome_zip_shp)

        nome_zip_excel = "Agregados_por_municipios_renda_responsavel_BR_20260508_xlsx.zip"
        url_excel = f"https://ftp.ibge.gov.br/Censos/Censo_Demografico_2022/Agregados_por_Setores_Censitarios_Rendimento_do_Responsavel/{nome_zip_excel}"
        caminho_zip_excel = os.path.join(pasta_cache, nome_zip_excel)

        feedback.setProgress(10)
        self.baixar_e_validar_zip(url_shp, caminho_zip_shp, feedback)
        if feedback.isCanceled():
            return {}

        feedback.setProgress(25)
        self.baixar_e_validar_zip(url_excel, caminho_zip_excel, feedback)
        if feedback.isCanceled():
            return {}

        feedback.setProgress(40)
        with zipfile.ZipFile(caminho_zip_shp, "r") as z:
            z.extractall(pasta_extraida)
        with zipfile.ZipFile(caminho_zip_excel, "r") as z:
            z.extractall(pasta_extraida)

        caminho_shp = os.path.join(pasta_extraida, f"{sigla_uf}_Municipios_2022.shp")
        caminho_xlsx = os.path.join(pasta_extraida, "Agregados_por_municipios_renda_responsavel_BR.xlsx")

        feedback.setProgress(55)
        feedback.pushInfo("Calculando indicadores de rendimento, dispersão e estrutura domiciliar...")
        df = pd.read_excel(caminho_xlsx)
        df["CD_MUN"] = df["CD_MUN"].astype(str).str.strip()

        df_uf = df[df["CD_MUN"].str.startswith(prefixo_ibge)].copy()
        if df_uf.empty:
            raise QgsProcessingException(f"Nenhum dado encontrado para a UF {sigla_uf} ({prefixo_ibge}).")

        for col in ["V06001", "V06002", "V06003", "V06004", "V06005", "V06006"]:
            df_uf[col] = pd.to_numeric(df_uf[col].astype(str).str.replace(",", "."), errors="coerce")

        df_uf["MASSA_REND"] = df_uf["V06001"] * df_uf["V06004"]
        total_resp_uf = df_uf["V06001"].sum()
        media_uf = (df_uf["MASSA_REND"].sum() / total_resp_uf) if total_resp_uf > 0 else 0

        df_uf["REND_HAB"] = (df_uf["MASSA_REND"] / df_uf["V06002"]).round(2)
        df_uf["ASSIMETRIA"] = (df_uf["V06004"] / df_uf["V06006"]).round(3)
        df_uf["CV_RENDA"] = ((df_uf["V06005"].apply(lambda x: math.sqrt(x) if pd.notna(x) and x >= 0 else None) / df_uf["V06004"]) * 100).round(2)
        df_uf["MOR_DOM"] = (df_uf["V06002"] / df_uf["V06001"]).round(2)
        df_uf["DIF_UF_PCT"] = (((df_uf["V06004"] - media_uf) / media_uf) * 100).round(2) if media_uf > 0 else 0.0

        camada_shp = QgsVectorLayer(caminho_shp, "malha_ibge", "ogr")
        if not camada_shp.isValid():
            raise QgsProcessingException(f"Erro ao carregar shapefile: {caminho_shp}")

        areas_mun = {f["CD_MUN"]: float(f["AREA_KM2"]) for f in camada_shp.getFeatures() if f["AREA_KM2"]}
        df_uf["AREA_TMP"] = df_uf["CD_MUN"].map(areas_mun)
        df_uf["MASSA_KM2"] = (df_uf["MASSA_REND"] / df_uf["AREA_TMP"]).round(2)

        dados_por_mun = {}
        for _, row in df_uf.iterrows():
            dados_por_mun[str(row["CD_MUN"])] = [
                int(row["V06001"]) if pd.notna(row["V06001"]) else None,
                int(row["V06002"]) if pd.notna(row["V06002"]) else None,
                float(row["V06004"]) if pd.notna(row["V06004"]) else None,
                float(row["V06006"]) if pd.notna(row["V06006"]) else None,
                float(row["REND_HAB"]) if pd.notna(row["REND_HAB"]) else None,
                float(row["ASSIMETRIA"]) if pd.notna(row["ASSIMETRIA"]) else None,
                float(row["CV_RENDA"]) if pd.notna(row["CV_RENDA"]) else None,
                float(row["MOR_DOM"]) if pd.notna(row["MOR_DOM"]) else None,
                float(row["DIF_UF_PCT"]) if pd.notna(row["DIF_UF_PCT"]) else None,
                float(row["MASSA_KM2"]) if pd.notna(row["MASSA_KM2"]) else None,
            ]

        feedback.setProgress(70)
        campos_saida = QgsFields()
        for campo_orig in camada_shp.fields():
            campos_saida.append(campo_orig)

        novos_campos = [
            QgsField("RESP_TOT", QVariant.Int),
            QgsField("MORADORES", QVariant.Int),
            QgsField("REND_MED_R", QVariant.Double),
            QgsField("REND_MEDN", QVariant.Double),
            QgsField("REND_HAB", QVariant.Double),
            QgsField("ASSIMETRIA", QVariant.Double),
            QgsField("CV_RENDA", QVariant.Double),
            QgsField("MOR_DOM", QVariant.Double),
            QgsField("DIF_UF_PCT", QVariant.Double),
            QgsField("MASSA_KM2", QVariant.Double),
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
            self.post_processor = EstilizadorCamadaRendaPostProcessor(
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
            df_relatorio = df_uf.rename(columns={"V06004": "REND_MED_R", "V06006": "REND_MEDN"})
            self.gerar_relatorio_html(caminho_html, sigla_uf, nome_uf, df_relatorio, media_uf)
            resultados[self.OUTPUT_HTML] = caminho_html
            feedback.pushInfo(f"Relatório HTML gerado em: {caminho_html}")

        feedback.pushInfo("-" * 55)
        feedback.pushInfo(f"Concluído para {sigla_uf}! {total_feicoes} municípios processados.")
        feedback.pushInfo(f"Média ponderada estadual do responsável: R$ {media_uf:,.2f}")
        feedback.pushInfo("-" * 55)
        feedback.setProgress(100)
        return resultados
