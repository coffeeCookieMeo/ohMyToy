"""Framework handlers. Only local diagnostic previews are currently supported."""
from .events import FrameworkEvent
from .ports import PreviewNotice, PreviewOutput

PREVIEW = "feedback.preview"


def preview_handlers(output: PreviewOutput):
    def preview(event: FrameworkEvent):
        if not all(isinstance(k, str) and type(v) is int for k, v in event.data.items()):
            raise ValueError("preview details require named integer values")
        output.offer_preview(PreviewNotice(event.seq, event.source, tuple(event.data.items())))

    return {PREVIEW: preview}
