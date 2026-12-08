"""Configuração central.

Valores marcados como "provisório" são decisões técnicas desta etapa, não
requisitos do PDF de arquitetura. Devem ser confirmados antes de produção.
"""
from pathlib import Path

APP_NAME = "REDIGE"
APP_SUBTITLE = "Conformidade Normativa"
PROFILE_LABEL = "Revisão restrita à Classe A"

# Decisão atual do projeto: .doc e .docx (o .doc é convertido para .docx antes da análise).
ALLOWED_EXTENSIONS = (".doc", ".docx")

# Provisório: o PDF manda limitar o tamanho do arquivo e o tamanho
# descompactado, mas não fixa os valores.
MAX_UPLOAD_MB = 50
MAX_UNCOMPRESSED_MB = 200
MAX_ZIP_ENTRIES = 10_000

# Provisório: tempo máximo da conversão de .doc para .docx.
CONVERSION_TIMEOUT_S = 90
MAX_CONVERSION_PDF_PAGES = 250

# Caminho do catálogo da Classe A. O arquivo incluído nesta entrega é provisório.
CATALOG_PATH = Path(__file__).resolve().parent.parent / "catalog" / "class_a_catalog.json"

ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets"
