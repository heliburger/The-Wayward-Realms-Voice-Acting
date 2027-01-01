import pytest

from wayward import updates


@pytest.mark.parametrize("text, want", [
    ("1.2\n", "1.2"), ("1.10", "1.10"), ("2.0.1", "2.0.1"), ("1.1", None), ("1.0", None), ("0.9", None),
    ("", None), ("<html>", None), ("1.2; rm", None), ("9" * 60, None), ("\u0661.\u0662", None)])
def test_only_a_newer_number_counts(tmp_path, text, want):
    f = tmp_path / "version.txt"
    f.write_text(text, "utf-8")
    assert updates.newer(f.as_uri(), "1.1") == want


def test_no_internet_is_fine(tmp_path):
    assert updates.newer((tmp_path / "gone.txt").as_uri()) is None
    assert updates.number(updates.VERSION)
