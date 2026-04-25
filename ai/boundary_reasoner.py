from __future__ import annotations

from typing import Dict, List

from engine.llm import GeminiLLM
from engine.models import RepoAnalysis, ServicePlan
from engine.repo_analyzer import build_domain_dependency_graph


class BoundaryReasoner:
    """Option A core: uses structured repo summaries and LLM refinement."""

    def __init__(self) -> None:
        self.llm = GeminiLLM()

    def propose_services(
        self,
        analysis: RepoAnalysis,
        bypass_cache: bool = False, 
    ) -> tuple[List[ServicePlan], Dict[str, object]]:

        graph = build_domain_dependency_graph(analysis)
        heuristic = self._heuristic_services(analysis, graph)

        strategy: Dict[str, object] = {
            "mode": "heuristic",
            "llm_used": False,
            "fallback_used": True,
            "candidate_domains": list(analysis.domain_groups.keys()),
            "cache_bypassed": bypass_cache, 
        }

        if not self.llm.enabled:
            return heuristic, strategy

        result = self._llm_refine(analysis, heuristic, bypass_cache)

        if not result:
            strategy["mode"] = "hybrid_fallback"
            return heuristic, strategy

        rebuilt = self._merge_with_heuristic(analysis, heuristic, result, graph)

        strategy.update({
            "mode": "llm_structured_reasoning",
            "llm_used": True,
            "fallback_used": False,
            "llm_service_count": len(rebuilt),
        })

        return rebuilt, strategy

    def choose_extraction_order(
        self,
        services: List[ServicePlan],
        bypass_cache: bool = False, 
    ) -> List[str]:

        if not self.llm.enabled:
            return self._fallback_order(services)

        payload = [
            {
                "service_name": s.service_name,
                "depends_on": s.depends_on,
                "confidence": s.confidence,
                "file_count": len(s.files),
            }
            for s in services
        ]

        result = self.llm.suggest_json(
            prompt=(
                "Choose the safest extraction order for a monolith-to-microservice migration.\n"
                "Return strict JSON only. Prioritize low-risk, lower-coupled, higher-confidence services first.\n\n"
                f"Services: {payload}\n\n"
                'Return: {"extraction_order":["service1","service2"]}'
            ),
            system_instruction="Act as a cautious software architect.",
            bypass_cache=bypass_cache,  
        )

        raw = result.get("extraction_order") if isinstance(result, dict) else None

        if not isinstance(raw, list):
            return self._fallback_order(services)

        valid = {s.service_name for s in services}
        order: List[str] = []

        for item in raw:
            name = str(item).strip()
            if name in valid and name not in order:
                order.append(name)

        for service in services:
            if service.service_name not in order:
                order.append(service.service_name)

        return order

    def _heuristic_services(self, analysis: RepoAnalysis, graph: Dict[str, set]) -> List[ServicePlan]:
        services: List[ServicePlan] = []

        for domain, files in analysis.domain_groups.items():
            if not files:
                continue

            confidences = [analysis.file_confidence.get(path, 0.5) for path in files]
            routes = sum(len(analysis.route_inventory.get(path, [])) for path in files)
            entities = sum(len(analysis.entity_inventory.get(path, [])) for path in files)
            avg_conf = round(sum(confidences) / max(len(confidences), 1), 3)

            services.append(
                ServicePlan(
                    service_name=domain,
                    files=sorted(files),
                    depends_on=sorted(graph.get(domain, set())),
                    rationale=(
                        f"Grouped from domain '{domain}' using weighted static signals "
                        f"(paths, imports, routes, entities)."
                    ),
                    confidence=avg_conf,
                    evidence={
                        "route_count": routes,
                        "entity_count": entities,
                        "average_file_confidence": avg_conf,
                    },
                )
            )

        return services

    def _llm_refine(
        self,
        analysis: RepoAnalysis,
        heuristic: List[ServicePlan],
        bypass_cache: bool = False,  #
    ) -> List[Dict[str, object]]:

        compact = []

        for service in heuristic:
            sample_paths = service.files[:8]
            sample_nodes = [node for node in analysis.files if node.path in sample_paths]

            compact.append(
                {
                    "service_name": service.service_name,
                    "depends_on": service.depends_on,
                    "confidence": service.confidence,
                    "sample_files": sample_paths,
                    "route_hints": sorted({route for node in sample_nodes for route in node.route_hints})[:8],
                    "entity_hints": sorted({entity for node in sample_nodes for entity in node.entity_hints})[:8],
                    "summaries": [node.summary for node in sample_nodes[:4]],
                }
            )

        result = self.llm.suggest_json(
            prompt=(
                "Review candidate service boundaries for a monolith migration.\n"
                "Do not invent new files. You may keep the same services, adjust confidence, and improve rationale.\n"
                "Return strict JSON only.\n\n"
                f"Primary language: {analysis.primary_language}\n"
                f"Frameworks: {analysis.detected_frameworks}\n"
                f"Candidates: {compact}\n\n"
                'Return: {"services":[{"service_name":"...","files":["..."],"depends_on":["..."],"confidence":0.0,"rationale":"...","evidence":{"reasoning":["..."]}}]}'
            ),
            system_instruction="Act as a senior microservice architect. Prefer conservative, reviewable boundaries.",
            bypass_cache=bypass_cache, 
        )

        services = result.get("services") if isinstance(result, dict) else None
        return services if isinstance(services, list) else []

    def _merge_with_heuristic(
        self,
        analysis: RepoAnalysis,
        heuristic: List[ServicePlan],
        llm_services: List[Dict[str, object]],
        graph: Dict[str, set],
    ) -> List[ServicePlan]:

        valid_paths = {node.path for node in analysis.files}
        by_name = {service.service_name: service for service in heuristic}

        rebuilt: List[ServicePlan] = []
        seen = set()

        for item in llm_services:
            if not isinstance(item, dict):
                continue

            name = str(item.get("service_name", "")).strip()

            if name not in by_name or name in seen:
                continue

            base = by_name[name]

            raw_files = item.get("files")
            files = sorted({str(x) for x in raw_files if str(x) in valid_paths}) if isinstance(raw_files, list) else base.files

            deps = item.get("depends_on")
            depends_on = sorted({str(x) for x in deps if str(x) in by_name and str(x) != name}) if isinstance(deps, list) else sorted(graph.get(name, set()))

            confidence = item.get("confidence")
            try:
                confidence_value = float(confidence)
            except Exception:
                confidence_value = base.confidence

            rebuilt.append(
                ServicePlan(
                    service_name=name,
                    files=files or base.files,
                    depends_on=depends_on,
                    rationale=str(item.get("rationale", "")).strip() or base.rationale,
                    confidence=max(0.0, min(1.0, confidence_value)),
                    evidence=item.get("evidence") if isinstance(item.get("evidence"), dict) else base.evidence,
                )
            )

            seen.add(name)

        for name, service in by_name.items():
            if name not in seen:
                rebuilt.append(service)

        return rebuilt

    def _fallback_order(self, services: List[ServicePlan]) -> List[str]:
        ordered = sorted(
            services,
            key=lambda s: (len(s.depends_on), -s.confidence, len(s.files), s.service_name),
        )
        return [service.service_name for service in ordered]