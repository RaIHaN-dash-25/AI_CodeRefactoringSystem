from __future__ import annotations

import os
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Dict, List, Set

from engine.models import FileNode, RepoAnalysis
from engine.utils import SKIP_DIRS, TEXT_EXTENSIONS, load_json_if_exists, safe_read_text


LANGUAGE_BY_EXT = {
    ".py": "python",
    ".js": "javascript",
    ".jsx": "javascript",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".java": "java",
    ".kt": "kotlin",
    ".scala": "scala",
    ".go": "go",
    ".rb": "ruby",
    ".php": "php",
    ".cs": "csharp",
}

FRAMEWORK_PATTERNS = {
    "django": ["manage.py", "django", "INSTALLED_APPS"],
    "flask": ["from flask", "Flask("],
    "fastapi": ["from fastapi", "FastAPI("],
    "express": ["express()", "from 'express'", "require('express')"],
    "spring": ["@SpringBootApplication", "spring-boot", "org.springframework"],
    "laravel": ["artisan", "laravel", "Illuminate\\"],
    "rails": ["Gemfile", "rails", "ActiveRecord"],
    "nestjs": ["@nestjs", "NestFactory"],
    "react": ["react", "jsx"],
    "angular": ["@angular/", "angular.json"],
    "vue": ["vue", "createApp("],
}

IMPORT_PATTERNS = {
    "python": [r"^\s*import\s+([\w\.]+)", r"^\s*from\s+([\w\.]+)\s+import\s+"],
    "javascript": [r"from\s+['\"]([^'\"]+)['\"]", r"require\(['\"]([^'\"]+)['\"]\)"],
    "typescript": [r"from\s+['\"]([^'\"]+)['\"]", r"require\(['\"]([^'\"]+)['\"]\)"],
    "java": [r"^\s*import\s+([\w\.\*]+);"],
    "kotlin": [r"^\s*import\s+([\w\.\*]+)"],
    "scala": [r"^\s*import\s+([\w\.\*\{\}, ]+)"],
    "go": [r"^\s*import\s+\"([^\"]+)\"", r"^\s*\"([^\"]+)\"$"],
    "ruby": [r"require_relative\s+['\"]([^'\"]+)['\"]", r"require\s+['\"]([^'\"]+)['\"]"],
    "php": [r"^\s*use\s+([\w\\]+);", r"require(?:_once)?\s*\(?['\"]([^'\"]+)['\"]\)?"],
    "csharp": [r"^\s*using\s+([\w\.]+);"],
}

DOMAIN_SKIP = {"test", "tests", "spec", "specs", "docs", "config", "configs", "scripts", "assets", "static", "public"}
NON_SERVICE_DOMAINS = {"tests", "test", "spec", "specs", "__init__", "misc", "refactor_settings"}
SHARED_TOKENS = {"common", "shared", "utils", "util", "config", "base", "core", "lib", "helpers"}
ENTRY_DIR_NAMES = ["app", "src", "services", "modules", "packages", "lib"]
DOMAIN_KEYWORDS = {
    "users": ["user", "profile", "account", "auth"],
    "orders": ["order", "cart", "checkout"],
    "payments": ["payment", "invoice", "billing", "refund"],
    "notifications": ["notify", "notification", "email", "sms"],
}
ROUTE_PATTERNS = [r"@app\.route\(['\"]([^'\"]+)['\"]", r"@router\.(?:get|post|put|delete|patch)\(['\"]([^'\"]+)['\"]"]
ENTITY_PATTERNS = [r"class\s+([A-Z][A-Za-z0-9_]+)", r"interface\s+([A-Z][A-Za-z0-9_]+)"]


def analyze_repo(repo_root: Path) -> RepoAnalysis:
    settings = load_json_if_exists(repo_root / "refactor_settings.json")
    files = _collect_files(repo_root)
    primary_language = _primary_language(files)
    frameworks = _detect_frameworks(repo_root, files)
    file_nodes = [_build_file_node(repo_root, f, settings) for f in files]
    dependency_graph = {node.path: node.imports for node in file_nodes}
    domain_groups = _group_by_domain(file_nodes, settings)
    shared_files = _shared_files(file_nodes, settings, domain_groups)
    route_inventory = {node.path: node.route_hints for node in file_nodes if node.route_hints}
    entity_inventory = {node.path: node.entity_hints for node in file_nodes if node.entity_hints}
    file_confidence = {node.path: node.confidence for node in file_nodes}
    return RepoAnalysis(
        repo_root=str(repo_root),
        primary_language=primary_language,
        detected_frameworks=frameworks,
        files=file_nodes,
        dependency_graph=dependency_graph,
        domain_groups=domain_groups,
        shared_files=shared_files,
        settings=settings,
        route_inventory=route_inventory,
        entity_inventory=entity_inventory,
        file_confidence=file_confidence,
    )


def _collect_files(repo_root: Path) -> List[Path]:
    collected: List[Path] = []
    for root, dirs, files in os.walk(repo_root):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for file_name in files:
            path = Path(root) / file_name
            if path.suffix.lower() in TEXT_EXTENSIONS | set(LANGUAGE_BY_EXT.keys()):
                collected.append(path)
    return collected


def _primary_language(files: List[Path]) -> str:
    counts = Counter(LANGUAGE_BY_EXT.get(p.suffix.lower(), "other") for p in files)
    return counts.most_common(1)[0][0] if counts else "other"


def _detect_frameworks(repo_root: Path, files: List[Path]) -> List[str]:
    combined = "\n".join(safe_read_text(p)[:2000] for p in files[:80])
    repo_listing = "\n".join(str(p.relative_to(repo_root)) for p in files)
    found = []
    for framework, patterns in FRAMEWORK_PATTERNS.items():
        haystack = f"{combined}\n{repo_listing}"
        if any(pattern in haystack for pattern in patterns):
            found.append(framework)
    return sorted(set(found))


def _build_file_node(repo_root: Path, path: Path, settings: Dict[str, object]) -> FileNode:
    rel = str(path.relative_to(repo_root))
    language = LANGUAGE_BY_EXT.get(path.suffix.lower(), "other")
    text = safe_read_text(path)
    imports = _extract_imports(text, language)
    frameworks = [fw for fw, patterns in FRAMEWORK_PATTERNS.items() if any(p in text or p in rel for p in patterns)]
    route_hints = _extract_matches(text, ROUTE_PATTERNS)
    entity_hints = _extract_matches(text, ENTITY_PATTERNS)
    domain_scores = _score_domains(rel, text, imports, route_hints, entity_hints, settings)
    domain_hint, confidence = _choose_domain(rel, domain_scores, settings)
    return FileNode(
        path=rel,
        language=language,
        framework_hints=sorted(set(frameworks)),
        imports=imports,
        size=len(text),
        domain_hint=domain_hint,
        summary=_build_summary(rel, imports, route_hints, entity_hints),
        route_hints=route_hints,
        entity_hints=entity_hints,
        domain_scores=domain_scores,
        confidence=confidence,
    )


def _extract_imports(text: str, language: str) -> List[str]:
    patterns = IMPORT_PATTERNS.get(language, [])
    found: List[str] = []
    for pattern in patterns:
        for line in text.splitlines():
            for match in re.finditer(pattern, line):
                value = (match.group(1) or "").strip()
                if value:
                    found.append(value)
    return sorted(set(found))


def _extract_matches(text: str, patterns: List[str]) -> List[str]:
    matches: List[str] = []
    for pattern in patterns:
        matches.extend([match.group(1).strip() for match in re.finditer(pattern, text)])
    return sorted(set(matches))[:20]


def _score_domains(
    rel_path: str,
    text: str,
    imports: List[str],
    route_hints: List[str],
    entity_hints: List[str],
    settings: Dict[str, object],
) -> Dict[str, float]:
    configured = settings.get("domain_keywords", {}) if isinstance(settings.get("domain_keywords"), dict) else {}
    domain_keywords = {**DOMAIN_KEYWORDS, **{k: v for k, v in configured.items() if isinstance(v, list)}}
    preferred = settings.get("preferred_domains", []) if isinstance(settings.get("preferred_domains"), list) else []
    for domain in preferred:
        domain_keywords.setdefault(str(domain), [str(domain)])

    path_tokens = set(_tokenize_path(rel_path))
    import_tokens = _tokenize_imports(imports)
    route_tokens = set(_tokenize_text(" ".join(route_hints)))
    entity_tokens = set(_tokenize_text(" ".join(entity_hints)))
    text_tokens = set(_tokenize_text(text[:4000]))

    scores: Dict[str, float] = defaultdict(float)
    for domain, keywords in domain_keywords.items():
        normalized_keywords = {str(k).lower() for k in keywords}
        scores[domain] += 0.35 * len(path_tokens & normalized_keywords)
        scores[domain] += 0.25 * len(import_tokens & normalized_keywords)
        scores[domain] += 0.20 * len(route_tokens & normalized_keywords)
        scores[domain] += 0.15 * len(entity_tokens & normalized_keywords)
        scores[domain] += 0.05 * len(text_tokens & normalized_keywords)

    fallback = _infer_domain(rel_path, settings)
    scores[fallback] += 0.6
    return {key: round(value, 4) for key, value in scores.items() if value > 0}


def _choose_domain(rel_path: str, scores: Dict[str, float], settings: Dict[str, object]) -> tuple[str, float]:
    if not scores:
        fallback = _infer_domain(rel_path, settings)
        return fallback, 0.4
    ordered = sorted(scores.items(), key=lambda item: (-item[1], item[0]))
    best_domain, best_score = ordered[0]
    next_score = ordered[1][1] if len(ordered) > 1 else 0.0
    confidence = max(0.35, min(0.99, 0.55 + (best_score - next_score)))
    return best_domain, round(confidence, 3)


def _build_summary(rel_path: str, imports: List[str], route_hints: List[str], entity_hints: List[str]) -> str:
    parts = [f"path={rel_path}"]
    if imports:
        parts.append(f"imports={imports[:4]}")
    if route_hints:
        parts.append(f"routes={route_hints[:3]}")
    if entity_hints:
        parts.append(f"entities={entity_hints[:3]}")
    return " | ".join(parts)


def _infer_domain(rel_path: str, settings: Dict[str, object]) -> str:
    preferred = set(settings.get("preferred_domains", [])) if isinstance(settings.get("preferred_domains"), list) else set()
    rel = Path(rel_path)
    parts = rel.parts
    for part in parts:
        p = part.lower()
        if p in preferred:
            return p
    if rel.name == '__init__.py' and len(parts) >= 2:
        parent = parts[-2].lower()
        if parent in ENTRY_DIR_NAMES:
            return 'misc'
        return parent
    for part in parts:
        p = part.lower()
        if p not in DOMAIN_SKIP and p not in ENTRY_DIR_NAMES and not p.startswith("."):
            if "." not in p:
                return p
    stem = rel.stem.lower()
    if stem == '__init__' and len(parts) >= 2:
        parent = parts[-2].lower()
        if parent in ENTRY_DIR_NAMES:
            return 'misc'
        return parent
    return stem


def _group_by_domain(file_nodes: List[FileNode], settings: Dict[str, object]) -> Dict[str, List[str]]:
    groups: Dict[str, List[str]] = defaultdict(list)
    preferred = set(settings.get("preferred_domains", [])) if isinstance(settings.get("preferred_domains"), list) else set()
    for node in file_nodes:
        path_lower = node.path.lower()
        if '/tests/' in f'/{path_lower}' or path_lower.startswith('tests/'):
            continue
        if node.domain_hint in NON_SERVICE_DOMAINS and node.domain_hint not in preferred:
            continue
        if path_lower.endswith('refactor_settings.json'):
            continue
        groups[node.domain_hint].append(node.path)
    return dict(sorted(groups.items(), key=lambda item: (-len(item[1]), item[0])))


def _shared_files(file_nodes: List[FileNode], settings: Dict[str, object], domain_groups: Dict[str, List[str]]) -> List[str]:
    tokens = set(settings.get("shared_tokens", [])) if isinstance(settings.get("shared_tokens"), list) else set()
    tokens |= SHARED_TOKENS
    domain_paths = {path: domain for domain, files in domain_groups.items() for path in files}
    shared = []
    for node in file_nodes:
        lowered = node.path.lower()
        token_flag = any(token in lowered.split("/") for token in tokens) or any(f"/{token}." in f"/{lowered}" for token in tokens)
        import_domains = {domain for domain in domain_groups if domain in _tokenize_imports(node.imports) and domain != domain_paths.get(node.path)}
        if token_flag or len(import_domains) >= 2:
            shared.append(node.path)
    return sorted(set(shared))


def build_domain_dependency_graph(analysis: RepoAnalysis) -> Dict[str, Set[str]]:
    domains = set(analysis.domain_groups.keys())
    domain_graph: Dict[str, Set[str]] = {d: set() for d in domains}
    path_to_domain = {path: domain for domain, files in analysis.domain_groups.items() for path in files}

    for node in analysis.files:
        src_domain = path_to_domain.get(node.path, node.domain_hint)
        if src_domain not in domains:
            continue
        import_tokens = _tokenize_imports(node.imports)
        for candidate_domain in domains:
            if candidate_domain == src_domain:
                continue
            if candidate_domain in import_tokens:
                domain_graph[src_domain].add(candidate_domain)
    return domain_graph


def _tokenize_imports(imports: List[str]) -> Set[str]:
    tokens: Set[str] = set()
    for item in imports:
        normalized = item.replace("\\", "/").replace(".", "/")
        for token in normalized.split("/"):
            cleaned = token.strip().lower()
            if cleaned and cleaned not in {"app", "src", "lib", "services", "modules"}:
                tokens.add(cleaned)
    return tokens


def _tokenize_path(path: str) -> List[str]:
    return [piece.lower() for piece in re.split(r"[/_.-]+", path) if piece]


def _tokenize_text(text: str) -> List[str]:
    return [piece.lower() for piece in re.findall(r"[A-Za-z_]+", text)]
