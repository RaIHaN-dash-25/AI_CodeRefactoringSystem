from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any, Dict, List
from urllib.request import Request, urlopen


PROJECT_ROOT = Path(__file__).resolve().parents[1]
CACHE_DIR = PROJECT_ROOT / "result" / "cache"
CACHE_FILE = CACHE_DIR / "llm_cache.json"


class LLMCallLog:
    _calls: List[Dict[str, Any]] = []

    @classmethod
    def add(cls, payload: Dict[str, Any]) -> None:
        cls._calls.append(payload)

    @classmethod
    def dump(cls) -> List[Dict[str, Any]]:
        return list(cls._calls)

    @classmethod
    def clear(cls) -> None:
        cls._calls.clear()


def _load_local_env() -> None:
    env_path = PROJECT_ROOT / ".env"
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


class GeminiLLM:
    def __init__(self) -> None:
        _load_local_env()
        self.api_key = os.getenv("GEMINI_API_KEY", os.getenv("GOOGLE_API_KEY", "")).strip()
        self.model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()
        self.base_url = os.getenv(
            "GEMINI_BASE_URL",
            "https://generativelanguage.googleapis.com/v1beta",
        ).rstrip("/")
        self.timeout = int(os.getenv("GEMINI_TIMEOUT_SECONDS", "45"))
        self.use_llm = os.getenv("USE_LLM", "true").lower() == "true"
        self.cache_enabled = os.getenv("LLM_CACHE", "true").lower() == "true"
        self.temperature = float(os.getenv("GEMINI_TEMPERATURE", "0.2"))
        self.max_output_tokens = int(os.getenv("GEMINI_MAX_OUTPUT_TOKENS", "2048"))

    @property
    def enabled(self) -> bool:
        return self.use_llm and bool(self.api_key)

    def suggest(
        self,
        prompt: str,
        system_instruction: str = "",
        bypass_cache: bool = False,
    ) -> str:
        if not self.enabled:
            print("GEMINI NOT ENABLED")
            LLMCallLog.add({
                "status": "no_key_or_disabled",
                "model": self.model,
                "prompt_preview": prompt[:200],
                "bypass_cache": bypass_cache,
            })
            return ""

        cache_key = self._cache_key(prompt, system_instruction)

        if self.cache_enabled and not bypass_cache:
            cached = self._cache_get(cache_key)
            if cached is not None:
                print("⚡ GEMINI CACHE HIT")
                LLMCallLog.add({
                    "status": "cache_hit",
                    "model": self.model,
                    "prompt_preview": prompt[:200],
                    "response_preview": cached[:200],
                    "bypass_cache": bypass_cache,
                })
                return cached

        if bypass_cache:
            print("GEMINI API CALLED (CACHE BYPASSED)")
            LLMCallLog.add({
                "status": "cache_bypassed",
                "model": self.model,
                "prompt_preview": prompt[:200],
            })
        else:
            print("GEMINI API CALLED")

        payload: Dict[str, Any] = {
            "contents": [
                {
                    "role": "user",
                    "parts": [{"text": prompt}],
                }
            ],
            "generationConfig": {
                "temperature": self.temperature,
                "maxOutputTokens": self.max_output_tokens,
            },
        }

        if system_instruction:
            payload["systemInstruction"] = {
                "parts": [{"text": system_instruction}]
            }

        url = f"{self.base_url}/models/{self.model}:generateContent?key={self.api_key}"

        try:
            req = Request(
                url,
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )

            with urlopen(req, timeout=self.timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))

            text = self._extract_text(data)

            if self.cache_enabled and not bypass_cache and text:
                self._cache_set(cache_key, text)

            LLMCallLog.add({
                "status": "success",
                "model": self.model,
                "prompt_preview": prompt[:200],
                "response_preview": text[:200],
                "bypass_cache": bypass_cache,
            })

            return text

        except Exception as e:
            print("GEMINI ERROR:", e)
            LLMCallLog.add({
                "status": "error",
                "model": self.model,
                "error": str(e),
                "prompt_preview": prompt[:200],
                "bypass_cache": bypass_cache,
            })
            return ""

    def suggest_json(
        self,
        prompt: str,
        system_instruction: str = "",
        bypass_cache: bool = False,
    ) -> dict:
        text = self.suggest(
            prompt=prompt,
            system_instruction=(system_instruction + "\nReturn valid JSON only. Do not wrap it in markdown.").strip(),
            bypass_cache=bypass_cache,
        )

        if not text:
            return {}

        text = text.strip()

        if text.startswith("```"):
            stripped = text.strip("`")
            if stripped.startswith("json"):
                text = stripped[4:].strip()
            else:
                text = stripped

        try:
            return json.loads(text)
        except Exception:
            start = text.find("{")
            end = text.rfind("}")
            if start != -1 and end != -1 and end > start:
                try:
                    return json.loads(text[start:end + 1])
                except Exception:
                    return {}
            return {}

    def _extract_text(self, payload: Dict[str, Any]) -> str:
        candidates = payload.get("candidates", [])
        texts = []

        for c in candidates:
            parts = c.get("content", {}).get("parts", [])
            for p in parts:
                if "text" in p:
                    texts.append(p["text"])

        return "\n".join(texts).strip()

    def _cache_key(self, prompt: str, system_instruction: str) -> str:
        raw = json.dumps(
            {
                "model": self.model,
                "prompt": prompt,
                "system_instruction": system_instruction,
                "temperature": self.temperature,
                "max_output_tokens": self.max_output_tokens,
            },
            sort_keys=True,
        )
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def _cache_load(self) -> Dict[str, str]:
        if not CACHE_FILE.exists():
            return {}
        try:
            return json.loads(CACHE_FILE.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def _cache_save(self, cache: Dict[str, str]) -> None:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        CACHE_FILE.write_text(json.dumps(cache, indent=2), encoding="utf-8")

    def _cache_get(self, key: str) -> str | None:
        cache = self._cache_load()
        return cache.get(key)

    def _cache_set(self, key: str, value: str) -> None:
        cache = self._cache_load()
        cache[key] = value
        self._cache_save(cache)