# AI_CodeRefactoringSystem

AI_CodeRefactoringSystem is an **AI-assisted monolith-to-microservice analysis and refactoring planner**. It scans a target repository, builds static structure signals, uses an **Option A LLM reasoning layer** when available, and generates a proposed microservice-style output under `main/outcome/`.

## What it does

- analyzes repo structure, imports, routes, entities, and domain hints
- proposes service boundaries with confidence scores
- reviews service coupling and extraction risk
- generates a microservice-style project layout
- writes detailed metrics and reports for result analysis
- includes Colab-ready graph code for visualization

## Core architecture

### Deterministic analysis layer
- file discovery
- language/framework detection
- import extraction
- route/entity hint extraction
- weighted domain scoring

### AI reasoning layer (Option A)
- `ai/boundary_reasoner.py`
- `ai/dependency_reviewer.py`
- `ai/refactor_planner.py`

The LLM layer is used for:
- service-boundary refinement
- veto/risk review
- migration strategy planning

If no API key is set, the project still works using weighted static heuristics.

## Project layout

- `main/target/` - input monolith
- `main/outcome/` - generated output
- `agent/` - orchestration agents
- `ai/` - Option A LLM reasoning modules
- `engine/` - analyzers, models, metrics, orchestration
- `result/latest_run/` - reports and metrics
- `analysis_tools/` - Colab-ready graph scripts and notebook
- `examples/demo_monolith/` - demo repo

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Run with demo

```bash
python3 run.py --demo
```

## Run on your own repo

Place the repo in `main/target/` or use:

```bash
python3 run.py --target /path/to/repo
```

## Gemini / free API setup

Copy `.env.example` to `.env` and set:

```env
USE_LLM=true
GEMINI_API_KEY=your_key_here
GEMINI_MODEL=gemini-2.5-flash
LLM_CACHE=true
```

Supported keys:
- `GEMINI_API_KEY`
- `GOOGLE_API_KEY`
- `GEMINI_MODEL`
- `GEMINI_BASE_URL`
- `USE_LLM`
- `LLM_CACHE`

## Main outputs

After a run, inspect:

- `main/outcome/final_project/`
- `result/latest_run/findings.md`
- `result/latest_run/executive_summary.json`
- `result/latest_run/result_analysis_metrics.json`
- `result/latest_run/validation_report.json`
- `result/latest_run/llm_calls.json`

## Result analysis metrics

The main analysis file is:

```text
result/latest_run/result_analysis_metrics.json
```

It contains:
- performance metrics
- repo profile metrics
- coupling metrics
- AI effectiveness metrics
- service-level quality metrics
- overall score

## Colab graphs

Use:

```bash
python3 analysis_tools/colab_graphs.py result/latest_run/result_analysis_metrics.json
```

Or open the notebook:

```text
analysis_tools/colab_graphs.ipynb
```

## Notes

This project produces a **migration proposal and generated structure**, not a guaranteed fully working semantic refactor for every framework. It is designed to be reviewable, measurable, and easy to iterate on.
