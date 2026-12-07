"""Read saved Word comments locally, without executing Word or loading external resources."""

import re
from datetime import datetime
from io import BytesIO
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5
from xml.etree.ElementTree import Element, ParseError
from zipfile import BadZipFile, ZipFile

from defusedxml.common import DefusedXmlException
from defusedxml.ElementTree import fromstring

from ...review_campaign.api import CampaignId, DalId
from ...review_workspace.api import DocumentRevisionId
from ..domain import (
    DocumentAnchor,
    FindingId,
    FindingOrigin,
    FindingPriority,
    Reviewer,
    ReviewFinding,
)

_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_MAX_PACKAGE = 64 * 1024 * 1024
_MAX_PART = 16 * 1024 * 1024
_PRIORITY = re.compile(r"#\s*([0-9])\b")


class WordCommentsError(OSError):
    """The saved document could not be read completely."""


def _xml(archive: ZipFile, name: str) -> Element:
    with archive.open(name) as part:
        content = part.read(_MAX_PART + 1)
    if len(content) > _MAX_PART:
        raise WordCommentsError("Composant Word trop volumineux.")
    return fromstring(content, forbid_dtd=True)


def _comment_body(comment: Element) -> str:
    return "\n".join(
        "".join(node.text or "" for node in paragraph.iter(f"{_NS}t"))
        for paragraph in comment.iter(f"{_NS}p")
    )


def _comment_text(raw: str) -> tuple[str, FindingPriority | None]:
    text = re.sub(
        r" +", " ", raw.replace("\n", " ").replace("\r", " ").replace("\x07", " ")
    ).strip()
    match = _PRIORITY.search(text)
    if match is None:
        return text, None
    cleaned = (text[: match.start()] + text[match.end() :]).strip()
    # Do not silently drop a comment containing only a priority tag.
    return cleaned or text, FindingPriority(f"P{match.group(1)}")


def _ranges(document: Element) -> tuple[str, dict[str, int], dict[str, int]]:
    chunks: list[str] = []
    position = 0
    starts: dict[str, int] = {}
    ends: dict[str, int] = {}
    for node in document.iter():
        tag = node.tag
        identifier = node.get(f"{_NS}id")
        if tag == f"{_NS}commentRangeStart" and identifier is not None:
            starts[identifier] = position
        elif tag == f"{_NS}commentRangeEnd" and identifier is not None:
            ends[identifier] = position
        elif tag == f"{_NS}commentReference" and identifier is not None:
            starts.setdefault(identifier, position)
            ends.setdefault(identifier, position)
        else:
            text = (
                node.text or ""
                if tag == f"{_NS}t"
                else "\n"
                if tag in {f"{_NS}p", f"{_NS}br"}
                else "\t"
                if tag == f"{_NS}tab"
                else ""
            )
            chunks.append(text)
            position += len(text)
    return "".join(chunks), starts, ends


def read_word_comments(
    path: Path, campaign_id: CampaignId, dal_id: DalId, revision_id: DocumentRevisionId
) -> list[ReviewFinding]:
    """Project one saved revision. Never guess a page from the DOCX XML."""
    try:
        with path.open("rb") as stream:
            data = stream.read(_MAX_PACKAGE + 1)
        if len(data) > _MAX_PACKAGE:
            raise WordCommentsError("Document Word trop volumineux.")
        with ZipFile(BytesIO(data)) as archive:
            names = archive.namelist()
            if len(names) != len(set(names)) or len(names) > 10_000:
                raise WordCommentsError("Archive Word invalide.")
            document = _xml(archive, "word/document.xml")
            if "word/comments.xml" not in names:
                if any(node.tag == f"{_NS}commentReference" for node in document.iter()):
                    raise WordCommentsError("Partie des commentaires Word absente.")
                return []
            comments = _xml(archive, "word/comments.xml")
            if comments.tag != f"{_NS}comments":
                raise WordCommentsError("Format des commentaires Word non pris en charge.")
        body, starts, ends = _ranges(document)
        result: list[ReviewFinding] = []
        seen: set[str] = set()
        for comment in comments.findall(f"{_NS}comment"):
            identifier = comment.get(f"{_NS}id")
            author = comment.get(f"{_NS}author")
            date = comment.get(f"{_NS}date")
            if identifier is None or identifier in seen or author is None or date is None:
                raise WordCommentsError("Identité ou métadonnées de commentaire Word incomplètes.")
            seen.add(identifier)
            timestamp = datetime.fromisoformat(date)
            raw = _comment_body(comment)
            text, priority = _comment_text(raw)
            start, end = starts.get(identifier), ends.get(identifier)
            excerpt = (
                body[start:end][:5000]
                if start is not None and end is not None and end >= start
                else None
            )
            anchor = DocumentAnchor(revision_id, excerpt=excerpt or None, logical_position=start)
            result.append(
                ReviewFinding(
                    id=FindingId(
                        uuid5(
                            NAMESPACE_URL,
                            f"word:{campaign_id}:{dal_id}:{revision_id}:{identifier}",
                        )
                    ),
                    campaign_id=campaign_id,
                    dal_id=dal_id,
                    revision_id=revision_id,
                    reviewer=Reviewer(author),
                    created_at=timestamp,
                    modified_at=timestamp,
                    priority=priority,
                    jira_reference=None,
                    anchor=anchor,
                    text=text,
                    origin=FindingOrigin.WORD,
                    # No navigation for point anchors or excerpts clipped for display.
                    word_body=raw
                    if start is not None
                    and end is not None
                    and 0 < end - start <= 5000
                    and excerpt
                    and excerpt.strip()
                    else None,
                )
            )
        return result
    except WordCommentsError:
        raise
    except (
        OSError,
        KeyError,
        BadZipFile,
        ParseError,
        DefusedXmlException,
        ValueError,
        RuntimeError,
    ) as error:
        raise WordCommentsError(
            "Commentaires Word illisibles. Enregistrez puis fermez Word et réessayez."
        ) from error
