# Dados do IBGE (`ibge_dados_qgis`)

[![QGIS Version](https://img.shields.io/badge/QGIS-3.40%2B-green.svg)](https://qgis.org/)
[![License: GPL v3](https://img.shields.io/badge/License-GPLv3-blue.svg)](https://www.gnu.org/licenses/gpl-3.0)
[![Python](https://img.shields.io/badge/Python-3.12%2B-yellow.svg)](https://www.python.org/)

Plugin de Processamento (*Processing Provider*) para **QGIS 3.40+** que automatiza a obtenção, o cruzamento tabular, o cálculo de indicadores derivados e a representação cartográfica temática de dados demográficos, socioeconômicos e de infraestrutura domiciliar do **Instituto Brasileiro de Geografia e Estatística (IBGE)** por Unidade da Federação (UF).

---

## 📋 Visão Geral e Funcionalidades

O plugin conecta-se diretamente aos servidores oficiais do IBGE (Malhas Territoriais 2022 e Censo Demográfico 2022), realiza o download sob demanda com sistema inteligente de cache local e executa a junção espacial automática pelo código municipal de 7 dígitos (`CD_MUN`).

### Principais Recursos
* **Arquitetura Nativa do Processing (`FeatureSink`):** Permite gerar camadas temporárias em memória ou exportar diretamente para GeoPackage (`.gpkg`), Shapefile (`.shp`), GeoJSON, entre outros formatos suportados pelo QGIS.
* **Cartografia Temática Automatizada:** Aplica classificação graduada (Quebras Naturais de Jenks, Quantil ou Intervalo Igual) com paletas de cores selecionáveis (incluindo inversão) e rotulagem otimizada dos municípios (`NM_MUN`).
* **Relatórios Executivos em HTML:** Gera opcionalmente painéis estatísticos com médias ponderadas estaduais, medianas municipais e rankings dos municípios em melhor e pior situação.
* **Descoberta Dinâmica de Arquivos e Cache Local:** Identifica automaticamente as versões mais recentes das tabelas no FTP do IBGE e armazena os pacotes `.zip` em diretório temporário para acelerar reprocessamentos.

---

## 🛠️ Ferramentas Disponíveis

Após a instalação, abra a **Caixa de Ferramentas de Processamento** (`Ctrl+Alt+T`) e navegue até **Dados do IBGE > Censo Demográfico 2022**:

### 1. Análise Socioeconômica de Renda por UF (Censo 2022)
Cruza a malha municipal (2022) com os dados de rendimento nominal mensal das pessoas responsáveis pelos domicílios (`Agregados_por_municipios_renda_responsavel_BR`), gerando os seguintes atributos:

| Campo | Descrição |
| :--- | :--- |
| `RESP_TOT` | Total de pessoas responsáveis por domicílios particulares permanentes |
| `MORADORES` | Total de moradores em domicílios particulares permanentes |
| `REND_MED_R` | Rendimento nominal médio mensal do responsável (R$) |
| `REND_MEDN` | Rendimento nominal mediano mensal do responsável (R$) |
| `REND_HAB` | Rendimento médio estimado por morador (R$) |
| `ASSIMETRIA` | Índice de desigualdade interna (Razão Média / Mediana) |
| `CV_RENDA` | Coeficiente de variação do rendimento (%) |
| `MOR_DOM` | Média de moradores por domicílio |
| `DIF_UF_PCT` | Diferença percentual em relação à média ponderada estadual (%) |
| `MASSA_KM2` | Massa salarial estimada dos responsáveis por km² (R$/km²) |

### 2. Análise de Saneamento Básico e Domicílios por UF (Censo 2022)
Cruza a malha municipal (2022) com as tabelas nacionais de **Características dos Domicílios Particulares Permanentes Ocupados** (Partes 1 e 2), calculando:

| Campo | Descrição |
| :--- | :--- |
| `DOM_OCUP` | Total de domicílios particulares permanentes ocupados (`V00001`) |
| `AGUA_RED_P` | Abastecimento de água por rede geral de distribuição (%) (`V00111`) |
| `ESG_ADEQ_P` | Esgotamento sanitário adequado — rede geral/pluvial ou fossa séptica ligada à rede (%) (`V00309 + V00310`) |
| `LIXO_COL_P` | Coleta direta de lixo por serviço de limpeza (%) (`V00397`) |
| `BANH_EXC_P` | Domicílios com banheiro de uso exclusivo com chuveiro e vaso sanitário (%) (`V00494`) |
| `IND_SAN_AD` | Índice Geral de Saneamento Adequado (%) — média dos 3 pilares básicos (água, esgoto e lixo) |
| `DEF_SAN_PC` | Déficit Sintético de Saneamento Básico (%) (`100 - IND_SAN_AD`) |
| `DIF_UF_PP` | Diferença do saneamento adequado em relação à média ponderada estadual (pontos percentuais) |

---

## ⚙️ Pré-requisitos e Dependências

* **QGIS:** Versão `3.40` ou superior.
* **Bibliotecas Python:** `pandas` e `openpyxl` (utilizadas para leitura e consolidação das planilhas `.xlsx` do IBGE).

### Instalação das dependências no Linux (Debian / Ubuntu)
No Windows, o instalador padrão do QGIS já inclui `pandas` e `openpyxl`. Em distribuições Linux baseadas em Debian/Ubuntu, instale os pacotes pelo terminal antes de ativar o complemento:

```bash
sudo apt update && sudo apt install -y python3-pandas python3-openpyxl
```

*(Alternativamente, via `pip` no diretório do usuário: `python3 -m pip install --user pandas openpyxl`)*

---

## 📦 Instalação do Plugin no QGIS

### Opção 1: Via Arquivo ZIP (Recomendado)
1. Baixe o pacote `ibge_dados_qgis.zip` na página de [Releases](https://github.com/leandrofranca-ifpb/ibge-dados-qgis/releases) deste repositório.
2. No QGIS, acesse o menu **Complementos > Gerenciar e Instalar Complementos...**
3. Na aba **Instalar a partir do ZIP**, selecione o arquivo `ibge_dados_qgis.zip` e clique em **Instalar Complemento**.

### Opção 2: Instalação Manual / Desenvolvimento via Git
Clone o repositório diretamente na pasta de plugins do seu perfil do QGIS (renomeando a pasta destino para `ibge_dados_qgis` com *underscore*):

* **Linux:**
  ```bash
  cd ~/.local/share/QGIS/QGIS3/profiles/default/python/plugins/
  git clone https://github.com/leandrofranca-ifpb/ibge-dados-qgis.git ibge_dados_qgis
  ```
* **Windows (via Prompt de Comando / PowerShell):**
  ```cmd
  cd "%APPDATA%\QGIS\QGIS3\profiles\default\python\plugins"
  git clone https://github.com/leandrofranca-ifpb/ibge-dados-qgis.git ibge_dados_qgis
  ```

---

## 📁 Estrutura do Projeto

```text
ibge-dados-qgis/
├── LICENSE                             # Licença GNU GPL v3.0
├── README.md                           # Documentação do repositório
└── ibge_dados_qgis/                    # Pacote principal do complemento QGIS
    ├── __init__.py                     # Ponto de entrada (classFactory)
    ├── metadata.txt                    # Metadados oficiais do plugin
    ├── plugin.py                       # Registro/remoção do provedor no QGIS
    ├── provider.py                     # Provedor do Processing (DadosIBGEProvider)
    ├── icon.png                        # Ícone principal do provedor
    └── algorithms/                     # Ferramentas de geoprocessamento
        ├── __init__.py
        ├── analise_renda_uf.py         # Algoritmo de Análise de Renda (Censo 2022)
        ├── icon_renda.png              # Ícone da ferramenta de Renda
        ├── analise_saneamento_uf.py    # Algoritmo de Saneamento Básico (Censo 2022)
        └── icon_saneamento.png         # Ícone da ferramenta de Saneamento
```

---

## 📄 Licença e Autoria

* **Autor:** Leandro França (IFPB) — `leandro.franca@ifpb.edu.br`
* **Repositório:** [github.com/leandrofranca-ifpb/ibge-dados-qgis](https://github.com/leandrofranca-ifpb/ibge-dados-qgis)
* **Licença:** Distribuído sob a licença **GNU General Public License v3.0 (GPL-3.0)**. Consulte o arquivo `LICENSE` para mais informações.
* **Fonte dos Dados:** Instituto Brasileiro de Geografia e Estatística (IBGE) — Malhas Territoriais (2022) e Censo Demográfico 2022 (Agregados por Municípios).
