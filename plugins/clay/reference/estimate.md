# Estimate

Two hours figures for the same work: a developer alone, and a developer with AI. Both are the time to get that activity
done, not only the developer's hands-on time: with AI the column holds the developer's prompts, reading and fixes plus the
minutes spent waiting for the AI to run. The AI is much faster to write code and slower to trust, so development shrinks and
review grows. Never give a figure from memory of how long such work "usually takes": the numbers come from
`python3 <plugin root>/scripts/estimate.py`, from the complexity you judge for each item and the coefficients in
`<plugin root>/reference/estimate-coefficients.json`. A repo may override cells in `<repo>/factory/estimate.json`.

## 1. Find the basis

Look in the conversation, then in the Arguments line, for what the user points at: a plan (tasks `### Task N`), a spec, or text of
either pasted in. Name what you found and read it.

| Found | Basis | Confidence |
|-------|-------|------------|
| A plan with tasks | `plan` | the best: estimate per task |
| A spec, no plan | `spec` | medium: estimate per feature or section of the spec |
| Neither, but the conversation describes the work | `chat` | low |
| Nothing to estimate | none | ask what to estimate and stop |

With no plan, before estimating run `python3 <plugin root>/scripts/estimate.py candidates --root <repo>`. When the repo holds plans or
specs, name up to three in the question below as a fourth option. Then ask once (`STYLE.md` rule 1, the question tool `hosts.md` names for
this host), recommended option first:

1. Brainstorm the request first (`factory-brainstorm`), then estimate from its design.
2. Write the spec or the plan first (`factory-plan` once a spec exists), then estimate from it.
3. Estimate now from the conversation, with a wider range.

On 1 or 2 say which command to run and that `factory-estimate` should be run again afterwards, then stop. On 3 go on with basis `chat`.

## 2. Judge the complexity

Per item, one level. Start from the task's tier (light S or M, medium M, careful L, heavy or fable XL) and move it with what the item touches:

| Level | Meaning |
|-------|---------|
| S, low | one file or a known pattern repeated; nothing to decide; a test that copies an existing one |
| M, medium | 2 to 4 files; new logic with its own tests; no new dependency |
| L, high | 5 or more files, or crosses modules, or touches data, migrations or a public interface, or needs a decision the spec leaves open |
| XL, very high | a new subsystem, an unfamiliar technology, several external integrations, money or security handling |

For a plan run `python3 <plugin root>/scripts/estimate.py facts <plan>`: it prints per task the files, created files, steps, accept
criteria and whether a verify command exists. It stops with a message on a plan it cannot tell task from task; say so and stop.

## 3. Rows

One row per activity that applies. Use these keys, each with one item per unit of work:

- `analysis`: one item per feature area, not per task. Skip when a spec or plan already decided everything.
- `development`, `testing`: one item per task.
- `review`: one item per task. Code written by an AI is read by a person, so it is never skipped.
- `integration`: fixes and joining the pieces; one item per group of tasks that touch each other.
- `documentation`: one item per task that changes a document.
- `release`: checks in a real environment and handover; one item for the whole.

An activity outside the list (a data migration, a vendor wait) is a row with `complexity`, `human` and `ai` hours written by you, and a `note`
that says why. The input:

```json
{"basis": "plan", "basis_note": "orders.md, 4 tasks", "lang": "it",
 "rows": [{"activity": "development", "items": ["S", "M", "M", "L"]},
          {"activity": "Data migration", "complexity": "L", "human": 6, "ai": 4, "note": "one-off import"}]}
```

`basis_note` names the file or the conversation; `lang` is `it` or `en`, the language of the chat; `hours_per_day` (default 8) only when the user
gives another. Run it as one plain command, `python3 <plugin root>/scripts/estimate.py table --json '<input on one line>' --root <repo>`: no file to write, no heredoc, no apostrophe in a note. Show its output unchanged; it already opens with the basis line, so do not repeat it. Exit 2 names what to correct.

When the repo has a finished plan with an execution record, compare its measured duration with the machine-time line. Do not change the coefficients yourself:
when the gap is large, suggest an override in `factory/estimate.json`.

## 4. After the table

- Basis `chat` or `spec`: list the assumptions you made, one line each, so the user can correct them. With basis `plan`, only the ones that matter.
- Days are indicative and not calendar time; say so only through the table's own line.
- Ask once whether to write the estimate as a document (PDF). On no, stop.

## 5. The document

Write `docs/estimates/YYYY-MM-DD-<topic>.md` (ask for another folder only if the repo's instructions name one), in the language of the chat, with these sections in this order:

1. Request summary.
2. Plain description for managers and customers: what the work does and why, functional detail, no file names, no technology the reader cannot judge.
3. Technical summary for colleagues, who will then read the spec and the plan: the relative paths of the spec and the plan in the project; with basis `chat`, say that neither exists yet.
4. Considerations, open questions and points to discuss with management: the assumptions of step 4 become questions here.
5. Estimates: the table output, unchanged.

Then run `python3 <plugin root>/scripts/estimate.py pdf <document.md>`. Exit 3 means no converter was found (it looks for Chrome or Chromium, wkhtmltopdf,
weasyprint, pandoc and installs nothing): keep the Markdown and say how to convert it. Do not commit or push the document.
