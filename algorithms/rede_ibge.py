import os
import tempfile
import zipfile

from qgis.core import QgsNetworkAccessManager, QgsProcessingException
from qgis.PyQt.QtCore import QEventLoop, QTimer, QUrl
from qgis.PyQt.QtNetwork import QNetworkReply, QNetworkRequest


def url_oficial_ibge(url):
    endereco = QUrl(url)
    return (
        endereco.isValid()
        and endereco.scheme() == "https"
        and endereco.host() in {"ftp.ibge.gov.br", "geoftp.ibge.gov.br"}
        and endereco.port(443) == 443
        and not endereco.userInfo()
    )


def obter_dados_ibge(url, timeout, feedback):
    endereco = QUrl(url)
    for _ in range(6):
        if feedback.isCanceled():
            return None
        if not url_oficial_ibge(endereco.toString()):
            raise QgsProcessingException(
                f"Endereço fora dos servidores HTTPS do IBGE: {endereco.toString()}"
            )

        pedido = QNetworkRequest(endereco)
        pedido.setAttribute(
            QNetworkRequest.Attribute.RedirectPolicyAttribute, QNetworkRequest.RedirectPolicy.ManualRedirectPolicy
        )
        pedido.setRawHeader(b"User-Agent", b"QGIS Plugin Dados IBGE")
        resposta = QgsNetworkAccessManager.instance().get(pedido)
        loop = QEventLoop()
        timer = QTimer()
        timer.setSingleShot(True)
        timer.timeout.connect(resposta.abort)
        resposta.finished.connect(loop.quit)
        feedback.canceled.connect(resposta.abort)
        try:
            if feedback.isCanceled():
                resposta.abort()
            if not resposta.isFinished():
                timer.start(timeout * 1000)
                loop.exec()
            if feedback.isCanceled():
                return None

            status = resposta.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
            destino = resposta.attribute(QNetworkRequest.Attribute.RedirectionTargetAttribute)
            if resposta.error() != QNetworkReply.NetworkError.NoError:
                raise QgsProcessingException(
                    f"Falha ao acessar {endereco.toString()}: {resposta.errorString()}"
                )
            if status in (301, 302, 303, 307, 308) and destino:
                endereco = endereco.resolved(destino)
                continue
            if status != 200:
                raise QgsProcessingException(f"Falha HTTP {status} ao acessar {endereco.toString()}")
            return bytes(resposta.readAll())
        finally:
            timer.stop()
            feedback.canceled.disconnect(resposta.abort)
            resposta.deleteLater()

    raise QgsProcessingException(f"Excesso de redirecionamentos ao acessar {url}")


def baixar_e_validar_zip(url, destino, feedback, timeout):
    nome = os.path.basename(destino)
    if zipfile.is_zipfile(destino):
        feedback.pushInfo(f"Reaproveitando ZIP em cache: {nome}")
        return

    feedback.pushInfo(f"Baixando {nome} do servidor do IBGE...")
    dados = obter_dados_ibge(url, timeout, feedback)
    if dados is None:
        return

    try:
        with tempfile.TemporaryDirectory(dir=os.path.dirname(destino)) as pasta:
            temporario = os.path.join(pasta, nome)
            with open(temporario, "wb") as arquivo:
                arquivo.write(dados)
            if not zipfile.is_zipfile(temporario):
                raise QgsProcessingException(f"O arquivo baixado ({nome}) não é um ZIP válido.")
            os.replace(temporario, destino)
    except OSError as erro:
        raise QgsProcessingException(f"Erro ao salvar {nome}: {erro}") from erro

    feedback.pushInfo(f"Download validado com sucesso: {nome}")
