from backend.app.services.llm import deterministic_search_plan
from backend.app.services.loc import build_loc_preview_url, build_loc_query


ARTHUR_PROMPT = (
    "Search newspapers from November 15, 1871 through December 31, 1871 for articles about "
    "Chester A. Arthur's appointment as Collector of the Port of New York by President "
    "Ulysses S. Grant. Focus on New York City papers such as the New York Times, New York "
    "Herald, New York Tribune, and Evening Post for official announcements, political "
    "reactions, and coverage of customs house reform efforts following the removal of "
    "Thomas Murphy. Include reports on Arthur's assumption of office and related political "
    "commentary."
)


def test_deterministic_plan_extracts_short_terms_from_long_library_prompt():
    plan = deterministic_search_plan(ARTHUR_PROMPT)

    assert plan["date_start"] == "1871-11-15"
    assert plan["date_end"] == "1871-12-31"
    assert 2 <= len(plan["query_terms"]) <= 4
    assert all(len(term) <= 80 for term in plan["query_terms"])
    assert any("Arthur" in term for term in plan["query_terms"])


def test_deterministic_plan_builds_sane_loc_query():
    plan = deterministic_search_plan(ARTHUR_PROMPT)
    query = build_loc_query(plan)

    assert len(query) < 120
    assert "Search newspapers" not in query
    assert "Arthur" in query


def test_build_loc_preview_url_includes_dates_and_query():
    plan = deterministic_search_plan(ARTHUR_PROMPT)
    url = build_loc_preview_url(plan)

    assert url.startswith("https://www.loc.gov/collections/chronicling-america/?")
    assert "dates=1871-11-15%2F1871-12-31" in url
    assert "q=" in url
