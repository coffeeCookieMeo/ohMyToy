"""Map game-owned Python objects to named framework events, one stream at a time."""
from collections import defaultdict, deque
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True)
class FrameworkEvent:
    name: str
    game: str
    source: str
    seq: int
    data: Mapping[str, object]


@dataclass(frozen=True)
class Binding:
    """Match exact game types. Project matched objects in declaration order."""
    target: str
    inputs: tuple[type, ...]
    mode: Literal["any", "all", "sequence"] = "all"
    within: int = 0
    project: Callable[..., Mapping[str, object]] = lambda *events: {}

    def __post_init__(self):
        object.__setattr__(self, "inputs", tuple(self.inputs))
        if not isinstance(self.target, str) or not self.target.strip() or not callable(self.project):
            raise ValueError("a binding needs a named target and a callable projection")
        if not self.inputs or not all(isinstance(kind, type) for kind in self.inputs):
            raise ValueError("a binding needs at least one game event class")
        if self.mode not in ("any", "all", "sequence"):
            raise ValueError("unknown combination mode")
        if self.mode != "sequence" and len(set(self.inputs)) != len(self.inputs):
            raise ValueError("use sequence for repeated inputs")
        if type(self.within) is not int or self.within < 0:
            raise ValueError("within must be a nonnegative sequence distance")


class _Matcher:
    def __init__(self, binding, handler):
        self.binding = binding
        self.handler = handler
        self.pending = deque(maxlen=len(binding.inputs)) if binding.mode == "sequence" else {}

    def accept(self, seq, event):
        rule = self.binding
        if len(rule.inputs) == 1 or rule.mode == "any":
            return (event,)

        # Keep only the latest candidate per input or the last N ordered inputs.
        pending = self.pending
        if rule.mode == "sequence":
            pending.append((seq, event))
            if len(pending) < len(rule.inputs) or seq - pending[0][0] > rule.within:
                return None
            matched = [item for _, item in pending]
            if tuple(map(type, matched)) != rule.inputs:
                return None
        else:
            pending[type(event)] = (seq, event)
            if len(pending) < len(rule.inputs) or any(seq - n > rule.within for n, _ in pending.values()):
                return None
            matched = [pending[kind][1] for kind in rule.inputs]
        pending.clear()
        return matched


class EventAdapter:
    """One instance per game run and source. Submit all events of a tick together."""
    def __init__(self, game: str, source: str, bindings: tuple[Binding, ...],
                 handlers: Mapping[str, Callable[[FrameworkEvent], None]]):
        self.game = game
        self.source = source
        self._routes = defaultdict(list)
        for rule in bindings:
            handler = handlers.get(rule.target)
            if not callable(handler):
                raise ValueError(f"unregistered framework event: {rule.target!r}")
            matcher = _Matcher(rule, handler)
            for key in set(map(id, rule.inputs)):
                self._routes[key].append(matcher)
        self._last_seq = -1

    def reset(self):
        self._last_seq = -1
        for matchers in self._routes.values():
            for matcher in matchers:
                matcher.pending.clear()

    def feed(self, seq: int, *events: object) -> tuple[FrameworkEvent, ...]:
        if type(seq) is not int or seq < 0:
            raise ValueError("seq must be a nonnegative integer")
        if seq <= self._last_seq:
            return ()
        self._last_seq = seq
        emitted = []
        for event in events:
            for matcher in self._routes.get(id(type(event)), ()):
                matched = matcher.accept(seq, event)
                if matched is None:
                    continue
                rule = matcher.binding
                data = dict(rule.project(*matched))
                message = FrameworkEvent(rule.target, self.game, self.source, seq, data)
                matcher.handler(message)
                emitted.append(message)
        return tuple(emitted)
