from __future__ import annotations

from collections import Counter
from typing import Dict, List, Set

from engine.llm import GeminiLLM
from engine.models import ArchitectureProposal, RepoAnalysis
from engine.repo_analyzer import build_domain_dependency_graph


class DependencyReviewer:
    def __init__(self) -> None:
        self.llm = GeminiLLM()

    def review(self, analysis: RepoAnalysis, proposal: ArchitectureProposal) -> ArchitectureProposal:
        domain_graph = build_domain_dependency_graph(analysis)
        inbound = self._inbound_counts(domain_graph)
        shared_set = set(analysis.shared_files)

        reviews = self._llm_reviews(analysis, proposal, inbound, shared_set) if self.llm.enabled else []
        by_name = {
            str(item.get("service_name", "")).strip(): item
            for item in reviews
            if isinstance(item, dict)
        }

        used_llm = bool(by_name)
        for service in proposal.services:
            if service.service_name in by_name:
                item = by_name[service.service_name]
                service.vetoed = bool(item.get("veto", False))
                service.veto_reason = str(item.get("reason", "")).strip()
                service.evidence.update({
                    "dependency_review_source": "llm",
                    "inbound_dependencies": inbound.get(service.service_name, 0),
                    "shared_file_count": len([f for f in service.files if f in shared_set]),
                })
            else:
                self._fallback_review(service, inbound, shared_set)

        proposal.extraction_order = [s.service_name for s in sorted(
            proposal.services,
            key=lambda s: (s.vetoed, len(s.depends_on), -s.confidence, s.service_name),
        )]
        if used_llm:
            proposal.notes.append("Dependency Reviewer used structured Gemini veto analysis with rule fallback.")
        else:
            proposal.notes.append("Dependency Reviewer used rule-based analysis because Gemini was unavailable.")
        proposal.notes.append(f"Dependency review blocked {len([s for s in proposal.services if s.vetoed])} services.")
        return proposal

    def _fallback_review(self, service, inbound: Dict[str, int], shared_set: Set[str]) -> None:
        shared_count = len([f for f in service.files if f in shared_set])
        inbound_count = inbound.get(service.service_name, 0)
        risk_points = 0
        reasons: List[str] = []
        if service.confidence < 0.5:
            risk_points += 2
            reasons.append("low boundary confidence")
        if len(service.depends_on) >= 2:
            risk_points += 2
            reasons.append("multiple outbound dependencies")
        if inbound_count >= 2:
            risk_points += 2
            reasons.append("high inbound coupling")
        if shared_count / max(len(service.files), 1) > 0.45:
            risk_points += 2
            reasons.append("heavy shared-code overlap")
        service.vetoed = risk_points >= 4
        service.veto_reason = ", ".join(reasons) if service.vetoed else service.veto_reason
        service.evidence.update({
            "dependency_review_source": "rules",
            "risk_points": risk_points,
            "inbound_dependencies": inbound_count,
            "shared_file_count": shared_count,
        })

    def _llm_reviews(
        self,
        analysis: RepoAnalysis,
        proposal: ArchitectureProposal,
        inbound: Dict[str, int],
        shared_set: Set[str],
    ) -> List[Dict[str, object]]:
        payload = [
            {
                "service_name": s.service_name,
                "depends_on": s.depends_on,
                "confidence": s.confidence,
                "file_count": len(s.files),
                "shared_file_count": len([f for f in s.files if f in shared_set]),
                "inbound_dependencies": inbound.get(s.service_name, 0),
            }
            for s in proposal.services
        ]
        result = self.llm.suggest_json(
            prompt=(
                "Review candidate services and decide which ones should be postponed.\n"
                "Veto only when coupling/shared overlap makes extraction risky.\n"
                "Return strict JSON only.\n\n"
                f"Primary language: {analysis.primary_language}\n"
                f"Frameworks: {analysis.detected_frameworks}\n"
                f"Services: {payload}\n\n"
                'Return: {"service_reviews":[{"service_name":"...","veto":true,"reason":"..."}]}'
            ),
            system_instruction="Act as a conservative architecture reviewer.",
        )
        reviews = result.get("service_reviews") if isinstance(result, dict) else None
        return reviews if isinstance(reviews, list) else []

    def _inbound_counts(self, graph: Dict[str, Set[str]]) -> Dict[str, int]:
        counts = Counter()
        for _, deps in graph.items():
            for dep in deps:
                counts[dep] += 1
        return counts
