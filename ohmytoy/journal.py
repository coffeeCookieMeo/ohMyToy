"""Local rotating event log shared by the session and connection adapters."""
import json
import logging
from logging.handlers import RotatingFileHandler
import time

_encode = json.JSONEncoder(ensure_ascii=False).encode


class Journal:
    def __init__(self, directory):
        directory.mkdir(exist_ok=True, parents=True)
        self.path = directory / "events.log"
        self.logger = logging.Logger("ohMyToy")
        self.handler = RotatingFileHandler(self.path, maxBytes=1024*1024, backupCount=2, encoding="utf-8")
        self.logger.addHandler(self.handler)

    def write(self, kind, **fields):
        row = dict(at=time.strftime("%Y-%m-%dT%H:%M:%S%z"), event=kind, **fields)
        if self.logger.isEnabledFor(logging.INFO):
            self.logger.handle(logging.LogRecord(self.logger.name, logging.INFO, __file__, 0, _encode(row), (), None))

    def close(self):
        self.handler.close()
