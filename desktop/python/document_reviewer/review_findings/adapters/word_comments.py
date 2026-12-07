"""Read saved Word comments locally, without executing Word or loading external resources."""

import re
from collections import Counter
from datetime import UTC, datetime
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5
from xml.etree.ElementTree import Element, ParseError
from zipfile import BadZipFile, ZipFile
from zlib import error as CompressionError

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
from ..ports import PartialWordComments, WordCommentsError, WordCommentsErrorCode

_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_DATE_UTC = "{http://schemas.microsoft.com/office/word/2023/wordml/word16du}dateUtc"
_MAX_PACKAGE = 64 * 1024 * 1024
_MAX_PART = 16 * 1024 * 1024
_PRIORITY = re.compile(r"#\s*([0-9])\b")


def _xml(archive: ZipFile, name: str) -> Element:
    with archive.open(name) as part:
        content = part.read(_MAX_PART + 1)
    if len(content) > _MAX_PART:
        raise WordCommentsError(WordCommentsErrorCode.SIZE)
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


def _timestamp(comment: Element) -> datetime | None:
    # Preserve the report's existing calendar date when Word writes both attributes.
    for key in (f"{_NS}date", _DATE_UTC):
        value = comment.get(key)
        if value is None or "T" not in value:
            continue
        try:
            timestamp = datetime.fromisoformat(value)
        except ValueError:
            continue
        if key == _DATE_UTC and timestamp.utcoffset() is None:
            # This Microsoft extension is defined to be in UTC.
            return timestamp.replace(tzinfo=UTC)
        return timestamp
    return None


def read_word_comments(
    path: Path, campaign_id: CampaignId, dal_id: DalId, revision_id: DocumentRevisionId
) -> list[ReviewFinding]:
    """Project one saved revision. Never guess a page from the DOCX XML."""
    try:
        with path.open("rb") as stream:
            data = stream.read(_MAX_PACKAGE + 1)
        if len(data) > _MAX_PACKAGE:
            raise WordCommentsError(WordCommentsErrorCode.SIZE)
        with ZipFile(BytesIO(data)) as archive:
            names = archive.namelist()
            if len(names) != len(set(names)) or len(names) > 10_000:
                raise WordCommentsError(WordCommentsErrorCode.PACKAGE)
            document = _xml(archive, "word/document.xml")
            if document.tag != f"{_NS}document":
                raise WordCommentsError(WordCommentsErrorCode.FORMAT)
            if "word/comments.xml" not in names:
                if any(node.tag == f"{_NS}commentReference" for node in document.iter()):
                    raise WordCommentsError(WordCommentsErrorCode.FORMAT)
                return []
            comments = _xml(archive, "word/comments.xml")
            if comments.tag != f"{_NS}comments":
                raise WordCommentsError(WordCommentsErrorCode.FORMAT)
        body, starts, ends = _ranges(document)
        result: list[ReviewFinding] = []
        entries = comments.findall(f"{_NS}comment")
        identities = Counter(comment.get(f"{_NS}id") for comment in entries)
        skipped = 0
        for comment in entries:
            identifier = comment.get(f"{_NS}id")
            author = comment.get(f"{_NS}author")
            if (
                not identifier
                or not identifier.strip()
                or identities[identifier] != 1
                or not author
            ):
                skipped += 1
                continue
            try:
                timestamp = _timestamp(comment)
                raw = _comment_body(comment)
                text, priority = _comment_text(raw)
                start, end = starts.get(identifier), ends.get(identifier)
                excerpt = (
                    body[start:end][:5000]
                    if start is not None and end is not None and end >= start
                    else None
                )
                anchor = DocumentAnchor(
                    revision_id, excerpt=excerpt or None, logical_position=start
                )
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
            except ValueError:
                # A non-text comment or invalid author must not conceal the other records.
                skipped += 1
        if skipped:
            raise PartialWordComments(tuple(result), skipped, sha256(data).hexdigest())
        return result
    except WordCommentsError:
        raise
    except OSError as error:
        raise WordCommentsError(WordCommentsErrorCode.ACCESS) from error
    except (BadZipFile, CompressionError, RuntimeError) as error:
        raise WordCommentsError(WordCommentsErrorCode.PACKAGE) from error
    except (KeyError, ParseError, DefusedXmlException) as error:
        raise WordCommentsError(WordCommentsErrorCode.FORMAT) from error
    except ValueError as error:
        raise WordCommentsError(WordCommentsErrorCode.METADATA) from error
