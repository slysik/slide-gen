# Databricks Senior SA Panel Presentation — Slide Outline

## Context

- Interview: Build, Demo, Pitch panel interview
- Format: 60-minute mock customer call with CIO, CDO, VP Engineering personas
- Scoring: 75% story / 25% build
- Slides: 5 primary + 1 backup appendix
- Style: Sketch-note / hand-drawn (Excalidraw), pastel Databricks palette
- Delivery: Export Excalidraw as PNG → drop into Google Slides

---

## Slide 1 — Discovery + Assumptions

**Title:** "What We Heard From Your Team"

**Left column — Persona Playback:**
- CIO — Fragmented platforms, slow insights, rising costs
- CDO — Governance gaps, inconsistent definitions, shadow data
- VP Eng — Fragile pipelines, tool sprawl, hiring and retention risk

**Left column — Working Assumptions (below personas):**
- Batch data latency around 24 hours
- Most reports still built in Excel (provocative — red text)
- AI/ML is ad-hoc experiments, not in production (provocative — red text)
- Close with: "Tell me where these are wrong"

**Right column — Success Metrics:**
- Time-to-insight: batch to near real-time
- Consolidate tools onto one platform
- Retire manual recurring reports
- AI models on governed, trusted data

**Right column — Today vs Future (bottom right):**
- Today box (pink): Silos + Manual
- Arrow with "Databricks" label
- Future box (green): Unified Lakehouse

**Talk track:** "Let me play back what we heard — from a CIO lens you're dealing with... from data leadership... from engineering... Does this reflect where you're feeling the most pain?"

---

## Slide 2 — Current State Pain

**Title:** "Where Things Break Today"

**Top row — four disconnected silos (left to right):**
- Legacy Warehouse
- Spreadsheet Reports
- Ad-Hoc Notebooks
- Shadow Data Stores

**Middle — chaos zone (all silos flow down into):**
- "No Single Source of Truth — Inconsistent KPIs"

**Bottom — business impact statements:**
- Decisions delayed by stale or conflicting data
- Engineering time wasted on manual pipelines
- AI initiatives blocked — no governed foundation

**Talk track:** "This is the picture we see across organizations like yours — disconnected systems feeding into chaos. The cost isn't just technical, it's business velocity."

---

## Slide 3 — Proposed Architecture (Databricks Platform)

**Title area (left side):** "databricks — Data + AI Platform"

**Main box — layered architecture, top to bottom:**

| Layer | Content | Fill Color |
|-------|---------|------------|
| Services | SQL Warehouse — AI/BI — Mosaic AI | White |
| Governance | Unity Catalog (Schema, Catalog, Permissions) | White |
| Lakehouse | Bronze (Raw) → Silver (Clean) → Gold (Business) | Light blue |
| Compute | Serverless Compute | White |
| Storage | Cloud Object Storage | Light blue-white |

**Talk track:** "This is the foundation — your engineering teams move fast, your data leaders trust the numbers, and your business leaders use AI safely."

---

## Slide 4 — Demo Framing / Scenes

**Title:** "Three Scenes, Three Seats at the Table"

**Three stacked horizontal bands, top to bottom:**

| Persona | Color | Headline | Description | Demo |
|---------|-------|----------|-------------|------|
| VP Engineering | Green | Build Once, Use Everywhere | Reusable pipelines from raw to business-ready | Bronze to Silver to Gold with quality checks |
| CDO | Purple | Governed, Consistent KPIs | Define metrics once, everyone sees same truth | Gold tables with governed views and dashboards |
| CIO | Blue | AI Grounded in Trusted Data | Safe AI answering from governed lakehouse | Natural-language assistant on governed KPIs |

**Talk track:** "I'll walk through three short scenes, each from one of your seats at the table."

---

## Slide 5 — 30/60/90 + Ask

**Title:** "Proving Value Fast"

**Three side-by-side columns (left to right, arrows between):**

| 30 Days — Prove It (green) | 60 Days — Expand (yellow) | 90 Days — Scale (blue) |
|---------------------------|--------------------------|----------------------|
| One domain in medallion | Additional data sources | More personas, more AI scenarios |
| Critical KPIs in dashboards | Hardened governance model | Self-service data products |
| Single AI assistant use case | CI/CD for key pipelines | Legacy decommissioning plan |

**Bottom — The Ask (orange box):**
- "Two-week design workshop with data and engineering leads"
- Validate assumptions against real schemas and SLAs
- Co-design first data products and AI use cases
- Define success metrics and governance model

**Talk track:** "Here's how we prove value fast — and my ask is modest: a two-week design workshop to validate these assumptions with your real data."

---

## Slide 6 — Technical Appendix (Backup)

**Title:** "Under the Hood"

*Only shown if VP Eng asks for depth.*

**Top row — pipeline flow (left to right):**
- Ingestion (Auto Loader, Streaming) → Medallion Architecture (Bronze to Silver to Gold via DLT Pipelines) → Serving (Dashboards, AI Endpoints)

**Governance bar (full width):**
- Unity Catalog — Lineage, Access Control, Data Quality

**Three detail boxes (side by side):**
- Compute: Serverless SQL, Jobs Clusters, Interactive Notebooks
- CI/CD + DevOps: Repos, Asset Bundles, GitHub Actions
- AI + ML: Feature Store, Model Serving, Vector Search, Agents

**Bottom bar:**
- Cloud Object Storage — Delta Lake (Open Format, ACID)

---

## Design Constraints (Eval Criteria)

These four constraints form the automated eval suite:

**C1 — Legibility:** All text fontSize 30 or larger. No exceptions.

**C2 — Pastel Palette:** Only approved pastel fills. Only three text colors: #1e1e1e (dark), #e03e2d (Databricks red), #757575 (muted). No bright/saturated fills.

**C3 — Linear Flow:** Each slide reads either left-to-right OR top-to-bottom. No mixed directions, no diagonal arrows.

**C4 — No Numbers/Ordinals:** No slide numbers, no numbered lists, no ordinal markers. Use spatial position for sequence. Only exception: "30/60/90" as a concept name.

---

## Approved Color Palette

**Fills (pastel only):**
- Pinks: #fef2f0, #ffc9c9
- Blues: #a5d8ff, #e8f4fc, #f0f6ff
- Greens: #b2f2bb, #d0e8d0
- Purples: #d0bfff
- Yellows: #fff3bf, #fef9c3
- Teals: #c3fae8
- Oranges: #ffd8a8, #f0c8a0
- Neutrals: #ffffff, #d8d8d8, #e0e0e0
- Medallion: Bronze #f0c8a0, Silver #d8d8d8, Gold #fef9c3

**Strokes (muted):**
#e8c4bc, #d4a0a0, #7fb8e0, #b8d4e8, #88c890, #a89ed0, #d4c080, #c89060, #c8a830, #a0a0a0, #88c8b0, #e03e2d, #1e1e1e

**Text (strict whitelist):**
- #1e1e1e — primary dark
- #e03e2d — Databricks red accent
- #757575 — secondary muted
