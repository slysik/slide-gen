#!/usr/bin/env python3
"""
Slide Autoresearch — Self-improving prompt optimization for Databricks SA interview slides.

Karpathy autoresearch pattern — all Gemini, no Anthropic API key needed:
1. Generate 6 slides (5 primary + 1 backup) with current prompt (Gemini image gen)
2. Evaluate each against 4 criteria via Gemini vision → score out of 24
3. Compare against best score — keep winner
4. Mutate the winner prompt for next cycle (Gemini text)
5. Repeat every 2 minutes

Usage:
    python3 autoresearch.py              # Continuous loop
    python3 autoresearch.py --once        # Single cycle
    python3 autoresearch.py --cycles 5    # Run N cycles
    python3 autoresearch.py --reset --once # Reset state + single cycle
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import sys
import time
import traceback
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

# ─── Config ───────────────────────────────────────────────────────────────────

GEMINI_KEY = os.getenv("NANO_BANANA_API_KEY") or os.getenv("GEMINI_API_KEY")

GEN_MODEL = "gemini-2.5-flash-image"       # Image generation
EVAL_MODEL = "claude-sonnet-4-6"           # Vision eval via claude CLI (Max sub)
MUTATE_MODEL = "claude-sonnet-4-6"         # Prompt mutation via claude CLI (Max sub)
CLAUDE_CLI_MODEL = os.getenv("CLAUDE_CLI_MODEL", "sonnet")  # sonnet or opus

# Full path to claude CLI (subprocess can't resolve PATH the same way)
import shutil as _shutil
CLAUDE_BIN = _shutil.which("claude") or "/Users/slysik/.local/bin/claude"

BASE_DIR = Path(__file__).resolve().parent / "data"
PROMPT_FILE = BASE_DIR / "prompt.txt"
FAILURES_MEMORY_FILE = BASE_DIR / "failures_memory.json"
BEST_PROMPT_FILE = BASE_DIR / "best_prompt.txt"
STATE_FILE = BASE_DIR / "state.json"
RESULTS_FILE = BASE_DIR / "results.jsonl"
SLIDES_DIR = BASE_DIR / "slides"
SPELLING_GUARD_FILE = BASE_DIR / "spelling_guard.txt"  # User-editable: one word/phrase per line

BATCH_SIZE = 7  # 5 primary + 2 backup/deep-dive
CYCLE_SECONDS = 120
MAX_GEN_WORKERS = 3
MAX_EVAL_WORKERS = 1  # Sequential — claude CLI conflicts when concurrent
MAX_SCORE = BATCH_SIZE * 4  # 24

# ─── Slide Definitions (from slide-outline.md) ──────────────────────────────

SLIDES = [
    {
        "id": "slide_1_assumptions",
        "title": "Assumptions",
        "description": (
            "Assumptions slide in rich hand-drawn sketchnote illustration style — "
            "bold marker fonts with natural imperfections, hand-drawn pictogram icons for every concept, "
            "dashed rough-edged borders on boxes, light pastel watercolor fills. NOT a wireframe. "
            "TITLE BAR at the very top of the slide, full width: bold large marker text 'Assumptions' left-aligned. "
            "LAYOUT below the title: two columns side by side at the top, one full-width box below. "
            "LEFT COLUMN (light blue fill, dashed border): "
            "Header 'Our Read' in bold marker font with a hand-drawn magnifying glass icon. "
            "EXACTLY FOUR bullet points, each on its own line with a small hand-drawn icon, NO wrapping: "
            "lightning bolt icon — 'Business wants faster answers', "
            "scatter/nodes icon — 'Data is siloed across teams', "
            "gear icon — 'Engineering carries too much load', "
            "brain icon — 'AI trust lags behind AI interest'. "
            "RIGHT COLUMN (light green fill, dashed border): "
            "Header 'Why It Matters' in bold marker font with a hand-drawn warning/flag icon. "
            "EXACTLY FOUR bullet points, each on its own line with a small hand-drawn icon, NO wrapping, NO duplicates: "
            "clock icon — 'Slow insight slows decisions', "
            "broken-chain icon — 'Manual work lowers trust', "
            "tools icon — 'More tools add cost and risk', "
            "lock+brain icon — 'AI needs trusted data'. "
            "BOTTOM FULL-WIDTH BOX (Databricks brand light pink fill, dashed border, hand-drawn star/lightbulb icon): "
            "Header 'What Good Looks Like' in bold marker with a Databricks red underline. "
            "Body text: 'A simpler platform for data, analytics, and AI with faster insight, stronger governance, and less tool sprawl'. "
            "Layout: two equal columns top, full-width callout box bottom."
        ),
    },
    {
        "id": "slide_2_pain",
        "title": "Where Things Break Today",
        "description": (
            "Current State Pain slide in rich hand-drawn sketchnote illustration style — "
            "bold marker fonts with natural imperfections, hand-drawn pictogram icons for every concept, "
            "dashed rough-edged borders, light pastel watercolor fills. NOT a wireframe. "
            "Subtitle text directly below the title in smaller marker font: 'Common friction across the current state'. "
            "LAYOUT: three equal columns side by side (swim lanes), then one full-width box below. "
            "NO hub-and-spoke. NO circular layout. Strict left-to-right columns then bottom box. "
            "LANE 1 (light yellow fill, dashed border): "
            "Header 'Business Teams' in bold marker with a hand-drawn people/group icon. "
            "THREE bullet points with hand-drawn icons: "
            "hourglass icon — 'Waiting too long for answers', "
            "split-arrow icon — 'Different teams see different numbers', "
            "paper/pencil icon — 'Manual reporting fills the gap'. "
            "LANE 2 (light orange fill, dashed border): "
            "Header 'Data Teams' in bold marker with a hand-drawn database/table icon. "
            "THREE bullet points with hand-drawn icons: "
            "bug/warning icon — 'Data quality issues found too late', "
            "scales/balance icon — 'Definitions and policies vary by domain', "
            "shuffle icon — 'Too much time fixing data gaps'. "
            "LANE 3 (light blue fill, dashed border): "
            "Header 'Engineering' in bold marker with a hand-drawn gear/wrench icon. "
            "THREE bullet points with hand-drawn icons: "
            "broken-pipe icon — 'Pipelines are brittle and hard to maintain', "
            "stack/tools icon — 'Too many tools and handoffs across the stack', "
            "clock icon — 'New requests take too long to deliver'. "
            "BOTTOM FULL-WIDTH BOX (Databricks brand light pink fill, dashed border, hand-drawn chain-break icon): "
            "Header 'The Pattern' in bold marker with a Databricks red underline. "
            "Body text: 'Data silos create delays, rework, and low trust across business, data, and engineering'. "
            "Layout: three equal swim-lane columns top, full-width callout box bottom."
        ),
    },
    {
        "id": "slide_3_demo_architecture",
        "title": "Demo Architecture Components",
        "description": (
            "Platform architecture slide in rich hand-drawn sketchnote style. "
            "TITLE BAR at the very top of the slide, full width: bold large marker text 'Demo Architecture Components' left-aligned. "
            "PRODUCT NAME EXCEPTIONS — spell exactly: "
            "'SQL Warehouses', 'BI + AI Apps', 'Mosaic AI', 'Data Engineering and ML', "
            "'Unity Catalog', 'Bronze', 'Silver', 'Gold', 'Delta', 'Databricks', 'Unified Data + AI Platform'. "
            "OVERALL LAYOUT: two clear zones side by side. "
            "LEFT ZONE (narrow, ~25% width, Databricks brand light pink fill, dashed border) — hand-lettered title block, vertically centered: "
            "Line 1: red hand-drawn Databricks stacked-books logo icon. "
            "Line 2: 'Databricks' in bold marker font. "
            "Line 3: red down-arrow. "
            "Line 4: 'Unified Data + AI Platform' in large marker lettering. "
            "Line 5: smaller italic text — 'One foundation for data, governance, analytics, and AI'. "
            "All text horizontal, easy to read, NOT rotated. "
            "RIGHT ZONE (~75% width) — a single large dashed-border container with light orange background (#fff0e6). "
            "Inside: FOUR horizontal bands stacked top to bottom, same width, equal spacing. "
            "Each band has its label on the LEFT EDGE, content filling the rest. "
            "ROW 1 (light purple fill) — label 'Analytics & AI' on left with a hand-drawn chart icon. "
            "FOUR hand-drawn boxes side by side inside the row: "
            "'SQL Warehouses' with a database+gear icon, "
            "'BI + AI Apps' with a dashboard icon, "
            "'Mosaic AI' with a brain icon, "
            "'Data Engineering and ML' with a pipeline/flow icon. "
            "ROW 2 (light green fill) — label 'Unity Catalog' on left with a hand-drawn lock icon. "
            "Inside: wide box with TOP text 'Governed access to data and AI' in hand-lettered font. "
            "BOTTOM: FIVE hand-drawn icon+label pairs evenly spaced: "
            "shield icon 'Govern', magnifier icon 'Discover', lock icon 'Secure', share-arrow icon 'Share', clipboard icon 'Audit'. "
            "ROW 3 (light blue fill) — label 'Data Lakehouse' on left with a Delta triangle icon. "
            "Inside: FIVE labeled items left to right with hand-drawn icons and arrows between them: "
            "lightning+clock icon labeled 'Streaming and batch' → cylinder icon labeled 'Bronze' → cylinder icon labeled 'Silver' → cylinder icon labeled 'Gold' → Delta triangle icon labeled 'Trusted Delta tables'. "
            "CRITICAL: 'Silver' is S-i-l-v-e-r NOT Friver. 'Bronze' is B-r-o-n-z-e. 'Gold' is G-o-l-d. "
            "ROW 4 (light yellow fill) — label 'Compute' on left with a hand-drawn Spark/server icon. "
            "Inside text: 'Smart compute, on demand'. "
            "Do NOT add the word 'Layer' to any row label. "
            "Layout: left title block + right dashed container with four rows top to bottom."
        ),
    },
    {
        "id": "slide_4_demo_workflow",
        "title": "Demo Workflow",
        "description": (
            "Demo Framing slide in rich hand-drawn sketchnote illustration style — "
            "bold marker fonts with natural imperfections, hand-drawn pictogram icons for every persona and concept, "
            "dashed rough-edged borders, light pastel watercolor fills. NOT a wireframe. "
            "LAYOUT: three horizontal bands stacked top to bottom, each full width, each with a distinct pastel fill. "
            "BAND A (light green fill, dashed border): "
            "Left edge label: hand-drawn gear icon + bold text 'VP Eng'. "
            "Line 1: 'Reusable pipelines from raw to business-ready'. "
            "Line 2: flow diagram — cylinder icon 'Bronze' → cylinder icon 'Silver' → cylinder icon 'Gold' with hand-drawn arrows. "
            "Line 3: 'Build once, reuse across analytics and AI'. "
            "BAND B (light purple fill, dashed border): "
            "Left edge label: hand-drawn chart icon + bold text 'CDO'. "
            "Line 1: 'Governed, consistent metrics'. "
            "Line 2: flow diagram — table icon 'Gold data' → shield icon 'governed views' → dashboard icon 'trusted dashboards' with arrows. "
            "Line 3: 'Define once, so every team sees the same truth'. "
            "BAND C (light blue fill, dashed border): "
            "Left edge label: hand-drawn building icon + bold text 'CIO'. "
            "Line 1: 'AI grounded in trusted data'. "
            "Line 2: flow diagram — lock+database icon 'Governed data' → brain icon 'AI applications' with arrow. "
            "Line 3: 'Safe AI with answers from governed data'. "
            "Layout: three bands stacked top to bottom, equal height, full width."
        ),
    },
    {
        "id": "slide_5_roadmap",
        "title": "Proving Value, Then Scaling",
        "description": (
            "Roadmap + Ask slide in rich hand-drawn sketchnote illustration style — "
            "bold marker fonts with natural imperfections, hand-drawn pictogram icons for every concept, "
            "dashed rough-edged borders, light pastel watercolor fills. NOT a wireframe. "
            "TITLE BAR at the very top of the slide, full width: bold large marker text 'Proving Value, Then Scaling' left-aligned. "
            "LAYOUT below the title: three columns left to right with right-pointing hand-drawn arrows between them, "
            "plus one full-width box below. "
            "LEFT COLUMN (light green fill, dashed border, hand-drawn rocket icon at top): "
            "Header: 'Prove It' in large bold marker. "
            "THREE bullet points with hand-drawn icons: "
            "cylinder-stack icon — 'Bronze, Silver, Gold foundation', "
            "dashboard icon — 'Core metrics and live views', "
            "brain icon — 'One trusted AI use case'. "
            "Right-pointing hand-drawn arrow to middle column. "
            "MIDDLE COLUMN (light yellow fill, dashed border, hand-drawn expand/arrows icon at top): "
            "Header: 'Expand' in large bold marker. "
            "THREE bullet points with hand-drawn icons: "
            "plus icon — 'Add more data sources', "
            "shield icon — 'Governed access model', "
            "git-branch icon — 'Standardized CI/CD'. "
            "Right-pointing hand-drawn arrow to right column. "
            "RIGHT COLUMN (light blue fill, dashed border, hand-drawn globe/scale icon at top): "
            "Header: 'Scale' in large bold marker. "
            "THREE bullet points with hand-drawn icons: "
            "people icon — 'More teams, more AI', "
            "self-service icon — 'Self-service on trusted data', "
            "sunset/trash icon — 'Retire old tools'. "
            "BOTTOM FULL-WIDTH BOX (Databricks brand light pink fill, dashed border, hand-drawn handshake icon): "
            "Bold text: 'The Ask' with a Databricks red underline. "
            "Sub-text: 'Working session to validate priorities, architecture, and rollout plan'. "
            "Layout: three columns left to right, ask box below spanning full width."
        ),
    },
    {
        "id": "slide_6_solution_arch",
        "title": "Engineering View: Delivery Architecture",
        "description": (
            "VP Engineering technical deep-dive backup slide in rich hand-drawn sketchnote illustration style — "
            "bold marker fonts with natural imperfections, hand-drawn pictogram icons for every concept, "
            "dashed rough-edged borders, light pastel watercolor fills. NOT a wireframe. "
            "TITLE BAR at the very top of the slide, full width: bold large marker text 'Engineering View: Delivery Architecture' left-aligned. "
            "PRODUCT NAME EXCEPTIONS — spell exactly: 'Unity Catalog', 'Bronze', 'Silver', 'Gold', 'Delta Lake'. "
            "LAYOUT: four horizontal bands stacked top to bottom, each full width. "
            "ROW 1 (light blue fill, dashed border) — header label 'Pipeline Pattern' on left with a pipeline/flow icon. "
            "Left-to-right flow with hand-drawn arrows: "
            "lightning+clock icon box 'Batch and streaming intake' → "
            "cylinder icon box 'Bronze' → "
            "cylinder icon box 'Silver' → "
            "cylinder icon box 'Gold' → "
            "final box labeled 'Consumption' containing THREE stacked bullet lines: "
            "'Governed views', 'Dashboards', 'AI applications'. "
            "ROW 2 (light purple fill, dashed border) — header label 'Unity Catalog' on left with a lock icon. "
            "Inside: FOUR hand-drawn icon+label pairs evenly spaced: "
            "shield icon 'Govern', lock icon 'Secure', lineage-graph icon 'Data trail', share-arrow icon 'Share'. "
            "Below the icons, small italic text: 'Central governance across data and AI assets'. "
            "ROW 3 (light green fill, dashed border) — header label 'Execution Model' on left with a gear icon. "
            "THREE detail boxes side by side: "
            "'Compute' box with server+cloud icons — bullet list: 'SQL', 'Jobs', 'Notebooks', 'Serverless'. "
            "'CI/CD' box with git-branch+wrench icons — bullet list: 'Repos', 'Bundles', 'Git', 'Deployment'. "
            "'AI Applications' box with brain+search icons — bullet list: 'Models', 'Search', 'Agents'. "
            "ROW 4 (light orange fill, dashed border) — header label 'Delta Lake' on left with a Delta triangle icon. "
            "Inside text: 'Open format with reliable transactions'. "
            "Layout: four rows stacked top to bottom, left-to-right pipeline flow within Row 1."
        ),
    },
    {
        "id": "slide_7_unity_catalog",
        "title": "UNDER THE HOOD",
        "description": (
            "Unity Catalog deep-dive backup slide in rich hand-drawn sketchnote illustration style — "
            "bold marker fonts with natural imperfections, hand-drawn pictogram icons for every concept, "
            "dashed rough-edged borders, light pastel watercolor fills. NOT a wireframe. "
            "PRODUCT NAME EXCEPTIONS — spell exactly: 'Unity Catalog', 'CDO'. "
            "SUBTITLE below the title in smaller bold marker: 'Unity Catalog Deep Dive'. "
            "TOP BANNER (light purple fill, dashed border, full width): "
            "hand-drawn control-panel/shield icon + bold text: 'One control plane for data and AI'. "
            "LAYOUT below the banner: four equal columns side by side, then one full-width callout box at the bottom. "
            "COLUMN 1 (light blue fill, dashed border): "
            "Header 'Define Once' in bold marker with a hand-drawn pencil/definition icon. "
            "THREE bullet points: 'Shared definitions', 'Clear ownership', 'Common governance rules'. "
            "COLUMN 2 (light green fill, dashed border): "
            "Header 'Control Access' in bold marker with a hand-drawn lock/key icon. "
            "THREE bullet points: 'Fine-grained permissions', 'Policy-based security', 'Governed views by team'. "
            "COLUMN 3 (light yellow fill, dashed border): "
            "Header 'Data Trail' in bold marker with a hand-drawn lineage-graph icon (nodes + arrows). "
            "THREE bullet points: 'Source to Gold', 'Gold to dashboard', 'Gold to AI'. "
            "COLUMN 4 (light orange fill, dashed border): "
            "Header 'Share Safely' in bold marker with a hand-drawn share/upload-arrow icon. "
            "THREE bullet points: 'Cross-team sharing', 'No duplicate copies', 'Trusted reuse at scale'. "
            "BOTTOM FULL-WIDTH BOX (Databricks brand light pink fill, dashed border, hand-drawn trophy/star icon): "
            "Bold header 'CDO Value' with a Databricks red underline. "
            "Body text: 'Consistent metrics, stronger trust, and governed data ready for analytics and AI'. "
            "Layout: full-width top banner, four equal columns, full-width bottom callout."
        ),
    },
]

# ─── Eval Prompt ──────────────────────────────────────────────────────────────

EVAL_PROMPT = """You are evaluating a Databricks interview presentation slide image against 4 strict criteria. Examine the image carefully.

Criteria:
1. LEGIBLE_AND_GRAMMATICAL: ALL text in the slide is clearly readable — no garbled, overlapping, blurry, or cut-off text. All words are real English words spelled correctly. Sentences/phrases are grammatically correct. Font size appears large enough to present (≥30pt equivalent).

2. PASTEL_COLORS: The slide uses ONLY soft pastel colors for fills (light purple, light blue, light green, light pink, light yellow, light teal, light orange, white, light gray, or Databricks brand light pink #fdecea). No bright, saturated, neon, or dark-colored fills. White background counts as passing. Text should be dark (#1e1e1e), Databricks red (#e03e2d), or muted gray (#757575) only.

3. LINEAR_LAYOUT: The slide flows in ONE clear direction — either strictly left-to-right OR strictly top-to-bottom (or a grid that reads left-to-right then top-to-bottom). Not circular, radial, scattered, hub-and-spoke, or multi-directional. Columns reading left-to-right count as passing. Rows reading top-to-bottom count as passing.

4. NO_NUMBERS: The slide contains ZERO digits, step numbers, ordinals (1st, 2nd, 3rd), sequence indicators (Step 1, Phase 2), numbered lists, or any numerical characters. Only text labels allowed. Exception: the phrase "30/60/90" is allowed ONLY as a concept name, but individual numbers like "30", "60", "90" used as column headers still fail.

Rate each criterion as PASS (true) or FAIL (false). Be strict.

Respond in this exact JSON format ONLY — no markdown, no explanation, just the JSON:
{"legible_and_grammatical": true, "pastel_colors": true, "linear_layout": true, "no_numbers": true, "failures": []}

If any criterion fails, set it to false and add a brief description to the failures array."""

# ─── Mutation Prompt ──────────────────────────────────────────────────────────

MUTATION_TEMPLATE = """You are optimizing a text-to-image prompt for generating Databricks interview presentation slides. The prompt is sent to Gemini's image generation model along with per-slide content descriptions. Your goal: modify the STYLE/RULES portion of the prompt so generated slides consistently pass ALL 4 evaluation criteria.

CURRENT PROMPT (style + rules section):
---
{current_prompt}
---

LAST BATCH RESULTS ({score}/{max_score}):
- Legible & grammatical: {leg_rate}/{batch_size}
- Pastel colors: {col_rate}/{batch_size}
- Linear layout: {lin_rate}/{batch_size}
- No numbers/ordinals: {num_rate}/{batch_size}

LAST BATCH FAILURES:
{failures}

PERSISTENT FAILURES (recurring across {total_runs} runs — these NEVER go away without explicit fixing):
{recurring_failures}

BEST SCORE SO FAR: {best_score}/{max_score}

RULES FOR YOUR MODIFICATION:
- Keep the core hand-drawn/sketch-note whiteboard aesthetic
- PRIORITY: Address the PERSISTENT FAILURES first — these recur every single run
- For persistent spelling failures: add an explicit "DO NOT misspell" list with the correct spelling and the wrong version (e.g. "Write 'Catalog' NOT 'Catelog'")
- For persistent layout failures: add a per-slide layout override (e.g. "slide_2_pain MUST flow strictly top-to-bottom — NO hub-and-spoke")
- For any criterion below {threshold}/{batch_size}, add VERY explicit constraints
- Be specific and imperative — image models respond to direct commands
- Keep prompt under 600 words
- Return ONLY the new prompt text — no explanation, no markdown fences"""

FONT_PATH = "/System/Library/Fonts/SFNS.ttf"  # Clean system font for text overlay

FIX_PROMPT = """Examine this presentation slide carefully. Find ALL text that is misspelled, garbled, nonsensical, or incorrectly capitalized (e.g. "KPIS" should be "KPIs").

For each error, return its bounding box in pixels and the correct replacement text.

Return ONLY a JSON array — no explanation, no markdown fences. Each item:
{"found": "Catelog", "correct": "Catalog", "bbox": [x1, y1, x2, y2], "bg_color": "#ffffff"}

where bbox is [left, top, right, bottom] in pixels, and bg_color is the approximate background color of that text region (hex, e.g. "#fef2f0" for light pink, "#ffffff" for white).

Common errors to look for: Catelog→Catalog, Incosistent/Innosistent→Inconsistent, Pinelines/Pinpelines→Pipelines, Hardned→Hardened, KPIS→KPIs, Spreadsheat→Spreadsheet, Appexix→Appendix, Lineige/Linege→Lineage, Medallian→Medallion, Dashbsards→Dashboards, Endponts→Endpoints, Decomisnioning→Decommissioning, governned→governed.

If no errors found, return: []"""

# ─── Helpers ──────────────────────────────────────────────────────────────────


def load_failures_memory() -> dict:
    """Load accumulated failure counts across all runs."""
    if FAILURES_MEMORY_FILE.exists():
        return json.loads(FAILURES_MEMORY_FILE.read_text())
    return {"failure_counts": {}, "total_runs": 0}


def update_failures_memory(eval_results: list[dict], slide_ids: list[str]):
    """Append this run's failures to persistent memory."""
    memory = load_failures_memory()
    memory["total_runs"] += 1
    counts = memory["failure_counts"]
    for result, sid in zip(eval_results, slide_ids):
        for fail in result.get("failures", []):
            if fail == "eval_error":
                continue
            key = f"[{sid}] {fail}"
            counts[key] = counts.get(key, 0) + 1
    # Sort by frequency descending
    memory["failure_counts"] = dict(
        sorted(counts.items(), key=lambda x: x[1], reverse=True)
    )
    FAILURES_MEMORY_FILE.write_text(json.dumps(memory, indent=2))
    return memory


def top_recurring_failures(top_n: int = 15) -> tuple[str, int]:
    """Return formatted string of most persistent failures and total run count."""
    memory = load_failures_memory()
    counts = memory["failure_counts"]
    total = memory["total_runs"]
    if not counts:
        return "- None yet", total
    lines = []
    for fail, count in list(counts.items())[:top_n]:
        pct = int(count / max(total, 1) * 100)
        lines.append(f"  ({count}/{total} runs, {pct}%) {fail}")
    return "\n".join(lines), total


def load_state() -> dict:
    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text())
    return {"best_score": -1, "run_number": 0}


def save_state(state: dict):
    STATE_FILE.write_text(json.dumps(state, indent=2))


def load_prompt() -> str:
    return PROMPT_FILE.read_text().strip()


def save_prompt(prompt: str):
    PROMPT_FILE.write_text(prompt)


# ─── Post-processing: Spell-fix via Claude bbox + Pillow ────────────────────


def fix_slide_spelling(image_path: Path) -> Path:
    """Ask Claude to find misspelled text bboxes, paint over with Pillow, redraw correctly."""
    import subprocess
    from PIL import Image, ImageDraw, ImageFont

    b64 = base64.b64encode(image_path.read_bytes()).decode()
    msg = json.dumps({
        "type": "user",
        "message": {"role": "user", "content": [
            {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": b64}},
            {"type": "text", "text": FIX_PROMPT},
        ]},
    })
    clean_env = {k: v for k, v in os.environ.items() if k != "ANTHROPIC_API_KEY"}

    result = subprocess.run(
        [CLAUDE_BIN, "-p", "--verbose", "--model", "sonnet",  # Sonnet: faster for bbox detection
         "--input-format", "stream-json", "--output-format", "stream-json"],
        input=msg, capture_output=True, text=True, timeout=180,
        cwd="/tmp", env=clean_env,
    )

    fixes = []
    for line in result.stdout.strip().split("\n"):
        if not line.strip():
            continue
        try:
            obj = json.loads(line)
            if obj.get("type") == "result" and obj.get("subtype") == "success":
                text = obj["result"].strip()
                if text.startswith("```"):
                    text = text.split("```")[1]
                    if text.startswith("json"):
                        text = text[4:]
                    text = text.strip()
                fixes = json.loads(text)
                break
        except (json.JSONDecodeError, KeyError):
            continue

    if not fixes:
        return image_path  # Nothing to fix

    img = Image.open(image_path).convert("RGBA")
    draw = ImageDraw.Draw(img)

    try:
        # Scale font size relative to image height (~2.5% of height)
        font_size = max(20, int(img.height * 0.025))
        font = ImageFont.truetype(FONT_PATH, size=font_size)
    except Exception:
        font = ImageFont.load_default()

    fixed_count = 0
    for fix in fixes:
        try:
            x1, y1, x2, y2 = fix["bbox"]
            correct = fix["correct"]
            bg_hex = fix.get("bg_color", "#ffffff").lstrip("#")
            bg_rgb = tuple(int(bg_hex[i:i+2], 16) for i in (0, 2, 4)) + (255,)

            # Pad bbox slightly for full coverage
            pad = 4
            x1, y1, x2, y2 = x1 - pad, y1 - pad, x2 + pad, y2 + pad

            # Paint over misspelled text
            draw.rectangle([x1, y1, x2, y2], fill=bg_rgb)
            # Redraw correct text
            draw.text((x1 + pad, y1 + pad), correct, fill=(30, 30, 30, 255), font=font)
            fixed_count += 1
        except Exception:
            continue

    if fixed_count == 0:
        return image_path

    # Save as new file (keep original)
    fixed_path = image_path.parent / f"{image_path.stem}_fixed.png"
    img = img.convert("RGB")
    img.save(fixed_path)
    print(f"      Fixed {fixed_count} spelling error(s) → {fixed_path.name}")
    return fixed_path


# ─── Generation (Gemini Image Gen) ───────────────────────────────────────────


def generate_one(gemini_client, prompt: str, slide: dict, output_path: Path) -> bool:
    """Generate a single slide via Gemini image generation."""
    from google.genai import types

    # Hardcoded known-bad spellings
    base_guard_lines = [
        "  • 'Unity Catalog' (NOT 'Catelog', 'Catalogr', 'Unity_Catalog')",
        "  • 'Silver' (NOT 'Friver', 'Sliver')",
        "  • 'Workload' (NOT 'Worklolad', 'Workloload')",
        "  • 'Pipelines' (NOT 'Pinpelines', 'Piplines')",
        "  • 'Hardened' (NOT 'Hardned')",
        "  • 'Self-Serve Data' (do NOT duplicate — write it once only)",
        "  • No word may appear twice in a row (e.g. 'vector vector' is forbidden)",
    ]
    # Load user-editable spelling_guard.txt (one exact word/phrase per line)
    if SPELLING_GUARD_FILE.exists():
        for line in SPELLING_GUARD_FILE.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#"):
                base_guard_lines.append(f"  • '{line}' — spell this EXACTLY as written")
    SPELLING_GUARD = (
        "CRITICAL SPELLING — render these words EXACTLY as written, zero tolerance for typos:\n"
        + "\n".join(base_guard_lines) + "\n"
    )
    full_prompt = (
        f"{prompt}\n\n"
        f"FORMAT: 16:9 landscape orientation. Fill the FULL WIDTH of a wide horizontal canvas. "
        f"Content must span edge-to-edge horizontally. Do NOT leave large empty margins on the sides.\n\n"
        f"{SPELLING_GUARD}\n"
        f"--- SLIDE TO CREATE ---\n"
        f"Title: {slide['title']}\n"
        f"Content & Layout: {slide['description']}"
    )
    try:
        response = gemini_client.models.generate_content(
            model=GEN_MODEL,
            contents=full_prompt,
            config=types.GenerateContentConfig(
                response_modalities=["IMAGE", "TEXT"],
            ),
        )
        for part in response.candidates[0].content.parts:
            if part.inline_data:
                output_path.parent.mkdir(parents=True, exist_ok=True)
                output_path.write_bytes(part.inline_data.data)
                # Resize to 1920x1080 (Google Slides landscape) — pad with white if needed
                try:
                    from PIL import Image as PilImage
                    TARGET_W, TARGET_H = 1920, 1080
                    img = PilImage.open(output_path).convert("RGB")
                    img_w, img_h = img.size
                    # Scale to fit within 1920x1080 preserving aspect ratio
                    scale = min(TARGET_W / img_w, TARGET_H / img_h)
                    new_w = int(img_w * scale)
                    new_h = int(img_h * scale)
                    img = img.resize((new_w, new_h), PilImage.LANCZOS)
                    # Paste centered onto white 1920x1080 canvas
                    canvas = PilImage.new("RGB", (TARGET_W, TARGET_H), (255, 255, 255))
                    offset_x = (TARGET_W - new_w) // 2
                    offset_y = (TARGET_H - new_h) // 2
                    canvas.paste(img, (offset_x, offset_y))
                    canvas.save(output_path)
                except Exception as resize_err:
                    print(f"    [resize warning] {slide['id']}: {resize_err}")
                return True
        return False
    except Exception as e:
        print(f"    GEN ERROR ({slide['id']}): {e}")
        return False


# ─── Evaluation (Claude CLI — uses Max subscription) ─────────────────────────


def evaluate_one(gemini_client, image_path: Path) -> dict | None:
    """Evaluate a single slide against 4 criteria via Claude CLI vision."""
    import subprocess

    image_bytes = image_path.read_bytes()
    b64 = base64.b64encode(image_bytes).decode()
    suffix = image_path.suffix.lower()
    mime_map = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}
    mime_type = mime_map.get(suffix, "image/png")

    msg = json.dumps({
        "type": "user",
        "message": {
            "role": "user",
            "content": [
                {"type": "image", "source": {"type": "base64", "media_type": mime_type, "data": b64}},
                {"type": "text", "text": EVAL_PROMPT},
            ],
        },
    })

    try:
        # Strip ANTHROPIC_API_KEY so claude CLI uses Max subscription, not .env key
        clean_env = {k: v for k, v in os.environ.items() if k != "ANTHROPIC_API_KEY"}
        result = subprocess.run(
            [
                CLAUDE_BIN, "-p", "--verbose",
                "--model", CLAUDE_CLI_MODEL,
                "--input-format", "stream-json",
                "--output-format", "stream-json",
            ],
            input=msg,
            capture_output=True,
            text=True,
            timeout=180,
            cwd="/tmp",  # Avoid loading project CLAUDE.md/tools
            env=clean_env,
        )
        # Extract result from stream-json output
        for line in result.stdout.strip().split("\n"):
            if not line.strip():
                continue
            try:
                obj = json.loads(line)
                if obj.get("type") == "result" and obj.get("subtype") == "success":
                    text = obj["result"].strip()
                    # Clean markdown fences if present
                    if "```" in text:
                        text = text.split("```")[1]
                        if text.startswith("json"):
                            text = text[4:]
                        text = text.strip()
                    return json.loads(text)
            except (json.JSONDecodeError, KeyError):
                continue
        print(f"    EVAL ERROR: no result found. stderr={result.stderr[:200]}")
        return None
    except Exception as e:
        print(f"    EVAL ERROR: {e}")
        return None


# ─── Mutation (Claude CLI — uses Max subscription) ───────────────────────────


def mutate_prompt(
    gemini_client,
    current_prompt: str,
    eval_results: list[dict],
    slide_ids: list[str],
    best_score: int,
    recurring_failures: str = "- None yet",
    total_runs: int = 0,
) -> str:
    """Use Claude CLI to improve the prompt based on failure analysis."""
    import subprocess

    n = len(eval_results)
    leg = sum(1 for r in eval_results if r.get("legible_and_grammatical"))
    col = sum(1 for r in eval_results if r.get("pastel_colors"))
    lin = sum(1 for r in eval_results if r.get("linear_layout"))
    num = sum(1 for r in eval_results if r.get("no_numbers"))

    failure_lines = []
    for result, sid in zip(eval_results, slide_ids):
        fails = result.get("failures", [])
        if fails:
            failure_lines.append(f"  {sid}: {'; '.join(fails)}")
    failures_text = "\n".join(failure_lines) if failure_lines else "- None"

    threshold = max(1, n - 2)

    prompt_text = MUTATION_TEMPLATE.format(
        current_prompt=current_prompt,
        score=leg + col + lin + num,
        max_score=MAX_SCORE,
        leg_rate=leg,
        col_rate=col,
        lin_rate=lin,
        num_rate=num,
        best_score=best_score,
        failures=failures_text,
        batch_size=n,
        threshold=threshold,
        recurring_failures=recurring_failures,
        total_runs=total_runs,
    )

    clean_env = {k: v for k, v in os.environ.items() if k != "ANTHROPIC_API_KEY"}
    result = subprocess.run(
        [CLAUDE_BIN, "-p", "--model", CLAUDE_CLI_MODEL, prompt_text],
        capture_output=True,
        text=True,
        timeout=180,
        cwd="/tmp",  # Avoid loading project CLAUDE.md/tools
        env=clean_env,
    )
    if result.returncode != 0 or not result.stdout.strip():
        print(f"    MUTATE ERROR: {result.stderr[:200]}")
        return current_prompt  # Keep current prompt on failure
    return result.stdout.strip()


# ─── Excalidraw Backup Generation ────────────────────────────────────────────

EXCALIDRAW_PROMPT = """Convert this presentation slide description into a valid Excalidraw JSON file.

Rules:
- Output ONLY raw JSON — no markdown fences, no explanation
- Use hand-drawn style: roughness=1, strokeStyle="solid"
- Canvas size: 1280x720 (set elements to fit this viewport)
- Use pastel fills matching the description (light green=#d1fae5, light blue=#dbeafe, light purple=#ede9fe, light yellow=#fef9c3, light orange=#ffedd5, light pink=#fce7f3, white=#ffffff, Databricks brand light pink=#fdecea)
- Text elements: fontFamily=1 (hand-drawn), fontSize=20 for body, 28 for headers, 36 for titles
- Every piece of text from the slide content must appear as a separate "text" element
- Boxes/sections as "rectangle" elements with appropriate fill
- Arrows as "arrow" elements between boxes
- Group related elements with matching groupIds
- Dark text color: #1e1e1e. Databricks red: #e03e2d for accents

Output this exact JSON structure:
{{
  "type": "excalidraw",
  "version": 2,
  "source": "autoresearch",
  "elements": [ ...array of element objects... ],
  "appState": {{ "viewBackgroundColor": "#ffffff" }},
  "files": {{}}
}}

Each element must have: id (unique string), type, x, y, width, height, strokeColor, backgroundColor, fillStyle, strokeWidth, roughness, opacity, groupIds, seed, version.
Text elements also need: text, fontSize, fontFamily, textAlign, verticalAlign.
Arrow elements also need: points (array of [x,y]), startArrowhead, endArrowhead.

SLIDE TO CONVERT:
Title: {title}
Description: {description}"""


def generate_excalidraw(slide: dict, png_path: Path) -> None:
    """Generate an Excalidraw backup file alongside the PNG. Runs in background thread."""
    import subprocess, threading

    excalidraw_path = png_path.with_suffix(".excalidraw")
    prompt_text = EXCALIDRAW_PROMPT.format(
        title=slide["title"],
        description=slide["description"],
    )
    msg = json.dumps({
        "type": "user",
        "message": {"role": "user", "content": [{"type": "text", "text": prompt_text}]},
    })
    clean_env = {k: v for k, v in os.environ.items() if k != "ANTHROPIC_API_KEY"}
    try:
        result = subprocess.run(
            [CLAUDE_BIN, "-p", "--verbose", "--model", "sonnet",
             "--input-format", "stream-json", "--output-format", "stream-json"],
            input=msg, capture_output=True, text=True, timeout=180,
            cwd="/tmp", env=clean_env,
        )
        for line in result.stdout.strip().split("\n"):
            if not line.strip():
                continue
            try:
                obj = json.loads(line)
                if obj.get("type") == "result" and obj.get("subtype") == "success":
                    text = obj["result"].strip()
                    if "```" in text:
                        text = text.split("```")[1]
                        if text.startswith("json"):
                            text = text[4:]
                        text = text.strip()
                    # Validate it's real JSON before saving
                    json.loads(text)
                    excalidraw_path.write_text(text)
                    print(f"      [excalidraw] saved: {excalidraw_path.name}")
                    return
            except (json.JSONDecodeError, KeyError):
                continue
        print(f"      [excalidraw] FAILED: {slide['id']} — no valid JSON in response")
    except Exception as e:
        print(f"      [excalidraw] ERROR ({slide['id']}): {e}")


# ─── Main Cycle ──────────────────────────────────────────────────────────────


def run_cycle(gemini_client, state: dict) -> dict:
    """Run one autoresearch optimization cycle."""
    run_num = state["run_number"] + 1
    state["run_number"] = run_num
    run_dir = SLIDES_DIR / f"run_{run_num:03d}"
    run_dir.mkdir(parents=True, exist_ok=True)

    prompt = load_prompt()

    print(f"\n{'='*60}")
    print(f"RUN {run_num} | {datetime.now().strftime('%H:%M:%S')} | Best: {state['best_score']}/{MAX_SCORE}")
    print(f"{'='*60}")

    # ── Generate ──────────────────────────────────────────────────
    print(f"\n  Generating {BATCH_SIZE} slides...")
    generated: list[tuple[int, dict, Path]] = []

    with ThreadPoolExecutor(max_workers=MAX_GEN_WORKERS) as pool:
        futures = {}
        for i, slide in enumerate(SLIDES):
            out = run_dir / f"{slide['id']}.png"
            f = pool.submit(generate_one, gemini_client, prompt, slide, out)
            futures[f] = (i, slide, out)

        for f in as_completed(futures):
            i, slide, out = futures[f]
            try:
                ok = f.result()
            except Exception as e:
                ok = False
                print(f"    [{i+1}/{BATCH_SIZE}] ERROR: {e}")
            if ok:
                generated.append((i, slide, out))
                print(f"    [{i+1}/{BATCH_SIZE}] generated: {slide['title']}")
                # Excalidraw generation disabled during optimization — run generate_excalidraw.py on winners
            else:
                print(f"    [{i+1}/{BATCH_SIZE}] FAILED: {slide['title']}")

    if not generated:
        print("  ERROR: No slides generated. Skipping cycle.")
        save_state(state)
        return state

    # ── Evaluate ──────────────────────────────────────────────────
    print(f"\n  Evaluating {len(generated)} slides via Gemini vision...")
    eval_results: list[dict] = []
    slide_ids: list[str] = []

    with ThreadPoolExecutor(max_workers=MAX_EVAL_WORKERS) as pool:
        futures = {}
        for i, slide, path in generated:
            f = pool.submit(evaluate_one, gemini_client, path)
            futures[f] = (i, slide, path)

        for f in as_completed(futures):
            i, slide, path = futures[f]
            try:
                result = f.result()
            except Exception as e:
                result = None
                print(f"    [{slide['id']}] EVAL ERROR: {e}")

            if result:
                eval_results.append(result)
                slide_ids.append(slide["id"])
                criteria_pass = sum([
                    result.get("legible_and_grammatical", False),
                    result.get("pastel_colors", False),
                    result.get("linear_layout", False),
                    result.get("no_numbers", False),
                ])
                fails = result.get("failures", [])
                print(f"    [{slide['id']}] {criteria_pass}/4 | {'; '.join(fails) if fails else 'all pass'}")
            else:
                eval_results.append({
                    "legible_and_grammatical": False,
                    "pastel_colors": False,
                    "linear_layout": False,
                    "no_numbers": False,
                    "failures": ["eval_error"],
                })
                slide_ids.append(slide["id"])
                print(f"    [{slide['id']}] 0/4 | eval failed")

    # ── Score ─────────────────────────────────────────────────────
    leg = sum(1 for r in eval_results if r.get("legible_and_grammatical"))
    col = sum(1 for r in eval_results if r.get("pastel_colors"))
    lin = sum(1 for r in eval_results if r.get("linear_layout"))
    num = sum(1 for r in eval_results if r.get("no_numbers"))
    score = leg + col + lin + num

    print(f"\n  SCORE: {score}/{MAX_SCORE}")
    print(f"    Legible:    {leg}/{BATCH_SIZE}")
    print(f"    Pastel:     {col}/{BATCH_SIZE}")
    print(f"    Linear:     {lin}/{BATCH_SIZE}")
    print(f"    No numbers: {num}/{BATCH_SIZE}")

    # Per-slide breakdown
    print(f"\n  PER-SLIDE:")
    for sid, result in zip(slide_ids, eval_results):
        passes = sum([
            result.get("legible_and_grammatical", False),
            result.get("pastel_colors", False),
            result.get("linear_layout", False),
            result.get("no_numbers", False),
        ])
        fails = result.get("failures", [])
        status = "PASS" if passes == 4 else f"FAIL({'; '.join(fails)})"
        print(f"    {sid}: {passes}/4 — {status}")

    # ── Log ───────────────────────────────────────────────────────
    per_slide = {}
    for sid, result in zip(slide_ids, eval_results):
        per_slide[sid] = {
            "legible": result.get("legible_and_grammatical", False),
            "pastel": result.get("pastel_colors", False),
            "linear": result.get("linear_layout", False),
            "no_numbers": result.get("no_numbers", False),
            "failures": result.get("failures", []),
        }

    log_entry = {
        "run": run_num,
        "timestamp": datetime.now().isoformat(),
        "score": score,
        "max": MAX_SCORE,
        "criteria": {"legible": leg, "pastel": col, "linear": lin, "no_numbers": num},
        "per_slide": per_slide,
        "prompt_len": len(prompt),
        "generated": len(generated),
    }
    with open(RESULTS_FILE, "a") as f:
        f.write(json.dumps(log_entry) + "\n")

    # ── Update failure memory ──────────────────────────────────────
    update_failures_memory(eval_results, slide_ids)
    recurring, total_runs = top_recurring_failures()
    print(f"\n  TOP RECURRING FAILURES (across {total_runs} runs):")
    for line in recurring.split("\n")[:5]:
        print(f"  {line}")

    # ── Keep or discard ───────────────────────────────────────────
    if score > state["best_score"]:
        old_best = state["best_score"]
        state["best_score"] = score
        BEST_PROMPT_FILE.write_text(prompt)
        print(f"\n  NEW BEST! {score}/{MAX_SCORE} (was {old_best})")
        print(f"  Saved to: {BEST_PROMPT_FILE}")
    else:
        print(f"\n  No improvement ({score} vs best {state['best_score']})")
        if BEST_PROMPT_FILE.exists():
            print("  Reverting to best prompt for next mutation")

    # ── Mutate ────────────────────────────────────────────────────
    if score < MAX_SCORE:
        print("\n  Mutating prompt...")
        base_prompt = BEST_PROMPT_FILE.read_text().strip() if BEST_PROMPT_FILE.exists() else prompt
        new_prompt = mutate_prompt(
            gemini_client, base_prompt, eval_results, slide_ids, state["best_score"],
            recurring, total_runs,
        )
        save_prompt(new_prompt)
        print(f"  New prompt ({len(new_prompt)} chars):")
        preview = new_prompt[:200].replace("\n", " ")
        print(f"    {preview}...")
    else:
        print(f"\n  PERFECT {MAX_SCORE}/{MAX_SCORE}! Prompt fully optimized.")

    save_state(state)
    return state


# ─── Entry Point ──────────────────────────────────────────────────────────────


def main():
    parser = argparse.ArgumentParser(description="Slide autoresearch loop")
    parser.add_argument("--once", action="store_true", help="Run a single cycle")
    parser.add_argument("--cycles", type=int, default=0, help="Run N cycles (0=infinite)")
    parser.add_argument("--reset", action="store_true", help="Reset state and start fresh")
    args = parser.parse_args()

    if not GEMINI_KEY:
        print("ERROR: NANO_BANANA_API_KEY or GEMINI_API_KEY not set", file=sys.stderr)
        sys.exit(1)

    # Lazy imports
    from google import genai

    BASE_DIR.mkdir(parents=True, exist_ok=True)
    SLIDES_DIR.mkdir(parents=True, exist_ok=True)

    if args.reset:
        print("Resetting state...")
        save_state({"best_score": -1, "run_number": 0})
        if RESULTS_FILE.exists():
            RESULTS_FILE.rename(RESULTS_FILE.with_suffix(".jsonl.bak"))
            print(f"  Backed up old results to {RESULTS_FILE.with_suffix('.jsonl.bak')}")

    gemini_client = genai.Client(api_key=GEMINI_KEY)
    state = load_state()

    print("Slide Autoresearch — Databricks SA Interview")
    print(f"  Gen model:    {GEN_MODEL}")
    print(f"  Eval model:   {EVAL_MODEL}")
    print(f"  Mutate model: {MUTATE_MODEL}")
    print(f"  Slides:       {BATCH_SIZE} (5 primary + 1 backup)")
    print(f"  Max score:    {MAX_SCORE}")
    print(f"  Cycle:        {CYCLE_SECONDS}s")
    print(f"  State:        run {state['run_number']}, best {state['best_score']}/{MAX_SCORE}")
    print(f"\n  Slides to generate:")
    for s in SLIDES:
        print(f"    - {s['title']} ({s['id']})")

    if args.once:
        run_cycle(gemini_client, state)
        return

    max_cycles = args.cycles or float("inf")
    i = 0
    while i < max_cycles:
        start = time.time()
        try:
            state = run_cycle(gemini_client, state)
        except Exception as e:
            print(f"\n  CYCLE ERROR: {e}")
            traceback.print_exc()
        elapsed = time.time() - start
        i += 1

        if i < max_cycles:
            wait = max(0, CYCLE_SECONDS - elapsed)
            if wait > 0:
                print(f"\n  Waiting {wait:.0f}s until next cycle...")
                time.sleep(wait)
            else:
                print(f"\n  Cycle took {elapsed:.0f}s (>{CYCLE_SECONDS}s budget)")

    print(f"\nDone. Best score: {state['best_score']}/{MAX_SCORE}")
    if BEST_PROMPT_FILE.exists():
        print(f"Best prompt: {BEST_PROMPT_FILE}")


if __name__ == "__main__":
    main()
