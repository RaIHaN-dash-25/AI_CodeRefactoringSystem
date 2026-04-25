# Mac + VS Code guide

## Run the demo

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python3 run.py --demo
```

## Run on your own monolith

1. Open this folder in VS Code.
2. Copy your monolithic project folder into `main/target/`.
3. Open the terminal in VS Code.
4. Run:

```bash
source .venv/bin/activate
python3 run.py
```

## Result locations

- Generated project: `main/outcome/final_project/`
- Findings: `result/latest_run/findings.md`
- Dependency graph: `result/latest_run/dependency_graph.json`
- Agent logs: `result/latest_run/agent_logs/`

## Optional API key setup

Create `.env` from `.env.example` and fill values.
