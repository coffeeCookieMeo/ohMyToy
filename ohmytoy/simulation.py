"""Synchronous in-process preview. No driver, network or worker thread."""
from .ports import PreviewNotice


class MemoryPreview:
    """Count accepted notices and keep only the latest one for inspection."""

    def __init__(self, journal=None):
        self._journal = journal
        self.enabled = True
        self.receipts = 0
        self.last_notice: PreviewNotice | None = None

    def offer_preview(self, notice: PreviewNotice) -> bool:
        if not self.enabled:
            return False
        self.last_notice = notice
        self.receipts += 1
        if self._journal is not None:
            self._journal.write("mock.ack", seq=notice.seq, source=notice.source, mode="memory")
        return True
