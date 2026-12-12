# Decision records

A numbered record (`NNNN-short-title.md`) holds one locked or verified decision, with the sections Context, Decision, Consequences and Verified on (date and how).
A phase record (`phase-N.md` for phases 1 to 8, `phase-N-<slug>.md` after that) lists the decisions, gates, status and review findings of one phase.
The build plan is `docs/plan.md`. Section numbers in records refer to it.

## Index

- `0001-pi-1.3.0-contract.md`: Pi 1.3.0 API contract.
- `0009-pi-1.4.0.md`: Pi 1.4.0 differences from the 1.3.0 contract.
- `0002-workflow-and-pins.md`: workflow, git, and dependency pins.
- `0003-finnish-pii-stack.md`: Finnish PII stack for `pseudo-svc`.
- `0004-litellm-openrouter-zdr.md`: LiteLLM, OpenRouter ZDR, and the Presidio backstop.
- `0005-mcp-integrations.md`: MCP integrations (phase 6).
- `phase-1.md` to `phase-8.md`: tasks, decisions, and gates per phase. Phase 6 also has 0005.
- `phase-9-ui.md`: production UI on shadcn/ui, design brief, review protocol and status.
- `0006-ui-reference.md`: deep research on Claude Web and ChatGPT UI (October 2026).
- `phase-10-models.md`: model picker, thinking level, per-chat ZDR override; OpenRouter research.
- `phase-11-15-plan.md`: the starting decisions for phases 11 to 15 (superseded by the phase records).
- `phase-11-files.md`: the Files screen: routes, path guard, trash, origins, quota, attach and save artifact.
- `phase-12-pseudo.md`: rare surrogate pairs, the surrogate collision check, email and street address surrogates, lone lower-case surnames, corpus gate.
- `phase-13-thread.md`: fork into a new chat, thinking row, usage and cost in EUR, timestamps, find bar.
- `phase-14-search.md`: the `web_search` tool through the `zdr/search` alias (OpenRouter web plugin, Exa), the entity approval card, guard rules, search rows and usage.
- `phase-15-admin.md`: agent and automation editors, signed-in devices, the encrypted full export (OpenSSL `enc` AES-256 over a stdlib zip; AES-256-GCM since phase 35), usage per agent and search count.
- `phase-16-polish.md`: one deep agent (Tutkija merged into Avustaja), the CSP report endpoint, prompt cache counts, local OCR for scanned PDFs.
- `phase-17-memory.md`: memory 2: claims and evidence in SQLite, one masked extraction call per chat, per-turn claims block after the cached prefix, MEMORY.md from claims, review tab, Finnish memory eval.
- `0007-memory-and-search-research.md`, `0008-viz-research.md`: deep research on memory and search, and on charts and diagrams.
- `phase-19-viz.md`: the `vega-lite` chart block, the Mermaid theme, the design kit for HTML artifacts, SVG and PNG export, the sandbox page.
- `phase-20-thread.md`: inline chart and diagram figures with light PNG export, one artifact whitelist, the streaming card, the panel per chat, the message queue and model change during a run, figure fonts and colour roles.
- `phase-21-polish.md`: the "Sarake" flowchart look and wrapped export text, the "Uusimmat" catalog section from OpenRouter `~latest` aliases, the confidence-marker trial, tool-row icons, the per-chat auto-approve toggle and the skill-runner image note.
- `phase-22-quick-wins.md`: model error status and detail, the ZDR refusal classifier, fork without title lock, topic dedupe and links, idle PWA auto-update, the Escape audit, auto-approve for subagent children, plain http on the wifi, Pi 1.4.0, the WebKit screens project.
- `phase-23-modes-router.md`: per-chat output modes (`agents/modes/*.md`, `suora` and `perusteellinen` on by default, confidence as a mode), the mechanics-only assistant prompt, the mode editor and writers, the path router.
- `phase-24-edit-in-place.md`: edit a user message in place as a version (sibling user entries in the Pi session tree, `pa-leaf`), the version switcher, what readers see.
- `phase-25-harness-tools.md`: `profile_edit`, `automation_edit` and `chat_read` behind a mandatory card with a diff or YAML view, the audit trail, and `fetch_url` in place of the `web-digest` skill.
- `phase-26-waiting-keyboard.md`: the waiting line "Vaiheet" (`message.phase` sent and headers, the receipt with stored times), the thread that keeps its bottom when an Android keyboard opens, and send that keeps the keyboard open.
- `phase-27-streaming.md`: the streaming reply: one article from the live reply to the final message, deltas batched per frame, the caret on the last character and its breathing, a thread that does not render per delta, held-back tables and emphasis, and any upward scroll that stops the follow.
- `phase-28-fixes.md`: MEMORY.md regeneration on activation, the Tila chip link to the mode editor, the relative Luottamus scale, pseudonym marks behind a setting.
- `phase-30-audits.md`: the three audits before publication (`docs/audits/`) and their fixes in batches A (security) and B (architecture, lint, masked artifacts in a tainted chat).
- `phase-31-publication.md`: license, CI, the history rewrite, supply-chain settings, synthetic names.
- `phase-32-readme.md`: the short and long README, the media, the threat model, the open name.
- `phase-33-recall.md`: detection recall: lower-case streets with a house number mid-phrase, a first name with an inflected surname that has a place reading, nicknames through the vault, the corpus gate at the measured floor.
- `phase-34-vault-add.md`: a lone lower-case form of a frequent `-nen` surname goes to the pending lane, the `vault.add` message and the add form on the vault screen.
- `phase-35-security-fixes.md`: four audit follow-ups: a URL from an attachment asks before `fetch_url`, the `Origin` check on non-GET routes, the 90-day session cap, the export file with AES-256-GCM and its decrypt script.
- `phase-36-redact-fixes.md`: fixes from the REDACT evaluation: a lone lower-case vault hit must be a name, no glued names at creation, pending entities stay pending, dates in brackets and day ranges are no phones (PR A); foreign, Cyrillic, chat-handle and three-part names (PR B); an invalid hetu next to a hetu word, street suffixes raitio, silta and puisto (PR C); name particles, ALL-CAPS pairs, a surrogate pool without places, places that Voikko knows (PR D).
- `phase-37-pii-compare.md`: the locked, offline 1:1 comparison of `pseudo-svc` with four open PII detectors on REDACT FI (bardsai, GLiNER2, the City of Helsinki text-anonymizer, OpenAI privacy-filter), the pins and the results.
- `phase-38-redact-first.md`: first place on REDACT FI with rules: the dev and test parts, a vault matcher without recompiles, hetu cues and address shapes, the kinds `DOB` and `ID` (codes and social handles) with surrogates that are never real values, and the results.
- `../threat-model.md`: the threat-model note of plan §14 (assets, trust boundaries, attackers, controls, residual risks). It lives outside this folder because it is not a decision record.
