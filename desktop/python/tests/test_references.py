from uuid import uuid4

import pytest

from document_reviewer.review_workspace.adapters import SQLiteReferenceCatalog
from document_reviewer.review_workspace.navigation import stable_reference


@pytest.mark.parametrize(
    "value",
    [
        "http://example.invalid/page",
        "https://user@example.invalid/page",
        "https://example.invalid/login",
        "https://example.invalid/sso/continue",
        "https://example.invalid/%6cogin",
        "https://example.invalid/page?access_token=secret",
        "https://example.invalid/page?code=private",
        "https://example.invalid/page?next=https://example.invalid&session_id=private",
        "https://example.invalid/redirect?next=https%3A%2F%2Fexample.invalid%2Foauth",
    ],
)
def test_unstable_or_sensitive_reference_is_rejected(value: str) -> None:
    with pytest.raises(ValueError):
        stable_reference(value)


def test_stable_reference_drops_fragment_and_preserves_safe_page_query() -> None:
    assert stable_reference("https://example.invalid/docs?id=42#section") == (
        "https://example.invalid/docs?id=42"
    )


def test_reference_associations_are_scoped_to_review_item_and_campaign(tmp_path) -> None:
    store = SQLiteReferenceCatalog(tmp_path / "reviews.sqlite3")
    first, second = uuid4(), uuid4()
    store.save_reference("megaopex", first, "https://example.invalid/a", "A")
    store.save_reference("confluence", first, "https://example.invalid/b", "B")
    store.save_reference("megaopex", second, "https://example.invalid/c", "C")
    assert store.references(first) == ("https://example.invalid/a", "https://example.invalid/b")
    assert store.references(second) == ("https://example.invalid/c", None)
    store.remove_reference("megaopex", first)
    assert store.references(first) == (None, "https://example.invalid/b")


def test_persistence_adapter_revalidates_reference_before_write(tmp_path) -> None:
    store = SQLiteReferenceCatalog(tmp_path / "reviews.sqlite3")
    item_id = uuid4()
    with pytest.raises(ValueError):
        store.save_reference(
            "megaopex", item_id, "https://example.invalid/page?token=private", "synthetic"
        )
    assert store.references(item_id) == (None, None)
