"""Compatibility imports for existing PBZ scripts. New callers use PBZSession."""
from adapters.pbz import DEFAULT_BINDINGS, report_drop
from ohmytoy.devices.coyote import CoyoteConnection, Simulation, interfaces
from ohmytoy.events import EventAdapter
from ohmytoy.feedback import preview_handlers
from ohmytoy.journal import Journal

__all__ = ["Link", "Journal", "Simulation", "interfaces"]


class Link(CoyoteConnection):
    def hit(self, sample, event, origin):
        adapter = EventAdapter("pbz", origin, DEFAULT_BINDINGS, preview_handlers(self))
        report_drop(adapter, self.log, self.mode, sample.seq, event["damage"], sample.hp)
