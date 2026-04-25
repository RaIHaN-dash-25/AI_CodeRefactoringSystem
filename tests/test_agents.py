from agent.architect_agent.agent import ArchitectAgent
from agent.dependency_agent.agent import DependencyAgent
from engine.orchestrator import EXAMPLES_DIR
from engine.repo_analyzer import analyze_repo


def test_architect_and_dependency_agents_produce_order():
    repo = EXAMPLES_DIR / "demo_monolith"
    analysis = analyze_repo(repo)
    proposal = ArchitectAgent().run(analysis)
    updated = DependencyAgent().run(analysis, proposal)
    assert updated.extraction_order
    assert len(updated.services) >= 4
