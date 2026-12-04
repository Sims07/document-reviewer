"""Local, revision-scoped editable copies; the original is never opened for writing."""

from collections.abc import Callable
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID

from .adapters import validate_word_input
from .local_file import read_limited
from .ports import DocumentError


class WordReviewCopyStore:
    def __init__(self, root: Path, copy_file: Callable[[Path, Path], None]) -> None:
        self.root = root
        self.copy_file = copy_file

    def path_for(self, campaign: UUID, dal: UUID, revision: UUID) -> Path:
        return self.root / str(campaign) / str(dal) / f"DR-{dal.hex}-{revision.hex}.docx"

    def prepare(
        self, source: Path, campaign: UUID, dal: UUID, revision: UUID, fingerprint: str
    ) -> Path:
        if source.suffix.lower() != ".docx":
            raise DocumentError("Word natif nécessite un DOCX.")
        content = read_limited(source)
        if sha256(content).hexdigest() != fingerprint:
            raise DocumentError("La révision source a changé. Rouvrez le DAL.")
        validate_word_input(content, native=True)
        destination = self.path_for(campaign, dal, revision)
        try:
            if destination.is_symlink():
                raise DocumentError("Lien de fichier non autorisé.")
            if destination.exists():
                validate_word_input(read_limited(destination), native=True)
                return destination
            destination.parent.mkdir(parents=True, exist_ok=True)
            with TemporaryDirectory(dir=destination.parent) as temp:
                staging = Path(temp) / destination.name
                self.copy_file(source, staging)
                if sha256(read_limited(staging)).hexdigest() != fingerprint:
                    raise DocumentError("La source a changé pendant la copie.")
                # Publish without replacing a previously annotated copy.
                destination.hardlink_to(staging)
            return destination
        except OSError as error:
            raise DocumentError("Impossible de préparer la copie locale Word.") from error


def copy_windows_file(source: Path, destination: Path) -> None:
    """Windows CopyFile preserves NTFS streams, including Zone.Identifier."""
    import sys

    if sys.platform != "win32":
        raise DocumentError("Word natif est disponible uniquement sous Windows.")
    try:
        import win32file

        if win32file.GetDriveType(str(destination.anchor)) != 3:
            raise DocumentError("La copie Word doit rester sur un disque local.")
        win32file.CopyFile(str(source), str(destination), True)
        # Fail closed if a security stream exists on the source but was not copied.
        zone = Path(str(source) + ":Zone.Identifier")
        try:
            original_zone = zone.read_bytes()
        except FileNotFoundError:
            return
        if Path(str(destination) + ":Zone.Identifier").read_bytes() != original_zone:
            raise DocumentError("Les métadonnées de sécurité Word n’ont pas été conservées.")
    except DocumentError:
        raise
    except Exception as error:
        raise DocumentError("Copie Windows refusée ou indisponible.") from error
