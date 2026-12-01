"""In-memory synthetic text quality example for pinned smolagents 1.21.2."""
import json

from smolagents.tools import Tool


class DocumentQualityTool(Tool):
    name = "document_quality"
    description = "Count characters and nonempty lines in literal synthetic text."
    inputs = {"text": {"type": "string", "description": "Synthetic text"}}
    output_type = "string"

    def forward(self, text: str) -> str:
        if not isinstance(text, str):
            raise TypeError("text must be a string")
        if len(text) > 4096:
            raise ValueError("text exceeds 4096 characters")
        nonempty = sum(bool(line.strip()) for line in text.splitlines())
        return json.dumps(
            {"character_count": len(text), "nonempty_lines": nonempty,
             "status": "ok" if nonempty else "empty"},
            separators=(",", ":"),
        )
