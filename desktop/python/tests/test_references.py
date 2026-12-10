import sqlite3
from contextlib import closing
from uuid import uuid4

import pytest

from document_reviewer.review_workspace.adapters import SQLiteReferenceCatalog
from document_reviewer.review_workspace.navigation import (
    requires_reference_confirmation,
    stable_reference,
)
from document_reviewer.review_workspace.ports import ReferenceStorageError


@pytest.mark.parametrize(
    "value",
    [
        "http://example.invalid/page",
        "https://user:password@example.invalid/page",
        "https://example.invalid/login",
        "https://example.invalid/sso/continue",
        "https://example.invalid/%6cogin",
        "https://example.invalid/login.action",
        "https://example.invalid/#!/oauth/callback",
        "https://example.invalid/page?access_token=secret",
        "https://example.invalid/page?code=private&state=auth-state",
        "https://example.invalid/page?next=https://example.invalid&session_id=private",
        "https://example.invalid/redirect?next=https%3A%2F%2Fexample.invalid%2Foauth",
        "https://example.invalid/page#access%5ftoken=synthetic-secret",
        "https://example.invalid/page;jsessionid=synthetic-secret",
        "https://example.invalid/page?meta=Bearer+synthetic-secret",
        "https://example.invalid/page?ticket=ST-12345-synthetic",
        "https://example.invalid/page?id=eyJhbGciOiJub25lIn0.synthetic.signature",
    ],
)
def test_unstable_or_sensitive_reference_is_rejected_even_with_confirmation(value: str) -> None:
    with pytest.raises(ValueError) as error:
        stable_reference(value, confirmed=True)
    assert value not in str(error.value)
    assert "synthetic-secret" not in str(error.value)


def test_reference_preserves_business_url_query_encoding_and_fragment() -> None:
    value = (
        "https://example.invalid/docs/R%2fD?objectId=42&title=Authentication+design"
        "&spaceKey=BO&tab=1&tab=2&untouched=%2f#details%20du%20DAL"
    )
    assert stable_reference(value) == value
    assert not requires_reference_confirmation(value, {("example.invalid", 443)})
    with pytest.raises(ValueError):
        requires_reference_confirmation(value, {("other.invalid", 443), ("example.invalid", 8443)})


@pytest.mark.parametrize(
    "value",
    [
        "https://example.invalid/page?key=DAL-42&filter=latest#section",
        "https://example.invalid/page?code=DAL-42",
        "https://example.invalid/#/architecture?ticket=DAL-42",
    ],
)
def test_ambiguous_values_require_confirmation_and_are_preserved(value: str) -> None:
    assert requires_reference_confirmation(value, {("example.invalid", 443)})
    with pytest.raises(ValueError):
        stable_reference(value)
    assert stable_reference(value, confirmed=True) == value


def test_reference_associations_are_scoped_to_review_item_and_campaign(tmp_path) -> None:
    database = tmp_path / "reviews.sqlite3"
    store = SQLiteReferenceCatalog(database)
    first, second = uuid4(), uuid4()
    ambiguous = "https://example.invalid/a?key=object%2Fone#part"
    store.save_reference("megaopex", first, ambiguous, "A", confirmed=True)
    store.save_reference("confluence", first, "https://example.invalid/b", "B")
    store.save_reference("megaopex", second, "https://example.invalid/c", "C")
    reopened = SQLiteReferenceCatalog(database)
    assert reopened.references(first) == (ambiguous, "https://example.invalid/b")
    assert reopened.references(second) == ("https://example.invalid/c", None)
    reopened.remove_reference("megaopex", first)
    assert reopened.references(first) == (None, "https://example.invalid/b")


def test_failed_reference_replacement_keeps_the_committed_value(tmp_path, caplog) -> None:
    database = tmp_path / "reviews.sqlite3"
    store = SQLiteReferenceCatalog(database)
    item_id = uuid4()
    previous = "https://example.invalid/previous#section"
    attempted = "https://example.invalid/page?key=synthetic-private-value"
    store.save_reference("megaopex", item_id, previous, "synthetic")
    with closing(sqlite3.connect(database)) as db:
        db.execute("BEGIN IMMEDIATE")
        with pytest.raises(ReferenceStorageError) as error:
            store.save_reference("megaopex", item_id, attempted, "synthetic", confirmed=True)
        assert attempted not in str(error.value)
    with pytest.raises(ValueError):
        store.save_reference(
            "megaopex",
            item_id,
            "https://example.invalid/page?token=private",
            "synthetic",
            confirmed=True,
        )
    assert store.references(item_id) == (previous, None)
    assert "synthetic-private-value" not in caplog.text
    store.save_reference("megaopex", item_id, attempted, "synthetic", confirmed=True)
    assert store.references(item_id) == (attempted, None)


def test_additive_migration_keeps_legacy_associations_and_source_origins_are_isolated(tmp_path):
    database = tmp_path / "reviews.sqlite3"
    item_id = uuid4()
    saved = "https://example.invalid/legacy?id=32"
    with closing(sqlite3.connect(database)) as db, db:
        db.execute("CREATE TABLE workspace_schema (version INTEGER NOT NULL)")
        db.execute("INSERT INTO workspace_schema VALUES (1)")
        db.execute(
            "CREATE TABLE review_references (item_id TEXT, kind TEXT, url TEXT, "
            "label TEXT, updated_at TEXT, PRIMARY KEY(item_id, kind))"
        )
        db.execute(
            "INSERT INTO review_references VALUES(?,?,?,?,?)",
            (str(item_id), "megaopex", saved, "Ancienne référence", "2026-01-01"),
        )
    store = SQLiteReferenceCatalog(database)
    store.save_source_origins("megaopex", {("sso.example.invalid", 8443)})
    reopened = SQLiteReferenceCatalog(database)
    assert reopened.references(item_id) == (saved, None)
    assert reopened.source_origins("megaopex") == {("sso.example.invalid", 8443)}
    assert reopened.source_origins("confluence") == set()
    reopened.save_source_origins("megaopex", set())
    assert store.source_origins("megaopex") == set()


def test_primary_origin_migration_keeps_approved_sites(tmp_path):
    database = tmp_path / "reviews.sqlite3"
    with closing(sqlite3.connect(database)) as db, db:
        db.execute("CREATE TABLE workspace_schema (version INTEGER NOT NULL)")
        db.execute("INSERT INTO workspace_schema VALUES (2)")
        db.execute(
            "CREATE TABLE source_origins (kind TEXT, host TEXT, port INTEGER, "
            "PRIMARY KEY(kind, host, port))"
        )
        db.execute("INSERT INTO source_origins VALUES('megaopex','sso.example.invalid',443)")
    store = SQLiteReferenceCatalog(database)
    extra = {("sso.example.invalid", 443)}
    primary = ("catalogue.example.invalid", 443)
    assert store.source_access("megaopex") == (None, extra)
    store.save_source_origins("megaopex", extra, primary)
    assert SQLiteReferenceCatalog(database).source_access("megaopex") == (primary, extra)
    assert store.source_access("confluence") == (None, set())


def test_version_adrs_are_local_ordered_and_separate_from_dal_references(tmp_path):
    from document_reviewer.review_workspace.api import VersionAdr

    path = tmp_path / "reviews.sqlite3"
    catalog = SQLiteReferenceCatalog(path)
    version, other_version, dal = uuid4(), uuid4(), uuid4()
    previous = "https://example.invalid/dal"
    catalog.save_reference("confluence", dal, previous, "DAL")
    a = VersionAdr(uuid4(), "Premier ADR", "https://example.invalid/adr?pageId=101")
    b = VersionAdr(uuid4(), "Second ADR", "https://example.invalid/adr?pageId=102")
    catalog.save_version_adr(version, a)
    catalog.save_version_adr(version, b)
    catalog.save_version_adr(other_version, a)
    reopened = SQLiteReferenceCatalog(path)
    assert reopened.version_adrs(version) == (a, b)
    assert reopened.version_adrs(other_version) == (a,)
    renamed = VersionAdr(a.adr_id, "ADR renommé", a.url)
    reopened.save_version_adr(version, renamed)
    assert catalog.version_adrs(version) == (renamed, b)
    for invalid_url in (
        a.url,
        "http://example.invalid/adr",
        "https://example.invalid/login.action",
        "https://example.invalid/adr?token=synthetique",
    ):
        with pytest.raises(ValueError):
            reopened.save_version_adr(version, VersionAdr(uuid4(), "Ne pas garder", invalid_url))
    reopened.remove_version_adr(other_version, b.adr_id)
    assert reopened.version_adrs(version) == (renamed, b)
    reopened.remove_version_adr(version, b.adr_id)
    assert reopened.version_adrs(version) == (renamed,)
    assert reopened.references(dal) == (None, previous)
