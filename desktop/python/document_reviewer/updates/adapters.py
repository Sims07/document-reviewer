"""Read the public release feed and stage verified packages without touching user data."""

import hashlib
import json
import re
import shutil
import stat
from http.client import HTTPMessage
from pathlib import Path, PurePosixPath
from ssl import SSLError
from tempfile import TemporaryDirectory
from threading import Event
from time import monotonic
from typing import IO
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from zipfile import ZipFile

from .api import Release, UpdateCheckError

REPOSITORY = "Sims07/document-reviewer"
FEED = f"https://github.com/{REPOSITORY}/releases/latest/download/update.json"
MAX_ARCHIVE = 100 * 1024 * 1024
MAX_EXTRACTED = 200 * 1024 * 1024
HOSTS = {"github.com", "release-assets.githubusercontent.com"}
VERSION = r"[0-9]+\.[0-9]+\.[0-9]+"
ASSET = re.compile(rf"document-reviewer-python-({VERSION})\.zip")
TAG = re.compile(r"desktop-build-([1-9][0-9]{0,9})")


def allowed_url(url: str) -> bool:
    parsed = urlsplit(url)
    return (
        parsed.scheme == "https"
        and parsed.hostname in HOSTS
        and parsed.username is None
        and parsed.password is None
        and parsed.port in (None, 443)
    )


class ReleaseRedirect(HTTPRedirectHandler):
    def redirect_request(
        self,
        req: Request,
        fp: IO[bytes],
        code: int,
        msg: str,
        headers: HTTPMessage,
        newurl: str,
    ) -> Request | None:
        if not allowed_url(newurl):
            raise ValueError("Redirection non autorisée")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def read_build_metadata(package: Path) -> tuple[int, str]:
    data = json.loads((package / "build.json").read_text(encoding="utf-8"))
    value = data["build"]
    if type(value) is not int or value < 0:
        raise ValueError("Numéro de build invalide")
    version = data.get("version")
    if not isinstance(version, str) or not re.fullmatch(VERSION, version):
        version = ""
    return int(value), version


def read_build(package: Path) -> int:
    return read_build_metadata(package)[0]


def parse_release(data: object, current: int) -> Release | None:
    if not isinstance(data, dict):
        raise ValueError("Publication invalide")
    tag = TAG.fullmatch(str(data.get("tag_name", "")))
    if not tag or data.get("draft") is not False or data.get("prerelease") is not False:
        raise ValueError("Publication non stable")
    build = int(tag.group(1))
    if build <= current:
        return None
    assets = data.get("assets")
    if not isinstance(assets, list):
        raise ValueError("Ressources invalides")
    candidates = [
        asset
        for asset in assets
        if isinstance(asset, dict) and ASSET.fullmatch(str(asset.get("name", "")))
    ]
    if len(candidates) != 1:
        raise ValueError("Archive unique introuvable")
    asset = candidates[0]
    name = str(asset["name"])
    version = name.removeprefix("document-reviewer-python-").removesuffix(".zip")
    digest = str(asset.get("digest", ""))
    size = asset.get("size")
    url = f"https://github.com/{REPOSITORY}/releases/download/{tag.group(0)}/{name}"
    if (
        not re.fullmatch(r"sha256:[0-9a-f]{64}", digest)
        or type(size) is not int
        or not 0 < size <= MAX_ARCHIVE
        or asset.get("browser_download_url") != url
    ):
        raise ValueError("Intégrité de la publication non vérifiable")
    notes = data.get("body")
    return Release(
        build,
        version,
        url,
        digest.removeprefix("sha256:"),
        size,
        notes.strip()[:12000] if isinstance(notes, str) else "",
    )


def check_release(current: int) -> Release | None:
    opener = build_opener(ReleaseRedirect())
    request = Request(FEED, headers={"Accept": "application/json", "Cache-Control": "no-cache"})
    try:
        with opener.open(request, timeout=15) as response:
            payload = response.read(1024 * 1024 + 1)
        if len(payload) > 1024 * 1024:
            raise ValueError("Publication trop volumineuse")
        return parse_release(json.loads(payload), current)
    except HTTPError as error:
        if error.code == 429 or (
            error.code == 403 and error.headers.get("X-RateLimit-Remaining") == "0"
        ):
            message = "Limite de requêtes GitHub atteinte. Réessayez plus tard."
        elif error.code in (401, 403, 407):
            message = "Accès à GitHub refusé."
        elif error.code == 404:
            message = "Manifeste de mise à jour indisponible sur GitHub."
        else:
            message = f"GitHub a renvoyé une erreur HTTP {error.code}."
        raise UpdateCheckError(message) from error
    except URLError as error:
        if isinstance(error.reason, SSLError):
            raise UpdateCheckError("Connexion sécurisée à GitHub impossible.") from error
        if isinstance(error.reason, TimeoutError):
            raise UpdateCheckError("GitHub ne répond pas dans le délai prévu.") from error
        raise UpdateCheckError("Connexion à GitHub impossible.") from error
    except TimeoutError as error:
        raise UpdateCheckError("GitHub ne répond pas dans le délai prévu.") from error
    except SSLError as error:
        raise UpdateCheckError("Connexion sécurisée à GitHub impossible.") from error
    except OSError as error:
        raise UpdateCheckError("Connexion à GitHub interrompue.") from error
    except ValueError as error:
        raise UpdateCheckError("Publication GitHub invalide ou incomplète.") from error


def extract_verified(archive_path: Path, target: Path, release: Release, cancel: Event) -> None:
    root = f"document-reviewer-python-{release.version}"
    seen: set[str] = set()
    total = 0
    with ZipFile(archive_path) as archive:
        entries = archive.infolist()
        if len(entries) > 2000:
            raise ValueError("Archive trop volumineuse")
        for entry in entries:
            path = PurePosixPath(entry.filename)
            relative = path.parts[1:]
            if (
                len(path.parts) < 2
                or path.parts[0] != root
                or any(not re.fullmatch(r"[a-zA-Z0-9_.-]+", part) for part in path.parts)
                or any(part in (".", "..") or part.endswith(".") for part in path.parts)
                or any(
                    re.fullmatch(r"CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9]", part.split(".")[0].upper())
                    for part in path.parts
                )
                or entry.filename != path.as_posix()
                or stat.S_ISLNK(entry.external_attr >> 16)
                or entry.is_dir()
                or path.as_posix().casefold() in seen
            ):
                raise ValueError("Chemin d'archive interdit")
            if len(relative) == 1:
                if relative[0] not in {
                    "Install.cmd",
                    "Start.cmd",
                    "WINDOWS.md",
                    "requirements.lock",
                    "launcher.py",
                    "build.json",
                }:
                    raise ValueError("Fichier racine inattendu")
            elif relative[0] != "document_reviewer" or not (
                path.suffix == ".py"
                or relative == ("document_reviewer", "preview_assets", "preview.js")
            ):
                raise ValueError("Fichier inattendu")
            seen.add(path.as_posix().casefold())
            total += entry.file_size
            if total > MAX_EXTRACTED:
                raise ValueError("Archive décompressée trop volumineuse")
        for entry in entries:
            if cancel.is_set():
                raise InterruptedError()
            destination = target.joinpath(*PurePosixPath(entry.filename).parts[1:])
            destination.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(entry) as source, destination.open("xb") as output:
                shutil.copyfileobj(source, output)
    if read_build(target) != release.build:
        raise ValueError("Build inattendu")
    for required in (
        "requirements.lock",
        "document_reviewer/__main__.py",
        "document_reviewer/__init__.py",
        "document_reviewer/preview_assets/preview.js",
        "launcher.py",
        "Start.cmd",
        "Install.cmd",
    ):
        if not (target / required).is_file():
            raise ValueError("Archive incomplète")


def stage_release(root: Path, release: Release, cancel: Event) -> None:
    if not allowed_url(release.url):
        raise ValueError("Source non autorisée")
    versions = root / ".versions"
    versions.mkdir(exist_ok=True)
    destination = versions / str(release.build)
    opener = build_opener(ReleaseRedirect())
    with TemporaryDirectory(dir=versions) as temporary:
        temp = Path(temporary)
        archive = temp / "release.zip"
        digest = hashlib.sha256()
        size = 0
        deadline = monotonic() + 180
        with opener.open(Request(release.url), timeout=15) as response, archive.open("wb") as out:
            while chunk := response.read(64 * 1024):
                if cancel.is_set() or monotonic() > deadline:
                    raise InterruptedError()
                size += len(chunk)
                if size > release.size:
                    raise ValueError("Taille inattendue")
                digest.update(chunk)
                out.write(chunk)
        if size != release.size or digest.hexdigest() != release.digest:
            raise ValueError("Empreinte SHA-256 incorrecte")
        package = temp / "package"
        extract_verified(archive, package, release, cancel)
        if cancel.is_set():
            raise InterruptedError()
        if destination.exists():
            shutil.rmtree(destination)
        package.rename(destination)
    marker = root / ".pending-update.tmp"
    marker.write_text(str(release.build), encoding="ascii")
    marker.replace(root / ".pending-update")
