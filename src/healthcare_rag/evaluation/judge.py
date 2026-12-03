"""Faithfulness judge: a larger local model checks whether each answer sentence is supported.

Uses a different, stronger model than the one that wrote the answer (default qwen2.5:7b in
Ollama), so the generator is not grading itself. An LLM judge is an approximation: treat its
scores as a strong signal, and read the flagged sentences yourself.
"""
from __future__ import annotations

import json

from healthcare_rag import config

JUDGE_SYSTEM = """You are a strict fact-checker for a medical information assistant.
Decide whether a STATEMENT is fully supported by the SOURCES.
- Supported: every fact in the statement (numbers, units, substances, conditions, time periods) is stated in the sources or follows directly from them.
- Translation between Arabic and English is fine; judge the meaning.
- A different substance or unit (for example "salt" instead of "sodium") makes it NOT supported.
- Generic safety advice such as "consult your doctor" counts as supported.
Reply only with JSON: {"supported": true or false, "reason": "<short reason>"}"""


class OllamaJudge:
    def __init__(self, model_name: str = config.JUDGE_MODEL, host: str = config.OLLAMA_HOST):
        import ollama

        self.client = ollama.Client(host=host)
        self.model_name = model_name

    def available(self) -> bool:
        try:
            names = [m.model for m in self.client.list().models]
        except Exception:
            return False
        return any(n == self.model_name or n.startswith(self.model_name + ":") for n in names)

    def check(self, statement: str, sources: str) -> tuple[bool, str]:
        response = self.client.chat(
            model=self.model_name,
            messages=[{"role": "system", "content": JUDGE_SYSTEM},
                      {"role": "user", "content": f"SOURCES:\n{sources}\n\nSTATEMENT:\n{statement}"}],
            format="json",
            options={"temperature": 0, "num_ctx": 8192},
            keep_alive="5m",
        )
        try:
            data = json.loads(response.message.content)
            return bool(data.get("supported")), str(data.get("reason", ""))
        except (json.JSONDecodeError, AttributeError):
            return False, f"unparseable judge output: {response.message.content[:80]!r}"

    def unload(self) -> None:
        self.client.chat(model=self.model_name, messages=[], keep_alive=0)
