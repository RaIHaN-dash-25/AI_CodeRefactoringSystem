from __future__ import annotations

from typing import List

from ai.boundary_reasoner import BoundaryReasoner
from engine.models import ArchitectureProposal, RepoAnalysis


class ArchitectAgent:
    name = "architect_agent"

    def __init__(self) -> None:
        self.reasoner = BoundaryReasoner()

    def run(self, analysis: RepoAnalysis) -> ArchitectureProposal:
        # Architect decisions are the most important place to force fresh LLM reasoning.
        # This assumes BoundaryReasoner.propose_services supports bypass_cache=True.
        services, strategy = self.reasoner.propose_services(
            analysis,
            bypass_cache=True,
        )
        extraction_order = self.reasoner.choose_extraction_order(services)

        notes: List[str] = [f"Detected primary language: {analysis.primary_language}"]
        if analysis.detected_frameworks:
            notes.append("Detected frameworks: " + ", ".join(analysis.detected_frameworks))

        notes.append(
            "Architect Agent used Option A structured reasoning with fresh LLM execution."
            if strategy.get("llm_used")
            else "Architect Agent used weighted static boundary analysis."
        )

        if strategy.get("cache_bypassed"):
            notes.append("LLM cache was bypassed for fresh architectural reasoning.")

        return ArchitectureProposal(
            services=services,
            extraction_order=extraction_order,
            notes=notes,
            llm_strategy=strategy,
        )