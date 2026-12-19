"""Offline synthetic evidence capture and bounded, anchored append-only ledger."""
from dataclasses import asdict, dataclass
from enum import Enum
import errno
import fcntl
import hashlib
import io
import json
import os
from pathlib import Path
import re
import stat
import tempfile

from contract import (MAX_BYTES, ContractError, Reason, Snapshot, Status,
                      canonical_bytes, compare)
from replay import Evaluation, Failure, _Fault, _reply, replay

REFERENCE_SCHEMA = "ai-iv.shadow.reference.v1"
EVENT_SCHEMA = "ai-iv.shadow.event.v1"
ENTRY_SCHEMA = "ai-iv.shadow.ledger.entry.v1"
MAX_LINE = 65_536
MAX_FILE = 8 * 1024 * 1024
MAX_ENTRIES = 256
ZERO = "0" * 64

_HEX = re.compile(r"[0-9a-f]{64}")
_COMMIT = re.compile(r"[0-9a-f]{40}")
_RUN = re.compile(r"[A-Za-z0-9_.-]{1,80}")


class Code(str, Enum):
    INVALID_EVENT = "INVALID_EVENT"
    INVALID_HEAD = "INVALID_HEAD"
    HEAD_MISMATCH = "HEAD_MISMATCH"
    CORRUPT_LEDGER = "CORRUPT_LEDGER"
    LIMIT_EXCEEDED = "LIMIT_EXCEEDED"
    LOCK_BUSY = "LOCK_BUSY"
    STORAGE_FAILURE = "STORAGE_FAILURE"
    COMMIT_UNCERTAIN = "COMMIT_UNCERTAIN"


class LedgerError(Exception):
    def __init__(self, code: Code, candidate_head=None):
        self.code = code
        self.candidate_head = candidate_head
        super().__init__(code.value)


def _require(condition, code=Code.INVALID_EVENT):
    if not condition:
        raise LedgerError(code)


def _sha(raw):
    return hashlib.sha256(raw).hexdigest()


def _match(value, pattern):
    return type(value) is str and pattern.fullmatch(value) is not None


def _hex(value):
    return _match(value, _HEX)


def _keys(value, names, code=Code.INVALID_EVENT):
    _require(type(value) is dict and set(value) == set(names), code)


def _decode(raw, limit=MAX_LINE, code=Code.INVALID_EVENT):
    _require(type(raw) is bytes and 0 < len(raw) <= limit, code)

    def unique(pairs):
        result = {}
        for k, v in pairs:
            _require(k not in result, code)
            result[k] = v
        return result

    def no_number(_):
        raise LedgerError(code)

    def integer(text):
        _require(len(text) <= 20, code)
        return int(text)

    try:
        value = json.loads(raw.decode("utf-8"), object_pairs_hook=unique,
                           parse_float=no_number, parse_constant=no_number,
                           parse_int=integer)
        pending = [(value, 0)]
        count = 0
        while pending:
            node, depth = pending.pop()
            count += 1
            _require(count <= 2048 and depth <= 24, code)
            if type(node) is str:
                node.encode("utf-8")
            elif type(node) is dict:
                pending.extend((v, depth+1) for v in node.values())
                pending.extend((k, depth+1) for k in node)
            elif type(node) is list:
                pending.extend((v, depth+1) for v in node)
        _require(type(value) is dict and canonical_bytes(value) == raw, code)
        return value
    except (UnicodeError, ValueError, RecursionError):
        raise LedgerError(code) from None


def _anchor(value):
    if value is None:
        return {"state": "MISSING", "sha256": None}
    if _hex(value):
        return {"state": "VALID", "sha256": value}
    return {"state": "INVALID", "sha256": None}


def _meta(raw, anchor=None, record=None):
    kind = ("ABSENT" if raw is None else "NON_BYTES" if type(raw) is not bytes
            else "OVERSIZED" if len(raw) > MAX_BYTES else "BOUNDED")
    return {"kind":kind, "length":len(raw) if type(raw) is bytes else None,
            "received_sha256":_sha(raw) if kind == "BOUNDED" else None,
            "anchor":_anchor(anchor), "record":record}


def _validate_anchor(anchor):
    _keys(anchor, ("state","sha256"))
    _require((anchor["state"] == "VALID" and _hex(anchor["sha256"])) or
             (anchor["state"] in ("MISSING","INVALID") and anchor["sha256"] is None))


def _validate_meta(meta):
    _keys(meta, ("kind","length","received_sha256","anchor","record"))
    _validate_anchor(meta["anchor"])
    kind, n, digest = meta["kind"], meta["length"], meta["received_sha256"]
    _require((kind == "BOUNDED" and type(n) is int and 0 <= n <= MAX_BYTES
              and _hex(digest))
             or (kind == "OVERSIZED" and type(n) is int and MAX_BYTES < n <= 2**63-1
                 and digest is None)
             or (kind in ("ABSENT","NON_BYTES") and n is None and digest is None))
    if meta["record"] is not None:
        _require(type(meta["record"]) is dict and kind == "BOUNDED")
        raw = canonical_bytes(meta["record"])
        _require(len(raw) == n and _sha(raw) == digest)


def _validate_reference(value):
    _keys(value, ("schema","source","snapshot_sha256","request_sha256","truth"))
    source=value["source"]
    _keys(source, ("kind","commit","run_id"))
    _require(value["schema"] == REFERENCE_SCHEMA and
             source["kind"] == "SYNTHETIC_REFERENCE_ASSERTION" and
             _match(source["commit"],_COMMIT) and _match(source["run_id"],_RUN)
             and _hex(value["snapshot_sha256"]) and _hex(value["request_sha256"])
             and value["truth"] in ("SATISFIED","VIOLATED","UNKNOWN"))


def _reference(raw, expected):
    meta = _meta(raw, expected)
    if (meta["kind"] == "BOUNDED" and meta["anchor"]["state"] == "VALID"
            and meta["received_sha256"] == expected):
        try:
            value = _decode(raw,MAX_BYTES)
            _validate_reference(value)
            meta["record"] = value
        except LedgerError:
            pass
    return meta


def _reference_state(meta):
    if meta["kind"] == "ABSENT":
        return "REFERENCE_MISSING"
    if meta["anchor"]["state"] != "VALID":
        return "REFERENCE_UNANCHORED"
    if meta["kind"] != "BOUNDED":
        return "REFERENCE_INVALID"
    if meta["received_sha256"] != meta["anchor"]["sha256"]:
        return "REFERENCE_DIGEST_MISMATCH"
    return "REFERENCE_VALID" if meta["record"] is not None else "REFERENCE_INVALID"


def _classify(result, ref):
    eligible = result["eligibility"]
    engine = result["engine"]
    shadow_truth = ({"GREEN":"SATISFIED","RED":"VIOLATED"}.get(engine["gate"])
                    if engine is not None else None)
    ref_state = _reference_state(ref)
    match = ref_state == "REFERENCE_VALID" and (
        ref["record"]["snapshot_sha256"] == eligible["snapshot_sha256"]
        and ref["record"]["request_sha256"] == result["request_sha256"])
    reference_truth = ref["record"]["truth"] if match else None
    if eligible["status"] == "NOT_COMPARABLE":
        outcome, why = "NOT_COMPARABLE", "SHADOW_NOT_COMPARABLE"
    elif eligible["status"] == "UNKNOWN":
        outcome, why = "INCONCLUSIVE", "SHADOW_INELIGIBLE"
    elif result["evaluation"] == "FAILED":
        outcome, why = "REPLAY_FAILED", "SHADOW_EXECUTION_FAILED"
    elif shadow_truth is None:
        outcome, why = "INCONCLUSIVE", "SHADOW_UNKNOWN"
    elif ref_state != "REFERENCE_VALID":
        outcome, why = "INCONCLUSIVE", ref_state
    elif not match:
        outcome, why = "INCONCLUSIVE", "REFERENCE_CONTEXT_MISMATCH"
    elif reference_truth == "UNKNOWN":
        outcome, why = "INCONCLUSIVE", "REFERENCE_UNKNOWN"
    elif reference_truth == shadow_truth:
        outcome, why = "AGREEMENT", "MATCHED_TRUTH_VALUES"
    else:
        outcome, why = "DISAGREEMENT", "CONFLICTING_TRUTH_VALUES"
    return {"outcome":outcome,"reason":why,"shadow_truth":shadow_truth,
            "reference_truth":reference_truth,"reference_state":ref_state,
            "reference_context_matched":match}


def _validate_engine(engine, snapshot, request_digest):
    # Reuse the unchanged Stage 2 reply validator, without executing a worker.
    # Reconstruct its wire from the archived evidence (never a command).
    _keys(engine, ("gate","reason","scope","hidden_enclosure","k21_interval",
                   "structural_gain_ratio","proven_no_common_constant_drive",
                   "conditional_on_external_kernel","witness_ids"))
    fields=["SHADOW_LINEAR_RESULT_V1",snapshot.sha256,request_digest]
    for key in ("gate","reason","scope"):
        _require(type(engine[key]) is str and len(engine[key]) <= 80)
        fields.append(engine[key])
    for key in ("hidden_enclosure","k21_interval"):
        interval=engine[key]
        _require(interval is None or (type(interval) is list and len(interval)==2
                 and all(type(x) is str and len(x) <= 21 for x in interval)))
        fields.extend(interval if interval is not None else ["-","-"])
    ratio=engine["structural_gain_ratio"]
    _require(ratio is None or (type(ratio) is str and len(ratio)<=21))
    fields.append(ratio if ratio is not None else "-")
    for key in ("proven_no_common_constant_drive","conditional_on_external_kernel"):
        _require(type(engine[key]) is bool)
        fields.append("1" if engine[key] else "0")
    witnesses=engine["witness_ids"]
    _require(type(witnesses) is list and len(witnesses)<=2
             and all(type(w) is str and len(w)<=80 for w in witnesses))
    fields += [str(len(witnesses)),*witnesses]
    try:
        verified=_reply(("\n".join(fields)+"\n").encode("ascii"),snapshot.sha256,
                        request_digest,snapshot.detached_view())
    except (_Fault, UnicodeError):
        raise LedgerError(Code.INVALID_EVENT) from None
    _require(canonical_bytes(asdict(verified)) == canonical_bytes(engine))


def _validate_event(v):
    _keys(v, ("schema","snapshot","request","reference","worker_anchor","replay","classification"))
    _require(v["schema"]==EVENT_SCHEMA)
    for key in ("snapshot","request","reference"):
        _validate_meta(v[key])
    sm, qm, ref = v["snapshot"],v["request"],v["reference"]
    _validate_anchor(v["worker_anchor"])
    _require(qm["anchor"] == _anchor(None))
    if ref["record"] is not None:
        _require(ref["anchor"]["state"]=="VALID"
                 and ref["anchor"]["sha256"]==ref["received_sha256"])
        _validate_reference(ref["record"])
    result=v["replay"]
    _keys(result, ("eligibility","evaluation","request_sha256","worker_sha256","failure","engine"))
    eligible=result["eligibility"]
    _keys(eligible, ("status","reason","snapshot_sha256"))
    status, reason = eligible["status"],eligible["reason"]
    _require(status in tuple(x.value for x in Status) and reason in tuple(x.value for x in Reason))
    _require((status=="COMPARABLE" and reason=="MATCHED_DECLARED_CONTRACT")
             or (status=="NOT_COMPARABLE" and reason in ("VOLUME_AMOUNT_MAPPING_UNQUALIFIED","CONTEXT_MISMATCH"))
             or (status=="UNKNOWN" and reason not in ("MATCHED_DECLARED_CONTRACT",
                 "VOLUME_AMOUNT_MAPPING_UNQUALIFIED","CONTEXT_MISMATCH")))
    snap=None
    if sm["record"] is not None:
        _require(sm["anchor"]["state"]=="VALID")
        try:
            snap=Snapshot(canonical_bytes(sm["record"]),sm["anchor"]["sha256"])
        except ContractError:
            raise LedgerError(Code.INVALID_EVENT) from None
        _require(snap.sha256 == eligible["snapshot_sha256"])
    else:
        _require(eligible["snapshot_sha256"] is None and status=="UNKNOWN")
    if status == "COMPARABLE":
        _require(snap is not None and qm["record"] is not None)
        qraw=canonical_bytes(qm["record"])
        _require(canonical_bytes(asdict(compare(snap.raw,snap.sha256,qraw))) ==
                 canonical_bytes(eligible) and result["request_sha256"] == _sha(qraw))
        eval_status=result["evaluation"]
        _require(eval_status in ("EVALUATED","FAILED"))
        worker=result["worker_sha256"]
        if worker is not None:
            _require(_hex(worker) and v["worker_anchor"]["state"]=="VALID"
                     and worker==v["worker_anchor"]["sha256"])
        if eval_status=="EVALUATED":
            _require(worker is not None and result["failure"] is None and result["engine"] is not None)
            _validate_engine(result["engine"],snap,result["request_sha256"])
        else:
            _require(result["failure"] in tuple(x.value for x in Failure) and result["engine"] is None)
            pre={"INVALID_TIMEOUT","INVALID_WORKER_ANCHOR","WORKER_UNAVAILABLE",
                 "WORKER_TOO_LARGE","WORKER_DIGEST_MISMATCH"}
            _require((worker is None)==(result["failure"] in pre))
    else:
        _require(qm["record"] is None and result["evaluation"]=="NOT_EVALUATED"
                 and all(result[k] is None for k in ("request_sha256","worker_sha256","failure","engine")))
        # When retention policy permits exact Stage 1 replay, check it.
        if snap is not None:
            c=compare(snap.raw,snap.sha256,None)
            if c.reason.value in ("VOLUME_AMOUNT_MAPPING_UNQUALIFIED","INVALID_OBSERVATION"):
                _require(canonical_bytes(asdict(c))==canonical_bytes(eligible))
            else:
                # A validated amount snapshot cannot itself fail source or
                # signature validation. Only a request/context failure can
                # remain when the valid snapshot was retained.
                _require(reason in ("MISSING_REQUEST","INPUT_TYPE","INPUT_TOO_LARGE",
                    "INVALID_JSON","DUPLICATE_KEY","NONCANONICAL","TOO_COMPLEX",
                    "UNSUPPORTED_SCHEMA","INVALID_STRUCTURE","SNAPSHOT_MISMATCH",
                    "UNSUPPORTED_SEMANTICS","INVALID_RATIONAL","UNSUPPORTED_SCOPE",
                    "MISSING_PROVENANCE","INVALID_SIGNATURE","INVALID_PRIOR",
                    "CONTEXT_MISMATCH"))
        # Unretained invalid request/snapshot bytes cannot be re-evaluated.
    _require(canonical_bytes(v["classification"]) == canonical_bytes(_classify(result,ref)))


@dataclass(frozen=True,slots=True,init=False)
class Event:
    raw: bytes

    def __init__(self,raw):
        _validate_event(_decode(raw))
        object.__setattr__(self,"raw",raw)

    def view(self):
        return _decode(self.raw)


def capture(snapshot_raw, snapshot_anchor, request_raw, worker_path, worker_anchor,
            reference_raw=None, reference_anchor=None, timeout_s=3.0):
    """Actually replay, then retain immutable independent synthetic evidence."""
    actual=replay(snapshot_raw,snapshot_anchor,request_raw,worker_path,worker_anchor,timeout_s)
    snap=None
    if actual.eligibility.snapshot_sha256 is not None:
        snap=Snapshot(snapshot_raw,snapshot_anchor).detached_view()
    request=(json.loads(request_raw) if actual.eligibility.status is Status.COMPARABLE else None)
    ref=_reference(reference_raw,reference_anchor)
    result=asdict(actual)
    # Normalize tuples and string enums into the wire representation.
    v={"schema":EVENT_SCHEMA,"snapshot":_meta(snapshot_raw,snapshot_anchor,snap),
       "request":_meta(request_raw,record=request),"reference":ref,
       "worker_anchor":_anchor(worker_anchor),"replay":result,
       "classification":_classify(result,ref)}
    return Event(canonical_bytes(v))


@dataclass(frozen=True,slots=True)
class Head:
    count: int
    tail_sha256: str

    def __post_init__(self):
        _require(type(self.count) is int and 0<=self.count<=MAX_ENTRIES and _hex(self.tail_sha256)
                 and ((self.count==0)==(self.tail_sha256==ZERO)),Code.INVALID_HEAD)


GENESIS=Head(0,ZERO)


@dataclass(frozen=True,slots=True)
class LedgerView:
    head: Head
    entries: tuple[Event,...]
    raw: bytes


def _path(path):
    try:
        p=Path(path)
        _require(p.name not in ("",".",".."),Code.STORAGE_FAILURE)
        return p.parent.resolve(strict=True)/p.name
    except (OSError,TypeError,ValueError,RuntimeError):
        raise LedgerError(Code.STORAGE_FAILURE) from None


def _read(path):
    try:
        fd=os.open(path,os.O_RDONLY|os.O_NONBLOCK|os.O_NOFOLLOW)
        with os.fdopen(fd,"rb") as f:
            info=os.fstat(f.fileno())
            _require(stat.S_ISREG(info.st_mode),Code.STORAGE_FAILURE)
            _require(info.st_size<=MAX_FILE,Code.LIMIT_EXCEEDED)
            raw=f.read(MAX_FILE+1)
            _require(len(raw)<=MAX_FILE,Code.LIMIT_EXCEEDED)
            return raw
    except FileNotFoundError:
        return b""
    except OSError:
        raise LedgerError(Code.STORAGE_FAILURE) from None


def _scan(raw,expected):
    _require(type(expected) is Head,Code.INVALID_HEAD)
    Head(expected.count,expected.tail_sha256)
    _require(len(raw)<=MAX_FILE,Code.LIMIT_EXCEEDED)
    _require(not raw or raw.endswith(b"\n"),Code.CORRUPT_LEDGER)
    head,events=GENESIS,[]
    # LF only; not splitlines(), which recognizes unrelated control chars.
    for line in io.BytesIO(raw):
        _require(head.count<MAX_ENTRIES and len(line)<=MAX_LINE,Code.LIMIT_EXCEEDED)
        v=_decode(line,code=Code.CORRUPT_LEDGER)
        _keys(v,("schema","sequence","previous_sha256","event","entry_sha256"),Code.CORRUPT_LEDGER)
        digest=v.pop("entry_sha256")
        _require(v["schema"]==ENTRY_SCHEMA and type(v["sequence"]) is int
                 and v["sequence"]==head.count+1 and v["previous_sha256"]==head.tail_sha256
                 and _hex(digest) and digest==_sha(canonical_bytes(v)),Code.CORRUPT_LEDGER)
        try:
            events.append(Event(canonical_bytes(v["event"])))
        except LedgerError:
            raise LedgerError(Code.CORRUPT_LEDGER) from None
        head=Head(v["sequence"],digest)
    _require(head==expected,Code.HEAD_MISMATCH)
    return LedgerView(head,tuple(events),raw)


def verify(path,expected):
    """Verify against an externally retained exact head, never trust file tail."""
    return _scan(_read(_path(path)),expected)


def _next(head,event):
    _require(type(event) is Event,Code.INVALID_EVENT)
    validated=Event(event.raw)
    _require(head.count<MAX_ENTRIES,Code.LIMIT_EXCEEDED)
    core={"schema":ENTRY_SCHEMA,"sequence":head.count+1,"previous_sha256":head.tail_sha256,
          "event":validated.view()}
    digest=_sha(canonical_bytes(core))
    line=canonical_bytes(dict(core,entry_sha256=digest))
    _require(len(line)<=MAX_LINE,Code.LIMIT_EXCEEDED)
    return Head(head.count+1,digest),line


def _replace(path,raw,candidate):
    tmp=None
    replaced=False
    try:
        fd,name=tempfile.mkstemp(prefix="."+path.name+".tmp-",dir=path.parent)
        tmp=Path(name)
        with os.fdopen(fd,"wb") as f:
            _require(f.write(raw)==len(raw),Code.STORAGE_FAILURE)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp,path)
        replaced=True
        dfd=os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY)
        try:
            os.fsync(dfd)
        finally:
            os.close(dfd)
    except OSError:
        raise LedgerError(Code.COMMIT_UNCERTAIN,candidate) if replaced else LedgerError(Code.STORAGE_FAILURE)
    finally:
        if tmp is not None and not replaced:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass  # a temp orphan is not a committed record


def append(path,expected,event):
    """One cooperating writer; compare-and-append against the anchored head."""
    p=_path(path)
    try:
        fd=os.open(p.with_name("."+p.name+".lock"),
                   os.O_CREAT|os.O_RDWR|os.O_NONBLOCK|os.O_NOFOLLOW,0o600)
    except OSError:
        raise LedgerError(Code.STORAGE_FAILURE) from None
    try:
        _require(stat.S_ISREG(os.fstat(fd).st_mode),Code.STORAGE_FAILURE)
        try:
            fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError as exc:
            raise LedgerError(Code.LOCK_BUSY if exc.errno in (errno.EAGAIN,errno.EACCES)
                              else Code.STORAGE_FAILURE) from None
        view=_scan(_read(p),expected)
        candidate,line=_next(view.head,event)
        raw=view.raw+line
        _require(len(raw)<=MAX_FILE,Code.LIMIT_EXCEEDED)
        _replace(p,raw,candidate)
        return candidate
    except OSError:
        raise LedgerError(Code.STORAGE_FAILURE) from None
    finally:
        # Closing the only lock descriptor releases the cooperating lock.
        os.close(fd)
