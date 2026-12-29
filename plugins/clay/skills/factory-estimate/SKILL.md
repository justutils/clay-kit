---
name: factory-estimate
description: Estimate the time and complexity of a piece of work as a table by activity, for a developer alone and for a developer with AI. Reads the plan or spec the conversation points to; can also write the estimate as a PDF document for managers.
disable-model-invocation: true
argument-hint: [what to estimate, or a plan or spec path]
---

Plugin root: ${CLAUDE_PLUGIN_ROOT}
If the line above does not show an absolute path, the plugin root is the folder two levels above the folder that holds this SKILL.md (the folder that contains skills/).
Follow <plugin root>/STYLE.md. Read these parts of the shared reference together, in one message: <plugin root>/reference/estimate.md, <plugin root>/reference/hosts.md. Use the plugin root above wherever they say `<plugin root>`.

Arguments: $ARGUMENTS (may be empty)
If the Arguments line still shows a placeholder that starts with $, the arguments are the text the user typed after the command name.

Follow `estimate.md`. Change nothing in the repository except the estimate document, and only when the user asks for it. Do not start a run.
