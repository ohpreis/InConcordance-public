from backend.app.services.loc import (
    article_matches_research,
    build_loc_query,
    normalize_loc_fulltext,
    parse_fulltext_service_response,
    score_article_relevance,
)
from backend.app.services.quotes import quote_matches_research


def test_build_loc_query_quotes_multi_word_terms():
    plan = {
        "query_terms": ["Chester A. Arthur", "Collector of the Port of New York", "appointment"],
    }
    assert build_loc_query(plan) == (
        '"Chester A. Arthur" "Collector of the Port of New York"'
    )


def test_build_loc_query_respects_max_terms():
    plan = {
        "query_terms": ["Chester A. Arthur", "Collector", "Thomas Murphy"],
    }
    assert build_loc_query(plan, max_terms=1) == '"Chester A. Arthur"'


def test_article_matches_research_requires_topic_terms():
    plan = {"query_terms": ["Chester A. Arthur", "Collector of the Port of New York"]}
    relevant = {
        "title": "Custom House Affairs",
        "snippet": "Chester A. Arthur, Collector of the Port of New York, was confirmed today.",
        "ocr_text": "",
    }
    irrelevant = {
        "title": "Worcester daily spy",
        "snippet": "The retail boot and shoe stores will close at eight o'clock.",
        "ocr_text": "",
    }

    assert article_matches_research(relevant, plan) is True
    assert article_matches_research(irrelevant, plan) is False


def test_score_article_relevance_ranks_better_matches_higher():
    plan = {"query_terms": ["Chester A. Arthur"]}
    strong = {
        "title": "Chester A. Arthur confirmed",
        "snippet": "Chester A. Arthur will serve as Collector.",
        "ocr_text": "Chester A. Arthur addressed reporters at the custom house.",
    }
    weak = {
        "title": "Local news",
        "snippet": "Merchants on Main Street met yesterday.",
        "ocr_text": "",
    }

    assert score_article_relevance(strong, plan) > score_article_relevance(weak, plan)
    assert article_matches_research(weak, plan) is False


def test_quote_matches_research_filters_unrelated_passages():
    plan = {"query_terms": ["Chester A. Arthur", "Collector of the Port of New York"]}
    relevant = {"quote": "Mr. Arthur said the Collector of the Port must reform customs inspections."}
    irrelevant = {"quote": "The retail boot and shoe stores will close at eight o'clock p.m."}

    assert quote_matches_research(relevant, plan) is True
    assert quote_matches_research(irrelevant, plan) is False


def test_parse_fulltext_service_response_strips_highlight_tags():
    raw = (
        '{"segment.xml":{"full_text":"General [[tag]]Chester[[/tag]] A. '
        '[[tag]]Arthur[[/tag]] was appointed Collector."}}'
    )
    text = parse_fulltext_service_response(raw)
    assert text == "General Chester A. Arthur was appointed Collector."
    assert normalize_loc_fulltext("[[tag]]Arthur[[/tag]]") == "Arthur"
