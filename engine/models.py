from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Dict, List, Any


@dataclass
class FileNode:
    path: str
    language: str
    framework_hints: List[str] = field(default_factory=list)
    imports: List[str] = field(default_factory=list)
    size: int = 0
    domain_hint: str = "misc"
    summary: str = ""
    route_hints: List[str] = field(default_factory=list)
    entity_hints: List[str] = field(default_factory=list)
    domain_scores: Dict[str, float] = field(default_factory=dict)
    confidence: float = 0.0


@dataclass
class RepoAnalysis:
    repo_root: str
    primary_language: str
    detected_frameworks: List[str]
    files: List[FileNode]
    dependency_graph: Dict[str, List[str]]
    domain_groups: Dict[str, List[str]]
    shared_files: List[str]
    settings: Dict[str, Any] = field(default_factory=dict)
    route_inventory: Dict[str, List[str]] = field(default_factory=dict)
    entity_inventory: Dict[str, List[str]] = field(default_factory=dict)
    file_confidence: Dict[str, float] = field(default_factory=dict)


@dataclass
class ServicePlan:
    service_name: str
    files: List[str]
    depends_on: List[str]
    rationale: str
    vetoed: bool = False
    veto_reason: str = ""
    confidence: float = 0.0
    evidence: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ArchitectureProposal:
    services: List[ServicePlan]
    extraction_order: List[str]
    notes: List[str] = field(default_factory=list)
    llm_strategy: Dict[str, Any] = field(default_factory=dict)


@dataclass
class RefactorOutcome:
    final_project_path: str
    copied_files: int
    shared_files: int
    service_count: int
    generated_files: List[str]


# ✅ UPGRADED VALIDATION REPORT
@dataclass
class ValidationReport:
    passed: bool
    checks: Dict[str, bool]
    messages: List[str]

    # Existing
    test_command: str = ""
    test_command_succeeded: bool = False

    # NEW STRUCTURED DATA
    service_results: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    dependency_results: Dict[str, Any] = field(default_factory=dict)
    syntax_results: Dict[str, Any] = field(default_factory=dict)
    isolation_scores: Dict[str, float] = field(default_factory=dict)


@dataclass
class RunArtifacts:
    analysis: RepoAnalysis
    architecture: ArchitectureProposal
    outcome: RefactorOutcome
    validation: ValidationReport

    def to_dict(self) -> Dict[str, Any]:
        return {
            "analysis": asdict(self.analysis),
            "architecture": asdict(self.architecture),
            "outcome": asdict(self.outcome),
            "validation": asdict(self.validation),
        }