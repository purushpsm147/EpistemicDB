"""Provider-neutral model adapter with fail-closed caps. Only a FAKE (scripted) transport
exists; the network transport is a refusing stub. No credentials, no network, no downloads.

Protocol (provider-neutral): one run = one stateless conversation for one
(task, arm, repeat). The transport receives {"envelope", "turns", "settings"} and returns a
Turn: either an expansion request {"expand": handle} or a final raw text. The adapter
enforces at its boundary, before any send:
  * model-call cap and cumulative token cap across the whole stage (fail closed: CapReached
    is raised BEFORE the call that would exceed it);
  * per-run expansion caps: ≤ max_calls expand calls and ≤ max_bytes cumulative bytes_v1 of
    expansion content; beyond either, the constant {"error": "expand_cap_reached"} with no
    data; unadvertised handles get {"error": "not_available"} (and count as a call);
  * per-run turn limit (max_calls + 2): exceeding it ends the run as a runtime error.
Token accounting sums the reported input tokens over ALL turns of a run (expansion turns
included). Metrics from a non-real transport carry provenance "simulated"."""
import time
from dataclasses import dataclass, field

from .canon import bytes_v1

CAP_REACHED = {"error": "expand_cap_reached"}
NOT_AVAILABLE = {"error": "not_available"}


class CapReached(Exception):
    pass


class TransportDisabled(Exception):
    pass


@dataclass(frozen=True)
class Settings:
    model_id: str
    max_output_tokens: int = 128
    temperature: float = 0.0
    constrained_decoding: bool = True
    max_model_calls: int = 0            # stage cap; 0 = no call allowed (fail closed by default)
    max_total_tokens: int = 0           # stage cap on reported input+output tokens; 0 = none allowed
    max_expand_calls: int = 2
    max_expand_bytes: int = 4000

    def __post_init__(self):
        for k in ("max_output_tokens", "max_model_calls", "max_total_tokens", "max_expand_calls", "max_expand_bytes"):
            v = getattr(self, k)
            if not isinstance(v, int) or isinstance(v, bool) or v < 0:
                raise ValueError(f"{k} must be a non-negative integer")


@dataclass
class Turn:
    expand: str = None
    raw_output: str = None
    truncated: bool = False
    model_identity: str = None
    input_tokens: int = None
    output_tokens: int = None
    cached_tokens: int = None
    error: str = None


class Transport:
    is_real = False
    name = "abstract"

    def send(self, request):
        raise NotImplementedError


class NetworkTransport(Transport):
    """Placeholder for a future real provider. Refuses every call: no route is authorized."""
    is_real = True
    name = "network-disabled"

    def send(self, request):
        raise TransportDisabled("no inference route is authorized (Order 010); network transport disabled")


class FakeTransport(Transport):
    """Scripted test double: script[(task_id, arm, repeat)] = list of Turn, consumed in order."""
    is_real = False
    name = "fake"

    def __init__(self, script, model_identity="fake-model"):
        self.script = {k: list(v) for k, v in script.items()}
        self.model_identity = model_identity
        self.sent = []

    def send(self, request):
        self.sent.append(request)
        key = request["identity"]
        turns = self.script.get(key)
        if not turns:
            return Turn(error="fake script exhausted", model_identity=self.model_identity)
        t = turns.pop(0)
        if t.model_identity is None:
            t.model_identity = self.model_identity
        return t


class Expander:
    """Per-run expansion with cumulative caps; the same store feeds every arm."""

    def __init__(self, store, max_calls, max_bytes):
        self.store, self.max_calls, self.max_bytes = store, max_calls, max_bytes
        self.calls, self.bytes = 0, 0

    def expand(self, handle):
        if self.calls >= self.max_calls:
            return CAP_REACHED
        self.calls += 1
        if handle not in self.store:
            return NOT_AVAILABLE
        resp = {"handle": handle, "rows": self.store[handle]}
        n = bytes_v1(resp)
        if self.bytes + n > self.max_bytes:
            return CAP_REACHED
        self.bytes += n
        return resp


@dataclass
class RunResult:
    raw_output: str = None
    truncated: bool = False
    error: str = None
    model_identity: str = None
    input_tokens: int = None            # summed over turns; None if any turn did not report
    output_tokens: int = None
    cached_tokens: int = None
    latency_ms: int = 0
    model_calls: int = 0
    expand_calls: int = 0
    expand_bytes: int = 0
    turns: list = field(default_factory=list)


class Adapter:
    def __init__(self, transport, settings):
        self.transport, self.settings = transport, settings
        self.model_calls, self.total_tokens = 0, 0

    def _check_caps(self):
        if self.model_calls >= self.settings.max_model_calls:
            raise CapReached("model-call cap reached")
        if self.total_tokens >= self.settings.max_total_tokens:
            raise CapReached("token cap reached")

    def run(self, identity, envelope, store):
        s = self.settings
        ex = Expander(store, s.max_expand_calls, s.max_expand_bytes)
        res, turns = RunResult(), []
        sums = {"input_tokens": 0, "output_tokens": 0, "cached_tokens": 0}
        t0 = time.monotonic()
        for _ in range(s.max_expand_calls + 2):
            self._check_caps()                                    # fail closed BEFORE sending
            req = {"identity": identity, "envelope": envelope, "turns": list(turns),
                   "settings": {"model_id": s.model_id, "max_output_tokens": s.max_output_tokens,
                                "temperature": s.temperature, "constrained_decoding": s.constrained_decoding}}
            t = self.transport.send(req)
            self.model_calls += 1
            res.model_calls += 1
            res.model_identity = t.model_identity
            for k in sums:
                v = getattr(t, k)
                if sums[k] is not None:
                    sums[k] = None if v is None else sums[k] + v
            self.total_tokens += (t.input_tokens or 0) + (t.output_tokens or 0)
            if t.error:
                res.error = t.error
                break
            if t.expand is not None:
                out = ex.expand(t.expand)
                turns.append({"expand": t.expand, "response": out})
                continue
            res.raw_output, res.truncated = t.raw_output, t.truncated
            break
        else:
            res.error = "turn limit exceeded"
        res.latency_ms = int((time.monotonic() - t0) * 1000)
        res.input_tokens, res.output_tokens, res.cached_tokens = sums["input_tokens"], sums["output_tokens"], sums["cached_tokens"]
        res.expand_calls, res.expand_bytes, res.turns = ex.calls, ex.bytes, turns
        return res
