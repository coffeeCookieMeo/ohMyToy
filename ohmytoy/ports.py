"""Contracts shared by application code and device adapters."""
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class PreviewNotice:
    """Diagnostic data for a local preview. Contains no hardware command."""
    seq: int
    source: str
    details: tuple[tuple[str, int], ...]


class PreviewOutput(Protocol):
    def offer_preview(self, notice: PreviewNotice) -> bool:
        """Queue locally if available. Never buffer for a later connection."""
        ...
