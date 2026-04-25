from __future__ import annotations

import time
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from statistics import mean
from typing import Any, Dict, List

from engine.models import ArchitectureProposal, RepoAnalysis


@dataclass
class PerformanceMetrics:
    agent_timings: Dict[str, float] = field(default_factory=dict)
    total_execution_time: float = 0.0
    llm_call_count: int = 0
    llm_total_time: float = 0.0
    llm_cache_hits: int = 0
    files_analyzed: int = 0
    total_file_size: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "agent_timings_seconds": self.agent_timings,
            "total_execution_seconds": round(self.total_execution_time, 3),
            "llm_calls": self.llm_call_count,
            "llm_cache_hits": self.llm_cache_hits,
            "llm_cache_hit_rate": round(self.llm_cache_hits / max(self.llm_call_count, 1), 3),
            "avg_llm_call_time_seconds": round(self.llm_total_time / max(self.llm_call_count, 1), 3),
            "files_analyzed": self.files_analyzed,
            "total_file_size_kb": round(self.total_file_size / 1024, 2),
        }


@dataclass
class RepoProfileMetrics:
    total_files: int = 0
    total_lines_of_code: int = 0
    avg_file_size: float = 0.0
    max_file_size: int = 0
    language_distribution: Dict[str, int] = field(default_factory=dict)
    framework_count: int = 0
    route_count: int = 0
    entity_count: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "total_files": self.total_files,
            "total_lines_of_code_estimate": self.total_lines_of_code,
            "avg_file_size_bytes": round(self.avg_file_size, 2),
            "max_file_size_bytes": self.max_file_size,
            "language_distribution": self.language_distribution,
            "framework_count": self.framework_count,
            "route_count": self.route_count,
            "entity_count": self.entity_count,
        }


@dataclass
class CouplingMetrics:
    total_dependencies: int = 0
    avg_dependencies_per_service: float = 0.0
    max_dependencies: int = 0
    circular_dependencies: List[List[str]] = field(default_factory=list)
    coupling_intensity: float = 0.0
    cohesion_score: float = 0.0
    shared_file_ratio: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "total_dependencies": self.total_dependencies,
            "avg_dependencies_per_service": round(self.avg_dependencies_per_service, 2),
            "max_dependencies": self.max_dependencies,
            "circular_dependencies_count": len(self.circular_dependencies),
            "circular_dependency_chains": self.circular_dependencies,
            "coupling_intensity": round(self.coupling_intensity, 3),
            "cohesion_score": round(self.cohesion_score, 3),
            "shared_file_ratio": round(self.shared_file_ratio, 3),
        }


@dataclass
class AIMetrics:
    llm_enabled: bool = False
    files_with_confidence: int = 0
    avg_file_confidence: float = 0.0
    avg_service_confidence: float = 0.0
    vetoed_services: int = 0
    llm_success_rate: float = 0.0
    reasoning_mode: str = "deterministic"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "llm_enabled": self.llm_enabled,
            "files_with_confidence": self.files_with_confidence,
            "avg_file_confidence": round(self.avg_file_confidence, 3),
            "avg_service_confidence": round(self.avg_service_confidence, 3),
            "vetoed_services": self.vetoed_services,
            "llm_success_rate": round(self.llm_success_rate, 3),
            "reasoning_mode": self.reasoning_mode,
        }


@dataclass
class ServiceQualityMetrics:
    service_name: str
    file_count: int = 0
    total_size: int = 0
    dependency_count: int = 0
    inbound_dependency_count: int = 0
    isolation_score: float = 0.0
    extraction_risk: str = "low"
    confidence: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "service_name": self.service_name,
            "file_count": self.file_count,
            "total_size_bytes": self.total_size,
            "outbound_dependencies": self.dependency_count,
            "inbound_dependencies": self.inbound_dependency_count,
            "isolation_score": round(self.isolation_score, 3),
            "extraction_risk": self.extraction_risk,
            "confidence": round(self.confidence, 3),
        }


@dataclass
class ComprehensiveMetrics:
    performance: PerformanceMetrics = field(default_factory=PerformanceMetrics)
    repo_profile: RepoProfileMetrics = field(default_factory=RepoProfileMetrics)
    coupling: CouplingMetrics = field(default_factory=CouplingMetrics)
    ai: AIMetrics = field(default_factory=AIMetrics)
    service_metrics: List[ServiceQualityMetrics] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "performance": self.performance.to_dict(),
            "repo_profile": self.repo_profile.to_dict(),
            "coupling": self.coupling.to_dict(),
            "ai": self.ai.to_dict(),
            "service_quality": [s.to_dict() for s in self.service_metrics],
            "overall_score": self._calculate_overall_score(),
        }

    def _calculate_overall_score(self) -> Dict[str, Any]:
        coupling_score = max(0, 100 - (self.coupling.coupling_intensity * 100))
        cohesion_score = self.coupling.cohesion_score * 100
        shared_score = max(0, 100 - (self.coupling.shared_file_ratio * 100))
        circular_score = max(0, 100 - min(50, len(self.coupling.circular_dependencies) * 10))
        confidence_score = self.ai.avg_service_confidence * 100
        scores = [coupling_score, cohesion_score, shared_score, circular_score, confidence_score]
        overall = sum(scores) / len(scores) if scores else 0
        grade = "A" if overall >= 90 else "B" if overall >= 80 else "C" if overall >= 70 else "D" if overall >= 60 else "F"
        return {
            "overall_score": round(overall, 2),
            "grade": grade,
            "coupling_score": round(coupling_score, 2),
            "cohesion_score": round(cohesion_score, 2),
            "shared_file_score": round(shared_score, 2),
            "circular_dependency_score": round(circular_score, 2),
            "confidence_score": round(confidence_score, 2),
        }


class MetricsCollector:
    def __init__(self):
        self.metrics = ComprehensiveMetrics()
        self.start_time: float = 0.0
        self.agent_start_times: Dict[str, float] = {}

    def start_pipeline(self) -> None:
        self.start_time = time.time()

    def end_pipeline(self) -> None:
        self.metrics.performance.total_execution_time = time.time() - self.start_time

    def start_agent(self, agent_name: str) -> None:
        self.agent_start_times[agent_name] = time.time()

    def end_agent(self, agent_name: str) -> None:
        if agent_name in self.agent_start_times:
            self.metrics.performance.agent_timings[agent_name] = round(time.time() - self.agent_start_times[agent_name], 3)

    def analyze_repo(self, analysis: RepoAnalysis) -> None:
        profile = RepoProfileMetrics()
        profile.total_files = len(analysis.files)
        total_size = sum(node.size for node in analysis.files)
        profile.total_lines_of_code = sum(max(1, node.size // 45) for node in analysis.files)
        profile.avg_file_size = total_size / max(len(analysis.files), 1)
        profile.max_file_size = max((node.size for node in analysis.files), default=0)
        profile.language_distribution = dict(Counter(node.language for node in analysis.files))
        profile.framework_count = len(analysis.detected_frameworks)
        profile.route_count = sum(len(node.route_hints) for node in analysis.files)
        profile.entity_count = sum(len(node.entity_hints) for node in analysis.files)
        self.metrics.repo_profile = profile
        self.metrics.performance.files_analyzed = len(analysis.files)
        self.metrics.performance.total_file_size = total_size
        confidences = [node.confidence for node in analysis.files if node.confidence]
        self.metrics.ai.files_with_confidence = len(confidences)
        self.metrics.ai.avg_file_confidence = mean(confidences) if confidences else 0.0

    def analyze_architecture(self, analysis: RepoAnalysis, proposal: ArchitectureProposal) -> None:
        all_deps = [len(s.depends_on) for s in proposal.services]
        self.metrics.coupling.total_dependencies = sum(all_deps)
        self.metrics.coupling.avg_dependencies_per_service = sum(all_deps) / max(len(all_deps), 1)
        self.metrics.coupling.max_dependencies = max(all_deps, default=0)
        self.metrics.coupling.shared_file_ratio = len(analysis.shared_files) / max(len(analysis.files), 1)
        self.metrics.coupling.circular_dependencies = self._detect_cycles(proposal)
        service_count = len(proposal.services)
        max_possible = service_count * (service_count - 1)
        self.metrics.coupling.coupling_intensity = self.metrics.coupling.total_dependencies / max(max_possible, 1)
        self.metrics.coupling.cohesion_score = sum(len(s.files) for s in proposal.services) / max(len(analysis.files), 1)
        inbound = self._inbound_counts(proposal)
        self.metrics.service_metrics = []
        for service in proposal.services:
            isolation = 1.0 - ((len(service.depends_on) + inbound.get(service.service_name, 0)) / max(service_count * 2, 1))
            risk = "high" if service.vetoed or service.confidence < 0.5 else "medium" if len(service.depends_on) >= 2 else "low"
            self.metrics.service_metrics.append(
                ServiceQualityMetrics(
                    service_name=service.service_name,
                    file_count=len(service.files),
                    total_size=sum(node.size for node in analysis.files if node.path in set(service.files)),
                    dependency_count=len(service.depends_on),
                    inbound_dependency_count=inbound.get(service.service_name, 0),
                    isolation_score=max(0.0, round(isolation, 3)),
                    extraction_risk=risk,
                    confidence=service.confidence,
                )
            )
        service_conf = [s.confidence for s in proposal.services if s.confidence]
        self.metrics.ai.avg_service_confidence = mean(service_conf) if service_conf else 0.0
        self.metrics.ai.vetoed_services = len([s for s in proposal.services if s.vetoed])
        self.metrics.ai.reasoning_mode = proposal.llm_strategy.get("mode", "deterministic") if isinstance(proposal.llm_strategy, dict) else "deterministic"

    def analyze_llm_calls(self, llm_calls: List[Dict[str, Any]]) -> None:
        self.metrics.performance.llm_call_count = len(llm_calls)
        self.metrics.performance.llm_cache_hits = len([c for c in llm_calls if c.get("status") == "cache_hit"])
        self.metrics.ai.llm_enabled = any(c.get("status") != "no_key_or_disabled" for c in llm_calls) if llm_calls else False
        successful = len([c for c in llm_calls if c.get("status") in {"success", "cache_hit"}])
        self.metrics.ai.llm_success_rate = successful / max(len(llm_calls), 1)

    def get_metrics(self) -> ComprehensiveMetrics:
        return self.metrics

    def _inbound_counts(self, proposal: ArchitectureProposal) -> Dict[str, int]:
        inbound = defaultdict(int)
        for service in proposal.services:
            for dep in service.depends_on:
                inbound[dep] += 1
        return inbound

    def _detect_cycles(self, proposal: ArchitectureProposal) -> List[List[str]]:
        graph = {service.service_name: set(service.depends_on) for service in proposal.services}
        cycles: List[List[str]] = []
        seen = set()
        for service in graph:
            stack = [(service, [service])]
            while stack:
                node, path = stack.pop()
                for neighbor in graph.get(node, set()):
                    if neighbor == service and len(path) > 1:
                        cycle = tuple(sorted(path))
                        if cycle not in seen:
                            seen.add(cycle)
                            cycles.append(path + [service])
                    elif neighbor not in path and len(path) < len(graph):
                        stack.append((neighbor, path + [neighbor]))
        return cycles


def generate_metrics_report(metrics: ComprehensiveMetrics) -> str:
    overall = metrics._calculate_overall_score()
    lines = [
        "# Result Analysis Metrics",
        "",
        "## Overall",
        f"- Overall score: {overall['overall_score']} ({overall['grade']})",
        f"- Coupling score: {overall['coupling_score']}",
        f"- Cohesion score: {overall['cohesion_score']}",
        f"- Confidence score: {overall['confidence_score']}",
        "",
        "## Performance",
    ]
    for name, value in metrics.performance.agent_timings.items():
        lines.append(f"- {name}: {value}s")
    lines.extend([
        f"- Total execution: {round(metrics.performance.total_execution_time, 3)}s",
        f"- LLM calls: {metrics.performance.llm_call_count}",
        "",
        "## Service Quality",
    ])
    for service in metrics.service_metrics:
        lines.append(
            f"- {service.service_name}: confidence={round(service.confidence, 3)}, "
            f"outbound={service.dependency_count}, inbound={service.inbound_dependency_count}, risk={service.extraction_risk}"
        )
    return "\n".join(lines) + "\n"
