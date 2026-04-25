from __future__ import annotations

import ast
import json
import subprocess
from pathlib import Path
from typing import Dict, List, Set, Tuple

from engine.llm import GeminiLLM
from engine.models import ArchitectureProposal, RepoAnalysis, RefactorOutcome, ValidationReport


class TestAgent:
    name = "test_agent"

    def __init__(self) -> None:
        self.llm = GeminiLLM()

    def run(
        self,
        analysis: RepoAnalysis,
        proposal: ArchitectureProposal,
        outcome: RefactorOutcome,
    ) -> ValidationReport:
        final_project = Path(outcome.final_project_path)

        checks: Dict[str, bool] = {
            "final_project_exists": final_project.exists(),
            "gateway_exists": (final_project / "gateway" / "gateway.py").exists(),
            "service_index_exists": (final_project / "meta" / "service_index.json").exists(),
            "at_least_one_service": outcome.service_count > 0,
            "copied_some_files": outcome.copied_files > 0,
        }

        messages: List[str] = []
        raw_test_output = ""

        service_results = self._validate_services(final_project, proposal)
        dependency_results = self._check_cross_service_dependencies(final_project)
        syntax_results = self._check_python_syntax_and_imports(final_project)

        self._merge_high_level_checks(checks, service_results, dependency_results, syntax_results)

        messages.extend(self._service_messages(service_results))
        messages.extend(self._dependency_messages(dependency_results))
        messages.extend(self._syntax_messages(syntax_results))

        test_command = analysis.settings.get("test_command", "") if isinstance(analysis.settings, dict) else ""
        test_command_succeeded = False

        if test_command:
            try:
                result = subprocess.run(
                    test_command,
                    cwd=analysis.repo_root,
                    shell=True,
                    capture_output=True,
                    text=True,
                    timeout=120,
                )
                test_command_succeeded = result.returncode == 0
                raw_test_output = ((result.stdout or "") + "\n" + (result.stderr or "")).strip()
                messages.append("Source repo test command executed.")
                if raw_test_output:
                    messages.append("Source test output tail:\n" + raw_test_output[-1200:])
            except Exception as exc:
                raw_test_output = str(exc)
                messages.append(f"Source repo test command failed to execute: {exc}")
        else:
            messages.append("No repo-specific test command configured; deterministic validation only.")

        generated_smoke = self._run_generated_project_smoke(final_project)
        checks["generated_project_smoke_passed"] = generated_smoke["passed"]
        messages.extend(generated_smoke["messages"])

        blocked = [s.service_name for s in proposal.services if s.vetoed]
        if blocked:
            messages.append("Blocked services: " + ", ".join(blocked))

        isolation = self._build_service_isolation_scores(service_results, dependency_results, syntax_results)
        for service_name, score in isolation.items():
            messages.append(f"Service isolation score [{service_name}]: {score:.3f}")

        needs_llm = (
            blocked
            or not all(checks.values())
            or (bool(test_command) and not test_command_succeeded)
            or not generated_smoke["passed"]
        )

        if self.llm.enabled and needs_llm:
            llm_diagnosis = self._llm_diagnosis(
                analysis=analysis,
                proposal=proposal,
                checks=checks,
                service_results=service_results,
                dependency_results=dependency_results,
                syntax_results=syntax_results,
                raw_test_output=raw_test_output,
                test_command_succeeded=test_command_succeeded,
                isolation=isolation,
            )
            if llm_diagnosis:
                messages.append("LLM diagnosis: " + llm_diagnosis)

        if self.llm.enabled and not needs_llm:
            proposal.notes.append("Test Agent skipped Gemini because deterministic validation passed cleanly.")
        elif self.llm.enabled and needs_llm:
            proposal.notes.append("Test Agent used Gemini for failure diagnosis.")
        else:
            proposal.notes.append("Test Agent used deterministic validation because Gemini was unavailable.")

        passed = (
            all(checks.values())
            and (test_command_succeeded or not test_command)
        )

        return ValidationReport(
            passed=passed,
            checks=checks,
            messages=messages,
            test_command=test_command,
            test_command_succeeded=test_command_succeeded,
            service_results=service_results,
            dependency_results=dependency_results,
            syntax_results=syntax_results,
            isolation_scores=isolation,
        )

    def _validate_services(self, final_project: Path, proposal: ArchitectureProposal) -> Dict[str, Dict[str, object]]:
        services_dir = final_project / "services"
        results: Dict[str, Dict[str, object]] = {}

        for service in proposal.services:
            service_dir = services_dir / service.service_name
            py_files = list(service_dir.rglob("*.py")) if service_dir.exists() else []
            manifest_candidates = [
                service_dir / "manifest.json",
                service_dir / "service.json",
                service_dir / "meta.json",
            ]

            has_manifest = any(p.exists() for p in manifest_candidates)
            has_files = len(py_files) > 0
            exists = service_dir.exists()

            entrypoint_candidates = [
                service_dir / "app.py",
                service_dir / "main.py",
                service_dir / "routes.py",
                service_dir / "__init__.py",
            ]
            has_entrypoint_candidate = any(p.exists() for p in entrypoint_candidates)

            results[service.service_name] = {
                "exists": exists,
                "has_files": has_files,
                "file_count": len(py_files),
                "has_manifest": has_manifest,
                "has_entrypoint_candidate": has_entrypoint_candidate,
                "vetoed": bool(service.vetoed),
                "depends_on_count": len(service.depends_on or []),
            }

        return results

    def _check_cross_service_dependencies(self, final_project: Path) -> Dict[str, object]:
        services_dir = final_project / "services"
        if not services_dir.exists():
            return {
                "passed": False,
                "violations": [],
                "service_outbound_counts": {},
            }

        service_names = sorted([p.name for p in services_dir.iterdir() if p.is_dir()])
        violations: List[Dict[str, str]] = []
        outbound_counts: Dict[str, int] = {name: 0 for name in service_names}

        for service_name in service_names:
            service_dir = services_dir / service_name
            for py_file in service_dir.rglob("*.py"):
                try:
                    tree = ast.parse(py_file.read_text(encoding="utf-8"))
                except Exception:
                    continue

                for node in ast.walk(tree):
                    if isinstance(node, ast.Import):
                        for alias in node.names:
                            imported = alias.name.split(".")[0]
                            if imported in service_names and imported != service_name:
                                outbound_counts[service_name] += 1
                                violations.append({
                                    "service": service_name,
                                    "file": str(py_file.relative_to(final_project)),
                                    "kind": "import",
                                    "target": imported,
                                })

                    elif isinstance(node, ast.ImportFrom):
                        if node.module:
                            imported = node.module.split(".")[0]
                            if imported in service_names and imported != service_name:
                                outbound_counts[service_name] += 1
                                violations.append({
                                    "service": service_name,
                                    "file": str(py_file.relative_to(final_project)),
                                    "kind": "from_import",
                                    "target": imported,
                                })

        return {
            "passed": len(violations) == 0,
            "violations": violations,
            "service_outbound_counts": outbound_counts,
        }

    def _check_python_syntax_and_imports(self, final_project: Path) -> Dict[str, object]:
        syntax_errors: List[Dict[str, str]] = []
        unresolved_like_imports: List[Dict[str, str]] = []
        python_files = list(final_project.rglob("*.py"))

        allowed_roots = {"shared", "gateway", "services", "meta"}

        for py_file in python_files:
            rel = str(py_file.relative_to(final_project))
            try:
                source = py_file.read_text(encoding="utf-8")
                tree = ast.parse(source)
            except Exception as exc:
                syntax_errors.append({
                    "file": rel,
                    "error": str(exc),
                })
                continue

            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom):
                    if node.module and node.level == 0:
                        root = node.module.split(".")[0]
                        if root in {"main", "src", "app", "monolith"}:
                            unresolved_like_imports.append({
                                "file": rel,
                                "module": node.module,
                                "reason": "looks like monolith-era import",
                            })
                elif isinstance(node, ast.Import):
                    for alias in node.names:
                        root = alias.name.split(".")[0]
                        if root in {"main", "src", "app", "monolith"}:
                            unresolved_like_imports.append({
                                "file": rel,
                                "module": alias.name,
                                "reason": "looks like monolith-era import",
                            })

        return {
            "passed": len(syntax_errors) == 0 and len(unresolved_like_imports) == 0,
            "syntax_errors": syntax_errors,
            "unresolved_like_imports": unresolved_like_imports,
            "python_file_count": len(python_files),
            "allowed_roots": sorted(allowed_roots),
        }

    def _run_generated_project_smoke(self, final_project: Path) -> Dict[str, object]:
        messages: List[str] = []

        if not final_project.exists():
            return {
                "passed": False,
                "messages": ["Generated project smoke check skipped because final project does not exist."],
            }

        python_files = list(final_project.rglob("*.py"))
        if not python_files:
            return {
                "passed": False,
                "messages": ["Generated project smoke check failed: no Python files found in final project."],
            }

        messages.append(f"Generated project smoke check inspected {len(python_files)} Python files.")
        return {
            "passed": True,
            "messages": messages,
        }

    def _merge_high_level_checks(
        self,
        checks: Dict[str, bool],
        service_results: Dict[str, Dict[str, object]],
        dependency_results: Dict[str, object],
        syntax_results: Dict[str, object],
    ) -> None:
        checks["all_services_exist"] = all(
            bool(info.get("exists")) for info in service_results.values()
        ) if service_results else False

        checks["all_services_have_files"] = all(
            bool(info.get("has_files")) for info in service_results.values()
        ) if service_results else False

        checks["all_services_have_entrypoint_candidate"] = all(
            bool(info.get("has_entrypoint_candidate")) for info in service_results.values()
        ) if service_results else False

        checks["no_cross_service_dependency_violations"] = bool(dependency_results.get("passed", False))
        checks["python_syntax_clean"] = len(syntax_results.get("syntax_errors", [])) == 0
        checks["no_monolith_style_imports"] = len(syntax_results.get("unresolved_like_imports", [])) == 0

    def _service_messages(self, service_results: Dict[str, Dict[str, object]]) -> List[str]:
        messages: List[str] = []
        for service_name, info in service_results.items():
            messages.append(
                "Service validation "
                f"[{service_name}]: exists={info['exists']}, "
                f"has_files={info['has_files']}, "
                f"file_count={info['file_count']}, "
                f"has_manifest={info['has_manifest']}, "
                f"has_entrypoint_candidate={info['has_entrypoint_candidate']}, "
                f"vetoed={info['vetoed']}"
            )
        return messages

    def _dependency_messages(self, dependency_results: Dict[str, object]) -> List[str]:
        messages: List[str] = []
        violations = dependency_results.get("violations", [])
        outbound = dependency_results.get("service_outbound_counts", {})

        messages.append(f"Cross-service dependency violations: {len(violations)}")
        if outbound:
            messages.append("Outbound dependency counts: " + json.dumps(outbound, sort_keys=True))

        for item in violations[:20]:
            messages.append(
                f"Violation: service={item['service']}, file={item['file']}, "
                f"kind={item['kind']}, target={item['target']}"
            )
        return messages

    def _syntax_messages(self, syntax_results: Dict[str, object]) -> List[str]:
        messages: List[str] = []
        syntax_errors = syntax_results.get("syntax_errors", [])
        unresolved_like_imports = syntax_results.get("unresolved_like_imports", [])

        messages.append(f"Generated Python files inspected: {syntax_results.get('python_file_count', 0)}")
        messages.append(f"Syntax errors found: {len(syntax_errors)}")
        messages.append(f"Monolith-style import warnings: {len(unresolved_like_imports)}")

        for item in syntax_errors[:20]:
            messages.append(f"Syntax error: file={item['file']}, error={item['error']}")

        for item in unresolved_like_imports[:20]:
            messages.append(
                f"Import warning: file={item['file']}, module={item['module']}, reason={item['reason']}"
            )

        return messages

    def _build_service_isolation_scores(
        self,
        service_results: Dict[str, Dict[str, object]],
        dependency_results: Dict[str, object],
        syntax_results: Dict[str, object],
    ) -> Dict[str, float]:
        outbound = dependency_results.get("service_outbound_counts", {})
        import_warnings = syntax_results.get("unresolved_like_imports", [])

        warnings_per_service: Dict[str, int] = {name: 0 for name in service_results.keys()}
        for item in import_warnings:
            file_path = item.get("file", "")
            parts = Path(file_path).parts
            if len(parts) >= 2 and parts[0] == "services":
                service_name = parts[1]
                if service_name in warnings_per_service:
                    warnings_per_service[service_name] += 1

        scores: Dict[str, float] = {}
        for service_name, info in service_results.items():
            score = 1.0

            if not info.get("exists"):
                score -= 0.40
            if not info.get("has_files"):
                score -= 0.30
            if not info.get("has_entrypoint_candidate"):
                score -= 0.10
            if info.get("vetoed"):
                score -= 0.15

            score -= min(0.25, 0.03 * int(outbound.get(service_name, 0)))
            score -= min(0.20, 0.04 * int(warnings_per_service.get(service_name, 0)))

            scores[service_name] = round(max(0.0, min(1.0, score)), 3)

        return scores

    def _llm_diagnosis(
        self,
        analysis: RepoAnalysis,
        proposal: ArchitectureProposal,
        checks: Dict[str, bool],
        service_results: Dict[str, Dict[str, object]],
        dependency_results: Dict[str, object],
        syntax_results: Dict[str, object],
        raw_test_output: str,
        test_command_succeeded: bool,
        isolation: Dict[str, float],
    ) -> str:
        prompt = (
            "Review this refactoring validation state and summarize the next best fix.\n"
            "Return 3-5 concise sentences only.\n\n"
            f"Primary language: {analysis.primary_language}\n"
            f"Frameworks: {analysis.detected_frameworks}\n"
            f"Checks: {checks}\n"
            f"Blocked services: {[s.service_name for s in proposal.services if s.vetoed]}\n"
            f"Service results: {service_results}\n"
            f"Dependency results: {dependency_results}\n"
            f"Syntax results: {syntax_results}\n"
            f"Isolation scores: {isolation}\n"
            f"Test command succeeded: {test_command_succeeded}\n"
            f"Test output tail: {raw_test_output[-2500:]}\n"
        )
        return self.llm.suggest(
            prompt,
            "Act as a senior software test lead focused on validating monolith-to-microservice migrations.",
            bypass_cache=True,
        )