from guardian.explain import Explanation
from guardian.render import MARKER, render_comment
from tests.conftest import load_fixture, run

REPO_URL = "https://example.com/deploy-guardian"
EXPLANATION = Explanation("ok", "amazon.nova-lite-v1:0", "Fixed example explanation.")


def risky():
    return run(load_fixture("templates", "risky_stack.json"), load_fixture("changesets", "rds_replacement.json"))


def test_golden_risky_english(golden):
    golden("risky_en.md", render_comment(risky(), EXPLANATION, "en", REPO_URL))


def test_golden_risky_spanish(golden):
    golden("risky_es.md", render_comment(risky(), EXPLANATION, "es", REPO_URL))


def test_golden_clean_english(golden):
    golden("clean_en.md", render_comment(run(load_fixture("templates", "clean.json")), None, "en", REPO_URL))


def test_marker_is_the_first_line():
    assert render_comment(risky()).splitlines()[0] == MARKER == "<!-- deploy-guardian:v1 -->"


def test_default_language_is_english_and_unknown_falls_back():
    assert render_comment(risky(), lang="fr") == render_comment(risky(), lang="en")


def test_explanation_is_shown_only_when_ok():
    result = risky()
    assert "<details>" in render_comment(result, EXPLANATION)
    for status in ("skipped", "error", "quota_exceeded", "disabled"):
        assert "<details>" not in render_comment(result, Explanation(status))
    assert "<details>" not in render_comment(result, None)


def test_finding_rows_keep_exactly_five_columns():
    rows = [
        line
        for line in render_comment(risky()).splitlines()
        if line.startswith(("| 🔴 | GD", "| 🟠 | GD", "| 🟡 | GD"))
    ]
    assert len(rows) == 5
    assert all(row.replace("\\|", "").count("|") == 6 for row in rows)


def test_no_repo_url_means_no_link():
    assert "[How it works]" not in render_comment(risky())
    assert "[How it works](" + REPO_URL + ")" in render_comment(risky(), repo_url=REPO_URL)
