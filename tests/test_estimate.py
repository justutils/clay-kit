import json
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
SCRIPT = HERE.parent / "plugins/clay/scripts/estimate.py"
sys.path.insert(0, str(SCRIPT.parent))
import estimate  # noqa: E402

PLAN = """# Orders Plan

**Spec:** docs/superpowers/specs/2026-11-11-orders-design.md

### Task 1: Order model

**Tier:** light
**Files:** `tests/test_order.py`
**Accept:** 1. An order has lines.
**Verify:** `pytest tests/test_order.py`

- Create: `shop/order.py`
- [ ] write the test
- [ ] implement

### Task 2: Totals

**Tier:** medium
**Files:** `shop/order.py`, `shop/money.py`, `tests/test_totals.py`

- [ ] write the test
- [ ] implement
- [ ] document
"""


def coeff():
    return estimate.load_coefficients(None)


def spec(rows, basis="plan", **extra):
    return {"basis": basis, "basis_note": "orders.md, 2 tasks", "rows": rows, **extra}


def test_default_coefficients_cover_every_activity_and_level():
    c = coeff()
    for activity in c["activities"]:
        assert set(c["activities"][activity]) == {"S", "M", "L", "XL"}
        for cell in c["activities"][activity].values():
            assert set(cell) == {"human", "ai", "machine"}
            assert cell["machine"] <= cell["ai"]


def test_ai_makes_development_shorter_and_review_longer():
    a = coeff()["activities"]
    for level in ("S", "M", "L", "XL"):
        assert a["development"][level]["ai"] < a["development"][level]["human"]
        assert a["review"][level]["ai"] > a["review"][level]["human"]


def test_row_is_the_sum_of_its_items():
    c = coeff()
    result = estimate.compute(spec([{"activity": "development", "items": ["S", "M", "M"]}]), c)
    cells = c["activities"]["development"]
    row = result["rows"][0]
    assert row["human"] == pytest.approx(cells["S"]["human"] + 2 * cells["M"]["human"])
    assert row["ai"] == pytest.approx(cells["S"]["ai"] + 2 * cells["M"]["ai"])


def test_total_row_is_the_sum_of_the_rows_as_shown():
    rows = [{"activity": "analysis", "items": ["M"]}, {"activity": "development", "items": ["S", "L"]}, {"activity": "review", "items": ["M", "M"]}]
    result = estimate.compute(spec(rows), coeff())
    assert result["totals"]["human"] == pytest.approx(sum(r["human"] for r in result["rows"]))
    assert result["totals"]["ai"] == pytest.approx(sum(r["ai"] for r in result["rows"]))


def test_hours_are_rounded_to_half_hours():
    result = estimate.compute(spec([{"activity": "development", "items": ["S", "M", "L", "XL"]}]), coeff())
    for key in ("human", "ai"):
        assert result["rows"][0][key] * 2 == int(result["rows"][0][key] * 2)


def test_row_complexity_is_the_mean_level_rounded_up_from_half():
    assert estimate.mean_level(["S"]) == "S"
    assert estimate.mean_level(["M", "M", "L"]) == "M"
    assert estimate.mean_level(["S", "S", "S", "L"]) == "M"
    assert estimate.mean_level(["S", "XL"]) == "L"
    assert estimate.mean_level(["XL", "XL"]) == "XL"


def test_days_use_eight_hour_days_and_are_indicative():
    result = estimate.compute(spec([{"activity": "development", "items": ["XL", "XL"]}]), coeff())
    t = result["totals"]
    assert t["human_days"] == pytest.approx(t["human"] / 8, abs=0.05)
    assert t["ai_days"] == pytest.approx(t["ai"] / 8, abs=0.05)


def test_hours_per_day_can_be_changed_by_the_input():
    result = estimate.compute(spec([{"activity": "development", "items": ["XL", "XL"]}], hours_per_day=6), coeff())
    assert result["totals"]["human_days"] == pytest.approx(result["totals"]["human"] / 6, abs=0.05)


def test_range_widens_as_the_basis_gets_weaker():
    rows = [{"activity": "development", "items": ["M", "M"]}]
    width = {}
    for basis in ("plan", "spec", "chat"):
        t = estimate.compute(spec(rows, basis=basis), coeff())["totals"]
        low, high = t["human_range"]
        assert low < t["human"] < high
        width[basis] = high - low
    assert width["plan"] < width["spec"] < width["chat"]


def test_machine_time_is_part_of_the_ai_total_not_added_to_it():
    result = estimate.compute(spec([{"activity": "development", "items": ["M", "L"]}]), coeff())
    assert 0 < result["totals"]["machine"] <= result["totals"]["ai"]


def test_explicit_hours_replace_the_coefficients_for_an_unlisted_activity():
    row = {"activity": "Data migration", "complexity": "L", "human": 6, "ai": 4, "note": "one-off"}
    result = estimate.compute(spec([row]), coeff())
    assert (result["rows"][0]["human"], result["rows"][0]["ai"], result["rows"][0]["complexity"]) == (6, 4, "L")
    assert result["rows"][0]["label"] == "Data migration"


@pytest.mark.parametrize("bad, message", [
    ({"activity": "development", "items": []}, "items"),
    ({"activity": "development", "items": ["XXL"]}, "XXL"),
    ({"activity": "teleportation", "items": ["M"]}, "teleportation"),
    ({"activity": "Data migration", "complexity": "M", "human": 3}, "ai"),
])
def test_bad_rows_are_refused_by_name(bad, message):
    with pytest.raises(ValueError, match=message):
        estimate.compute(spec([bad]), coeff())


def test_bad_basis_and_empty_rows_are_refused():
    with pytest.raises(ValueError, match="basis"):
        estimate.compute(spec([{"activity": "review", "items": ["S"]}], basis="vibes"), coeff())
    with pytest.raises(ValueError, match="rows"):
        estimate.compute(spec([]), coeff())


def test_repo_file_overrides_one_cell_and_keeps_the_rest(tmp_path):
    (tmp_path / "factory").mkdir()
    (tmp_path / "factory/estimate.json").write_text(json.dumps({"activities": {"development": {"M": {"human": 99, "ai": 9, "machine": 1}}}}))
    c = estimate.load_coefficients(tmp_path)
    base = estimate.load_coefficients(None)
    assert c["activities"]["development"]["M"]["human"] == 99
    assert c["activities"]["development"]["S"] == base["activities"]["development"]["S"]
    assert c["activities"]["review"] == base["activities"]["review"]


def test_broken_repo_file_names_itself(tmp_path):
    (tmp_path / "factory").mkdir()
    (tmp_path / "factory/estimate.json").write_text("{nope")
    with pytest.raises(ValueError, match="factory/estimate.json"):
        estimate.load_coefficients(tmp_path)


def test_table_has_one_row_per_activity_a_total_row_and_the_four_columns():
    rows = [{"activity": "analysis", "items": ["M"]}, {"activity": "development", "items": ["M", "L"]}]
    table = estimate.render(estimate.compute(spec(rows), coeff()), "en")
    lines = [l for l in table.splitlines() if l.startswith("|")]
    assert len(lines) == 2 + 2 + 1
    assert lines[0].count("|") == 5
    assert lines[-1].startswith("| **Total**")
    assert "Medium" in lines[2]


def test_table_is_available_in_italian():
    table = estimate.render(estimate.compute(spec([{"activity": "review", "items": ["S"]}], lang="it"), coeff()), "it")
    assert "Attività" in table and "Totale" in table and "Bassa" in table and "Revisione" in table
    assert "giornate" in table


def test_italian_table_writes_decimals_with_a_comma():
    table = estimate.render(estimate.compute(spec([{"activity": "development", "items": ["S", "S", "M"]}], lang="it"), coeff()), "it")
    assert "2,5" in table and "2.5" not in table


def test_table_states_basis_range_and_machine_time_below_the_rows():
    table = estimate.render(estimate.compute(spec([{"activity": "development", "items": ["M"]}]), coeff()), "en")
    below = table.split("| **Total**")[1]
    assert "orders.md, 2 tasks" in table
    assert "not calendar" in below
    assert "AI execution" in below


def test_facts_report_what_the_complexity_rubric_looks_at():
    facts = estimate.facts(PLAN)
    assert [f["number"] for f in facts] == [1, 2]
    assert facts[0] == {"number": 1, "title": "Order model", "tier": "light", "files": 2, "created": 1, "steps": 2, "accept": 1, "verify": True}
    assert facts[1]["files"] == 3 and facts[1]["steps"] == 3 and facts[1]["verify"] is False


def test_facts_of_a_plan_that_cannot_run_say_why():
    with pytest.raises(ValueError, match="duplicate|Task 1"):
        estimate.facts("# P\n\n### Task 1: A\n\n- [ ] a\n\n### Task 1: B\n\n- [ ] b\n")


def test_candidates_list_the_newest_plans_and_specs_without_indexes(tmp_path):
    for folder, names in (("plans", ["2026-10-01-a.md", "2026-12-01-b.md", "INDEX.md"]), ("specs", ["2026-11-01-c-design.md"])):
        d = tmp_path / "docs/superpowers" / folder
        d.mkdir(parents=True)
        for n in names:
            (d / n).write_text("# x\n")
    found = estimate.candidates(tmp_path)
    assert found["plans"] == ["docs/superpowers/plans/2026-12-01-b.md", "docs/superpowers/plans/2026-10-01-a.md"]
    assert found["specs"] == ["docs/superpowers/specs/2026-11-01-c-design.md"]


def test_candidates_are_limited_to_three_per_kind(tmp_path):
    d = tmp_path / "docs/superpowers/plans"
    d.mkdir(parents=True)
    for day in range(1, 7):
        (d / f"2026-12-0{day}-p.md").write_text("# x\n")
    assert len(estimate.candidates(tmp_path)["plans"]) == 3
    assert estimate.candidates(tmp_path)["specs"] == []


def test_html_has_headings_lists_tables_and_escapes_text():
    md = "# Title <b>\n\nA **bold** and `code` line & more.\n\n- one\n- two\n\n| A | B |\n|---|--:|\n| 1 | 2 |\n"
    html = estimate.to_html(md)
    assert "<h1>Title &lt;b&gt;</h1>" in html
    assert "<strong>bold</strong>" in html and "<code>code</code>" in html and "&amp; more" in html
    assert html.count("<li>") == 2
    assert "<table>" in html and "<th>A</th>" in html and 'style="text-align:right"' in html and "<td" in html


def test_pdf_picks_the_first_converter_found_and_builds_its_command(tmp_path):
    md, pdf = tmp_path / "e.md", tmp_path / "e.pdf"
    md.write_text("# T\n")
    calls = []

    def run(cmd, **kw):
        calls.append(cmd)
        pdf.write_bytes(b"%PDF-1.4")
        return subprocess.CompletedProcess(cmd, 0, "", "")

    found = {"google-chrome-stable": "/usr/bin/google-chrome-stable", "wkhtmltopdf": "/usr/bin/wkhtmltopdf"}
    engine, message = estimate.make_pdf(md, pdf, which=found.get, run=run)
    assert engine == "google-chrome-stable"
    assert calls[0][0] == "/usr/bin/google-chrome-stable" and any(a.startswith("--print-to-pdf=") for a in calls[0])
    assert "--headless" in " ".join(calls[0])


def test_pdf_falls_back_when_the_first_converter_fails(tmp_path):
    md, pdf = tmp_path / "e.md", tmp_path / "e.pdf"
    md.write_text("# T\n")

    def run(cmd, **kw):
        if "chrome" in cmd[0]:
            return subprocess.CompletedProcess(cmd, 1, "", "boom")
        pdf.write_bytes(b"%PDF-1.4")
        return subprocess.CompletedProcess(cmd, 0, "", "")

    found = {"google-chrome": "/usr/bin/google-chrome", "wkhtmltopdf": "/usr/bin/wkhtmltopdf"}
    engine, _ = estimate.make_pdf(md, pdf, which=found.get, run=run)
    assert engine == "wkhtmltopdf"


def test_pdf_without_any_converter_says_so_and_changes_nothing(tmp_path):
    md, pdf = tmp_path / "e.md", tmp_path / "e.pdf"
    md.write_text("# T\n")
    engine, message = estimate.make_pdf(md, pdf, which=lambda name: None, run=lambda *a, **k: pytest.fail("nothing to run"))
    assert engine is None and not pdf.exists()
    assert "pandoc" in message and "e.md" in message


def test_pdf_leaves_no_html_next_to_the_document(tmp_path):
    md, pdf = tmp_path / "e.md", tmp_path / "e.pdf"
    md.write_text("# T\n")

    def run(cmd, **kw):
        pdf.write_bytes(b"%PDF-1.4")
        return subprocess.CompletedProcess(cmd, 0, "", "")

    estimate.make_pdf(md, pdf, which={"wkhtmltopdf": "/usr/bin/wkhtmltopdf"}.get, run=run)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["e.md", "e.pdf"]


def test_cli_table_reads_the_input_file_and_prints_the_table(tmp_path):
    data = tmp_path / "in.json"
    data.write_text(json.dumps(spec([{"activity": "analysis", "items": ["S"]}], lang="it")))
    out = subprocess.run([sys.executable, str(SCRIPT), "table", str(data)], capture_output=True, text=True)
    assert out.returncode == 0 and "Totale" in out.stdout


def test_cli_table_takes_the_input_inline_so_no_file_is_needed():
    out = subprocess.run([sys.executable, str(SCRIPT), "table", "--json", json.dumps(spec([{"activity": "review", "items": ["M"]}]))], capture_output=True, text=True)
    assert out.returncode == 0 and "| **Total** | **1** | **2** |" in out.stdout


def test_cli_table_needs_exactly_one_input():
    out = subprocess.run([sys.executable, str(SCRIPT), "table"], capture_output=True, text=True)
    assert out.returncode == 2 and "--json" in out.stderr


def test_cli_table_refuses_a_bad_input_with_exit_two(tmp_path):
    data = tmp_path / "in.json"
    data.write_text(json.dumps(spec([{"activity": "nope", "items": ["S"]}])))
    out = subprocess.run([sys.executable, str(SCRIPT), "table", str(data)], capture_output=True, text=True)
    assert out.returncode == 2 and "nope" in out.stderr


def test_cli_facts_prints_json(tmp_path):
    plan = tmp_path / "plan.md"
    plan.write_text(PLAN)
    out = subprocess.run([sys.executable, str(SCRIPT), "facts", str(plan)], capture_output=True, text=True)
    assert out.returncode == 0 and [f["number"] for f in json.loads(out.stdout)] == [1, 2]
