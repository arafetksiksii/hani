# 0002: Hani changes memory with checked line edits, in a separate pass

Status: accepted

## Context
Letting a model rewrite a whole memory file is simple but lossy: models silently drop or reword lines, and memory erodes without anyone noticing. Memory also has to be testable on its own, apart from the chat.

## Decision
- The extractor returns edits, not files: `add` (a bullet under a known section), `update` and `remove` (an existing bullet, quoted exactly).
- Code applies edits (`edits.apply_edit`, pure). An `update` or `remove` whose line is not in the file is rejected, as are duplicates, unknown sections, paths outside the layout (`layout.py`) and files over 6,000 characters. Valid edits in the same batch still apply.
- Extraction runs after the reply, on a cheaper model (`Purpose.EXTRACT_MEMORY`, gpt-oss-20b, low reasoning effort), so chat stays fast and memory can be evaluated alone.
- Each pass writes one revision per changed file with the extractor's reasoning; reverting writes a new revision instead of deleting history.
- Recall v0: core files always, topic files by topic. Embeddings come when evals show recall misses.

## Consequences
Every memory change is small, explained and reversible. The extractor can still choose badly (miss a fact, pick the wrong section, duplicate across files); those are quality problems measured by the memory eval set, not prevented by code.
