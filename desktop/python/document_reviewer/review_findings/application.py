"""Use cases for authoring, restoring, and exporting review findings."""

import re
from collections.abc import Callable
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from uuid import UUID

from ..review_campaign.api import CampaignId, DalId
from ..review_workspace.api import DocumentRevisionId
from .domain import (
    AnchorState,
    DocumentAnchor,
    FindingOrigin,
    FindingPriority,
    PageProvenance,
    ReadingSheet,
    ReadingSheetExport,
    ReadingSheetMetadata,
    ReadingSheetRow,
    Reviewer,
    ReviewFinding,
    export_order,
)
from .ports import (
    ExportWriter,
    FindingRepository,
    PartialWordComments,
    PartialWordSnapshot,
    ReviewerProfileStore,
)

_VERSION_PATTERN = re.compile(r"(?:^|[^A-Za-z0-9])V(\d{1,2})(?![0-9])", re.IGNORECASE)


class FindingNotFoundError(LookupError):
    pass


class DestinationExistsError(FileExistsError):
    pass


class ReviewFindings:
    def __init__(
        self,
        repository: FindingRepository,
        profile: ReviewerProfileStore,
        now: Callable[[], datetime],
        word_comments: Callable[[CampaignId, DalId], list[ReviewFinding]] | None = None,
    ) -> None:
        self.repository = repository
        self.profile = profile
        self.now = now
        self.word_comments = word_comments

    def create(
        self,
        *,
        campaign_id: CampaignId,
        dal_id: DalId,
        revision_id: DocumentRevisionId,
        text: str,
        priority: FindingPriority | None = None,
        jira_reference: str | None = None,
        anchor: DocumentAnchor | None = None,
        reviewer_name: str | None = None,
    ) -> ReviewFinding:
        reviewer = Reviewer(reviewer_name if reviewer_name is not None else self.profile.get_name())
        finding = ReviewFinding.create(
            campaign_id=campaign_id,
            dal_id=dal_id,
            revision_id=revision_id,
            reviewer=reviewer,
            created_at=self.now(),
            priority=priority,
            jira_reference=jira_reference.strip() if jira_reference else None,
            anchor=anchor,
            text=text,
        )
        self.repository.save(finding)
        return finding

    def update(
        self,
        campaign_id: CampaignId,
        dal_id: DalId,
        finding_id: UUID,
        *,
        text: str,
        priority: FindingPriority | None,
        jira_reference: str | None,
        anchor: DocumentAnchor | None,
        reviewer_name: str,
        revision_id: DocumentRevisionId,
    ) -> ReviewFinding:
        existing = self.repository.get_for_dal(campaign_id, dal_id, finding_id)
        if existing is None:
            raise FindingNotFoundError(str(finding_id))
        updated = replace(
            existing,
            revision_id=revision_id,
            reviewer=Reviewer(reviewer_name),
            modified_at=self.now(),
            priority=priority,
            jira_reference=jira_reference.strip() if jira_reference else None,
            anchor=anchor,
            text=text.strip(),
        )
        self.repository.save(updated)
        return updated

    def delete(self, campaign_id: CampaignId, dal_id: DalId, finding_id: UUID) -> None:
        if self.repository.get_for_dal(campaign_id, dal_id, finding_id) is None:
            raise FindingNotFoundError(str(finding_id))
        self.repository.delete(campaign_id, dal_id, finding_id)

    def list_for_dal(self, campaign_id: CampaignId, dal_id: DalId) -> list[ReviewFinding]:
        manual = self.repository.list_for_dal(campaign_id, dal_id)
        if self.word_comments is None:
            return manual
        partial = None
        try:
            word = self.word_comments(campaign_id, dal_id)
        except PartialWordComments as error:
            word = list(error.findings)
            partial = error.snapshot
        seen = {finding.id for finding in manual}
        for finding in word:
            if (
                finding.origin is not FindingOrigin.WORD
                or finding.campaign_id != campaign_id
                or finding.dal_id != dal_id
                or finding.id in seen
            ):
                raise ValueError("Projection de commentaires Word invalide.")
            seen.add(finding.id)
        if partial is not None:
            raise PartialWordComments(tuple(manual + word), partial.skipped, partial.file_sha256)
        return manual + word

    def set_reviewer_profile(self, name: str) -> None:
        Reviewer(name.strip())
        self.profile.set_name(name.strip())

    def get_reviewer_profile(self) -> str:
        return self.profile.get_name()

    def anchor_states(
        self, findings: list[ReviewFinding], current_revision: DocumentRevisionId | None
    ) -> dict[UUID, AnchorState]:
        result: dict[UUID, AnchorState] = {}
        for finding in findings:
            if finding.anchor is None:
                result[finding.id] = AnchorState.GENERAL
            elif current_revision is None:
                result[finding.id] = AnchorState.UNAVAILABLE
            else:
                result[finding.id] = finding.anchor.state_for(current_revision)
        return result

    def export_dal(
        self,
        *,
        campaign_id: CampaignId,
        dal_id: DalId,
        source_filename: str,
        destination: Path,
        writer: ExportWriter,
        overwrite: bool = False,
        bo_fo_override: str | None = None,
        version_override: str | None = None,
        confirmed_partial: PartialWordSnapshot | None = None,
    ) -> Path:
        if destination.exists() and not overwrite:
            raise DestinationExistsError(str(destination))
        skipped = 0
        try:
            findings = self.list_for_dal(campaign_id, dal_id)
        except PartialWordComments as error:
            if not error.findings or error.snapshot != confirmed_partial:
                raise
            findings, skipped = list(error.findings), error.skipped
        else:
            if confirmed_partial is not None:
                raise ValueError("Lecture modifiée depuis la confirmation de l’export partiel.")
        sheet = build_reading_sheet(
            findings,
            source_filename=source_filename,
            bo_fo_override=bo_fo_override,
            version_override=version_override,
            skipped_word_comments=skipped,
        )
        return writer.write(sheet, destination, overwrite=overwrite)

    def export_campaign(
        self,
        *,
        campaign_id: CampaignId,
        dal_sources: list[tuple[DalId, str]],
        destination_directory: Path,
        writer: ExportWriter,
        overwrite: bool = False,
    ) -> list[ReadingSheetExport]:
        destination_directory.mkdir(parents=True, exist_ok=True)
        targets = campaign_export_targets(dal_sources, destination_directory)
        if not overwrite and any(path.exists() for path in targets):
            raise DestinationExistsError("At least one campaign FDL already exists")
        # Read all inputs before creating any workbook; use one snapshot per DAL.
        snapshots = [self.list_for_dal(campaign_id, dal_id) for dal_id, _ in dal_sources]
        exports = []
        for (dal_id, source_filename), target, findings in zip(
            dal_sources, targets, snapshots, strict=True
        ):
            sheet = build_reading_sheet(findings, source_filename=source_filename)
            path = writer.write(sheet, target, overwrite=overwrite)
            exports.append(ReadingSheetExport(str(path), campaign_id, dal_id, len(findings)))
        return exports


def build_reading_sheet(
    findings: list[ReviewFinding],
    *,
    source_filename: str,
    bo_fo_override: str | None = None,
    version_override: str | None = None,
    skipped_word_comments: int = 0,
) -> ReadingSheet:
    name = Path(source_filename).name
    inferred_bo_fo = "BO" if "BO" in name.upper() else "FO" if "FO" in name.upper() else "NA"
    version_match = _VERSION_PATTERN.search(name)
    inferred_version = version_match.group(1) if version_match is not None else ""
    bo_fo = (
        bo_fo_override.strip().upper()
        if bo_fo_override is not None and bo_fo_override.strip()
        else inferred_bo_fo
    )
    if bo_fo not in {"BO", "FO", "NA"}:
        raise ValueError("BO / FO must be BO, FO, or NA")
    version = version_override.strip() if version_override is not None else inferred_version
    ordered = sorted(findings, key=export_order)
    rows = tuple(
        ReadingSheetRow(
            reference=index,
            finding=finding,
            page_and_paragraph=_format_location(finding),
            applicable_content=finding.anchor.excerpt
            if finding.anchor and finding.anchor.excerpt
            else "",
        )
        for index, finding in enumerate(ordered, start=1)
    )
    return ReadingSheet(ReadingSheetMetadata(bo_fo, version), rows, skipped_word_comments)


def _format_location(finding: ReviewFinding) -> str:
    anchor = finding.anchor
    if anchor is None:
        return ""
    page = anchor.page_number
    paragraph = anchor.paragraph
    position = anchor.logical_position
    if page is None and paragraph is None and position is None:
        return ""
    if page is None:
        page_text = "Page non déterminée" if paragraph is not None else ""
    elif anchor.provenance == PageProvenance.MANUAL:
        page_text = f"Page saisie : {page}"
    elif anchor.provenance == PageProvenance.ESTIMATED:
        page_text = f"Page estimée : {page}"
    else:
        page_text = str(page)
    if paragraph:
        return f"{page_text + ', ' if page_text else ''}paragraphe {paragraph}"
    if position is not None and anchor.location is None:
        return f"{page_text + ', ' if page_text else ''}position texte {position}"
    return page_text


def _safe_stem(source_filename: str) -> str:
    stem = Path(source_filename).stem
    sanitized = re.sub(r"[^A-Za-z0-9._-]+", "_", stem).strip("._-")
    return sanitized[:80] or "DAL"


def campaign_export_targets(
    dal_sources: list[tuple[DalId, str]], destination_directory: Path
) -> list[Path]:
    stems = [_safe_stem(source_filename) for _, source_filename in dal_sources]
    duplicate_stems = {stem for stem in stems if stems.count(stem) > 1}
    return [
        destination_directory
        / (f"{stem}-{dal_id}.xlsx" if stem in duplicate_stems else f"{stem}.xlsx")
        for (dal_id, _), stem in zip(dal_sources, stems, strict=True)
    ]
