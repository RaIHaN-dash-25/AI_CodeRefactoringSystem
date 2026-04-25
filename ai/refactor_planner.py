from __future__ import annotations

from typing import Dict, List

from engine.llm import GeminiLLM
from engine.models import ArchitectureProposal, RepoAnalysis


class RefactorPlanner:
    def __init__(self) -> None:
        self.llm = GeminiLLM()

    def build_strategy(self, analysis: RepoAnalysis, proposal: ArchitectureProposal) -> Dict[str, object]:
        fallback = {
            "mode": "deterministic",
            "rollout_strategy": [
                "Extract the lowest-coupled service first.",
                "Move shared utilities into a shared package.",
                "Expose contracts through the generated gateway.",
                "Validate after each extraction stage.",
            ],
            "validation_checkpoints": [
                "Run repo tests or smoke checks.",
                "Verify gateway routing table.",
                "Inspect blocked services before continuing.",
            ],
        }
        if not self.llm.enabled:
            return fallback

        compact = [
            {
                "service_name": s.service_name,
                "depends_on": s.depends_on,
                "confidence": s.confidence,
                "vetoed": s.vetoed,
            }
            for s in proposal.services
        ]
        result = self.llm.suggest_json(
            prompt=(
                "Create an implementation-focused migration plan for the proposed services.\n"
                "Return strict JSON only.\n\n"
                f"Primary language: {analysis.primary_language}\n"
                f"Frameworks: {analysis.detected_frameworks}\n"
                f"Extraction order: {proposal.extraction_order}\n"
                f"Services: {compact}\n\n"
                'Return: {"mode":"llm_structured_reasoning","rollout_strategy":["..."],"validation_checkpoints":["..."],"shared_contract_plan":["..."],"blockers":["..."]}'
            ),
            system_instruction="Act as a senior modernization lead.",
        )
        return result if isinstance(result, dict) and result else fallback
