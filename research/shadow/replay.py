"""Simulation-only, offline exact-linear replay. No command authority."""
from dataclasses import dataclass
from enum import Enum
from fractions import Fraction
import hashlib
import math
import os
from pathlib import Path
import re
import selectors
import signal
import stat
import subprocess
import time

from contract import Comparison, Snapshot, Status, compare

MAX_WIRE = 1024
MAX_STDOUT = 4096
MAX_STDERR = 2048
MAX_EXECUTABLE = 64 * 1024 * 1024
MAX_COMPONENT = 10**9
_DIGEST = re.compile(r"[0-9a-f]{64}")
_RATIONAL = re.compile(r"(?:0|[1-9][0-9]{0,9})(?:/[1-9][0-9]{0,9})?")
LOWER = "linear_family_lower_endpoint"
UPPER = "linear_family_upper_endpoint"


class Evaluation(str, Enum):
    NOT_EVALUATED = "NOT_EVALUATED"
    EVALUATED = "EVALUATED"
    FAILED = "FAILED"


class Failure(str, Enum):
    INVALID_TIMEOUT = "INVALID_TIMEOUT"
    INVALID_WORKER_ANCHOR = "INVALID_WORKER_ANCHOR"
    WORKER_UNAVAILABLE = "WORKER_UNAVAILABLE"
    WORKER_TOO_LARGE = "WORKER_TOO_LARGE"
    WORKER_DIGEST_MISMATCH = "WORKER_DIGEST_MISMATCH"
    LAUNCH_FAILED = "LAUNCH_FAILED"
    IO_FAILURE = "IO_FAILURE"
    TIMEOUT = "TIMEOUT"
    STDOUT_LIMIT = "STDOUT_LIMIT"
    STDERR_LIMIT = "STDERR_LIMIT"
    NONZERO_EXIT = "NONZERO_EXIT"
    SIGNAL_EXIT = "SIGNAL_EXIT"
    UNEXPECTED_STDERR = "UNEXPECTED_STDERR"
    INVALID_REPLY = "INVALID_REPLY"
    REPLY_IDENTITY_MISMATCH = "REPLY_IDENTITY_MISMATCH"
    CLEANUP_FAILED = "CLEANUP_FAILED"


@dataclass(frozen=True, slots=True)
class EngineEvidence:
    gate: str
    reason: str
    scope: str
    hidden_enclosure: tuple[str, str] | None
    k21_interval: tuple[str, str] | None
    structural_gain_ratio: str | None
    proven_no_common_constant_drive: bool
    conditional_on_external_kernel: bool
    witness_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ReplayResult:
    eligibility: Comparison
    evaluation: Evaluation
    request_sha256: str | None = None
    worker_sha256: str | None = None
    failure: Failure | None = None
    engine: EngineEvidence | None = None


class _Fault(Exception):
    def __init__(self, reason: Failure):
        self.reason = reason
        super().__init__(reason.value)


def _require(condition: bool, reason: Failure = Failure.INVALID_REPLY) -> None:
    if not condition:
        raise _Fault(reason)


def _worker_identity(worker_path, expected: str | None) -> tuple[Path, str]:
    _require(type(expected) is str and _DIGEST.fullmatch(expected) is not None,
             Failure.INVALID_WORKER_ANCHOR)
    # The caller controls the trusted local executable, not snapshot data.
    # Not a sandbox or protection against concurrent replacement.
    try:
        path = Path(worker_path).resolve(strict=True)
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as source:
            info = os.fstat(source.fileno())
            _require(stat.S_ISREG(info.st_mode) and os.access(path, os.X_OK),
                     Failure.WORKER_UNAVAILABLE)
            _require(info.st_size <= MAX_EXECUTABLE, Failure.WORKER_TOO_LARGE)
            h = hashlib.sha256()
            size = 0
            while True:
                data = source.read(min(64 * 1024, MAX_EXECUTABLE - size + 1))
                if not data:
                    break
                size += len(data)
                _require(size <= MAX_EXECUTABLE, Failure.WORKER_TOO_LARGE)
                h.update(data)
    except (OSError, TypeError, ValueError, RuntimeError):
        raise _Fault(Failure.WORKER_UNAVAILABLE) from None
    actual = h.hexdigest()
    _require(actual == expected, Failure.WORKER_DIGEST_MISMATCH)
    return path, actual


def _wire(view: dict, snapshot_sha256: str, request_sha256: str) -> bytes:
    sig = view["scope"]["signature"]
    claim = view["claim"]
    target = claim["target"]
    prior = view["scope"]["independent_k10_prior"]
    fields = ["SHADOW_EXACT_LINEAR_V1", snapshot_sha256, request_sha256,
              sig["b"], sig["a_plus_b"], sig["determinant"],
              claim["constant_drive"], target["lo"], target["hi"]]
    fields += ["NONE", "-", "-"] if prior is None else ["BOUNDED", prior["lo"], prior["hi"]]
    raw = ("\n".join(fields) + "\n").encode("ascii")
    _require(len(raw) <= MAX_WIRE, Failure.IO_FAILURE)
    return raw


def _time_left(deadline: float) -> float:
    remaining = deadline - time.monotonic()
    _require(remaining > 0, Failure.TIMEOUT)
    return remaining


def _exchange(path: Path, wire: bytes, timeout: float) -> bytes:
    deadline = time.monotonic() + timeout
    try:
        proc = subprocess.Popen([str(path)], stdin=subprocess.PIPE,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                start_new_session=True)
    except (OSError, ValueError):
        raise _Fault(Failure.LAUNCH_FAILED) from None
    reaped = False
    try:
        with selectors.DefaultSelector() as selector:
            streams = {"stdin": proc.stdin, "stdout": proc.stdout, "stderr": proc.stderr}
            for name, stream in streams.items():
                os.set_blocking(stream.fileno(), False)
                selector.register(stream, selectors.EVENT_WRITE if name == "stdin"
                                  else selectors.EVENT_READ, name)
            buffers = {"stdout": bytearray(), "stderr": bytearray()}
            limits = {"stdout": MAX_STDOUT, "stderr": MAX_STDERR}
            failures = {"stdout": Failure.STDOUT_LIMIT, "stderr": Failure.STDERR_LIMIT}
            offset = 0
            while selector.get_map():
                events = selector.select(_time_left(deadline))
                _require(bool(events), Failure.TIMEOUT)
                for key, _ in events:
                    stream, name = key.fileobj, key.data
                    try:
                        if name == "stdin":
                            offset += os.write(stream.fileno(), wire[offset:])
                            if offset == len(wire):
                                selector.unregister(stream)
                                stream.close()
                            continue
                        data = os.read(stream.fileno(), min(4096, limits[name] - len(buffers[name]) + 1))
                    except BlockingIOError:
                        continue
                    if not data:
                        selector.unregister(stream)
                        stream.close()
                        continue
                    buffers[name].extend(data)
                    _require(len(buffers[name]) <= limits[name], failures[name])
            try:
                code = proc.wait(timeout=_time_left(deadline))
                reaped = True
            except subprocess.TimeoutExpired:
                raise _Fault(Failure.TIMEOUT) from None
            _require(code >= 0, Failure.SIGNAL_EXIT)
            _require(code == 0, Failure.NONZERO_EXIT)
            _require(not buffers["stderr"], Failure.UNEXPECTED_STDERR)
            return bytes(buffers["stdout"])
    except (OSError, ValueError):
        raise _Fault(Failure.IO_FAILURE) from None
    finally:
        cleanup_failed = False
        if not reaped:
            # The child is started in its own process group. Kill the group on
            # fault before reaping (also covers inherited pipe holders),
            # then reap leader. Never signal a PID after successful wait.
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            except OSError:
                cleanup_failed = True
            try:
                proc.wait(timeout=1)
            except (OSError, subprocess.TimeoutExpired):
                cleanup_failed = True
        for stream in (proc.stdin, proc.stdout, proc.stderr):
            if not stream.closed:
                stream.close()
        _require(not cleanup_failed, Failure.CLEANUP_FAILED)


def _rat(text: str) -> Fraction:
    _require(_RATIONAL.fullmatch(text) is not None)
    f = Fraction(text)
    _require(str(f) == text and f.numerator <= MAX_COMPONENT and f.denominator <= MAX_COMPONENT)
    return f


def _interval(lo: str, hi: str) -> tuple[str, str] | None:
    if lo == hi == "-":
        return None
    _require(_rat(lo) <= _rat(hi))
    return lo, hi


def _reply(raw: bytes, snapshot_sha256: str, request_sha256: str, view: dict) -> EngineEvidence:
    try:
        _require(0 < len(raw) <= MAX_STDOUT and raw.endswith(b"\n"))
        fields = raw[:-1].decode("ascii").split("\n")
    except UnicodeError:
        raise _Fault(Failure.INVALID_REPLY) from None
    _require(14 <= len(fields) <= 16 and fields[0] == "SHADOW_LINEAR_RESULT_V1")
    _require(fields[1] == snapshot_sha256 and fields[2] == request_sha256,
             Failure.REPLY_IDENTITY_MISMATCH)
    gate, reason, scope = fields[3:6]
    _require(scope == "exact_linear_family")
    hidden = _interval(*fields[6:8])
    k21 = _interval(*fields[8:10])
    ratio_text = fields[10] if fields[10] != "-" else None
    ratio = _rat(ratio_text) if ratio_text is not None else None
    _require(fields[11] in ("0", "1") and fields[12] == "0")
    structural = fields[11] == "1"
    witnesses = tuple(fields[14:])
    _require(fields[13] == str(len(witnesses)))
    _require(all(w in (LOWER, UPPER) for w in witnesses)
             and len(set(witnesses)) == len(witnesses))

    if gate == "UNKNOWN":
        _require(reason in ("arithmetic_domain_exceeded", "invalid_query", "empty_model_set")
                 and hidden is None and k21 is None and ratio is None
                 and not structural and not witnesses)
    else:
        _require(gate in ("GREEN", "RED") and hidden is not None
                 and k21 is not None and ratio is not None)
        hlo, hhi = map(_rat, hidden)
        klo, khi = map(_rat, k21)
        _require(klo > 0 and ratio == khi / klo)
        claim = view["claim"]
        drive = _rat(claim["constant_drive"])
        scope_data = view["scope"]
        signature = scope_data["signature"]
        d = _rat(signature["determinant"])
        b = _rat(signature["b"])
        a = _rat(signature["a_plus_b"]) - b
        expected_lo, expected_hi = a - d/b, a
        prior = scope_data["independent_k10_prior"]
        if prior is not None:
            expected_lo = max(expected_lo, a - _rat(prior["hi"]))
            expected_hi = min(expected_hi, a - _rat(prior["lo"]))
        _require((klo, khi) == (expected_lo, expected_hi))
        lo, hi = (_rat(claim["target"][key]) for key in ("lo", "hi"))
        _require(hlo == drive*klo/d and hhi == drive*khi/d)
        _require(structural == (lo*ratio > hi))
        if structural:
            _require(gate == "RED" and reason == "structural_no_common_constant_drive"
                     and witnesses == (LOWER, UPPER))
        elif lo <= hlo and hhi <= hi:
            _require(gate == "GREEN" and reason == "enclosed" and not witnesses)
        else:
            expected = tuple(w for w, condition in ((LOWER, hlo < lo), (UPPER, hhi > hi))
                             if condition)
            _require(gate == "RED" and reason == "candidate_counterexample"
                     and witnesses == expected)
    return EngineEvidence(gate, reason, scope, hidden, k21, ratio_text,
                          structural, False, witnesses)


def replay(snapshot_raw: bytes, snapshot_anchor: str | None, request_raw: bytes | None,
           worker_path, worker_anchor: str | None, timeout_s: float = 3.0) -> ReplayResult:
    """Run the worker only after the existing Stage 1 gate qualifies the bytes."""
    eligibility = compare(snapshot_raw, snapshot_anchor, request_raw)
    if eligibility.status is not Status.COMPARABLE:
        return ReplayResult(eligibility, Evaluation.NOT_EVALUATED)
    request_digest = hashlib.sha256(request_raw).hexdigest()
    worker_digest = None
    try:
        _require(type(timeout_s) in (float, int) and 0.01 <= timeout_s <= 10.0
                 and math.isfinite(timeout_s), Failure.INVALID_TIMEOUT)
        path, worker_digest = _worker_identity(worker_path, worker_anchor)
        # Immutable bytes were validated by Stage 1; derive exclusively from
        # the snapshot rather than substituting values from the request.
        snap = Snapshot(snapshot_raw, snapshot_anchor)
        view = snap.detached_view()
        wire = _wire(view, snap.sha256, request_digest)
        result = _reply(_exchange(path, wire, timeout_s), snap.sha256, request_digest, view)
        return ReplayResult(eligibility, Evaluation.EVALUATED, request_digest,
                            worker_digest, engine=result)
    except _Fault as exc:
        return ReplayResult(eligibility, Evaluation.FAILED, request_digest,
                            worker_digest, failure=exc.reason)
