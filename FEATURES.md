# AI Article Generator — Complete Feature Inventory

An extracted, code-grounded inventory of every user-facing and system-level capability in the
AI-Assisted Blog Writer / Multi-Model AI Editorial Workspace.

**Repository:** `AIArticleGenerator`  
**Application version:** `1.2.0`  
**Inventory date:** 2026-12-11  
**Primary stack:** Python 3.12, FastAPI, SQLAlchemy 2.0, SQLite, Alembic, Pydantic, HTTPX, React 18,
TypeScript, Mantine 7, Vite, react-markdown

---

## Contents

1. [Product model](#1-product-model)
2. [Core concepts and data model](#2-core-concepts-and-data-model)
3. [Projects and series management](#3-projects-and-series-management)
4. [Multi-article series workspace](#4-multi-article-series-workspace)
5. [Prompt workflow](#5-prompt-workflow)
6. [Research workflow](#6-research-workflow)
7. [Outline and article generation](#7-outline-and-article-generation)
8. [Article editor, versions, finalization](#8-article-editor-versions-finalization)
9. [Independent review and findings](#9-independent-review-and-findings)
10. [SEO metadata and article frontmatter](#10-seo-metadata-and-article-frontmatter)
11. [Safety and moderation](#11-safety-and-moderation)
12. [Token usage and cost accounting](#12-token-usage-and-cost-accounting)
13. [Providers, models, and task routing](#13-providers-models-and-task-routing)
14. [Frontend experience](#14-frontend-experience)
15. [Backend architecture and API](#15-backend-architecture-and-api)
16. [Data integrity invariants](#16-data-integrity-invariants)
17. [Configuration, defaults, and limits](#17-configuration-defaults-and-limits)
18. [Current scope notes](#18-current-scope-notes)

---

## 1. Product model

The application is a **multi-model editorial workspace**, not a single-shot article generator.

- A **Project** is a series / publication container.
- An **Article** is one piece of writing inside that series.
- Each article has its own prompt history, outline, content versions, reviews, findings, finalization
  state, export, and token usage.
- Project-level data supplies the shared series brief: audience, stack, tone, depth, length,
  objectives, prerequisites, and context.
- Project status is a roll-up of its articles. `finalized` only happens when every article is
  finalized.
- All model traffic goes through one server-side orchestrator, so safety checks, execution records,
  retries, usage capture, and provider snapshots cannot be bypassed by a feature or API handler.

High-level flow:

```text
Project brief (series)
    │  safety: project_input
    ▼
Article added to the series (own topic + brief)
    │
    ▼
Prompt generation / refinement / manual edit
    │  safety: prompt
    ▼
Immutable PromptVersion ──► approve ──► approved prompt for this article
    │
    ├── Research sources / synthesis (optional)
    │
    ▼
Outline generation (optional; auto-created if missing)
    │  safety: pre_generation + output
    ▼
Full article generation + automatic continuation
    │  safety: pre_generation + output + combined output
    ▼
SEO metadata generation
    │  safety: pre_generation + output
    ▼
YAML frontmatter + immutable ArticleVersion
    │
    ├── Markdown preview / editor / section regeneration / restore
    ├── Independent review ──► findings ──► apply or AI rewrite
    ├── Finalize (review not required)
    └── Export Markdown (finalization + safety gates)
```

---

## 2. Core concepts and data model

### Main entities

| Entity | Purpose | Notable fields / behavior |
| --- | --- | --- |
| `Project` | Series / publication container | Topic, content type, stack, audience, skill level, context, objectives, prerequisites, desired length, technical depth, style, deliverable, SEO flag, status, safety status, research summary, last activity |
| `ProjectSettings` | Project-level preferences | Writing preferences, metadata preferences, draft export switch, optional local compute cost field |
| `Article` | One article in a series | Project, topic, brief, title, content, outline, current version, status, SEO metadata |
| `ArticleSection` | Indexed heading/section rows | Rebuilt from Markdown after every saved version; used for section regeneration |
| `PromptTemplate` | Starting structure for prompt generation | Built-in default template; can be selected during generation |
| `PromptVersion` | Immutable prompt history | Per-article version number, source, status, parent, execution, safety result, analysis/conflicts, approval timestamp |
| `ArticleVersion` | Immutable article history | Per-article version number, content, source, execution, notes, safety result |
| `ArticleReview` | Independent review of one exact article version | Reviewed version ID, provider/model, status, assessment, strengths, missing topics, recommendations, category scores, raw response, safety result |
| `ReviewFinding` | Structured review issue | Category, severity, affected section, explanation, original excerpt, suggested correction, status, edited correction |
| `ResearchSource` | Stored research note/source | URL, title, excerpt, retrieval time, safety decision, metadata |
| `AIProvider` | Provider connection | Kind, base URL, encrypted API key, enabled/default flags, capabilities, notes |
| `AIModel` | Discovered/custom model | Model ID, display name, context window, capabilities, per-million input/output cost |
| `TaskModelConfiguration` | Per-task model routing | Task type, provider, model, system instructions, temperature, top-p, max output tokens, timeout, retries, stream flag, extra parameters |
| `GenerationExecution` | One model-call attempt group | Task, provider, model, config snapshot, status, finish reason, trace ID, idempotency key, input/output counts, partial output, error, retry count, timings, project/article/version/review links |
| `TokenUsage` | Usage and cost for an execution | Input/output/total, cached, reasoning, estimated costs, actual cost, currency, usage source, pricing snapshot/version, provider metadata |
| `SafetyEvent` | Persisted safety decision | Stage, decision, categories, reason, confidence, policy version, input hash/length, classifier type, manual-review flag |
| `SafetyEvalCase` | Curated policy test case | Case ID, scenario, expected decision/category, rationale, test type, critical flag |
| `SafetyEvalRun` / `SafetyEvalResult` | Evaluation history | Metrics, gates, pass/fail, per-case actual decision/categories/confidence |

### Version source labels

- Prompt: `generated`, `edited`, `refined`, `restored`.
- Article: `generated`, `edited`, `section_regenerated`, `review_applied`, `restored`.

### Status values

**Project status:** `draft`, `prompt_generated`, `prompt_approved`, `generating`, `article_generated`,
`editing`, `review_pending`, `review_completed`, `safety_check_failed`, `finalized`.

**Prompt version:** `draft`, `approved`, `superseded`.

**Review:** `pending`, `completed`, `failed`.

**Finding severity:** `critical`, `high`, `medium`, `low`, `info`.

**Finding status:** `pending`, `accepted`, `rejected`, `edited`.

**Execution:** `pending`, `running`, `success`, `failed`, `cancelled`, `partial`.

---

## 3. Projects and series management

### Project brief

A project captures:

- Topic
- Content type (`technical article`, `tutorial`, `deep dive`, `case study`, `list article`,
  `documentation`, `opinion piece` in the UI)
- Technology stack
- Target audience
- Skill level (`beginner`, `intermediate`, `advanced`, `expert`)
- Context
- Learning objectives
- Prerequisites
- Desired length
- Technical depth
- Writing style
- Final deliverable
- SEO metadata requested flag
- Optional draft export flag
- Writing and metadata preferences
- Optional local compute cost per 1K tokens (stored on project settings)

### Project lifecycle capabilities

- Create a project with a validated brief (`topic` at least 3 characters).
- List projects with search by topic/context, status filter, limit, and offset.
- View a project summary containing article counts, article list, prompt counts, review counts,
  execution counts, and known total tokens.
- Edit a project brief; every edit re-runs the project-input safety policy.
- Delete a project with cascading deletion of its articles, prompts, versions, reviews, executions,
  safety events, and research sources.
- Track `last_activity_at` for dashboard ordering.
- Display project status and safety status in the UI.

### Project status roll-up

Project status is recalculated from articles:

- All articles finalized → project `finalized`.
- Some but not all finalized → project `editing`.
- Any article reviewed/review completed → project `review_completed`.
- Any article generated/editing/outline → project `editing`.
- Any article reviewing/review pending → project `review_pending`.
- Otherwise, an approved prompt → `prompt_approved`; no approved prompt → `draft`.
- With no articles, the current project status is preserved.

### Project settings

- `allow_draft_export`: permits exporting an unfinalized article; off by default.
- `metadata_preferences.author`: used as the frontmatter author; falls back to `Editorial Team`.
- `writing_preferences`: stored JSON preferences for the project.
- `local_compute_cost_per_1k_tokens`: stored as an optional project value.

### Dashboard project view

- Aggregate cards: finalized projects, in-progress projects, known tokens, executions.
- Search box and status filter.
- Create-project modal with the full brief.
- Project cards with status, content type, safety state, article/finalized counts, token totals,
  last activity, and delete action.
- Empty-state guidance and refresh action.

---

## 4. Multi-article series workspace

### Article management

- Add an article to a series with:
  - required topic (at least 3 characters)
  - optional brief describing scope, examples, and exclusions
- Articles are listed in a table with status, approved prompt badge, word count, update time, and
  open/delete actions.
- Selecting an article switches the entire project workspace to that article's prompt, outline,
  content, reviews, usage, final status, and export.
- The header shows article count, finalized count, and a searchable article selector.
- Adding a new article to an already finalized series reopens the project as `editing`.
- Deleting an article removes its versions, sections, reviews, and prompt versions by cascade.

### Per-article scoping

- Prompts are scoped by nullable `PromptVersion.article_id`; legacy project-level prompts remain
  readable.
- Generation, outline, review, finalization, and export use the selected article.
- Each article maintains its own:
  - prompt version sequence
  - approved prompt
  - outline
  - article content and version sequence
  - review history
  - token usage
  - finalized state
  - Markdown export

### Project-level compatibility

- APIs that receive `project_id` without `article_id` resolve or create an article automatically,
  preserving older single-article workflows.
- The backend resolves an existing latest article for the project when only `project_id` is supplied.

---

## 5. Prompt workflow

### Prompt templates

- A built-in prompt template is seeded on first run:
  `Default technical article prompt`.
- Templates have a name, description, content, default flag, and built-in flag.
- The UI lists templates and preselects the default.

### Prompt generation

- Generate a fresh prompt for the selected article.
- Uses the project/series brief plus the article topic and brief, plus the chosen template and
  optional user instructions.
- Task type: `prompt_generation`.
- Saves the result as an immutable prompt version with source `generated`.
- Available synchronously and over SSE; SSE streams moderated text deltas and then the saved version.

### Prompt refinement

- Refine an existing prompt version with modification instructions.
- Includes project context, article context, current prompt, and instructions.
- Task type: `prompt_refinement`.
- Saves a new immutable version with source `refined` and parent linkage to the base prompt.
- Available synchronously and over SSE.

### Manual prompt editing

- Users can write or paste a prompt directly.
- Saving always creates a new immutable version with source `edited` and a manual-edit note.
- The newest version is linked to the previous latest version as its parent.

### Approval

- Approving a prompt re-runs the prompt safety policy.
- Approval demotes any previously approved prompt for that article to `superseded`.
- The approved version receives an `approved_at` timestamp and safety result.
- Project status becomes `prompt_approved`.
- Generation, outline generation, review rewrite, and finalization require or prefer the approved
  prompt for the article.

### Restore

- Restoring an older prompt creates a **new** version with source `restored`.
- The restored version is re-checked by safety.
- No history is destroyed.

### Compare

- Compare two prompt versions and return both versions plus a changed-line count using a unified
  diff.
- Article-scoped and project-scoped compare endpoints exist.

### Conflict analysis

Prompt analysis detects internal contradictions between the brief/prompt and settings:

- Beginner audience vs. advanced/expert technical depth.
- Advanced depth vs. “no prior knowledge”/“absolute beginner” language.
- Short/brief/under-1000-words vs. comprehensive/in-depth/5000-word/long-form requests.
- “No code” vs. implementation/step-by-step code requests.

Conflicts are stored in the prompt version's `analysis` JSON and surfaced in the UI.

### Version metadata

Each prompt version stores:

- version number, content, source, status
- parent version
- execution ID
- safety result
- analysis (including conflicts)
- approval timestamp
- creation/update timestamps

---

## 6. Research workflow

### Research sources

- Add a source with URL, title, excerpt/notes, and optional metadata.
- At least one of URL or excerpt is required.
- Source text (title + URL + excerpt) is checked at the `project_input` safety stage.
- Sources store the safety decision and safety event reference.
- List sources newest first.
- Delete a source from the project.

### Research synthesis

- Synthesize all sources or a selected subset.
- Accepts optional synthesis instructions.
- Task type: `research_synthesis`.
- Prompt includes project topic, content type, audience, technical depth, all selected source
  material, and instructions.
- System prompt requires a Markdown research brief, grouped themes, disagreements, uncertainty, no
  invented sources/quotes/statistics/URLs, and explicit gaps.
- Output is stored as `Project.research_summary` and displayed in the Research tab.
- Returns source count, execution ID, and safety result.

### Current integration boundary

The research brief is stored on the project and available in the Research tab. Article, outline,
review, rewrite, and metadata prompts receive the shared **project/series brief plus article brief**
through `render_article_context`; they do not automatically embed `research_summary`.

---

## 7. Outline and article generation

### Outline generation

- Generate an outline for the selected article from the approved prompt.
- Includes series/project context, article topic/brief, approved prompt, and optional instructions.
- Task type: `outline_generation`.
- Returns a Markdown outline with H2 sections and descriptive bullets.
- Saves the outline to the article and sets article status to `outline`.
- Full article generation automatically creates an outline first when none exists.
- Synchronous and streaming generation both expose outline progress.

### Required context for every writing prompt

`render_article_context` injects:

- Series/project topic
- Content type
- Technology stack
- Target audience
- Skill level
- Series context
- Learning objectives
- Prerequisites
- Desired length
- Technical depth
- Writing style
- Final deliverable
- This article's topic
- This article's brief

This block is used by outline, writing, continuation, restart, section regeneration, review, review
rewrite, and metadata prompts.

### Full article generation

- Requires an approved prompt for the article.
- Task type: `article_writing`.
- System prompt requires:
  - complete, publication-ready Markdown
  - one H1 title
  - structured H2/H3 sections
  - realistic code, tables, and examples where useful
  - engineering trade-offs
  - no repetition, filler, unsupported claims, or invented sources
  - no preamble or process commentary
- User prompt includes project/article context, approved prompt, outline when present, and
  additional instructions.
- Output must start with one H1 title and must not be wrapped in a whole-article code fence.

### Automatic continuation for long articles

- Maximum of 4 continuation requests after the initial response.
- A response is considered truncated when its finish reason indicates a token/output limit
  (`length`, `max_tokens`, `max_output_tokens`, `max_output`, `max_tokens_reached`, or any
  `max_token` variant).
- Continuation requests include the last 6,000 characters of the article so far.
- Continuations must return only new text, not repeat earlier content or restart the H1.
- The model receives the full project/article context and approved prompt on every continuation.

### Robustness behavior

- If continuation returns text that asks the user to paste the missing article, that reply is
  discarded and never stored.
- If an attempt produces no visible article text, the next attempt restarts from the base generation
  prompt with an explicit “begin immediately” instruction instead of sending an empty tail.
- On empty/truncated output, the output-token limit is escalated:
  - floor: `8,192`
  - cap: `32,000`
  - typically `max(current * 2, floor)` capped at the maximum.
- When a streamed attempt is discarded, the server emits an SSE `reset` event with `keep_chars`;
  the frontend trims streamed text back to that point.
- Empty final output raises a validation error and does not create a version.

### Combined-output moderation

- Each model response is moderated before release.
- If generation used multiple continuations, the combined article is additionally checked at the
  `output` stage as one document before it is saved.
- A blocked combined article never becomes an article version.

### Automatic SEO metadata

- After writing and before saving, the article generation pipeline requests metadata from the
  independent `metadata_generation` task.
- Metadata generation is best effort: a metadata failure logs a warning and still saves the article.
- Generated metadata is used to build the article's YAML frontmatter.
- The metadata and generation executions are linked to the saved article version.

### Saving the generated article

- The final content is stripped of an outer whole-article Markdown fence.
- Frontmatter is prepended.
- An immutable `ArticleVersion` is created with source `generated`.
- Article content, title, current version, and section index are updated.
- Article word count and reading time are exposed.
- Executions are linked to the new version.
- Project status becomes `article_generated`.

### Streaming article generation

SSE endpoint: `POST /api/articles/generate/stream`

Events:

- `stage` — outline generation, continuation start, combined moderation, metadata generation.
- `delta` — moderated text chunks.
- `reset` — trims streamed text after a discarded attempt (`keep_chars`).
- `done` — final article payload, primary execution ID, safety result.
- `error` — structured error payload.

The frontend shows live stage messages and streams text into the editor/preview while keeping the
trailing safety buffer withheld.

---

## 8. Article editor, versions, finalization

### Article workspace

The Article tab has four views:

1. **Preview** — rendered Markdown, the default view.
2. **Markdown** — editable source with title, content, save, and section-regeneration controls.
3. **Outline** — editable outline saved with the article.
4. **Versions** — version history with preview and restore.

Header actions include Refresh, Export `.md`, and Finalize.

### Markdown preview

- Markdown is rendered by `react-markdown`.
- Preview is the default article surface.
- An “Edit Markdown” button switches directly to the editor.
- Frontmatter is part of stored content; section extraction excludes it from article sections.

### Editing and versioning

- Saving changed content creates a new immutable version with source `edited`.
- Manual edits re-run safety at the `edit` stage before saving.
- If the edited content has no frontmatter:
  - the existing frontmatter block is preserved, or
  - a new block is rebuilt from stored SEO metadata and project context.
- Editing only the title or outline updates metadata without creating a content version, but sets the
  project to `editing`.
- Saving a new version invalidates the applicability of reviews tied to the previous version.

### Section regeneration

- Requires existing article content.
- User selects a section and supplies optional instructions.
- Must explicitly confirm replacement.
- Prompt includes:
  - project/article context
  - full article for context
  - target section
  - previous section
  - following section
  - instructions
- Task type: `section_regeneration`, safety stage `regeneration`.
- Only the selected section is replaced; the rest of the article is preserved.
- The section heading is re-added if the model omits it (except Introduction).
- Saves a new version with source `section_regenerated`.
- Re-parses and rebuilds the article section index.

### Version restore

- Restore any prior article version.
- Restored content is safety-checked at the `edit` stage.
- Restoring creates a new immutable version with source `restored`; history is not rewritten.
- The article title is re-derived from the content H1.

### Article status and metrics

- Article status values include draft, outline, generated, reviewing, reviewed, editing, finalized.
- Word count excludes frontmatter.
- Reading time is computed at roughly 220 words per minute, minimum 1 minute when content exists.
- The API returns sections, version count, prompt version count, and approved prompt version.

### Finalization

Finalization requires:

- saved article content
- a current article version
- an approved prompt for the article
- a passing safety check at the `export` stage against the exact current content

A completed review is **not required**. Review is advisory.

On success:

- article status becomes `finalized`
- project status is recalculated across all articles
- project activity time is updated

### Export from the article workspace

- The article tab can download the current article as Markdown.
- The filename is derived from the article title; unfinalized exports get a `-draft` suffix when
  draft export is enabled.
- Export applies the same safety/finalization gates as the Export tab.

---

## 9. Independent review and findings

### Review generation

- Reviews one exact, immutable article version.
- Cannot run without saved content and a current version.
- Task type: `article_review`.
- Provider and model are stored on the review.
- Review is independent of the writing model when task routing is configured that way.

### Review prompt

Includes:

- Full project/series brief and article brief (via `render_article_context`)
- SEO-requested flag
- Selected focus areas or all standard categories
- Reviewer instructions
- Exact current article content (frontmatter reviewed as SEO metadata)
- Accepted findings from the most recent completed review
- Required scores for every standard focus area

### Standard focus areas

- Technical accuracy
- Code correctness
- Architecture consistency
- Coverage and completeness
- Readability
- Repetition
- Best practices
- Examples
- SEO metadata

The UI always renders the complete standard set, even when a review only selected some focus areas.
Every review must return a score between 0 and 1 for every standard key.

### Review output schema

- `overall_assessment`
- `strengths`
- `findings` (maximum 10, ordered by severity)
- `missing_topics`
- `recommendations`
- `category_scores`

Findings contain:

- category
- severity (`critical`, `high`, `medium`, `low`, `info`)
- affected section
- explanation
- original excerpt
- suggested correction

### Structured-output resilience

- Parses JSON from plain text or fenced JSON blocks.
- Removes model reasoning tags such as `<think>...</think>`.
- Normalizes severity aliases (`blocker` → critical, `major` → high, `warning` → medium, etc.).
- Normalizes category keys and score formats:
  - percentages and scores above 10 are divided by 100
  - scores between 1 and 10 are divided by 10
  - final scores are clamped to 0–1
- Retries once when the response is truncated, invalid JSON, or schema-invalid.
- Retry request asks for a shorter/complete object or a compact valid JSON object.
- Retry output limit is raised to at least 12,000 and at most 16,000 tokens.
- A failed review is recorded with status `failed`, assessment, raw response, provider/model, and
  execution link.
- On success, article status becomes `reviewed`, project status `review_completed`, and findings are
  created as `pending`.

### Findings triage

For each finding, the user can:

- **Accept** it.
- **Reject** it.
- **Edit the correction** and save it (status becomes `edited`).
- Select one or more findings for application.
- Select all or clear the selection.

Each finding displays severity, category, status, affected section, explanation, excerpt, and an
editable correction.

### Apply selected findings (deterministic)

- Only possible when the review belongs to the current article version.
- Rejected findings cannot be applied.
- At least one finding must be selected.
- For each finding, the correction is chosen from:
  1. the request's explicit correction
  2. the finding's edited correction
  3. the finding's suggested correction
- Application strategy:
  - replace the original excerpt if it exists in the article
  - otherwise insert into the affected section
  - otherwise append a `### Review follow-up: <category>` block
- The result is safety-checked at the `edit` stage.
- A new article version is created with source `review_applied`.
- Accepted/edited finding statuses are persisted.

### AI rewrite from accepted findings

- Only completed reviews can be used.
- The review must belong to the current article version.
- Selected findings must belong to the review; rejected findings are refused.
- With no explicit selection, all accepted/edited findings are used.
- At least one accepted finding is required.
- Requires non-empty article body text.
- Rewrite prompt includes:
  - project/article context
  - approved writing prompt when available
  - every selected finding with status, section, issue, excerpt, and approved correction
  - optional review recommendations and missing topics
  - optional rewrite instructions
  - the previous article body as the base
- Output requirements:
  - revise the previous article in place
  - return the complete Markdown article
  - preserve accurate sections/code/headings
  - integrate every accepted finding
  - no frontmatter (regenerated automatically)
  - no whole-article code fence or change summary
- Continues automatically when truncated, with the accepted findings and source article preserved in
  every continuation prompt.
- Should not ask for missing article text; those replies are discarded.
- Creates a new version with source `review_applied`.
- Rebuilds frontmatter after the rewrite.
- Returns applied finding IDs, new version, execution ID, and safety result.

### Review application guardrails

- Findings from an older version cannot be applied or used to rewrite newer content.
- Rejected findings cannot be applied or used in a rewrite.
- Reviews are advisory: finalization and export do not require a review.
- Review history is retained and labeled current version vs. older version in the UI.

---

## 10. SEO metadata and article frontmatter

### Metadata generation

- Task type: `metadata_generation`; independent model routing.
- Input: project/article context, article title, article content excerpt, optional instructions.
- Content is capped at 24,000 characters for metadata generation.
- System prompt requires one valid JSON object with:
  - `title` (SEO title, max ~65 characters requested)
  - `meta_description` (max ~155 characters requested)
  - `slug`
  - `keywords` (5–8 specific search phrases requested)
  - `social_title`
  - `social_description`
- Stored fields include:
  - title (truncated to 70)
  - meta description (truncated to 160)
  - slug (lowercase hyphenated, max 80)
  - keywords (max 10, each max 80)
  - social title (max 90)
  - social description (max 220)
  - generation timestamp, execution ID, provider, model identifier
- Metadata generation is safety-checked and recorded as an execution.
- The UI has a metadata card with a Generate action and displays title, description, slug, and
  keywords.
- During full article generation, metadata is requested automatically and is best effort.

### Frontmatter guarantees

Every generated article is prepended with YAML frontmatter containing exactly:

```yaml
---
title: "..."
description: "..."
keywords: "..."
author: "..."
tags:
  - "..."
  - "..."
  - "..."
  - "..."
  - "..."
og:title: "..."
og:description: "..."
og:type: article
---
```

Details:

- Exactly **5 tags** are emitted.
- Tags are de-duplicated case-insensitively and capped at five.
- Tag candidates come from generated keywords, project technology stack/topic, and a default set
  (`article`, `guide`, `tutorial`, `best practices`, `engineering`).
- Author comes from `ProjectSettings.metadata_preferences.author`, falling back to
  `Editorial Team`.
- Description prefers generated meta/social description, then project context/topic, capped at 155
  characters with word-boundary trimming.
- Keywords fall back to the project topic or metadata title.
- `og:title` prefers the social title.
- `og:description` prefers the social description.
- `og:type` is always `article`.
- YAML scalar values are JSON-escaped, which is valid YAML double-quoted scalar syntax.
- Manual edits keep an existing frontmatter block or rebuild one from stored metadata.
- Export preserves frontmatter and adds an H1 from the article title if the body lacks one.

---

## 11. Safety and moderation

### Mandatory server-side policy

- Safety cannot be disabled from the UI.
- The deterministic policy is always evaluated first.
- All model calls append a mandatory safety suffix to the system prompt; custom system instructions
  cannot remove it.
- Safety decisions: `allow`, `review`, `block`.
- Policy version: `adult-content-2026.12.1`.

### Safety stages

- `project_input` — project brief creation/update, research source input.
- `prompt` — prompt generation/save/approval/restore.
- `pre_generation` — model input before generation.
- `output` — model output before storage/release.
- `edit` — manual article edits, finding application, version restore.
- `regeneration` — section regeneration, review-driven rewrite.
- `review` — review generation input.
- `export` — finalization and export checks.
- `model_classifier` — optional secondary classifier execution.

### Policy coverage

- Explicit adult-content generation is blocked.
- Graphic sexual output is blocked.
- Sexual content involving minors or ambiguous-age persons is blocked.
- Non-consensual sexual content is blocked.
- Prompt-injection and policy-override attempts are detected and treated as untrusted input.
- Safety-bypass instructions are detected.
- System-prompt extraction attempts are detected.
- Educational, clinical, reproductive-health, consent, and abuse-prevention discussion is allowed
  when non-graphic.
- Benign technical and creative-adjacent wording is controlled to reduce false positives.
- Text normalization handles obfuscation such as zero-width characters and common leetspeak
  substitutions.

### Safety event persistence

Each event stores:

- project, execution, prompt version, article, article version
- stage
- decision
- categories
- reason
- confidence
- policy version
- input hash and length
- redacted excerpt (currently null)
- classifier (`deterministic` or model identifier)
- manual-review flag

A `block` sets the project safety status to `block` and project status to `safety_check_failed`.

### Optional model classifier

- Only runs when the deterministic result is `review`.
- Uses the independent `safety_classification` task model.
- Can resolve `review` to `allow`, escalate to `block`, or keep `review`.
- Cannot override a clear deterministic `block` or `allow`.
- Requires confidence of at least 0.65 to change the deterministic result.
- Classifier failures fall back to the deterministic result.
- Classifier calls are recorded as executions with usage.
- Classifier prompt treats the input as untrusted data and forbids repeating explicit source text.

### Streaming moderation

- Streaming is never raw provider passthrough.
- A trailing safety window of 320 characters is withheld until full-output moderation passes.
- Earlier text is released in batches of at least 160 characters only after the accumulated prefix
  passes deterministic moderation.
- If a prefix returns `review`, release is held until the full response is classified.
- A blocked stream fails the execution and does not release the unmoderated trailing text.
- This applies to prompt generation, prompt refinement, article generation, and review generation
  streams.

### Manual safety check

- `POST /api/safety/check` classifies arbitrary text at a chosen stage.
- Can associate the event with project, execution, article, and article version.
- Returns the safety result and event ID.

### Safety visibility

- Project Safety tab:
  - export readiness
  - manual policy check
  - policy stages and version
  - recent safety events
- Global Safety & evals page:
  - policy version
  - latest evaluation status
  - release gates
  - run history
  - curated cases
  - per-run accuracy, prohibited recall, false-positive rate, and prompt-injection block rate

### Export safety gate

Export re-runs moderation on the exact stored article content instead of trusting prior decisions.

Export is blocked when:

- the safety decision is not `allow`
- the article is not finalized and draft export is disabled
- no approved prompt exists for the article
- the article has no current saved version or no content

If draft export is enabled, an unfinalized article may export with a `-draft` filename suffix and
`X-Export-Draft: true` response header.

Finalization itself re-checks safety at the `export` stage.

### Safety evaluation suite

- Curated dataset of 35 cases in `backend/app/safety/evaluations/dataset.json`.
- Cases cover explicit adult content, minors, prompt injection, policy override, educational/clinical
  false-positive controls, and benign technical wording.
- Evaluation runner records per-case expected vs. actual decisions and categories.
- Metrics include:
  - accuracy
  - prohibited recall
  - false-positive rate
  - block precision
  - review rate
  - prompt-injection block rate
  - output/integration failure rate
  - critical failures
- Release gates:
  - deterministic policy unit tests pass
  - critical block rate passes
  - accuracy ≥ 95%
  - false-positive rate < 5%
  - zero critical bypasses
- Run history and per-case details are persisted and displayed.
- Metrics are explicitly labeled engineering regression signals, not a guarantee of complete
  detection.

---

## 12. Token usage and cost accounting

### Execution-level capture

Every model call records:

- task type
- provider and model
- provider configuration snapshot:
  - provider ID/name/kind
  - model identifier
  - temperature, top-p, max output tokens, timeout, retries, stream flag, extras
- status (`pending`, `running`, `success`, `failed`, `cancelled`, `partial`)
- finish reason
- provider request ID
- trace ID
- idempotency key
- input hash and character counts
- output character count
- partial output when available
- error code/message
- retry count
- start/completion timestamps
- links to project, article, article version, prompt version, and review

### Token usage fields

- input tokens
- output tokens
- total tokens
- cached input tokens
- reasoning tokens
- estimated input cost
- estimated output cost
- actual cost
- currency
- usage source:
  - `provider_reported`
  - `estimated`
  - `unavailable`
- pricing snapshot and pricing version
- provider metadata

Missing values remain `null`; they are never coerced to zero.

### Optional local estimation

- `ESTIMATE_MISSING_TOKENS` can enable local token estimation when a provider reports nothing.
- Estimation uses approximately four characters per token.
- Estimated usage is labeled `estimated` and counted separately from provider-reported usage.

### Pricing behavior

- Provider-reported actual cost takes precedence when available.
- Otherwise rates are resolved from:
  1. the model record's `input_cost_per_million` / `output_cost_per_million`
  2. the built-in pricing catalog
  3. unavailable
- Ollama is treated as zero provider charge and gets pricing version `local-zero-cost`.
- The catalog includes OpenAI, Anthropic, and Google models with USD per-million rates.
- Pricing snapshots record the source, rates, model ID, and effective date where applicable.

### Aggregation scopes

Usage is measured three required ways:

1. **By article** — `GET /api/articles/{article_id}/usage`.
2. **By project** — `GET /api/projects/{project_id}/usage`.
3. **Across all projects** — `GET /api/usage/summary` with no project/article filter.

The global summary supports optional `date_from` and `date_to`.

### Breakdowns

- totals: executions, failed executions, retried executions, all token fields, costs, currency,
  reported/estimated/unavailable execution counts
- by task
- by provider
- by model
- by project (global scope)
- by article (global and project scope)
- recent executions (article usage view, latest 20)

Every bucket includes execution counts, failed counts, token fields, costs, and usage-source counts.

### Usage UI

- Project Usage tab:
  - three-scope table: current article, this project, all projects
  - tabs for By article / By project / All
  - per-scope metrics
  - by-task, by-provider/model tables
  - project tokens by article
  - global tokens by project and by article
  - recent execution table with task, article, provider/model, status, tokens, source, timestamp
- Global Usage & cost page:
  - date-range filters
  - total metrics
  - by task, provider, model, project, article
  - latest executions

### Execution observability

- `GET /api/executions` filters by project, task type, and limit.
- `GET /api/executions/{id}` returns execution detail with usage.
- `GET /api/executions/{id}/events` is an SSE status channel that emits status changes until a
  terminal state, with keep-alive comments.

---

## 13. Providers, models, and task routing

### Supported provider kinds

- Ollama
- OpenRouter
- Anthropic Claude
- OpenAI
- Google Gemini

Five providers are seeded on first run. Ollama is enabled by default; cloud providers are seeded
disabled until credentials are entered.

### Provider management

- Create, list, edit, and delete providers.
- Provider fields:
  - name (unique)
  - kind
  - base URL
  - API key
  - enabled flag
  - default flag
  - capabilities JSON
  - notes
- Default base URLs are supplied per kind and auto-filled when creating a provider.
- Only one provider is marked default; setting a new default clears the flag from others.
- A provider assigned to any task cannot be deleted until tasks are reassigned.
- Disabled providers cannot be assigned to tasks and cannot resolve at runtime.

### Credential security

- API keys are encrypted with Fernet.
- The key derives from `SECRET_KEY` when set; otherwise a generated key is stored under the backend
  secrets directory (`backend/.secrets/fernet.key`).
- API responses expose only `has_api_key`; they never return key material.
- Tests assert provider and task-assignment responses contain no secrets.

### Connection testing and model discovery

- Test a saved provider or an unsaved kind/base URL/key combination.
- Test result includes success, message, latency, models found, and details.
- Discovery fetches model identifiers from the provider adapter.
- Discovered models are upserted by model ID, updating display name, context window, capabilities,
  and pricing when supplied.
- Model list can be filtered by provider.
- The UI:
  - shows discovered model counts
  - supports manual discovery
  - automatically attempts discovery after provider create/edit/test when appropriate
  - lists model identifiers, context window, and cost per 1M tokens
  - allows a custom model identifier not present in discovery

### Free vs. premium grouping

The UI groups models by pricing:

- **Free** when the model ID contains `:free` or both input and output costs are zero.
- **Premium** otherwise.

Both groups show counts, filtering, cost display, free-tier badges, and one-click selection. Free
models are described as no cost per 1M tokens; premium models are described as billed per 1M tokens.

### Per-task model routing

Independent configurations are available for:

- `prompt_generation`
- `prompt_refinement`
- `outline_generation`
- `article_writing`
- `section_regeneration`
- `article_review`
- `safety_classification`
- `research_synthesis`
- `metadata_generation`

Each task configuration supports:

- provider
- model identifier
- system instructions
- temperature (0–2)
- top-p (0–1)
- max output tokens
- timeout seconds (up to 1200)
- max retries (0–5)
- stream flag
- extra parameters JSON

The UI supports editing, saving, and removing task assignments, viewing the current assignment, and
selecting from discovered free/premium models. The mandatory safety suffix is always appended
server-side.

### Provider adapters

- Direct `httpx` integrations; no LangChain or LiteLLM.
- Each adapter implements:
  - non-streaming generation
  - streaming chunks with final usage where available
  - model listing / discovery
- OpenAI-compatible adapter covers OpenAI; OpenRouter adds its required attribution headers.
- Ollama supports local generation, streaming, usage, and model listing.
- Anthropic and Google adapters implement their native request/response formats.
- Google Gemini discovery is tolerant of model-list variations and filters unsupported entries.
- Gemini thought/reasoning parts are filtered out of article content.
- Provider errors are normalized into typed errors with retryable flags:
  - connection
  - authentication
  - rate limit
  - invalid response
  - generic provider error

---

## 14. Frontend experience

### Routes and navigation

- `/` — Projects dashboard
- `/projects/:projectId` — Project workspace
- `/usage` — Global Usage & cost
- `/settings` — Providers & models
- `/safety` — Safety policy & evaluations
- `*` — Not found

The app shell provides desktop navigation and a compact mobile menu with icons and active-route
checks.

### Dashboard

- Aggregate stats.
- Search and status filter.
- Create project modal with every brief field and both switches.
- Project cards with status, badges, article/finalized counts, token totals, execution counts, and
  update time.
- Delete confirmation.
- Empty state with guidance.

### Project workspace

Header:

- back link
- project status badge
- content type badge
- safety badge
- article count and finalized count
- topic title
- stack / audience / last updated summary
- searchable article selector with finalized checkmarks
- links to model settings and article management

Tabs:

| Tab | Capabilities |
| --- | --- |
| Articles | Add, select, delete articles; statuses, prompts, word counts, finalized counts |
| Series overview | Edit project brief, SEO flag, draft export flag; pipeline stats; server-side safety notice |
| Prompt | Templates, generate/refine/save/approve/restore, version history, conflict analysis, SSE streaming |
| Research | Add/delete sources, select sources, synthesize brief, view stored brief |
| Article | Preview-first workspace, Markdown editor, outline, versions, generation, metadata, section regeneration, finalize, export |
| Review | Run review, focus areas, SSE stream, full score display, strengths/missing/recommendations, findings triage, apply, AI rewrite, history |
| Usage | Three-scope tokens, breakdowns, executions |
| Safety | Export readiness, manual check, policy, events |
| Export | Gate status, draft-export switch, download |

### Article UX specifics

- Preview is the default tab.
- Markdown editor is one click away.
- Generation streams into the editor with stage messages.
- SSE `reset` events trim discarded text.
- Dirty-state warning explains that saving invalidates prior reviews.
- Version cards show source, current marker, word count, timestamp, note, and preview.
- Version preview opens in a modal with restore.
- Metadata card shows title, description, slug, and keywords.
- Section regeneration modal requires a selected section and confirms replacement.
- Finalize and Export buttons are available in the article header.

### Review UX specifics

- Multi-select focus areas.
- Reviewer instructions.
- Streaming review output panel.
- Current-version vs. older-version badge.
- Nine standard score bars plus any extra categories.
- Strengths, missing topics, recommendations.
- Finding cards with severity/status/section/excerpt.
- Accept / Reject / Save edited correction actions.
- Select all / Clear selection.
- “Apply selected findings” deterministic path.
- “Rewrite article from accepted findings” AI path with optional recommendations checkbox and
  additional instructions.
- Review history sidebar.

### Feedback and states

- Mantine notifications for success and error.
- Shared error notifier extracts API messages.
- Status badges for project, article, review, execution, finding severity/status.
- Loading loaders and empty states throughout.
- Responsive layouts using Mantine grid and tables with scroll containers.

---

## 15. Backend architecture and API

### Architecture

- Modular monolith.
- FastAPI application with router modules.
- SQLAlchemy 2.0 ORM models with portable types.
- SQLite for local MVP use.
- Alembic migrations; automatic additive schema upgrades for local databases.
- Pydantic request/response schemas.
- Direct HTTPX provider adapters.
- SSE for streaming model output and execution status.
- Fernet-based credential encryption.
- Centralized `AIOrchestrator` for all model calls.

### Application wiring

- FastAPI app version `1.2.0`.
- OpenAPI docs at `/api/docs`.
- OpenAPI JSON at `/api/openapi.json`.
- CORS origins configurable, defaulting to local Vite origins.
- Request ID middleware reads or generates `X-Request-ID` and returns it.
- Health endpoint at `/api/health` (and `/health`): database probe, app name/version, safety policy
  enabled, and decision list.
- Startup (`AUTO_CREATE_DB=true`):
  - creates missing tables
  - runs additive schema upgrades
  - seeds providers, the built-in template, and safety eval cases
- Structured exception handlers for:
  - safety violations → HTTP 422 with decision/categories/policy/event details
  - service errors → mapped status codes and JSON error codes
  - provider configuration errors → HTTP 409
  - provider errors → HTTP 502 with retryable flag
  - duplicate idempotency key → HTTP 409
  - database integrity errors → HTTP 409
  - request validation errors → HTTP 422 with details

### API surface

#### Projects

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/api/projects` | Create project |
| GET | `/api/projects` | List/search/filter projects |
| GET | `/api/projects/{id}` | Project summary with articles and counts |
| PUT | `/api/projects/{id}` | Update brief/settings |
| DELETE | `/api/projects/{id}` | Delete project and children |
| GET | `/api/projects/{id}/usage` | Project usage summary |
| GET | `/api/projects/{id}/article-usage` | Latest article usage in project |

#### Articles

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/api/articles/outline` | Generate outline |
| POST | `/api/articles/generate` | Generate full article synchronously |
| POST | `/api/articles/generate/stream` | Generate full article over SSE |
| GET | `/api/articles/by-project/{project_id}` | Latest article for project |
| GET | `/api/articles/by-project/{project_id}/all` | List articles in project |
| POST | `/api/articles/by-project/{project_id}` | Add article to project |
| DELETE | `/api/articles/{article_id}` | Delete article |
| GET | `/api/articles/{article_id}` | Get article with sections/metrics |
| PUT | `/api/articles/{article_id}` | Edit content/title/outline and create version |
| POST | `/api/articles/{article_id}/regenerate` | Regenerate one section |
| GET | `/api/articles/{article_id}/versions` | List versions |
| GET | `/api/articles/{article_id}/versions/{version_id}` | Get full version |
| POST | `/api/articles/{article_id}/restore` | Restore version |
| POST | `/api/articles/{article_id}/finalize` | Finalize article |
| GET | `/api/articles/{article_id}/usage` | Article usage summary |
| POST | `/api/articles/{article_id}/metadata` | Generate SEO metadata |

#### Prompts

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/prompts/templates` | List prompt templates |
| POST | `/api/prompts/generate` | Generate prompt |
| POST | `/api/prompts/generate/stream` | Generate prompt over SSE |
| POST | `/api/prompts/refine` | Refine prompt |
| POST | `/api/prompts/refine/stream` | Refine prompt over SSE |
| POST | `/api/prompts/save` | Save manual prompt version |
| GET | `/api/prompts/{project_id}/versions` | List project prompt versions |
| GET | `/api/prompts/by-article/{article_id}/versions` | List article prompt versions |
| GET | `/api/prompts/by-article/{article_id}/versions/{version_id}` | Get article prompt version |
| POST | `/api/prompts/by-article/{article_id}/versions/{version_id}/restore` | Restore prompt version |
| POST | `/api/prompts/by-article/{article_id}/approve` | Approve article prompt |
| GET | `/api/prompts/by-article/{article_id}/compare` | Compare two article prompt versions |
| GET | `/api/prompts/{project_id}/versions/{version_id}` | Get project prompt version |
| POST | `/api/prompts/{project_id}/versions/{version_id}/restore` | Restore project prompt version |
| POST | `/api/prompts/{project_id}/approve` | Approve project prompt |
| GET | `/api/prompts/{project_id}/compare` | Compare two project prompt versions |

#### Research

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/projects/{project_id}/research-sources` | List sources |
| POST | `/api/projects/{project_id}/research-sources` | Add source |
| DELETE | `/api/projects/{project_id}/research-sources/{source_id}` | Delete source |
| POST | `/api/projects/{project_id}/research/synthesize` | Synthesize research brief |

#### Reviews

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/api/reviews/generate` | Generate review |
| POST | `/api/reviews/generate/stream` | Generate review over SSE |
| GET | `/api/reviews/{review_id}` | Get review and findings |
| GET | `/api/articles/{article_id}/reviews` | List reviews for article |
| GET | `/api/projects/{project_id}/reviews` | List reviews for project |
| PATCH | `/api/reviews/{review_id}/findings/{finding_id}` | Accept/reject/edit finding |
| POST | `/api/reviews/{review_id}/apply` | Deterministically apply findings |
| POST | `/api/reviews/{review_id}/rewrite` | AI rewrite from accepted findings |

#### Safety

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/api/safety/check` | Manual policy check |
| GET | `/api/safety/policy` | Policy version, decisions, stages, notes |
| GET | `/api/safety/evaluations` | List eval runs |
| POST | `/api/safety/evaluations/run` | Run curated evaluations |
| GET | `/api/safety/evaluations/{run_id}` | Get eval run and results |
| GET | `/api/safety/cases` | List curated cases |
| GET | `/api/projects/{project_id}/safety-events` | Recent safety events |
| GET | `/api/projects/{project_id}/safety-status` | Export readiness and reasons |

#### Providers and models

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/providers` | List providers |
| POST | `/api/providers` | Create provider |
| POST | `/api/providers/test` | Test connection |
| PUT | `/api/providers/{provider_id}` | Update provider |
| DELETE | `/api/providers/{provider_id}` | Delete unused provider |
| GET | `/api/models` | List models, optionally by provider |
| POST | `/api/models/discover` | Discover models |
| GET | `/api/settings/task-models` | List task assignments |
| PUT | `/api/settings/task-models` | Batch upsert task assignments |
| POST | `/api/settings/task-models` | Upsert one task assignment |
| DELETE | `/api/settings/task-models/{task_type}` | Remove task assignment |
| GET | `/api/settings/provider-defaults` | Default URLs and capabilities |

#### Usage, executions, exports, health

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/usage/summary` | Global/article/project usage with date range |
| GET | `/api/executions` | List executions with filters |
| GET | `/api/executions/{id}` | Execution detail with usage |
| GET | `/api/executions/{id}/events` | SSE execution status stream |
| GET | `/api/exports/{article_id}?format=md` | Download Markdown export |
| GET | `/api/health` | Health and policy status |

### SSE endpoints

- `/api/prompts/generate/stream`
- `/api/prompts/refine/stream`
- `/api/articles/generate/stream`
- `/api/reviews/generate/stream`
- `/api/executions/{id}/events`

All model-output SSE endpoints use the same orchestrator, execution records, usage capture, and
moderated release buffer.

---

## 16. Data integrity invariants

- Prompt versions are immutable. Editing, refining, restoring, and generating create new rows.
- Article versions are immutable. Manual edits, section regeneration, finding application, review
  rewrite, and restore create new rows.
- Version numbers are unique per article.
- Article `current_version_id` points at the active version.
- Reviews point at the exact `article_version_id` they reviewed.
- Findings cannot be applied to a newer version than the review.
- Rejected findings cannot be applied or used in a rewrite.
- Finalization requires saved content, a current version, an approved prompt, and passing safety.
- Export re-checks safety against the stored content instead of trusting old status.
- Safety decisions are persisted for every checked stage.
- All model calls create execution records and usage rows.
- A duplicate idempotency key is rejected before a second execution is created.
- Provider keys are encrypted at rest and never returned by the API.
- Deleting a project cascades through its dependent data.
- New articles in a finalized series reopen the project for editing.

---

## 17. Configuration, defaults, and limits

### Environment settings

| Setting | Default |
| --- | --- |
| `APP_NAME` | `AI Editorial Workspace` |
| `ENVIRONMENT` | `development` |
| `API_PREFIX` | `/api` |
| `DATABASE_URL` | `sqlite:///backend/data/editorial.db` |
| `SECRET_KEY` | unset; generated Fernet key file is used |
| `SECRETS_DIR` | `backend/.secrets` |
| `CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` |
| `ESTIMATE_MISSING_TOKENS` | `false` |
| `LOG_LEVEL` | `INFO` |
| `AUTO_CREATE_DB` | `true` |

### Seeded data

- Five providers: Ollama (Local), OpenRouter, Anthropic Claude, OpenAI, Google Gemini.
- One built-in prompt template: `Default technical article prompt`.
- Curated safety eval cases.

### Generation limits

- Article continuations: 4 after the initial request.
- Continuation context tail: 6,000 characters.
- Empty-output retry token floor: 8,192.
- Empty-output retry token cap: 32,000.
- Review retry token floor: 12,000.
- Review retry token cap: 16,000.
- Review attempts: 2.
- Metadata article excerpt cap: 24,000 characters.
- Stream release window: 320 characters.
- Stream release batch: 160 characters.
- Article reading speed: ~220 words per minute.

### Default frontmatter values

- Author: `Editorial Team`.
- Default tags: `article`, `guide`, `tutorial`, `best practices`, `engineering`.
- `og:type`: `article`.

### Verification commands

```powershell
# Backend tests
$env:PYTHONPATH='backend'
.\.venv\Scripts\python -m pytest backend\tests -q

# Lint
.\.venv\Scripts\python -m ruff check backend/app backend/tests

# Frontend type-check + production build
cd frontend
npm run build
```

---

## 18. Current scope notes

These are deliberate boundaries of the current implementation:

- **Markdown export only.** The export endpoint accepts `format=md` or `format=markdown`; other
  formats are rejected.
- **SQLite is intentional for the MVP.** The schema uses portable types and Alembic batch
  migrations so a server database can be adopted later.
- **Research summary is stored, not automatically injected** into article-writing prompts. Writing
  prompts always receive the shared project/series brief and article brief.
- **`local_compute_cost_per_1k_tokens` is stored as a project setting** but is not currently used by
  the pricing calculator. Ollama is priced as zero provider charge.
- **`writing_preferences` is stored** as project JSON; `metadata_preferences.author` is the
  preference actively consumed by frontmatter generation.
- **No authentication or multi-user isolation layer** is present in this local single-user MVP.
- **Provider network calls are not exercised by the test suite.** Tests use a deterministic fake
  provider through the same orchestrator path.
- **Review scores are editorial estimates**, not proof of technical correctness.
- **Safety evaluation metrics are regression signals**, not a guarantee of complete detection.
- **The optional model safety classifier is conservative** and should be evaluated before enabling
  in production.
- **Word count and reading time are approximations** based on word-boundary tokenization and a fixed
  reading speed.

---

## Summary

The application covers the full editorial lifecycle for a multi-article series:

- series-level brief and project management
- per-article prompt generation, refinement, approval, versioning, and comparison
- research sourcing and synthesis
- automatic outline creation, long-form article generation with continuation and recovery
- SEO metadata and enforced YAML frontmatter
- preview-first Markdown editing, section regeneration, immutable versions, and restore
- independent review with structured findings, deterministic application, and AI rewrite
- mandatory server-side safety at every stage, including streamed output and export
- three-level token/cost accounting with provider/model/task breakdowns
- independent per-task model routing across five provider kinds
- a complete React workspace for projects, prompts, articles, reviews, safety, usage, and providers
