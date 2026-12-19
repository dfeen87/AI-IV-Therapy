"""Deterministic observed Stage 1 qualification; no controller integration."""
from collections import Counter
from copy import deepcopy
from dataclasses import FrozenInstanceError, asdict
import hashlib
import json
from pathlib import Path

from contract import (Comparison, MAX_BYTES, Reason, REQUEST_SCHEMA, SNAPSHOT_SCHEMA,
                      Snapshot, Status, canonical_bytes, compare)


HERE = Path(__file__).resolve().parent
PARENT = "0ad992fe75bd98a259dc4a20ed1467759f03ad9a"
CASES = []


def check(condition, label):
    if not condition:
        raise AssertionError(label)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def fixture():
    return {
        "schema": SNAPSHOT_SCHEMA,
        "source": {"kind": "SYNTHETIC_AMOUNT_FIXTURE", "commit": PARENT,
                   "run_id": "contract-fixture-1", "tick": 0},
        "observation_valid": True,
        "original_command": None,
        "claim": {
            "quantity": "HIDDEN_EQUILIBRIUM_AMOUNT",
            "amount_unit": "ABSTRACT_AMOUNT",
            "drive_unit": "ABSTRACT_AMOUNT_PER_TIME",
            "horizon": "STEADY_STATE", "quantifier": "ALL_ADMISSIBLE_MODELS",
            "constant_drive": "50", "target": {"lo": "30", "hi": "60"},
        },
        "scope": {
            "kind": "EXACT_LINEAR_FAMILY",
            "signature": {"b": "1", "a_plus_b": "5/2", "determinant": "1"},
            "signature_origin": "DECLARED_SYNTHETIC_FIXTURE",
            "independent_k10_prior": None, "prior_origin": "NONE",
        },
    }


def volume():
    value = fixture()
    value["source"]["kind"] = "VOLUME_SIMULATOR"
    value["source"]["run_id"] = "volume-fixture-1"
    value["claim"] = value["scope"] = None
    value["original_command"] = {
        "infusion_ml_per_min": "2.5000", "confidence": "0.750",
        "rationale": "synthetic wire fixture",
        "safety_override": False, "warning_flags": "fixture-only",
    }
    return value


def request_for(value, raw):
    return {"schema": REQUEST_SCHEMA, "snapshot_sha256": digest(raw),
            "claim": deepcopy(value["claim"]), "scope": deepcopy(value["scope"])}


def change(value, path, replacement):
    out = deepcopy(value)
    parent = out
    for part in path[:-1]:
        parent = parent[part]
    parent[path[-1]] = replacement
    return out


def omit(value, path):
    out = deepcopy(value)
    parent = out
    for part in path[:-1]:
        parent = parent[part]
    del parent[path[-1]]
    return out


U = Status.UNKNOWN
N = Status.NOT_COMPARABLE
C = Status.COMPARABLE


def observe(label, raw, anchor, req, status, reason, identity):
    actual = compare(raw, anchor, req)
    check(actual == Comparison(status, reason, identity), (label, actual, status, reason))
    record = asdict(actual)
    check(set(record) == {"status", "reason", "snapshot_sha256"}, label + ": output authority")
    CASES.append({"case": label, **record})


def main():
    f = fixture()
    raw = canonical_bytes(f)
    h = digest(raw)
    req = request_for(f, raw)
    reqraw = canonical_bytes(req)
    observe("exact matched declared fixture", raw, h, reqraw, C,
            Reason.MATCHED_DECLARED_CONTRACT, h)
    observe("request absent", raw, h, None, U, Reason.MISSING_REQUEST, h)

    # Snapshot identity changes even if mathematical claim is unchanged.
    for label, changed in [
        ("different run", change(f, ("source", "run_id"), "other")),
        ("different tick", change(f, ("source", "tick"), 1)),
        ("different source commit", change(f, ("source", "commit"), "a" * 40)),
    ]:
        b = canonical_bytes(changed)
        observe(label + " with stale anchor", b, h, reqraw, U, Reason.DIGEST_MISMATCH, None)
        observe(label + " with fresh anchor but stale request", b, digest(b), reqraw,
                U, Reason.SNAPSHOT_MISMATCH, digest(b))
    observe("missing anchor", raw, None, reqraw, U, Reason.MISSING_ANCHOR, None)
    observe("uppercase anchor", raw, h.upper(), reqraw, U, Reason.INVALID_ANCHOR, None)
    observe("wrong anchor", raw, "0" * 64, reqraw, U, Reason.DIGEST_MISMATCH, None)
    observe("mutable bytearray", bytearray(raw), h, reqraw, U, Reason.INPUT_TYPE, None)

    # Exact raw bytes remain canonical despite a changed detached object.
    snap = Snapshot(raw, h)
    view = snap.detached_view()
    view["source"]["tick"] = 999
    view["scope"]["signature"]["b"] = "99"
    f["source"]["run_id"] = "mutated-exporter"
    check(snap.raw == raw and snap.sha256 == h, "snapshot bytes retained")
    check(snap.detached_view()["source"]["tick"] == 0, "detached source")
    check(snap.detached_view()["scope"]["signature"]["b"] == "1", "detached nested scope")
    check(snap.detached_view()["source"]["run_id"] == "contract-fixture-1", "detached exporter")
    immutable_checks = 4
    for attr, value in (("raw", b"x"), ("sha256", "x")):
        try:
            setattr(snap, attr, value)
        except FrozenInstanceError:
            immutable_checks += 1
        else:
            raise AssertionError("snapshot fields writable")

    f = fixture()
    v = volume()
    vb = canonical_bytes(v)
    vh = digest(vb)
    observe("volume valid with no request", vb, vh, None, N,
            Reason.VOLUME_AMOUNT_MAPPING_UNQUALIFIED, vh)
    observe("volume valid with synthetic request", vb, vh, reqraw, N,
            Reason.VOLUME_AMOUNT_MAPPING_UNQUALIFIED, vh)
    v_snap = Snapshot(vb, vh)
    check(v_snap.detached_view()["original_command"] == v["original_command"],
          "original complete volume command retained")
    v_snap.detached_view()["original_command"]["infusion_ml_per_min"] = "99"
    v["original_command"]["rationale"] = "modified by exporter"
    check(v_snap.raw == vb and v_snap.detached_view()["original_command"] ==
          volume()["original_command"], "volume command detached, exact decimal text")
    immutable_checks += 2

    # Invalid raw documents are independently anchored to exercise the parser,
    # not masked by digest mismatch.
    raw_invalid = [
        ("empty", b"", Reason.INVALID_JSON),
        ("too large", b" " * (MAX_BYTES + 1), Reason.INPUT_TOO_LARGE),
        ("size boundary", b"{}" + b" " * (MAX_BYTES-2), Reason.NONCANONICAL),
        ("invalid utf8", b"\xff", Reason.INVALID_JSON),
        ("syntax", b"{", Reason.INVALID_JSON),
        ("top-level array", b"[]\n", Reason.INVALID_STRUCTURE),
        ("extra whitespace", b" " + raw, Reason.NONCANONICAL),
        ("missing terminal lf", raw[:-1], Reason.NONCANONICAL),
        ("duplicate key", b'{"schema":"x","schema":"x"}\n', Reason.DUPLICATE_KEY),
        ("nested duplicate", b'{"n":{"x":0,"x":0}}\n', Reason.DUPLICATE_KEY),
        ("float", b'{"x":1.0}\n', Reason.INVALID_JSON),
        ("exponent number", b'{"x":1e2}\n', Reason.INVALID_JSON),
        ("nan", b'{"x":NaN}\n', Reason.INVALID_JSON),
        ("positive infinity", b'{"x":Infinity}\n', Reason.INVALID_JSON),
        ("negative infinity", b'{"x":-Infinity}\n', Reason.INVALID_JSON),
        ("long integer", b'{"x":12345678901234567890}\n', Reason.INVALID_JSON),
        ("unpaired unicode surrogate", b'{"x":"\\ud800"}\n', Reason.INVALID_JSON),
        ("unpaired surrogate key", b'{"\\ud800":0}\n', Reason.INVALID_JSON),
        ("depth boundary exceeded", b'{"x":' + b'['*13 + b'0' + b']'*13 + b'}\n',
         Reason.TOO_COMPLEX),
        ("parser recursion", b'{"x":' + b'['*2000 + b'0' + b']'*2000 + b'}\n',
         Reason.TOO_COMPLEX),
        ("node cap", canonical_bytes({"x": [0] * 513}), Reason.TOO_COMPLEX),
    ]
    for label, b, why in raw_invalid:
        observe("snapshot " + label, b, digest(b), reqraw, U, why, None)
        # Request parser has the same wire constraints; verify separately.
        observe("request " + label, raw, h, b, U, why, h)

    # Each modified, independently anchored snapshot checks a single semantic
    # or schema boundary. Null validity is not truthy; booleans aren't ticks.
    invalid_changes = [
        ("schema version", ("schema",), "v2", Reason.UNSUPPORTED_SCHEMA),
        ("source kind", ("source", "kind"), "REAL_PATIENT", Reason.INVALID_SOURCE),
        ("invalid commit", ("source", "commit"), "not-a-commit", Reason.INVALID_SOURCE),
        ("invalid run", ("source", "run_id"), "../controller", Reason.INVALID_SOURCE),
        ("negative tick", ("source", "tick"), -1, Reason.INVALID_SOURCE),
        ("boolean tick", ("source", "tick"), True, Reason.INVALID_SOURCE),
        ("tick cap", ("source", "tick"), 10**9 + 1, Reason.INVALID_SOURCE),
        ("null observation flag", ("observation_valid",), None, Reason.INVALID_OBSERVATION),
        ("string observation flag", ("observation_valid",), "true", Reason.INVALID_OBSERVATION),
        ("fixture command injection", ("original_command",), volume()["original_command"],
         Reason.INVALID_COMMAND),
        ("physical unit", ("claim", "amount_unit"), "mg", Reason.UNSUPPORTED_SEMANTICS),
        ("volume flow unit", ("claim", "drive_unit"), "mL/min", Reason.UNSUPPORTED_SEMANTICS),
        ("different quantity", ("claim", "quantity"), "OBSERVED_AMOUNT", Reason.UNSUPPORTED_SEMANTICS),
        ("transient horizon", ("claim", "horizon"), "FINITE_TIME", Reason.UNSUPPORTED_SEMANTICS),
        ("point quantifier", ("claim", "quantifier"), "ONE_MODEL", Reason.UNSUPPORTED_SEMANTICS),
        ("invalid target order", ("claim", "target"), {"lo":"60","hi":"30"}, Reason.INVALID_STRUCTURE),
        ("missing signature provenance", ("scope", "signature_origin"), None, Reason.MISSING_PROVENANCE),
        ("claim of observed physiology", ("scope", "signature_origin"), "CLINICAL",
         Reason.MISSING_PROVENANCE),
        ("invalid signature zero b", ("scope", "signature", "b"), "0", Reason.INVALID_SIGNATURE),
        ("invalid zero determinant", ("scope", "signature", "determinant"), "0",
         Reason.INVALID_SIGNATURE),
        ("degenerate signature", ("scope", "signature", "determinant"), "3/2",
         Reason.INVALID_SIGNATURE),
        ("negative a", ("scope", "signature", "a_plus_b"), "1/2", Reason.INVALID_SIGNATURE),
        ("prior flag without prior", ("scope", "prior_origin"), "DECLARED_INDEPENDENT_SYNTHETIC_PRIOR",
         Reason.MISSING_PROVENANCE),
        ("catalogue scope", ("scope", "kind"), "DECLARED_FINITE_CATALOG", Reason.UNSUPPORTED_SCOPE),
        ("conditional kernel scope", ("scope", "kind"), "CONDITIONAL_LINEAR_KERNEL",
         Reason.UNSUPPORTED_SCOPE),
    ]
    for label, path, replacement, why in invalid_changes:
        b = canonical_bytes(change(f, path, replacement))
        observe("snapshot " + label, b, digest(b), reqraw, U, why, None)
        if path[0] in ("claim", "scope"):
            observe("request " + label, raw, h, canonical_bytes(change(req, path, replacement)),
                    U, why, h)

    for label, path, why in [
        ("missing observation flag", ("observation_valid",), Reason.INVALID_STRUCTURE),
        ("missing source", ("source",), Reason.INVALID_STRUCTURE),
        ("missing source tick", ("source", "tick"), Reason.INVALID_SOURCE),
        ("missing claim target", ("claim", "target"), Reason.INVALID_STRUCTURE),
        ("missing signature origin", ("scope", "signature_origin"), Reason.MISSING_PROVENANCE),
        ("missing prior origin", ("scope", "prior_origin"), Reason.MISSING_PROVENANCE),
        ("missing signature determinant", ("scope", "signature", "determinant"), Reason.INVALID_SIGNATURE),
    ]:
        b = canonical_bytes(omit(f, path))
        observe(label, b, digest(b), reqraw, U, why, None)

    # Unknown fields, including attempted authority and completeness flags.
    for label, obj, is_request in [
        ("snapshot unknown action", dict(f, command_override="ignored?"), False),
        ("request unknown action", dict(req, command_override="ignored?"), True),
        ("scope completeness flag", change(f, ("scope",), dict(f["scope"], declared_closed=True)), False),
        ("scope external kernel flag", change(req, ("scope",), dict(req["scope"], externally_qualified=True)), True),
    ]:
        b = canonical_bytes(obj)
        if is_request:
            observe(label, raw, h, b, U, Reason.INVALID_STRUCTURE, h)
        else:
            observe(label, b, digest(b), reqraw, U, Reason.INVALID_STRUCTURE, None)

    # Invalid observations are preserved in a structurally valid snapshot,
    # but never become comparable (including volume cases).
    for base in (fixture(), volume()):
        b = canonical_bytes(change(base, ("observation_valid",), False))
        observe("invalid observation " + base["source"]["kind"], b, digest(b), None,
                U, Reason.INVALID_OBSERVATION, digest(b))

    for label, path, replacement, why in [
        ("volume relabeled claim", ("claim",), f["claim"], Reason.UNSUPPORTED_SEMANTICS),
        ("volume relabeled scope", ("scope",), f["scope"], Reason.UNSUPPORTED_SEMANTICS),
        ("volume missing command", ("original_command",), None, Reason.INVALID_COMMAND),
        ("volume float command encoded as int", ("original_command", "infusion_ml_per_min"), 2,
         Reason.INVALID_COMMAND),
        ("volume NaN command", ("original_command", "infusion_ml_per_min"), "NaN",
         Reason.INVALID_COMMAND),
        ("volume false override as int", ("original_command", "safety_override"), 0,
         Reason.INVALID_COMMAND),
        ("volume oversized rationale", ("original_command", "rationale"), "x"*2049,
         Reason.INVALID_COMMAND),
    ]:
        b = canonical_bytes(change(volume(), path, replacement))
        observe(label, b, digest(b), None, U, why, None)

    # Canonical rational strings are admitted at exact bounds only.
    rational_bad = [None, True, 1, "-1", "+1", "01", "1.0", "1e0", "1/0",
                    "2/2", "0/2", "1/01", "1000000001", "1/1000000001", "1/"+"9"*50]
    for i, invalid in enumerate(rational_bad):
        b = canonical_bytes(change(f, ("claim", "constant_drive"), invalid))
        observe(f"invalid rational {i:02d}", b, digest(b), reqraw, U,
                Reason.INVALID_RATIONAL, None)
    for r in ("0", "1000000000", "1/1000000000", "999999999/1000000000"):
        ext = change(f, ("claim", "constant_drive"), r)
        b = canonical_bytes(ext)
        observe("valid rational " + r, b, digest(b), canonical_bytes(request_for(ext, b)),
                C, Reason.MATCHED_DECLARED_CONTRACT, digest(b))

    # The prior may overlap or meet the exact feasible prior endpoint.
    for prior, expected, label in [
        ({"lo":"2/5","hi":"4/5"}, C, "restricted family"),
        ({"lo":"1","hi":"1"}, C, "prior touches boundary"),
        ({"lo":"0","hi":"0"}, C, "prior zero boundary"),
        ({"lo":"1","hi":"2"}, C, "prior overlap"),
        ({"lo":"1000000000","hi":"1000000000"}, U, "empty prior intersection"),
        ({"lo":"4/5","hi":"2/5"}, U, "inverted prior"),
    ]:
        restricted = change(f, ("scope", "independent_k10_prior"), prior)
        restricted["scope"]["prior_origin"] = "DECLARED_INDEPENDENT_SYNTHETIC_PRIOR"
        b = canonical_bytes(restricted)
        observe(label, b, digest(b), canonical_bytes(request_for(restricted, b)), expected,
                Reason.MATCHED_DECLARED_CONTRACT if expected == C else Reason.INVALID_PRIOR,
                digest(b) if expected == C else None)
    ext = change(f, ("scope", "independent_k10_prior"), {"lo":"2/5","hi":"4/5"})
    b = canonical_bytes(ext)
    observe("prior supplied without independent provenance", b, digest(b), reqraw,
            U, Reason.MISSING_PROVENANCE, None)

    # Exact same observation identity but different valid mathematical queries:
    # NOT_COMPARABLE, not a contradiction or a math gate.
    for label, path, replacement in [
        ("different drive", ("claim", "constant_drive"), "51"),
        ("different target", ("claim", "target"), {"lo":"25","hi":"75"}),
        ("different valid signature", ("scope", "signature", "determinant"), "1/2"),
    ]:
        observe(label, raw, h, canonical_bytes(change(req, path, replacement)),
                N, Reason.CONTEXT_MISMATCH, h)
    other_prior = change(req, ("scope", "independent_k10_prior"), {"lo":"2/5","hi":"4/5"})
    other_prior["scope"]["prior_origin"] = "DECLARED_INDEPENDENT_SYNTHETIC_PRIOR"
    observe("different independent prior", raw, h, canonical_bytes(other_prior),
            N, Reason.CONTEXT_MISMATCH, h)
    observe("request digest malformed", raw, h,
            canonical_bytes(change(req, ("snapshot_sha256",), "wrong")), U,
            Reason.SNAPSHOT_MISMATCH, h)

    # Deterministic exhaustive single-byte bit flips of this finite fixture.
    # Test both the unchanged anchor and recomputed anchor with stale request.
    # This establishes finite input/identity behavior, not authentication.
    mutation_counts = Counter()
    for pos in range(len(raw)):
        b = raw[:pos] + bytes([raw[pos] ^ 1]) + raw[pos+1:]
        for anchor_mode, anchor in (("trusted_anchor", h), ("recomputed_anchor", digest(b))):
            outcome = compare(b, anchor, reqraw)
            check(outcome.status == U, ("mutated fixture became eligible", pos, outcome))
            if anchor_mode == "trusted_anchor":
                check(outcome.reason == Reason.DIGEST_MISMATCH, ("stale anchor", pos, outcome))
            mutation_counts[(anchor_mode, outcome.status.value, outcome.reason.value)] += 1

    counts = Counter((case["status"].value, case["reason"].value) for case in CASES)
    evidence = {
        "schema": "ai-iv.shadow.stage1.observed.v1",
        "source_sha256": {name: digest((HERE/name).read_bytes())
                          for name in ("contract.py", "test_contract.py")},
        "fixture_sha256": {"amount": h, "volume": vh},
        "named_cases": len(CASES), "immutability_checks": immutable_checks,
        "case_status_counts": dict(sorted(Counter(c["status"].value for c in CASES).items())),
        "case_reason_counts": [{"status": s, "reason": r, "observed": n}
                               for (s,r),n in sorted(counts.items())],
        "single_byte_mutation_positions": len(raw),
        "mutation_checks": sum(mutation_counts.values()),
        "mutation_results": [{"anchor_mode": a, "status": s, "reason": r, "observed": n}
                             for (a,s,r),n in sorted(mutation_counts.items())],
        "cases": CASES,
    }
    print(json.dumps(evidence, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
