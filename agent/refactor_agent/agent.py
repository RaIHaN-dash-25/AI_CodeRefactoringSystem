from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import List, Set

from engine.llm import GeminiLLM
from engine.models import ArchitectureProposal, RefactorOutcome, RepoAnalysis
from engine.utils import ensure_clean_dir, safe_read_text, write_json


class RefactorAgent:
    name = "refactor_agent"

    def __init__(self) -> None:
        self.llm = GeminiLLM()
        self.max_snippets = int(os.getenv("LLM_MAX_SERVICE_SNIPPETS", "2"))
        self.max_chars = int(os.getenv("LLM_MAX_SNIPPET_CHARS", "1200"))
        self.refactor_only_complex = os.getenv("LLM_REFACTOR_ONLY_COMPLEX", "true").lower() == "true"
        self.skip_docs = os.getenv("LLM_SKIP_DOCS", "true").lower() == "true"
        self.skip_test_only = os.getenv("LLM_SKIP_TEST_ONLY", "true").lower() == "true"

    def run(self, analysis: RepoAnalysis, proposal: ArchitectureProposal, outcome_dir: Path) -> RefactorOutcome:
        final_project = outcome_dir / "final_project"
        ensure_clean_dir(final_project)

        services_root = final_project / "services"
        shared_root = final_project / "shared"
        meta_root = final_project / "meta"
        gateway_root = final_project / "gateway"
        services_root.mkdir(parents=True, exist_ok=True)
        shared_root.mkdir(parents=True, exist_ok=True)
        meta_root.mkdir(parents=True, exist_ok=True)
        gateway_root.mkdir(parents=True, exist_ok=True)

        repo_root = Path(analysis.repo_root)
        copied_files = 0
        shared_files_count = 0
        generated_files: List[str] = []

        shared_set = set(analysis.shared_files)
        assigned: Set[str] = set()
        service_manifests = []

        llm_used_any = False
        llm_fallback_any = False

        for service in proposal.services:
            service_dir = services_root / service.service_name / "src"
            service_dir.mkdir(parents=True, exist_ok=True)
            copied_here = 0

            for rel_path in service.files:
                src_path = repo_root / rel_path
                if rel_path in shared_set:
                    continue

                target_path = service_dir / rel_path
                target_path.parent.mkdir(parents=True, exist_ok=True)

                if src_path.exists():
                    shutil.copy2(src_path, target_path)
                    copied_files += 1
                    copied_here += 1
                    assigned.add(rel_path)

            llm_notes = ""
            if self._should_use_llm_for_service(service):
                llm_notes = self._llm_refactor_artifacts(analysis, service)

            if llm_notes:
                llm_used_any = True
            elif self.llm.enabled and self._should_use_llm_for_service(service):
                llm_fallback_any = True

            manifest_path = services_root / service.service_name / "service_manifest.json"
            manifest = {
                "service_name": service.service_name,
                "depends_on": service.depends_on,
                "vetoed": service.vetoed,
                "veto_reason": service.veto_reason,
                "copied_files": copied_here,
                "rationale": service.rationale,
                "llm_used": bool(llm_notes),
                "llm_refactor_notes_file": "llm_refactor_notes.md" if llm_notes else "",
            }
            write_json(manifest_path, manifest)
            generated_files.append(str(manifest_path.relative_to(final_project)))
            service_manifests.append(manifest)

            if llm_notes:
                notes_path = services_root / service.service_name / "llm_refactor_notes.md"
                notes_path.write_text(llm_notes, encoding="utf-8")
                generated_files.append(str(notes_path.relative_to(final_project)))

        for rel_path in analysis.shared_files:
            src_path = repo_root / rel_path
            target_path = shared_root / rel_path
            target_path.parent.mkdir(parents=True, exist_ok=True)

            if src_path.exists():
                shutil.copy2(src_path, target_path)
                copied_files += 1
                shared_files_count += 1
                assigned.add(rel_path)

        unassigned = sorted({node.path for node in analysis.files} - assigned)
        overflow_dir = final_project / "unassigned"

        for rel_path in unassigned:
            src_path = repo_root / rel_path
            target_path = overflow_dir / rel_path
            target_path.parent.mkdir(parents=True, exist_ok=True)

            if src_path.exists():
                shutil.copy2(src_path, target_path)
                copied_files += 1

        gateway_manifest = {
            "strategy": "strangler-fig",
            "routes": {f"/{s.service_name}/*": f"services/{s.service_name}" for s in proposal.services},
            "shared_path": "shared/",
            "notes": proposal.notes,
        }
        write_json(gateway_root / "routes.json", gateway_manifest)

        gateway_code = self._gateway_stub(proposal)
        (gateway_root / "gateway.py").write_text(gateway_code, encoding="utf-8")
        generated_files.extend(["gateway/routes.json", "gateway/gateway.py"])

        migration_plan = self._migration_plan(proposal)
        (meta_root / "migration_plan.md").write_text(migration_plan, encoding="utf-8")
        write_json(meta_root / "service_index.json", service_manifests)
        generated_files.extend(["meta/migration_plan.md", "meta/service_index.json"])

        if self.llm.enabled:
            strategy_text = self._llm_migration_strategy(analysis, proposal)
            if strategy_text:
                llm_used_any = True
                strategy_path = meta_root / "llm_strategy.md"
                strategy_path.write_text(strategy_text, encoding="utf-8")
                generated_files.append("meta/llm_strategy.md")
            else:
                llm_fallback_any = True

        if llm_used_any and not llm_fallback_any:
            proposal.notes.append("Refactor Agent used Gemini for refactor guidance and migration notes.")
        elif self.llm.enabled and llm_fallback_any:
            proposal.notes.append("Refactor Agent used Gemini, but fallback was required for some outputs.")
        else:
            proposal.notes.append("Refactor Agent used deterministic file generation because Gemini was unavailable.")

        return RefactorOutcome(
            final_project_path=str(final_project),
            copied_files=copied_files,
            shared_files=shared_files_count,
            service_count=len(proposal.services),
            generated_files=generated_files,
        )

    def _should_use_llm_for_service(self, service) -> bool:
        files = service.files
        lower_files = [f.lower() for f in files]

        if self.skip_docs and all(
            f.endswith((".md", ".txt", ".yml", ".yaml", ".json", ".gradle")) for f in lower_files
        ):
            return False

        if self.skip_test_only and lower_files and all(
            "/test/" in f or f.endswith("tests.java") or f.endswith("test.java") or f.endswith(".md")
            for f in lower_files
        ):
            return False

        if self.refactor_only_complex:
            return service.vetoed or len(files) >= 8 or len(service.depends_on) >= 2

        return True

    def _migration_plan(self, proposal: ArchitectureProposal) -> str:
        lines = ["# Migration plan", "", "## Ordered extraction"]
        for idx, service_name in enumerate(proposal.extraction_order, start=1):
            service = next((s for s in proposal.services if s.service_name == service_name), None)
            if service is None:
                continue
            suffix = f" - BLOCKED: {service.veto_reason}" if service.vetoed else " - allowed"
            lines.append(f"{idx}. {service.service_name}{suffix}")
        lines.append("")
        lines.append("## Notes")
        lines.extend([f"- {note}" for note in proposal.notes])
        return "\n".join(lines) + "\n"

    def _gateway_stub(self, proposal: ArchitectureProposal) -> str:
        routes = {f"/{s.service_name}": s.service_name for s in proposal.services}
        body = [
            "ROUTES = " + repr(routes),
            "",
            "def resolve_route(path: str) -> str:",
            "    for prefix, service in ROUTES.items():",
            "        if path.startswith(prefix):",
            "            return service",
            "    return 'monolith-fallback'",
            "",
        ]
        return "\n".join(body)

    def _llm_refactor_artifacts(self, analysis: RepoAnalysis, service) -> str:
        repo_root = Path(analysis.repo_root)
        snippets = []

        selected_files = service.files[: self.max_snippets]
        for rel_path in selected_files:
            text = safe_read_text(repo_root / rel_path)[: self.max_chars]
            if text:
                snippets.append(f"FILE: {rel_path}\n{text}")

        if not snippets:
            return ""

        prompt = (
            "Give practical refactoring notes for extracting this service.\n"
            "Do not invent files.\n"
            "Return markdown only.\n\n"
            f"Service: {service.service_name}\n"
            f"Depends on: {service.depends_on}\n"
            f"Files: {selected_files}\n\n"
            + "\n\n".join(snippets)
        )

        return self.llm.suggest(prompt, "Act as a senior refactoring engineer.")

    def _llm_migration_strategy(self, analysis: RepoAnalysis, proposal: ArchitectureProposal) -> str:
        prompt = (
            "Summarize the migration strategy in markdown.\n"
            f"Primary language: {analysis.primary_language}\n"
            f"Frameworks: {analysis.detected_frameworks}\n"
            f"Ordered extraction: {proposal.extraction_order}\n"
            f"Blocked services: {[s.service_name for s in proposal.services if s.vetoed]}\n"
            "Use sections: rollout strategy, blockers, shared contract plan, validation checkpoints."
        )
        return self.llm.suggest(prompt, "Be concise and implementation-focused.")