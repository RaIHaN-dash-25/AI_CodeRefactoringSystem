from __future__ import annotations

from ai.dependency_reviewer import DependencyReviewer
from engine.models import ArchitectureProposal, RepoAnalysis


class DependencyAgent:
    name = "dependency_agent"

    def __init__(self) -> None:
        self.reviewer = DependencyReviewer()

    def run(self, analysis: RepoAnalysis, proposal: ArchitectureProposal) -> ArchitectureProposal:
        return self.reviewer.review(analysis, proposal)
