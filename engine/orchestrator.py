from __future__ import annotations

import argparse
import json
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from agent.architect_agent.agent import ArchitectAgent
from agent.dependency_agent.agent import DependencyAgent
from agent.refactor_agent.agent import RefactorAgent
from agent.test_agent.agent import TestAgent
from ai.refactor_planner import RefactorPlanner
from engine.llm import LLMCallLog
from engine.metrics import MetricsCollector, generate_metrics_report
from engine.models import RunArtifacts
from engine.repo_analyzer import analyze_repo
from engine.utils import clone_repo_into_target, copy_repo, ensure_clean_dir, find_single_repo_in_target, write_json


PROJECT_ROOT = Path(__file__).resolve().parents[1]
MAIN_DIR = PROJECT_ROOT / "main"
TARGET_DIR = MAIN_DIR / "target"
OUTCOME_DIR = MAIN_DIR / "outcome"
RESULT_DIR = PROJECT_ROOT / "result"
EXAMPLES_DIR = PROJECT_ROOT / "examples"


def main() -> None:
    parser = argparse.ArgumentParser(description="AI Code Refactoring System")
    parser.add_argument("--target", help="Path to a local project directory to analyze")
    parser.add_argument("--repo-url", help="GitHub/Git repository URL to clone into main/target")
    parser.add_argument("--branch", help="Optional branch name to clone")
    parser.add_argument("--demo", action="store_true", help="Load the bundled demo monolith into main/target first")
    args = parser.parse_args()

    chosen_inputs = [bool(args.demo), bool(args.target), bool(args.repo_url)]
    if sum(chosen_inputs) > 1:
        raise ValueError("Use only one of --demo, --target, or --repo-url at a time.")

    if args.demo:
        load_demo_into_target()
    if args.target:
        sync_external_target(Path(args.target))
    if args.repo_url:
        sync_remote_target(args.repo_url, args.branch)

    repo_root = find_single_repo_in_target(TARGET_DIR)
    artifacts = run_pipeline(repo_root)
    print(json.dumps(artifacts.to_dict(), indent=2))


def load_demo_into_target() -> None:
    ensure_clean_dir(TARGET_DIR)
    copy_repo(EXAMPLES_DIR / "demo_monolith", TARGET_DIR / "demo_monolith")


def sync_external_target(source: Path) -> None:
    if not source.exists() or not source.is_dir():
        raise FileNotFoundError(f"Target path not found: {source}")
    ensure_clean_dir(TARGET_DIR)
    copy_repo(source, TARGET_DIR / source.name)


def sync_remote_target(repo_url: str, branch: str | None = None) -> None:
    clone_repo_into_target(repo_url, TARGET_DIR, branch=branch)


def run_pipeline(repo_root: Path) -> RunArtifacts:
    LLMCallLog.clear()
    ensure_clean_dir(OUTCOME_DIR)
    latest_run = RESULT_DIR / "latest_run"
    ensure_clean_dir(latest_run)
    agent_logs = latest_run / "agent_logs"
    agent_logs.mkdir(parents=True, exist_ok=True)

    metrics_collector = MetricsCollector()
    metrics_collector.start_pipeline()

    try:
        analysis = analyze_repo(repo_root)
        metrics_collector.analyze_repo(analysis)
        write_json(agent_logs / "01_analysis.json", asdict(analysis))

        architect = ArchitectAgent()
        metrics_collector.start_agent("architect_agent")
        try:
            proposal = architect.run(analysis)
        finally:
            metrics_collector.end_agent("architect_agent")
        write_json(agent_logs / "02_architect.json", asdict(proposal))

        dependency = DependencyAgent()
        metrics_collector.start_agent("dependency_agent")
        try:
            proposal = dependency.run(analysis, proposal)
        finally:
            metrics_collector.end_agent("dependency_agent")
        metrics_collector.analyze_architecture(analysis, proposal)
        write_json(agent_logs / "03_dependency.json", asdict(proposal))

        refactor = RefactorAgent()
        metrics_collector.start_agent("refactor_agent")
        try:
            outcome = refactor.run(analysis, proposal, OUTCOME_DIR)
        finally:
            metrics_collector.end_agent("refactor_agent")
        write_json(agent_logs / "04_refactor.json", asdict(outcome))

        tester = TestAgent()
        metrics_collector.start_agent("test_agent")
        try:
            validation = tester.run(analysis, proposal, outcome)
        finally:
            metrics_collector.end_agent("test_agent")
        write_json(agent_logs / "05_test.json", asdict(validation))

    finally:
        metrics_collector.end_pipeline()

    llm_calls = LLMCallLog.dump()
    metrics_collector.analyze_llm_calls(llm_calls)

    planner = RefactorPlanner()
    strategy = planner.build_strategy(analysis, proposal)
    if isinstance(strategy, dict):
        proposal.llm_strategy.update(strategy)

    artifacts = RunArtifacts(
        analysis=analysis,
        architecture=proposal,
        outcome=outcome,
        validation=validation,
    )
    _write_reports(latest_run, artifacts, metrics_collector)
    write_json(latest_run / "llm_calls.json", llm_calls)
    return artifacts


def _write_reports(latest_run: Path, artifacts: RunArtifacts, metrics_collector: MetricsCollector) -> None:
    analysis = artifacts.analysis
    proposal = artifacts.architecture
    outcome = artifacts.outcome
    validation = artifacts.validation

    write_json(latest_run / "dependency_graph.json", analysis.dependency_graph)
    write_json(latest_run / "domain_groups.json", analysis.domain_groups)
    write_json(latest_run / "validation_report.json", asdict(validation))

    metrics = metrics_collector.get_metrics()
    overall_score = metrics._calculate_overall_score()
    write_json(latest_run / "metrics.json", metrics.to_dict())
    write_json(latest_run / "result_analysis_metrics.json", metrics.to_dict())
    (latest_run / "metrics_report.md").write_text(generate_metrics_report(metrics), encoding="utf-8")

    summary = {
        "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "primary_language": analysis.primary_language,
        "frameworks": analysis.detected_frameworks,
        "service_count": outcome.service_count,
        "copied_files": outcome.copied_files,
        "shared_files": outcome.shared_files,
        "passed": validation.passed,
        "blocked_services": [s.service_name for s in proposal.services if s.vetoed],
        "extraction_order": proposal.extraction_order,
        "reasoning_mode": proposal.llm_strategy.get("mode", "deterministic"),
        "quality_score": overall_score,
    }
    write_json(latest_run / "executive_summary.json", summary)
    (latest_run / "findings.md").write_text(_findings_md(artifacts), encoding="utf-8")


def _findings_md(artifacts: RunArtifacts) -> str:
    analysis = artifacts.analysis
    proposal = artifacts.architecture
    outcome = artifacts.outcome
    validation = artifacts.validation
    lines = [
        "# Findings",
        "",
        f"- Primary language: {analysis.primary_language}",
        f"- Detected frameworks: {', '.join(analysis.detected_frameworks) if analysis.detected_frameworks else 'none'}",
        f"- Candidate services: {len(proposal.services)}",
        f"- Generated service folders: {outcome.service_count}",
        f"- Files copied into outcome: {outcome.copied_files}",
        f"- Validation passed: {validation.passed}",
        f"- Reasoning mode: {proposal.llm_strategy.get('mode', 'deterministic')}",
        "",
        "## Service proposals",
    ]
    for service in proposal.services:
        status = f"BLOCKED - {service.veto_reason}" if service.vetoed else "ALLOWED"
        lines.append(
            f"- **{service.service_name}**: {status}; confidence={service.confidence}; depends on {service.depends_on or ['none']}"
        )
    lines.extend(["", "## Notes"])
    lines.extend([f"- {note}" for note in proposal.notes])
    lines.extend(["", "## Validation messages"])
    lines.extend([f"- {msg}" for msg in validation.messages])
    return "\n".join(lines) + "\n"