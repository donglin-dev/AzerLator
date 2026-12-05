import re

LINE_BREAKING = re.compile(
    r"(?:\s|[\x00-\x1f\x7f-\x9f\u061c\u200e\u200f\u2028-\u202e\u2066-\u2069\ud800-\udfff])+",
)
ELLIPSIS = "…"


def single_line(text: str, limit: int | None = None) -> str:
    line = LINE_BREAKING.sub(" ", text).strip()
    if limit is not None and len(line) > limit:
        return line[:limit - len(ELLIPSIS)] + ELLIPSIS
    return line
