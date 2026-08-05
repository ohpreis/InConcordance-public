from backend.app.services.explore import format_distilled_library_prompt


def test_format_distilled_library_prompt():
    prompt = format_distilled_library_prompt(
        ["Chester A. Arthur", "Charles Guiteau", "James A. Garfield"],
        "1881-07-02",
        "1881-09-20",
    )
    assert prompt == (
        "Chester A. Arthur, Charles Guiteau, James A. Garfield · 1881-07-02 – 1881-09-20"
    )


def test_extract_recommended_terms_fallback():
    from backend.app.services.explore import _extract_recommended_terms_fallback

    text = """
Some notes here.

Recommended search terms:
Arthur sworn in
Presidential succession 1881
Charles Guiteau
James A. Garfield

Verify in archive:
- Confirm dates
"""
    terms = _extract_recommended_terms_fallback(text)
    assert "Arthur sworn in" in terms
    assert "Charles Guiteau" in terms
    assert len(terms) <= 4
