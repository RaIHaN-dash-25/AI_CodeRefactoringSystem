from pathlib import Path

from engine.orchestrator import EXAMPLES_DIR, run_pipeline
from engine.repo_analyzer import analyze_repo


def test_analyze_repo_detects_python_demo():
    repo = EXAMPLES_DIR / "demo_monolith"
    analysis = analyze_repo(repo)
    assert analysis.primary_language == "python"
    assert "orders" in analysis.domain_groups
    assert analysis.shared_files


def test_pipeline_generates_outcome_and_results():
    repo = EXAMPLES_DIR / "demo_monolith"
    artifacts = run_pipeline(repo)
    final_project = Path(artifacts.outcome.final_project_path)
    assert final_project.exists()
    assert (final_project / "gateway" / "gateway.py").exists()
    assert (final_project / "meta" / "migration_plan.md").exists()
    assert artifacts.validation.passed is True
    service_names = {service.service_name for service in artifacts.architecture.services}
    assert {"users", "orders", "payments", "notifications"}.issubset(service_names)
