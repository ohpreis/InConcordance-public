from backend.app.services.consult import normalize_consult_response, normalize_reference


def test_normalize_link_reference():
    ref = normalize_reference(
        {
            "kind": "link",
            "label": "LOC Chronicling America",
            "url": "https://www.loc.gov/collections/chronicling-america/",
        }
    )
    assert ref == {
        "kind": "link",
        "label": "LOC Chronicling America",
        "url": "https://www.loc.gov/collections/chronicling-america/",
    }


def test_normalize_book_reference_without_url():
    ref = normalize_reference(
        {
            "kind": "book",
            "label": "Reeves biography",
            "citation": "Thomas C. Reeves, Gentleman Boss (New York: Knopf, 1975), ch. 4.",
        }
    )
    assert ref == {
        "kind": "book",
        "label": "Reeves biography",
        "citation": "Thomas C. Reeves, Gentleman Boss (New York: Knopf, 1975), ch. 4.",
    }


def test_normalize_book_reference_with_url():
    ref = normalize_reference(
        {
            "kind": "book",
            "label": "JSTOR article",
            "citation": "Author, Title (2020).",
            "url": "https://www.jstor.org/stable/12345",
        }
    )
    assert ref["kind"] == "book"
    assert ref["url"] == "https://www.jstor.org/stable/12345"


def test_normalize_consult_response_filters_invalid_links():
    payload = normalize_consult_response(
        {
            "paragraphs": [
                {
                    "text": "Arthur became president in September 1881.",
                    "references": [
                        {"kind": "link", "label": "Bad", "url": "not-a-url"},
                        {
                            "kind": "book",
                            "label": "Reeves",
                            "citation": "Thomas C. Reeves, Gentleman Boss (1975).",
                        },
                    ],
                }
            ]
        }
    )
    assert len(payload["paragraphs"]) == 1
    assert payload["paragraphs"][0]["text"].startswith("Arthur became")
    assert len(payload["paragraphs"][0]["references"]) == 1
    assert payload["paragraphs"][0]["references"][0]["kind"] == "book"
