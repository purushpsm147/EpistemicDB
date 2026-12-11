"""Provider-neutral model adapter with fail-closed RESERVATION caps. Only a FAKE (scripted)
transport exists; the network transport is a refusing stub. No credentials, no network.

Protocol: one run = one stateless conversation for one (task, arm, repeat). The transport
receives {"envelope", "turns", "settings"} (plus an out-of-payload correlation) and returns a Turn: an expansion
request {"expand": handle} or a final raw text, plus reported usage.

Caps, enforced at the boundary BEFORE every send (reservation, not after-the-fact):
  * the transport must give a conservative upper bound for the next request's input
    tokens (`estimate_input_tokens`); an unknown or malformed bound refuses the call;
  * reserve = bound + max_output_tokens; the call is refused if consumed + reserve would
    exceed the stage token cap, or if the stage model-call cap is reached;
  * after a call: usage must be reported as non-negative integers; missing/invalid usage,
    input above the bound or output above max_output_tokens STOPS the stage (the
    reservation is charged when usage is missing);
  * attempted calls are counted even when the transport raises; the partial run (turns,
    expansions, usage so far) is always returned with `stop` set, never discarded;
  * per-run expansion caps; at most max_expand_calls + 1 sends per run (3 by default): an
    expansion request on the last allowed send ends the run as a runtime error, never a 4th send;
  * the model payload is {envelope, turns, settings} only: task/arm/repeat routing travels as a
    separate `correlation` argument that is never serialized into the payload.
Metrics from a non-real transport carry provenance "simulated" (runlog)."""
import time
from dataclasses import dataclass, field

from .canon import bytes_v1, sha256

CAP_REACHED = {"error": "expand_cap_reached"}
PINNED_ESTIMATOR = "bytes_v1(request)"      # decision 7627938476: one deterministic, replayable bound


def pinned_input_bound(request):
    """Pinned offline input-token bound (each token covers >= 1 UTF-8 byte for byte-level
    tokenizers). The adapter reserves with it and replay recomputes it exactly."""
    return bytes_v1(request)


def empty_accounting():
    return {"known_input_tokens": 0, "known_output_tokens": 0, "known_cached_tokens": 0,
            "attempts_cached_unreported": 0, "attempts_unknown_usage": 0, "reserved_charge_unknown_usage": 0}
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
    max_total_tokens: int = 0           # stage cap on input+output tokens (reserved before send)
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

    def estimate_input_tokens(self, request):
        """Conservative upper bound on the request's input tokens, or None if unknown."""
        return None

    def send(self, request, correlation):
        """`request` is the exact model payload; `correlation` is offline routing that is NOT
        part of the payload and must never be serialized into model messages."""
        raise NotImplementedError


class NetworkTransport(Transport):
    """Placeholder for a future real provider: no estimator and every send refused."""
    is_real = True
    name = "network-disabled"

    def send(self, request, correlation):
        raise TransportDisabled("no inference route is authorized (Order 010); network transport disabled")


class FakeTransport(Transport):
    """Scripted test double: script[(task_id, arm, repeat)] = list of Turn, consumed in order.
    Its bound is the request's bytes_v1 (each token covers at least one byte of UTF-8 for
    byte-level tokenizers); a real transport must supply its own documented bound."""
    is_real = False
    name = "fake"

    def __setattr__(self, k, v):
        if k in ("name", "is_real"):
            raise AttributeError("a fake transport cannot be relabelled; evidence needs a separately approved runtime")
        super().__setattr__(k, v)

    def __init__(self, script, model_identity="fake-model", raise_on=None):
        self.script = {k: list(v) for k, v in script.items()}
        self.model_identity = model_identity
        self.raise_on = raise_on or set()
        self.sent = []

    def estimate_input_tokens(self, request):
        return bytes_v1(request)

    def send(self, request, correlation):
        self.sent.append(request)
        key = correlation
        if key in self.raise_on:
            raise RuntimeError("simulated transport failure")
        turns = self.script.get(key)
        if not turns:
            return Turn(error="fake script exhausted", model_identity=self.model_identity, input_tokens=0, output_tokens=0)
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
    stop: str = None                    # set when the STAGE must stop (cap, usage, transport failure)
    model_identity: str = None
    input_tokens: int = None            # summed over turns; None if any turn did not report
    output_tokens: int = None
    cached_tokens: int = None
    latency_ms: int = 0
    model_calls: int = 0                # attempted calls, including failed ones
    usage_accounting: dict = field(default_factory=empty_accounting)  # per-attempt known usage + unknown charges
    expand_calls: int = 0
    expand_bytes: int = 0
    transcript: list = field(default_factory=list)


def _nonneg(x):
    return isinstance(x, int) and not isinstance(x, bool) and x >= 0


class Adapter:
    def __init__(self, transport, settings):
        self.transport, self.settings = transport, settings
        self.model_calls, self.total_tokens = 0, 0

    def _reserve(self, req):
        s = self.settings
        if self.model_calls >= s.max_model_calls:
            raise CapReached("model-call cap reached")
        if not _nonneg(self.transport.estimate_input_tokens(req)):
            raise CapReached("transport gives no known input-token upper bound")
        bound = pinned_input_bound(req)
        need = bound + s.max_output_tokens
        if self.total_tokens + need > s.max_total_tokens:
            raise CapReached("token cap would be exceeded by the reserved call")
        return bound, need

    def run(self, identity, envelope, store):
        s = self.settings
        ex = Expander(store, s.max_expand_calls, s.max_expand_bytes)
        res, turns = RunResult(), []
        sums = {"input_tokens": 0, "output_tokens": 0, "cached_tokens": 0}
        t0 = time.monotonic()
        last = s.max_expand_calls
        for send_no in range(s.max_expand_calls + 1):                  # at most max_expand_calls + 1 sends per run
            req = {"envelope": envelope, "turns": list(turns),
                   "settings": {"model_id": s.model_id, "max_output_tokens": s.max_output_tokens,
                                "temperature": s.temperature, "constrained_decoding": s.constrained_decoding}}
            try:
                bound, need = self._reserve(req)
            except CapReached as e:
                res.stop = res.error = f"cap reached: {e}"
                break
            self.model_calls += 1                                 # counted as attempted before sending
            res.model_calls += 1
            acc = res.usage_accounting
            entry = {"request_sha256": sha256(req), "reservation": {"input_bound": bound, "charge": need}}
            try:
                t = self.transport.send(req, identity)
            except Exception as e:                                # noqa: BLE001 - recorded, stage stops
                self.total_tokens += need
                entry["exception"] = f"{type(e).__name__}: {e}"
                res.transcript.append(entry)
                acc["attempts_unknown_usage"] += 1
                acc["reserved_charge_unknown_usage"] += need
                res.stop = res.error = f"transport exception: {type(e).__name__}"
                for k in sums:
                    sums[k] = None
                break
            entry["response"] = {"expand": t.expand, "raw_output": t.raw_output, "truncated": t.truncated,
                                 "model_identity": t.model_identity, "input_tokens": t.input_tokens,
                                 "output_tokens": t.output_tokens, "cached_tokens": t.cached_tokens, "error": t.error}
            res.model_identity = t.model_identity
            usage_ok = _nonneg(t.input_tokens) and _nonneg(t.output_tokens) and \
                (t.cached_tokens is None or _nonneg(t.cached_tokens))
            if not usage_ok:
                self.total_tokens += need                         # charge the reservation
                acc["attempts_unknown_usage"] += 1
                acc["reserved_charge_unknown_usage"] += need
                res.transcript.append(entry)
                res.stop = res.error = "missing or invalid usage report"
                for k in sums:
                    sums[k] = None
                break
            self.total_tokens += t.input_tokens + t.output_tokens
            acc["known_input_tokens"] += t.input_tokens
            acc["known_output_tokens"] += t.output_tokens
            if t.cached_tokens is None:
                acc["attempts_cached_unreported"] += 1
            else:
                acc["known_cached_tokens"] += t.cached_tokens
            for k in sums:
                v = getattr(t, k)
                if sums[k] is not None:
                    sums[k] = None if v is None else sums[k] + v
            if t.input_tokens > bound or t.output_tokens > s.max_output_tokens:
                res.transcript.append(entry)
                res.stop = res.error = "usage overran the reservation"
                break
            if t.error:
                res.transcript.append(entry)
                res.error = t.error
                break
            if t.truncated:                                       # truncated output is terminal: no dispatch
                res.transcript.append(entry)
                res.raw_output, res.truncated = t.raw_output, True
                break
            if t.expand is not None and send_no == last:            # no expansion and no further send
                res.transcript.append(entry)
                res.error = "turn limit exceeded: expansion requested on the final allowed send"
                break
            if t.expand is not None:
                out = ex.expand(t.expand)
                entry["expansion"] = out
                res.transcript.append(entry)
                turns.append({"expand": t.expand, "response": out})
                continue
            res.transcript.append(entry)
            res.raw_output, res.truncated = t.raw_output, t.truncated
            break
        res.latency_ms = int((time.monotonic() - t0) * 1000)
        res.input_tokens, res.output_tokens, res.cached_tokens = sums["input_tokens"], sums["output_tokens"], sums["cached_tokens"]
        res.expand_calls, res.expand_bytes = ex.calls, ex.bytes
        return res
