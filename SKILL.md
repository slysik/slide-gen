---
name: autoresearch-slides
description: Self-improving slide prompt optimization for Databricks Sr. SA panel interview using the Karpathy autoresearch pattern. Generates 6 interview slides (5 primary + 1 VP Eng backup), evaluates via Claude vision, mutates the prompt, keeps winners.
allowed-tools: Read, Bash, Glob, Grep
---

# Autoresearch Slides — Databricks SA Interview

## What It Does
Applies the Karpathy autoresearch pattern to interview slide generation. Every 2 minutes:
1. Generates 6 slides (5 primary + 1 VP Eng backup) with the current prompt (Gemini image gen)
2. Evaluates each against 4 criteria via Claude Sonnet vision (score out of 24)
3. Keeps the prompt if it beats the best score, discards otherwise
4. Mutates the best prompt to try to improve further
5. Logs everything to JSONL for tracking

## Slides Generated
| # | ID | Title | Purpose |
|---|-----|-------|---------|
| 1 | slide_1_assumptions | What We Heard From Your Team | Assumptions |
| 2 | slide_2_pain | Where Things Break Today | Current state pain (4 silos → chaos) |
| 3 | slide_3_architecture | Databricks — Data + AI Platform | Layered solution architecture |
| 4 | slide_4_demo_walkthrough | Three Scenes, Three Seats | Customer stakeholders (Business Leader, CDO, and VP of Engineering) |
| 5 | slide_5_theask | Proving Business Value  | Business Outcomes | Roadmap + design workshop ask |
| 6 | slide_6_solution_arch | Engineering View: Delivery Architecture | Technical deep-dive |
| 7 | slide_7_data_governence | Under the Hood | Unity Catalog deep-dive |

## Eval Criteria (4 per slide, 24 max per batch)
1. **Legible & grammatical** — all text readable, correctly spelled, ≥30pt
2. **Pastel colors** — soft pastel fills only, no saturated/dark colors
3. **Linear layout** — strictly left-to-right or top-to-bottom
4. **No numbers** — zero digits, ordinals, or step numbers
5. **No text overlay** - text or boxes do not overlay are are positioned properly. consistant spacing between Quantitative/qualitative value sections  

## Quick Start

```bash
# Run continuous loop (every 2 min)
python3 autoresearch.py

# Single cycle (test)
python3 autoresearch.py --once

# Run N cycles
python3 autoresearch.py --cycles 10

# Reset state and start fresh
python3 autoresearch.py --reset --once

# Start the live dashboard
python3 dashboard.py --port 8501
```

## Environment
Requires in `.env`:
```
NANO_BANANA_API_KEY=your_gemini_api_key
ANTHROPIC_API_KEY=your_anthropic_api_key
```

Dependencies: `google-genai`, `anthropic`, `python-dotenv`

## File Structure

```
data/
  prompt.txt          # Current prompt being optimized
  best_prompt.txt     # Best prompt found so far
  state.json          # Loop state (run number, best score)
  results.jsonl       # Append-only experiment log
  slides/
    run_001/          # 6 slides per run
    run_002/
    ...
```

## Models
- **Generation**: `gemini-2.5-flash-image` (Gemini native image gen)
- **Evaluation**: `claude-sonnet-4-6` (vision + structured JSON output)
- **Mutation**: `claude-sonnet-4-6` (prompt rewriting based on failure analysis)

## Cost
- ~$0.03-0.05 per slide generation (Gemini Flash)
- ~$0.01 per eval (Sonnet vision)
- ~$0.01 per mutation (Sonnet text)
- **Total: ~$0.25-0.40 per cycle (6 slides)**
- At 2-min intervals: ~$7.50-12/hour
