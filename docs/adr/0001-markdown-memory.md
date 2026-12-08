# 0001: Hani's long-term memory is versioned Markdown in Postgres

Status: accepted

## Context
Hani must remember what each learner studies, knows and struggles with, across sessions, and the learner must be able to read, correct and delete it. LLMs read and edit Markdown well, and people can read it without tools.

## Decision
- Memory is a set of Markdown files per user (`profile.md`, `subjects/python.md`, `mistakes/python.md`, ...). The files are the source of truth for memory.
- Files live in Postgres (`memory_files`), not in git or on disk: free serverless hosts have no lasting disk, and private learning data must never sit in a code repository.
- Every change writes a `memory_revisions` row: previous and new content, author (`hani` or `user`), reason and source. This gives git's history, diff and revert.
- Sections of each file are embedded with pgvector so Hani recalls notes by meaning; only changed sections are re-embedded.
- Exact numbers (quiz attempts, mastery, review dates) stay in normal tables. Notes may show them, but never own them, so the model cannot invent a score.
- Users can export their memory as a folder of `.md` files.

## Consequences
Hani edits memory through tools (`read_memory`, `edit_memory`) and every edit is auditable and reversible. A consolidation job keeps files tidy. We give up real git commands, which a serverless host could not keep anyway.
