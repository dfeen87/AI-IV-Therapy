"""Stage 1 offline comparison contract, synthetic research only.

No controller or engine imports, executable commands, external I/O, or model
evaluation. The caller must anchor the expected SHA-256 independently.
"""
from dataclasses import dataclass
from enum import Enum
from fractions import Fraction
import hashlib
import json
import re

MAX_BYTES = 16_384
MAX_DEPTH = 12
MAX_NODES = 512
MAX_COMPONENT = 10**9
SNAPSHOT_SCHEMA = "ai-iv.shadow.snapshot.v1"
REQUEST_SCHEMA = "ai-iv.shadow.comparison.v1"

_DIGEST = re.compile(r"[0-9a-f]{64}")
_COMMIT = re.compile(r"[0-9a-f]{40}")
_RUN = re.compile(r"[A-Za-z0-9_.-]{1,80}")
_RATIONAL = re.compile(r"(?:0|[1-9][0-9]{0,9})(?:/[1-9][0-9]{0,9})?")
_DECIMAL = re.compile(r"(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?")


class Status(str, Enum):
    COMPARABLE = "COMPARABLE"
    NOT_COMPARABLE = "NOT_COMPARABLE"
    UNKNOWN = "UNKNOWN"


class Reason(str, Enum):
    MATCHED_DECLARED_CONTRACT = "MATCHED_DECLARED_CONTRACT"
    VOLUME_AMOUNT_MAPPING_UNQUALIFIED = "VOLUME_AMOUNT_MAPPING_UNQUALIFIED"
    CONTEXT_MISMATCH = "CONTEXT_MISMATCH"
    MISSING_ANCHOR = "MISSING_ANCHOR"
    INVALID_ANCHOR = "INVALID_ANCHOR"
    DIGEST_MISMATCH = "DIGEST_MISMATCH"
    INPUT_TYPE = "INPUT_TYPE"
    INPUT_TOO_LARGE = "INPUT_TOO_LARGE"
    INVALID_JSON = "INVALID_JSON"
    DUPLICATE_KEY = "DUPLICATE_KEY"
    NONCANONICAL = "NONCANONICAL"
    TOO_COMPLEX = "TOO_COMPLEX"
    UNSUPPORTED_SCHEMA = "UNSUPPORTED_SCHEMA"
    INVALID_STRUCTURE = "INVALID_STRUCTURE"
    INVALID_SOURCE = "INVALID_SOURCE"
    INVALID_OBSERVATION = "INVALID_OBSERVATION"
    INVALID_COMMAND = "INVALID_COMMAND"
    INVALID_RATIONAL = "INVALID_RATIONAL"
    INVALID_SIGNATURE = "INVALID_SIGNATURE"
    INVALID_PRIOR = "INVALID_PRIOR"
    MISSING_PROVENANCE = "MISSING_PROVENANCE"
    UNSUPPORTED_SCOPE = "UNSUPPORTED_SCOPE"
    UNSUPPORTED_SEMANTICS = "UNSUPPORTED_SEMANTICS"
    MISSING_REQUEST = "MISSING_REQUEST"
    SNAPSHOT_MISMATCH = "SNAPSHOT_MISMATCH"


class ContractError(ValueError):
    def __init__(self, reason: Reason):
        self.reason = reason
        super().__init__(reason.value)


def _require(condition: bool, reason: Reason) -> None:
    if not condition:
        raise ContractError(reason)


def canonical_bytes(value: object) -> bytes:
    """Fixture/export serialization only; does not validate a contract."""
    return (json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":"),
                       allow_nan=False) + "\n").encode("ascii")


def _digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _raw_boundary(raw: bytes) -> None:
    _require(type(raw) is bytes, Reason.INPUT_TYPE)
    _require(len(raw) <= MAX_BYTES, Reason.INPUT_TOO_LARGE)
    _require(bool(raw), Reason.INVALID_JSON)


def _pairs(pairs: list) -> dict:
    out = {}
    for key, value in pairs:
        _require(key not in out, Reason.DUPLICATE_KEY)
        out[key] = value
    return out


def _reject_number(_token: str) -> None:
    raise ContractError(Reason.INVALID_JSON)


def _integer(token: str) -> int:
    # Integers are used only for the bounded source tick. No huge conversion.
    _require(len(token) <= 11, Reason.INVALID_JSON)
    return int(token)


def _parse(raw: bytes) -> dict:
    _raw_boundary(raw)
    try:
        value = json.loads(raw.decode("utf-8"), object_pairs_hook=_pairs,
                           parse_float=_reject_number, parse_constant=_reject_number,
                           parse_int=_integer)
    except (UnicodeError, json.JSONDecodeError):
        raise ContractError(Reason.INVALID_JSON) from None
    except RecursionError:
        raise ContractError(Reason.TOO_COMPLEX) from None
    # Bound structural complexity before re-serialization or schema validation.
    pending = [(value, 0)]
    visited = 0
    while pending:
        node, depth = pending.pop()
        visited += 1
        _require(visited <= MAX_NODES and depth <= MAX_DEPTH, Reason.TOO_COMPLEX)
        # Reject unpaired Unicode surrogates; later cross-language readers
        # must see valid Unicode scalar values, even in escaped JSON text.
        if type(node) is str:
            try:
                node.encode("utf-8")
            except UnicodeError:
                raise ContractError(Reason.INVALID_JSON) from None
        if type(node) is dict:
            pending.extend((v, depth + 1) for v in node.values())
            pending.extend((k, depth + 1) for k in node)
        elif type(node) is list:
            pending.extend((v, depth + 1) for v in node)
    _require(type(value) is dict, Reason.INVALID_STRUCTURE)
    _require(canonical_bytes(value) == raw, Reason.NONCANONICAL)
    return value


def _keys(value: object, expected: set, reason: Reason = Reason.INVALID_STRUCTURE) -> None:
    _require(type(value) is dict and set(value) == expected, reason)


def _matches(value: object, pattern: re.Pattern) -> bool:
    return type(value) is str and pattern.fullmatch(value) is not None


def _schema(value: dict, version: str) -> None:
    _require(value.get("schema") == version, Reason.UNSUPPORTED_SCHEMA)


def _rational(value: object) -> Fraction:
    _require(_matches(value, _RATIONAL), Reason.INVALID_RATIONAL)
    result = Fraction(value)
    _require(str(result) == value and result.numerator <= MAX_COMPONENT
             and result.denominator <= MAX_COMPONENT, Reason.INVALID_RATIONAL)
    return result


def _interval(value: object, reason: Reason) -> tuple[Fraction, Fraction]:
    _keys(value, {"lo", "hi"}, reason)
    lo, hi = _rational(value["lo"]), _rational(value["hi"])
    _require(lo <= hi, reason)
    return lo, hi


def _claim(value: object) -> None:
    _keys(value, {"quantity", "amount_unit", "drive_unit", "horizon", "quantifier",
                  "constant_drive", "target"})
    # No physical or temporal mapping, no clinical units or point-model claim.
    supported = {
        "quantity": "HIDDEN_EQUILIBRIUM_AMOUNT",
        "amount_unit": "ABSTRACT_AMOUNT",
        "drive_unit": "ABSTRACT_AMOUNT_PER_TIME",
        "horizon": "STEADY_STATE",
        "quantifier": "ALL_ADMISSIBLE_MODELS",
    }
    _require(all(value[key] == val for key, val in supported.items()),
             Reason.UNSUPPORTED_SEMANTICS)
    _rational(value["constant_drive"])
    _interval(value["target"], Reason.INVALID_STRUCTURE)


def _scope(value: object) -> None:
    _require(type(value) is dict, Reason.INVALID_STRUCTURE)
    _require(value.get("kind") == "EXACT_LINEAR_FAMILY", Reason.UNSUPPORTED_SCOPE)
    _require("signature_origin" in value and "prior_origin" in value,
             Reason.MISSING_PROVENANCE)
    _keys(value, {"kind", "signature", "signature_origin", "independent_k10_prior",
                  "prior_origin"})
    _require(value["signature_origin"] == "DECLARED_SYNTHETIC_FIXTURE",
             Reason.MISSING_PROVENANCE)
    signature = value["signature"]
    _keys(signature, {"b", "a_plus_b", "determinant"}, Reason.INVALID_SIGNATURE)
    b, apb, d = (_rational(signature[k]) for k in ("b", "a_plus_b", "determinant"))
    # Necessary nondegenerate-family consistency only. The C++ engine must
    # independently qualify its bounded intermediate arithmetic in Stage 2.
    a = apb - b
    c = a * b - d
    _require(b > 0 and a > 0 and d > 0 and c > 0, Reason.INVALID_SIGNATURE)
    prior = value["independent_k10_prior"]
    if prior is None:
        _require(value["prior_origin"] == "NONE", Reason.MISSING_PROVENANCE)
    else:
        _require(value["prior_origin"] == "DECLARED_INDEPENDENT_SYNTHETIC_PRIOR",
                 Reason.MISSING_PROVENANCE)
        lo, hi = _interval(prior, Reason.INVALID_PRIOR)
        # k21 in [c/b,a] and a-k21 in supplied independent prior.
        _require(max(lo, Fraction(0)) <= min(hi, a - c/b), Reason.INVALID_PRIOR)


def _command(value: object) -> None:
    _keys(value, {"infusion_ml_per_min", "confidence", "rationale",
                  "safety_override", "warning_flags"}, Reason.INVALID_COMMAND)
    # Preserve textual decimals verbatim; no conversion to the model drive.
    # This is a wire representation check, not a command safety assessment.
    for key in ("infusion_ml_per_min", "confidence"):
        text = value[key]
        _require(type(text) is str and len(text) <= 64 and _matches(text, _DECIMAL),
                 Reason.INVALID_COMMAND)
    for key in ("rationale", "warning_flags"):
        _require(type(value[key]) is str and len(value[key]) <= 2048,
                 Reason.INVALID_COMMAND)
    _require(type(value["safety_override"]) is bool, Reason.INVALID_COMMAND)


def _snapshot(value: dict) -> None:
    _schema(value, SNAPSHOT_SCHEMA)
    _keys(value, {"schema", "source", "observation_valid", "original_command",
                  "claim", "scope"})
    source = value["source"]
    _keys(source, {"kind", "commit", "run_id", "tick"}, Reason.INVALID_SOURCE)
    _require(source["kind"] in ("VOLUME_SIMULATOR", "SYNTHETIC_AMOUNT_FIXTURE")
             and _matches(source["commit"], _COMMIT) and _matches(source["run_id"], _RUN)
             and type(source["tick"]) is int and 0 <= source["tick"] <= MAX_COMPONENT,
             Reason.INVALID_SOURCE)
    _require(type(value["observation_valid"]) is bool, Reason.INVALID_OBSERVATION)
    if source["kind"] == "VOLUME_SIMULATOR":
        _command(value["original_command"])
        # Volume sources cannot become amount claims merely by relabeling.
        _require(value["claim"] is None and value["scope"] is None,
                 Reason.UNSUPPORTED_SEMANTICS)
    else:
        _require(value["original_command"] is None, Reason.INVALID_COMMAND)
        _claim(value["claim"])
        _scope(value["scope"])


@dataclass(frozen=True, slots=True, init=False)
class Snapshot:
    """Value object; no mutable parsed structure or mutable byte buffer retained."""
    raw: bytes
    sha256: str

    def __init__(self, raw: bytes, expected_sha256: str | None):
        _raw_boundary(raw)
        _require(expected_sha256 is not None, Reason.MISSING_ANCHOR)
        _require(_matches(expected_sha256, _DIGEST), Reason.INVALID_ANCHOR)
        digest = _digest(raw)
        _require(digest == expected_sha256, Reason.DIGEST_MISMATCH)
        _snapshot(_parse(raw))
        object.__setattr__(self, "raw", raw)
        object.__setattr__(self, "sha256", digest)

    def detached_view(self) -> dict:
        return _parse(self.raw)


@dataclass(frozen=True, slots=True)
class Comparison:
    # Eligibility record only. No command, authorization or engine gate.
    status: Status
    reason: Reason
    snapshot_sha256: str | None = None


def compare(snapshot_raw: bytes, expected_sha256: str | None,
            request_raw: bytes | None) -> Comparison:
    """Pure, fail-closed gate for offline research eligibility.

    Snapshot and observation validation precede request validation. A valid
    volume snapshot is not comparable regardless of the supplied request.
    Only the separately anchored exact-linear synthetic contract can match.
    """
    digest = None
    try:
        snapshot = Snapshot(snapshot_raw, expected_sha256)
        digest = snapshot.sha256
        view = snapshot.detached_view()
        _require(view["observation_valid"], Reason.INVALID_OBSERVATION)
        if view["source"]["kind"] == "VOLUME_SIMULATOR":
            return Comparison(Status.NOT_COMPARABLE,
                              Reason.VOLUME_AMOUNT_MAPPING_UNQUALIFIED, digest)
        _require(request_raw is not None, Reason.MISSING_REQUEST)
        request = _parse(request_raw)
        _schema(request, REQUEST_SCHEMA)
        _keys(request, {"schema", "snapshot_sha256", "claim", "scope"})
        _require(_matches(request["snapshot_sha256"], _DIGEST)
                 and request["snapshot_sha256"] == digest, Reason.SNAPSHOT_MISMATCH)
        _claim(request["claim"])
        _scope(request["scope"])
        if request["claim"] != view["claim"] or request["scope"] != view["scope"]:
            return Comparison(Status.NOT_COMPARABLE, Reason.CONTEXT_MISMATCH, digest)
        return Comparison(Status.COMPARABLE, Reason.MATCHED_DECLARED_CONTRACT, digest)
    except ContractError as exc:
        return Comparison(Status.UNKNOWN, exc.reason, digest)
