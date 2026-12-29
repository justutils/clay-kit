#!/usr/bin/env python3
"""Arithmetic and plumbing for the estimate command: the table, the plan facts, the candidate files and the PDF.

The model judges the complexity of each item; this script turns those judgements into hours, so the sums are never
done in the model's head.

  estimate.py table (<input.json> | --json '<input>') [--root <repo>]   print the estimate table (Markdown) for the rows in the input
  estimate.py facts <plan.md>                      per task: files, steps, accept, verify (what the complexity rubric looks at)
  estimate.py candidates [--root <repo>]           the newest plans and specs of the repo
  estimate.py pdf <doc.md> [<doc.pdf>]             convert a Markdown document to PDF with a converter found on the machine

Exit 2 names a bad input; exit 3 means no PDF converter was found.
"""
import argparse
import html
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from factory_plan import parse_plan  # noqa: E402

COEFFICIENTS = Path(__file__).resolve().parent.parent / "reference/estimate-coefficients.json"
LEVELS = ("S", "M", "L", "XL")
CANDIDATE_LIMIT = 3
CHROME = ("google-chrome-stable", "google-chrome", "chromium", "chromium-browser", "chrome")

TEXT = {
    "en": {
        "activity": "Activity", "alone": "Hours, developer alone", "ai": "Hours, with AI", "complexity": "Complexity", "total": "Total",
        "basis": "Basis", "basis_name": {"plan": "plan", "spec": "spec", "chat": "chat only, no plan"},
        "days": "Totals in days of {hpd} h (indicative, not calendar: a day may be spread over the week): alone {a} d, with AI {b} d.",
        "range": "Indicative range ({basis} basis): alone {a}-{b} h, with AI {c}-{d} h.",
        "machine": "Of which AI execution: about {m} h (already inside the with-AI column).",
        "level": {"S": "Low", "M": "Medium", "L": "High", "XL": "Very high"},
        "activities": {"analysis": "Analysis and design", "development": "Development", "testing": "Testing", "review": "Review",
                       "integration": "Integration and fixes", "documentation": "Documentation", "release": "Release and checks"},
    },
    "it": {
        "activity": "Attività", "alone": "Ore, sviluppatore da solo", "ai": "Ore, con IA", "complexity": "Complessità", "total": "Totale",
        "basis": "Base", "basis_name": {"plan": "piano", "spec": "spec", "chat": "solo chat, nessun piano"},
        "days": "Totali in giornate da {hpd} ore (indicative, non di calendario: una giornata può essere spezzata lungo la settimana): da solo {a} g, con IA {b} g.",
        "range": "Intervallo indicativo (base {basis}): da solo {a}-{b} ore, con IA {c}-{d} ore.",
        "machine": "Di cui esecuzione IA: circa {m} ore (già comprese nella colonna con IA).",
        "level": {"S": "Bassa", "M": "Media", "L": "Alta", "XL": "Molto alta"},
        "activities": {"analysis": "Analisi e design", "development": "Sviluppo", "testing": "Test", "review": "Revisione",
                       "integration": "Integrazione e correzioni", "documentation": "Documentazione", "release": "Rilascio e verifiche"},
    },
}


def half(x: float) -> float:
    """Round to the nearest half hour (halves go up)."""
    return int(x * 2 + 0.5) / 2


def num(x: float) -> str:
    return f"{x:.1f}".rstrip("0").rstrip(".") if x != int(x) else str(int(x))


def merge(base: dict, extra: dict) -> dict:
    out = dict(base)
    for key, value in extra.items():
        out[key] = merge(out[key], value) if isinstance(value, dict) and isinstance(out.get(key), dict) else value
    return out


def load_coefficients(root: Path | None) -> dict:
    """The shipped coefficients, with `<root>/factory/estimate.json` laid over them cell by cell when the repo has one."""
    base = json.loads(COEFFICIENTS.read_text(encoding="utf-8"))
    override = Path(root) / "factory/estimate.json" if root else None
    if override and override.is_file():
        try:
            extra = json.loads(override.read_text(encoding="utf-8"))
        except json.JSONDecodeError as e:
            raise ValueError(f"factory/estimate.json is not valid JSON ({e.msg})")
        if not isinstance(extra, dict):
            raise ValueError("factory/estimate.json must hold a JSON object")
        base = merge(base, extra)
    return base


def mean_level(items: list[str]) -> str:
    """The level of a row: the mean of its items, halves rounded up."""
    mean = sum(LEVELS.index(i) for i in items) / len(items)
    return LEVELS[int(mean + 0.5)]


def compute(spec: dict, coeff: dict) -> dict:
    basis = spec.get("basis")
    if basis not in coeff["ranges"]:
        raise ValueError(f"basis must be one of {', '.join(coeff['ranges'])}, not {basis!r}")
    if not spec.get("rows"):
        raise ValueError("rows is empty: an estimate needs at least one activity")
    rows = []
    for raw in spec["rows"]:
        name = raw.get("activity", "")
        note = raw.get("note", "")
        if name in coeff["activities"] and "items" in raw:
            items = raw["items"]
            if not isinstance(items, list) or not items:
                raise ValueError(f"row {name!r}: items must be a non-empty list of {', '.join(LEVELS)}")
            for level in items:
                if level not in LEVELS:
                    raise ValueError(f"row {name!r}: unknown complexity {level!r} (use {', '.join(LEVELS)})")
            cells = [coeff["activities"][name][level] for level in items]
            rows.append({"key": name, "label": "", "complexity": mean_level(items), "note": note,
                         "human": half(sum(c["human"] for c in cells)), "ai": half(sum(c["ai"] for c in cells)),
                         "machine": sum(c["machine"] for c in cells)})
            continue
        if "human" not in raw or "ai" not in raw:
            known = ", ".join(coeff["activities"])
            raise ValueError(f"row {name!r}: not a known activity ({known}); an activity of your own needs complexity, human and ai hours (missing ai or human)")
        if raw.get("complexity") not in LEVELS:
            raise ValueError(f"row {name!r}: unknown complexity {raw.get('complexity')!r} (use {', '.join(LEVELS)})")
        rows.append({"key": "", "label": name, "complexity": raw["complexity"], "note": note,
                     "human": half(raw["human"]), "ai": half(raw["ai"]), "machine": float(raw.get("machine", 0))})
    hpd = spec.get("hours_per_day", coeff["hours_per_day"])
    human, ai = sum(r["human"] for r in rows), sum(r["ai"] for r in rows)
    low, high = coeff["ranges"][basis]
    return {
        "basis": basis, "basis_note": spec.get("basis_note", ""), "lang": spec.get("lang", "en"), "hours_per_day": hpd, "rows": rows,
        "totals": {"human": human, "ai": ai, "machine": half(sum(r["machine"] for r in rows)),
                   "human_days": round(human / hpd, 1), "ai_days": round(ai / hpd, 1),
                   "human_range": (half(human * low), half(human * high)), "ai_range": (half(ai * low), half(ai * high))},
    }


def render(result: dict, lang: str | None = None) -> str:
    lang = lang or result["lang"]
    t = TEXT[lang]
    tot = result["totals"]

    def num(x: float) -> str:
        return globals()["num"](x).replace(".", ",") if lang == "it" else globals()["num"](x)

    lines = [f"{t['basis']}: {t['basis_name'][result['basis']]}" + (f" ({result['basis_note']})" if result["basis_note"] else ""), "",
             f"| {t['activity']} | {t['alone']} | {t['ai']} | {t['complexity']} |", "|---|--:|--:|---|"]
    for r in result["rows"]:
        label = r["label"] or t["activities"][r["key"]]
        lines.append(f"| {label} | {num(r['human'])} | {num(r['ai'])} | {t['level'][r['complexity']]} |")
    lines.append(f"| **{t['total']}** | **{num(tot['human'])}** | **{num(tot['ai'])}** | |")
    lines += ["",
              t["days"].format(hpd=num(result["hours_per_day"]), a=num(tot["human_days"]), b=num(tot["ai_days"])),
              t["range"].format(basis=t["basis_name"][result["basis"]], a=num(tot["human_range"][0]), b=num(tot["human_range"][1]),
                                c=num(tot["ai_range"][0]), d=num(tot["ai_range"][1])),
              t["machine"].format(m=num(tot["machine"]))]
    return "\n".join(lines) + "\n"


def facts(text: str) -> list[dict]:
    """What the complexity rubric looks at, per task of a plan."""
    tasks = [t for t in parse_plan(text).tasks if t.kind == "task"]
    numbers = [t.number for t in tasks]
    repeated = sorted({n for n in numbers if numbers.count(n) > 1})
    if repeated:
        raise ValueError(f"duplicate task numbers: {', '.join(map(str, repeated))}; the plan cannot be told task from task")
    return [{"number": t.number, "title": t.title, "tier": t.tier, "files": len(t.files), "created": len(t.files_create),
             "steps": len(t.steps), "accept": len(t.accept), "verify": bool(t.verify)} for t in tasks]


def candidates(root: Path) -> dict:
    """The newest plans and specs of the repo, newest first, without index files."""
    out = {}
    for kind in ("plans", "specs"):
        folder = Path(root) / "docs/superpowers" / kind
        names = sorted((p.name for p in folder.glob("*.md") if p.name not in {"INDEX.md", "README.md"}), reverse=True) if folder.is_dir() else []
        out[kind] = [f"docs/superpowers/{kind}/{n}" for n in names[:CANDIDATE_LIMIT]]
    return out


def inline(text: str) -> str:
    text = html.escape(text, quote=False)
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    return re.sub(r"`([^`]+)`", r"<code>\1</code>", text)


def cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def to_html(md: str) -> str:
    """A small Markdown to HTML for the estimate document: headings, paragraphs, lists, pipe tables, bold, code."""
    out, para, lines, i = [], [], md.splitlines(), 0

    def flush():
        if para:
            out.append("<p>" + inline(" ".join(para)) + "</p>")
            para.clear()

    while i < len(lines):
        line = lines[i]
        if line.startswith("```"):
            flush()
            block = []
            i += 1
            while i < len(lines) and not lines[i].startswith("```"):
                block.append(lines[i])
                i += 1
            out.append("<pre>" + html.escape("\n".join(block)) + "</pre>")
        elif m := re.match(r"^(#{1,4})\s+(.*)$", line):
            flush()
            out.append(f"<h{len(m.group(1))}>{inline(m.group(2))}</h{len(m.group(1))}>")
        elif line.startswith("|") and i + 1 < len(lines) and re.match(r"^\|[\s:|-]+\|?\s*$", lines[i + 1]):
            flush()
            aligns = ["right" if c.endswith(":") and not c.startswith(":") else "center" if c.startswith(":") and c.endswith(":") else "" for c in cells(lines[i + 1])]
            style = [f' style="text-align:{a}"' if a else "" for a in aligns]
            rows = ["<tr>" + "".join(f"<th{style[k]}>{inline(c)}</th>" for k, c in enumerate(cells(line))) + "</tr>"]
            i += 2
            while i < len(lines) and lines[i].startswith("|"):
                rows.append("<tr>" + "".join(f"<td{style[k] if k < len(style) else ''}>{inline(c)}</td>" for k, c in enumerate(cells(lines[i]))) + "</tr>")
                i += 1
            out.append("<table>" + "".join(rows) + "</table>")
            continue
        elif re.match(r"^\s*([-*]|\d+\.)\s+", line):
            flush()
            tag = "ol" if re.match(r"^\s*\d+\.", line) else "ul"
            items = []
            while i < len(lines) and re.match(r"^\s*([-*]|\d+\.)\s+", lines[i]):
                items.append("<li>" + inline(re.sub(r"^\s*([-*]|\d+\.)\s+", "", lines[i])) + "</li>")
                i += 1
            out.append(f"<{tag}>" + "".join(items) + f"</{tag}>")
            continue
        elif not line.strip():
            flush()
        else:
            para.append(line.strip())
        i += 1
    flush()
    css = ("body{font-family:sans-serif;font-size:11pt;line-height:1.4;margin:2cm}table{border-collapse:collapse;margin:1em 0}"
           "th,td{border:1px solid #888;padding:4px 8px}th{background:#eee}code,pre{font-family:monospace;background:#f4f4f4}")
    return f'<!doctype html><html><head><meta charset="utf-8"><style>{css}</style></head><body>{"".join(out)}</body></html>'


def make_pdf(md: Path, pdf: Path, which=shutil.which, run=subprocess.run) -> tuple[str | None, str]:
    """Convert with the first converter that is installed and works; return (its name, message). Nothing is installed."""
    md, pdf = Path(md), Path(pdf)
    with tempfile.TemporaryDirectory() as tmp:
        page = Path(tmp) / "doc.html"
        page.write_text(to_html(md.read_text(encoding="utf-8")), encoding="utf-8")
        attempts = []
        for name in CHROME:
            if path := which(name):
                attempts.append((name, [path, "--headless", "--disable-gpu", "--no-pdf-header-footer", f"--print-to-pdf={pdf}", page.as_uri()]))
                break
        if path := which("wkhtmltopdf"):
            attempts.append(("wkhtmltopdf", [path, "--quiet", str(page), str(pdf)]))
        if path := which("weasyprint"):
            attempts.append(("weasyprint", [path, str(page), str(pdf)]))
        if path := which("pandoc"):
            attempts.append(("pandoc", [path, str(md), "-o", str(pdf)]))
        failures = []
        for name, cmd in attempts:
            done = run(cmd, capture_output=True, text=True, timeout=120)
            if done.returncode == 0 and pdf.exists() and pdf.stat().st_size > 0:
                return name, f"{pdf} written with {name}"
            pdf.unlink(missing_ok=True)
            failures.append(f"{name}: exit {done.returncode} {(done.stderr or '').strip()[:200]}")
    if failures:
        return None, f"every converter failed ({'; '.join(failures)}). The document stays at {md}."
    return None, f"No PDF converter found (looked for Chrome or Chromium, wkhtmltopdf, weasyprint, pandoc); nothing was installed. The document stays at {md}: convert it with any of them."


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("table")
    t.add_argument("input", nargs="?")
    t.add_argument("--json", dest="inline", help="the input itself, so no file has to be written")
    t.add_argument("--root", default=".")
    f = sub.add_parser("facts")
    f.add_argument("plan")
    c = sub.add_parser("candidates")
    c.add_argument("--root", default=".")
    p = sub.add_parser("pdf")
    p.add_argument("markdown")
    p.add_argument("pdf", nargs="?")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "table":
            if bool(a.input) == bool(a.inline):
                raise ValueError("give the input as a file or with --json, not both and not neither")
            raw = a.inline if a.inline else Path(a.input).read_text(encoding="utf-8")
            result = compute(json.loads(raw), load_coefficients(Path(a.root)))
            sys.stdout.write(render(result))
        elif a.cmd == "facts":
            print(json.dumps(facts(Path(a.plan).read_text(encoding="utf-8")), indent=2))
        elif a.cmd == "candidates":
            print(json.dumps(candidates(Path(a.root)), indent=2))
        else:
            md = Path(a.markdown)
            engine, message = make_pdf(md, Path(a.pdf) if a.pdf else md.with_suffix(".pdf"))
            print(message)
            return 0 if engine else 3
    except (ValueError, OSError, json.JSONDecodeError) as e:
        print(f"estimate.py: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
