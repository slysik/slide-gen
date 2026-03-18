#!/usr/bin/env python3
"""
Generate Excalidraw files for a specific run's slides.

Usage:
    python3 generate_excalidraw.py             # uses best run (highest score in results.jsonl)
    python3 generate_excalidraw.py --run 074   # specific run number
    python3 generate_excalidraw.py --run latest

Each PNG in the run directory gets a matching .excalidraw file you can open at excalidraw.com.
"""

import argparse
import base64
import json
import os
import subprocess
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent / "data"
RESULTS_FILE = BASE_DIR / "results.jsonl"
SLIDES_DIR = BASE_DIR / "slides"

import shutil
CLAUDE_BIN = shutil.which("claude") or "/Users/slysik/.local/bin/claude"

# Import slide definitions and prompt from autoresearch
sys.path.insert(0, str(Path(__file__).resolve().parent))
from autoresearch import SLIDES, EXCALIDRAW_PROMPT


def find_best_run() -> str:
    """Find the run number with the highest score in results.jsonl."""
    if not RESULTS_FILE.exists():
        raise FileNotFoundError("data/results.jsonl not found")
    best_run, best_score = None, -1
    with open(RESULTS_FILE) as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                r = json.loads(line)
                score = r.get("score", 0)
                if score > best_score:
                    best_score = score
                    best_run = r.get("run_number")
            except json.JSONDecodeError:
                continue
    if best_run is None:
        raise ValueError("No valid runs found in results.jsonl")
    print(f"Best run: {best_run:03d} (score {best_score})")
    return f"{best_run:03d}"


def generate_excalidraw_file(slide: dict, png_path: Path) -> bool:
    """Generate a .excalidraw file alongside the PNG using Claude CLI."""
    excalidraw_path = png_path.with_suffix(".excalidraw")
    if excalidraw_path.exists():
        print(f"  [skip] {excalidraw_path.name} already exists")
        return True

    prompt_text = EXCALIDRAW_PROMPT.format(
        title=slide["title"],
        description=slide["description"],
    )
    msg = json.dumps({
        "type": "user",
        "message": {"role": "user", "content": [{"type": "text", "text": prompt_text}]},
    })
    clean_env = {k: v for k, v in os.environ.items() if k != "ANTHROPIC_API_KEY"}

    print(f"  Generating {excalidraw_path.name}...")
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
                    json.loads(text)  # validate
                    excalidraw_path.write_text(text)
                    print(f"  [ok] saved {excalidraw_path.name}")
                    return True
            except (json.JSONDecodeError, KeyError):
                continue
        print(f"  [fail] no valid JSON for {slide['id']}")
        return False
    except subprocess.TimeoutExpired:
        print(f"  [timeout] {slide['id']}")
        return False
    except Exception as e:
        print(f"  [error] {slide['id']}: {e}")
        return False


def main():
    parser = argparse.ArgumentParser(description="Generate Excalidraw files for a run's slides")
    parser.add_argument("--run", default="best", help="Run number (e.g. 074), 'best', or 'latest'")
    args = parser.parse_args()

    if args.run == "best":
        run_id = find_best_run()
    elif args.run == "latest":
        run_dirs = sorted(SLIDES_DIR.glob("run_*"))
        if not run_dirs:
            print("No run directories found")
            sys.exit(1)
        run_id = run_dirs[-1].name.replace("run_", "")
        print(f"Latest run: {run_id}")
    else:
        run_id = args.run.zfill(3)

    run_dir = SLIDES_DIR / f"run_{run_id}"
    if not run_dir.exists():
        print(f"Run directory not found: {run_dir}")
        sys.exit(1)

    print(f"\nGenerating Excalidraw files for run_{run_id}...")
    slide_map = {s["id"]: s for s in SLIDES}
    ok_count = 0

    for png_path in sorted(run_dir.glob("*.png")):
        slide_id = png_path.stem
        slide = slide_map.get(slide_id)
        if not slide:
            print(f"  [skip] no slide definition for {slide_id}")
            continue
        if generate_excalidraw_file(slide, png_path):
            ok_count += 1

    print(f"\nDone: {ok_count}/{len(list(run_dir.glob('*.png')))} slides converted")
    print(f"Files saved to: {run_dir}/")
    print("Open any .excalidraw file at https://excalidraw.com — drag & drop to import")


if __name__ == "__main__":
    main()
