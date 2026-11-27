# -*- coding: utf-8 -*-
import os
from qgis.PyQt.QtGui import QIcon
from qgis.core import QgsProcessingProvider
from .algorithms.analise_renda_uf import AnaliseCompletaRendaIBGEAlgorithm
from .algorithms.analise_saneamento_uf import AnaliseSaneamentoIBGEAlgorithm


class DadosIBGEProvider(QgsProcessingProvider):
    def __init__(self):
        super().__init__()

    def loadAlgorithms(self):
        self.addAlgorithm(AnaliseCompletaRendaIBGEAlgorithm())
        self.addAlgorithm(AnaliseSaneamentoIBGEAlgorithm())

    def id(self):
        return "dados_ibge"

    def name(self):
        return self.tr("Dados do IBGE")

    def longName(self):
        return self.tr("Dados do IBGE — Censo Demográfico e Malhas Territoriais")

    def icon(self):
        icon_path = os.path.join(os.path.dirname(__file__), "icon.png")
        return QIcon(icon_path)
