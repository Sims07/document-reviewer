from pathlib import Path
from zipfile import ZipFile


def synthetic_docx(path: Path, extra: str = "") -> Path:
    with ZipFile(path, "w") as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr(
            "word/document.xml",
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            f"<w:body><w:p><w:r><w:t>DAL synthétique</w:t></w:r></w:p>{extra}</w:body>"
            "</w:document>",
        )
    return path
