"""Conversão de formatos comuns de documentos para DOCX.

Formatos aceitos no conversor: PDF, DOC, DOCX, ODT, RTF, TXT e HTML/HTM.
Arquivos DOC/ODT/RTF/TXT/HTML são convertidos com o LibreOffice headless;
PDF é convertido com pdf2docx. DOCX válido é devolvido sem alterações.

Todos os arquivos são processados em diretório temporário, com perfil isolado do
LibreOffice e limite de tempo. Os arquivos temporários são removidos ao final.
"""

from __future__ import annotations

import importlib.util
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path, PurePosixPath, PureWindowsPath

from . import config
from .validation import ValidationResult, validate_upload


class ConversionError(Exception):
    """Falha de conversão com uma mensagem segura para a interface."""


CONVERTIBLE_EXTENSIONS = (".pdf", ".doc", ".docx", ".odt", ".rtf", ".txt", ".html", ".htm")
_PDF_SIGNATURE = b"%PDF-"
_RTF_SIGNATURE = b"{\\rtf"
_ODT_MIMETYPE = b"application/vnd.oasis.opendocument.text"


def find_soffice() -> str | None:
    """Localiza o executável do LibreOffice."""
    return shutil.which("soffice") or shutil.which("libreoffice")


def is_available() -> bool:
    """Retorna se o LibreOffice está disponível para os formatos que o usam."""
    return find_soffice() is not None


def _safe_filename(filename: str | None) -> str:
    name = PureWindowsPath(PurePosixPath(filename or "").name).name.strip()
    return name or "documento"


def _validate_conversion_upload(filename: str | None, data: bytes | None) -> ValidationResult:
    """Valida tamanho, extensão e assinaturas mínimas antes de converter."""
    name = _safe_filename(filename)
    lower_name = name.lower()
    suffix = Path(lower_name).suffix

    if not filename or data is None:
        return ValidationResult(False, "no_file", "Selecione um arquivo para converter.", name, 0)
    size = len(data)
    if size == 0:
        return ValidationResult(False, "empty", "O arquivo está vazio.", name, size)
    max_bytes = config.MAX_UPLOAD_MB * 1024 * 1024
    if size > max_bytes:
        return ValidationResult(
            False,
            "too_large",
            f"O arquivo excede o limite de {config.MAX_UPLOAD_MB} MB.",
            name,
            size,
        )
    if suffix not in CONVERTIBLE_EXTENSIONS:
        return ValidationResult(
            False,
            "bad_extension",
            "Formato não aceito. Use PDF, DOC, DOCX, ODT, RTF, TXT ou HTML.",
            name,
            size,
        )

    # Reutiliza a validação mais rigorosa do REDIGE para os formatos Word.
    if suffix in (".doc", ".docx"):
        return validate_upload(name, data)

    if suffix == ".pdf":
        if not data.startswith(_PDF_SIGNATURE):
            return ValidationResult(False, "bad_signature", "O conteúdo não corresponde a um PDF válido.", name, size)
    elif suffix == ".rtf":
        if not data.lstrip(b"\xef\xbb\xbf \t\r\n")[:5].lower() == _RTF_SIGNATURE:
            return ValidationResult(False, "bad_signature", "O conteúdo não corresponde a um arquivo RTF válido.", name, size)
    elif suffix == ".odt":
        try:
            import io

            with zipfile.ZipFile(io.BytesIO(data)) as package:
                entries = package.infolist()
                total_uncompressed = sum(entry.file_size for entry in entries)
                if (
                    len(entries) > config.MAX_ZIP_ENTRIES
                    or total_uncompressed > config.MAX_UNCOMPRESSED_MB * 1024 * 1024
                    or "mimetype" not in package.namelist()
                    or "content.xml" not in package.namelist()
                ):
                    raise ValueError("estrutura inválida")
                if package.read("mimetype") != _ODT_MIMETYPE:
                    raise ValueError("tipo inválido")
                if any(name.startswith(("Basic/", "Scripts/")) for name in package.namelist()):
                    return ValidationResult(
                        False,
                        "has_macros",
                        "O documento ODT contém scripts/macros e foi recusado.",
                        name,
                        size,
                    )
        except (zipfile.BadZipFile, zipfile.LargeZipFile, OSError, RuntimeError, ValueError, KeyError):
            return ValidationResult(False, "corrupted", "O arquivo ODT está corrompido ou tem estrutura inválida.", name, size)
    elif suffix in (".txt", ".html", ".htm"):
        # Evita encaminhar conteúdo binário arbitrário ao processador de documentos.
        if b"\x00" in data and suffix != ".txt":
            return ValidationResult(False, "bad_signature", "O arquivo não parece ser um documento de texto válido.", name, size)
        if suffix == ".txt" and b"\x00" in data and not (data.startswith(b"\xff\xfe") or data.startswith(b"\xfe\xff")):
            return ValidationResult(False, "bad_signature", "O arquivo TXT contém dados binários inválidos.", name, size)

    return ValidationResult(True, "ok_conversion", "Arquivo aceito para conversão.", name, size, suffix.lstrip("."))


def _run_libreoffice_to_docx(data: bytes, source_extension: str) -> bytes:
    exe = find_soffice()
    if exe is None:
        raise ConversionError(
            "O LibreOffice não está instalado no servidor. No Ubuntu, instale-o com: sudo apt install libreoffice-writer."
        )

    with tempfile.TemporaryDirectory(prefix="redige_convert_") as temporary_directory:
        base = Path(temporary_directory)
        source_dir = base / "entrada"
        output_dir = base / "saida"
        profile_dir = base / "perfil"
        source_dir.mkdir()
        output_dir.mkdir()
        source = source_dir / f"entrada{source_extension}"
        source.write_bytes(data)

        command = [
            exe,
            "--headless",
            "--norestore",
            "--nolockcheck",
            "--nodefault",
            "--nologo",
            f"-env:UserInstallation={profile_dir.as_uri()}",
            "--convert-to",
            "docx:MS Word 2007 XML",
            "--outdir",
            str(output_dir),
            str(source),
        ]
        try:
            subprocess.run(
                command,
                check=True,
                capture_output=True,
                timeout=config.CONVERSION_TIMEOUT_S,
                env={
                    "PATH": "/usr/bin:/bin:/usr/local/bin",
                    "HOME": str(base),
                    "LANG": "C.UTF-8",
                },
            )
        except subprocess.TimeoutExpired as exc:
            raise ConversionError("A conversão excedeu o tempo limite e foi cancelada.") from exc
        except subprocess.CalledProcessError as exc:
            details = (exc.stderr or exc.stdout or b"").decode("utf-8", errors="replace").strip()
            message = "O LibreOffice não conseguiu converter esse arquivo. Ele pode estar protegido por senha, corrompido ou usar um recurso não suportado."
            if "source format" in details.lower() or "no export filter" in details.lower():
                message = f"O LibreOffice não oferece conversão para DOCX a partir de {source_extension.upper()} neste servidor."
            raise ConversionError(message) from exc
        except OSError as exc:
            raise ConversionError("Não foi possível iniciar o LibreOffice para converter o arquivo.") from exc

        output = output_dir / "entrada.docx"
        if not output.is_file() or output.stat().st_size == 0:
            raise ConversionError(
                "A conversão não gerou um DOCX válido. O arquivo pode estar protegido por senha ou corrompido."
            )
        return output.read_bytes()


def _run_pdf2docx(data: bytes) -> bytes:
    """Executa pdf2docx em processo separado para impor timeout ao processamento."""
    if importlib.util.find_spec("pdf2docx") is None:
        raise ConversionError(
            "A conversão de PDF requer a dependência pdf2docx. Instale as dependências do projeto com: python -m pip install -r requirements.txt."
        )

    with tempfile.TemporaryDirectory(prefix="redige_pdf_") as temporary_directory:
        base = Path(temporary_directory)
        source = base / "entrada.pdf"
        output = base / "saida.docx"
        source.write_bytes(data)
        script = """
import sys
import fitz
from pdf2docx import Converter
source, target, max_pages = sys.argv[1], sys.argv[2], int(sys.argv[3])
with fitz.open(source) as pdf:
    if pdf.needs_pass:
        raise SystemExit('PDF protegido por senha.')
    if pdf.page_count == 0:
        raise SystemExit('PDF sem páginas.')
    if pdf.page_count > max_pages:
        raise SystemExit('O PDF excede o limite de páginas permitido para conversão.')
    if not any(page.get_text('text').strip() for page in pdf):
        raise SystemExit('PDF escaneado sem camada de texto; OCR necessário.')
converter = Converter(source)
try:
    converter.convert(target, multi_processing=False)
finally:
    converter.close()
"""
        try:
            process = subprocess.run(
                [sys.executable, "-c", script, str(source), str(output), str(config.MAX_CONVERSION_PDF_PAGES)],
                check=True,
                capture_output=True,
                timeout=config.CONVERSION_TIMEOUT_S,
                env={
                    "PATH": "/usr/bin:/bin:/usr/local/bin",
                    "HOME": str(base),
                    "LANG": "C.UTF-8",
                    "PYTHONNOUSERSITE": "1",
                },
            )
        except subprocess.TimeoutExpired as exc:
            raise ConversionError("A conversão do PDF excedeu o tempo limite e foi cancelada.") from exc
        except subprocess.CalledProcessError as exc:
            details = (exc.stderr or exc.stdout or b"").decode("utf-8", errors="replace").strip()
            lowered = details.lower()
            if "protegido por senha" in lowered or "needs_pass" in lowered:
                message = "O PDF está protegido por senha. Remova a proteção e tente novamente."
            elif "excede o limite de páginas" in lowered:
                message = f"O PDF excede o limite de {config.MAX_CONVERSION_PDF_PAGES} páginas para conversão."
            elif "sem páginas" in lowered:
                message = "O PDF não contém páginas para converter."
            elif "ocr necessário" in lowered:
                message = "Este PDF parece ser escaneado (páginas em imagem) e não contém texto selecionável. É necessário aplicar OCR antes da conversão."
            else:
                message = "Não foi possível converter esse PDF. PDFs escaneados podem exigir OCR; arquivos protegidos ou corrompidos também podem falhar."
            raise ConversionError(message) from exc
        except OSError as exc:
            raise ConversionError("Não foi possível iniciar o conversor de PDF.") from exc

        if not output.is_file() or output.stat().st_size == 0:
            raise ConversionError("A conversão do PDF não gerou um arquivo DOCX válido.")
        return output.read_bytes()


def convert_to_docx(filename: str | None, data: bytes | None) -> tuple[bytes, ValidationResult, str]:
    """Converte um documento suportado para DOCX e retorna bytes, validação e mensagem."""
    check = _validate_conversion_upload(filename, data)
    if not check.ok or data is None:
        raise ConversionError(check.message)

    extension = Path(_safe_filename(filename)).suffix.lower()
    if extension == ".docx":
        # O documento já está no formato alvo; devolver o pacote validado evita perda de conteúdo.
        output = data
        message = "O arquivo já estava em DOCX; ele foi validado e mantido sem alterações."
    elif extension == ".pdf":
        output = _run_pdf2docx(data)
        message = "PDF convertido. Confira a formatação no DOCX, pois tabelas, colunas e PDFs escaneados podem exigir ajustes."
    else:
        output = _run_libreoffice_to_docx(data, extension)
        message = f"Arquivo {extension[1:].upper()} convertido para DOCX. Confira a formatação antes de usar o documento."

    output_check = validate_upload("convertido.docx", output)
    if not output_check.ok:
        raise ConversionError(
            "O conversor gerou um arquivo que não passou na validação DOCX. A saída foi descartada."
        )
    return output, check, message


def doc_to_docx(data: bytes) -> bytes:
    """Compatibilidade com o fluxo antigo da revisão de minutas .DOC."""
    output = _run_libreoffice_to_docx(data, ".doc")
    output_check = validate_upload("convertido.docx", output)
    if not output_check.ok:
        raise ConversionError("A conversão do .DOC gerou um arquivo DOCX inválido.")
    return output
