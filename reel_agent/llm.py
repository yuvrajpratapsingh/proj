"""Thin Claude wrapper: text, strict-JSON (self-repairing), and vision input."""
from __future__ import annotations
import base64, json, re
from pathlib import Path
from .core import log


def parse_json(raw: str):
    raw = re.sub(r"^```(?:json)?|```$", "", raw.strip(), flags=re.M).strip()
    i, j = raw.find("{"), raw.rfind("}")
    if i < 0 or j < 0:
        raise ValueError("no JSON object found")
    return json.loads(raw[i:j + 1])


class LLM:
    def __init__(self, cfg):
        import anthropic
        self.c = anthropic.Anthropic()
        self.model = cfg.llm_model

    def text(self, system, user, images=(), max_tokens=6000):
        content = []
        for p in images:
            content.append({"type": "image", "source": {
                "type": "base64", "media_type": "image/jpeg",
                "data": base64.b64encode(Path(p).read_bytes()).decode()}})
        content.append({"type": "text", "text": user})
        r = self.c.messages.create(model=self.model, max_tokens=max_tokens, system=system,
                                   messages=[{"role": "user", "content": content}])
        return "".join(b.text for b in r.content if b.type == "text")

    def json(self, stage, system, user, images=(), max_tokens=6000):
        system += "\n\nReply with ONE valid JSON object only. No markdown fences, no commentary."
        for attempt in range(3):
            raw = self.text(system, user, images, max_tokens)
            try:
                return parse_json(raw)
            except ValueError as e:
                log.warning("[%s] invalid JSON (%s), retrying", stage, e)
                user += "\n\nYour previous reply was not valid JSON. Return only the JSON object."
        raise RuntimeError(f"LLM returned invalid JSON 3x at stage {stage}")
