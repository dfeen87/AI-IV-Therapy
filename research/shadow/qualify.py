"""Independent, offline reconciliation of the four already-executed campaigns.

No imports from the implementation or its testing modules. This verifies
records, sources and current replay artifacts; it does not rerun numerical
models or impersonate a clinical or real-time qualification.
"""
from collections import Counter
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import argparse
import json
import re
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
BASE = "0ad992fe75bd98a259dc4a20ed1467759f03ad9a"
PRIOR = "e73051463d41ef04a5bad1d3b39e6e3f39ef6d38"
PINNED = {
    1: "2be931e8c44a094c66a864ac7fbc312d42ca57ad82cc81110ee5715c7dcbabad",
    2: "437fc92f4b450461562757af1960590085d20906d7b6a09dabd57102b4f43832",
    3: "c96a05eab62a93ff4d3bc5cd4a7490b2c5e9f720f6d3d5fb725b692ffac05008",
    4: "8f99b8b150181b7911f4549a2b6e3ac66a1c0b754a16e138af2de04592dd7afd",
}
MUTABLE = {
    "SHADOW.md", "research/shadow/README.md", "research/shadow/Makefile",
    ".github/workflows/shadow-research.yml",
}
PRIOR_SHADOW = {
    "STAGE2.md", "STAGE3.md", "STAGE4.md", "baseline_trace.cpp", "contract.py",
    "ledger.py", "replay.py", "replay_worker.cpp", "test_contract.py",
    "test_ledger.py", "test_noninterference.py", "test_replay.py",
    *(f"stage{i}_evidence.json" for i in PINNED),
}
IMMUTABLE = {"research/shadow/" + x for x in PRIOR_SHADOW}
NEW = {"research/shadow/" + x for x in (
    "STAGE5.md", "qualify.py", "stage5_evidence.json")}
SCOPE = MUTABLE | IMMUTABLE | NEW
DIFF_AXES = (
    "command_differences", "state_history_differences", "accounting_differences",
    "raw_input_differences", "whole_tick_differences",
)


class AuditError(Exception):
    pass


def require(condition, label):
    if not condition:
        raise AuditError(label)


def digest(raw):
    return sha256(raw).hexdigest()


def filehash(path):
    return digest(path.read_bytes())


def valid_hash(value):
    return isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value) is not None


def unique(rows, key, label):
    values = [key(row) for row in rows]
    require(len(set(values)) == len(values), label)
    return values


def counts(rows, key):
    return dict(sorted(Counter(key(row) for row in rows).items()))


def reconcile_hashes(evidence):
    hashes = {}
    links = 0
    roots = {1: HERE, 2: HERE.parent, 3: HERE, 4: ROOT}
    for stage, e in evidence.items():
        require(e["schema"] == f"ai-iv.shadow.stage{stage}.observed.v1", "schema")
        for name, claimed in e["source_sha256"].items():
            path = (roots[stage] / name).resolve()
            require(path.is_relative_to(ROOT) and valid_hash(claimed), "manifest path/digest")
            relative = str(path.relative_to(ROOT))
            require(hashes.get(relative, claimed) == claimed, "shared source contradiction")
            require(filehash(path) == claimed, "source digest mismatch")
            hashes[relative] = claimed
            links += 1
    return {"verified_digest_links": links, "distinct_files_verified": len(hashes),
            "verified_files": dict(sorted(hashes.items()))}


def audit_stage1(e):
    rows = e["cases"]
    unique(rows, lambda r: r["case"], "stage1 duplicate case")
    require(len(rows) == e["named_cases"], "stage1 case count")
    status = counts(rows, lambda r: r["status"])
    require(status == e["case_status_counts"], "stage1 status count")
    reason = Counter((r["status"], r["reason"]) for r in rows)
    declared = {(r["status"], r["reason"]): r["observed"] for r in e["case_reason_counts"]}
    require(len(declared) == len(e["case_reason_counts"]) and reason == declared, "stage1 reason count")
    mutations = e["mutation_results"]
    unique(mutations, lambda r: (r["anchor_mode"], r["status"], r["reason"]), "mutation duplicate bucket")
    by_anchor = Counter()
    for r in mutations:
        require(r["status"] == "UNKNOWN" and r["observed"] > 0, "mutation eligible")
        by_anchor[r["anchor_mode"]] += r["observed"]
    require(set(by_anchor) == {"trusted_anchor", "recomputed_anchor"} and
            all(n == e["single_byte_mutation_positions"] for n in by_anchor.values()) and
            sum(by_anchor.values()) == e["mutation_checks"], "mutation denominator")
    return {"named_cases": len(rows), "status_counts": status,
            "mutation_evaluations_by_anchor": dict(sorted(by_anchor.items())),
            "mutations_eligible": sum(r["observed"] for r in mutations if r["status"] != "UNKNOWN"),
            "reported_immutability_checks": e["immutability_checks"]}


def audit_stage2(e):
    named = e["actual_engine_named"]
    unique(named, lambda r: r["case"], "stage2 duplicate case")
    require(len(named) == e["actual_engine_named_count"], "stage2 named count")
    for row in named:
        require(row["evaluation"] == "EVALUATED" and row["failure"] is None and
                row["eligibility"]["status"] == "COMPARABLE" and row["worker_identity_verified"],
                "stage2 invalid evaluation")
    bucket = Counter((r["engine"]["gate"], r["engine"]["reason"]) for r in named)
    summary = e["actual_engine_named_outcome_counts"]
    require(len(summary) == len(bucket) and bucket ==
            {(r["gate"], r["reason"]): r["observed"] for r in summary}, "stage2 outcome count")
    grid = e["independent_exact_grid"]
    # The previous actual replay compares every row to a Fraction oracle.
    # Only a digest and aggregate buckets are frozen, not the individual rows.
    grid_buckets = grid["outcome_counts"]
    unique(grid_buckets, lambda r: (r["gate"], r["reason"]), "grid duplicate bucket")
    require(valid_hash(grid["observed_rows_sha256"]) and
            all(r["observed"] > 0 for r in grid_buckets) and
            sum(r["observed"] for r in grid_buckets) == grid["observed_cases"], "grid aggregate denominator")
    direct = e["direct_worker"]
    unique(direct["cases"], lambda r: r["case"], "direct worker duplicate")
    require(len(direct["cases"]) == direct["observed_cases"], "direct worker count")
    faults = e["fault_injection"]
    blocked, failed = faults["blocked_cases"], faults["failure_cases"]
    unique(blocked + failed, lambda r: r["case"], "stage2 duplicate fault")
    require(len(blocked) == faults["blocked_count"] and len(failed) == faults["failure_count"],
            "stage2 fault denominator")
    require(all(r["evaluation"] == "NOT_EVALUATED" and r["eligibility"]["status"] != "COMPARABLE"
                and r["engine"] is None and r["worker_launched"] is False for r in blocked),
            "ineligible worker launch")
    require(all(r["evaluation"] == "FAILED" and r["failure"] is not None and
                r["engine"] is None for r in failed) and faults["timeout_child_reaped"],
            "execution failure counted as evaluation")
    return {"named_engine_evaluations": len(named),
            "named_gate_counts": counts(named, lambda r: r["engine"]["gate"]),
            "grid_aggregate_evaluations": sum(r["observed"] for r in grid_buckets),
            "grid_rows_digest": grid["observed_rows_sha256"],
            "direct_protocol_cases": len(direct["cases"]),
            "blocked_no_launch": len(blocked), "execution_failures": len(failed),
            "timeout_child_reaped": faults["timeout_child_reaped"]}


def audit_stage3(e):
    capture, storage = e["capture"], e["storage"]
    rows = capture["cases"]
    unique(rows, lambda r: r["case"], "stage3 duplicate capture")
    for r in rows:
        c = r["classification"]
        matched = c["reference_context_matched"] and c["reference_state"] == "REFERENCE_VALID"
        truth = {"GREEN": "SATISFIED", "RED": "VIOLATED"}.get(r["gate"])
        require(c["shadow_truth"] == truth, "stage3 gate truth mismatch")
        if r["failure"] is not None:
            expected = "REPLAY_FAILED"
            require(r["gate"] is None, "failed capture gate")
        elif c["reason"] == "SHADOW_NOT_COMPARABLE":
            expected = "NOT_COMPARABLE"
            require(r["gate"] is None, "not comparable gate")
        elif matched and truth is not None and c["reference_truth"] in ("SATISFIED", "VIOLATED"):
            expected = "AGREEMENT" if truth == c["reference_truth"] else "DISAGREEMENT"
        else:
            expected = "INCONCLUSIVE"
        require(c["outcome"] == expected and valid_hash(r["normalized_event_sha256"]),
                "stage3 classification mismatch")
    observed = counts(rows, lambda r: r["classification"]["outcome"])
    require(len(rows) == capture["named_count"] and observed == capture["outcome_counts"], "stage3 capture count")
    checks = storage["cases"]
    unique(checks, lambda r: r["case"], "stage3 duplicate storage case")
    require(len(checks) == storage["observed_checks"] and all(r["observed"] in {"PASS", "HEAD_MISMATCH", "INVALID_HEAD",
                "CORRUPT_LEDGER", "LIMIT_EXCEEDED", "LOCK_BUSY", "STORAGE_FAILURE", "COMMIT_UNCERTAIN"}
                for r in checks),
            "stage3 storage check")
    require(storage["records_appended_and_reopened"] == storage["independent_chain_hash_matches"] == len(rows),
            "stage3 chain denominator")
    return {"captured_attempts": len(rows), "outcomes": observed, "storage_checks": len(checks),
            "verified_reopened_records": storage["records_appended_and_reopened"],
            "storage_dispositions": counts(checks, lambda r: r["observed"]),
            "reported_record_limit": storage["record_limit_verified"]}


def audit_stage4(e):
    coverage, pairs, volume, trials = e["coverage"], e["pairs"], e["volume_exports"], e["fault_trials"]
    unique(pairs, lambda r: (r["case"], r["scenario"]), "stage4 duplicate pair")
    unique(trials, lambda r: r["case"], "stage4 duplicate trial")
    require(set(unique(volume, lambda r: r["scenario"], "duplicate volume scenario")) == set(coverage),
            "volume scenario coverage")
    require(len(pairs) == e["paired_trace_comparisons"] and len(trials) == e["fault_trial_count"],
            "stage4 pair/trial count")
    paired_ticks = 0
    for pair in pairs:
        require(pair["ticks_compared"] == coverage[pair["scenario"]]["ticks"] > 0, "pair tick denominator")
        require(pair["equal_bytes"] is True and pair["equal_sha256"] is True and
                all(pair[k] == 0 for k in DIFF_AXES), "trace difference")
        paired_ticks += pair["ticks_compared"]
    require(paired_ticks == e["paired_ticks_compared"] and e["baseline_off_executions"] == len(coverage),
            "paired tick total")
    # One positive control is a separate nominal execution, not an equality pair.
    require(e["total_baseline_executions"] == len(coverage) + len(pairs) + 1 and
            e["baseline_ticks_executed"] == sum(c["ticks"] for c in coverage.values()) +
            paired_ticks + coverage["nominal"]["ticks"], "baseline execution denominator")
    observed = Counter()
    for v in volume:
        c = coverage[v["scenario"]]
        n = c["ticks"]
        require(c["valid_estimates"] + c["invalid_estimates"] == n and
                c["history_and_accounting_oracles_passed"] is True, "scenario coverage")
        require(v["observed_exports"] == v["commands_preserved"] == v["verified_ledger_entries"] ==
                v["verified_no_worker_launch"] == n, "volume preservation")
        require(v["outcome_counts"] == {k: n for k, n in (
            ("NOT_COMPARABLE", c["valid_estimates"]), ("INCONCLUSIVE", c["invalid_estimates"])) if n},
            "volume classification")
        observed.update(v["outcome_counts"])
    require(e["volume_no_launch_marker_positive_control"] is True, "no-launch positive control")
    for r in trials:
        v = r["evidence"]
        if v["evaluation"] == "FAILED":
            require(v["outcome"] == "REPLAY_FAILED" and v["failure"] is not None and
                    v["engine_gate"] is None, "stage4 execution failure")
        elif v["evaluation"] == "NOT_EVALUATED":
            require(v["engine_gate"] is None and v["outcome"] == "INCONCLUSIVE" and
                    v["failure"] is None, "stage4 unqualified evaluation")
        else:
            require(v["evaluation"] == "EVALUATED" and v["eligibility"] == "COMPARABLE" and
                    v["engine_gate"] in ("GREEN", "RED", "UNKNOWN") and v["failure"] is None,
                    "stage4 invalid engine outcome")
            if v["engine_gate"] == "UNKNOWN":
                require(v["outcome"] == "INCONCLUSIVE", "unknown mathematical result")
        if r["storage"] != "COMMITTED":
            require(v["evaluation"] == "EVALUATED", "storage fault not captured evaluation")
    held = [r for r in trials if r.get("baseline_completed_before_worker_release") is True]
    require(len(held) == 1 and held[0]["evidence"]["outcome"] == "REPLAY_FAILED" and
            any(r["case"] == "baseline completed while held worker pending" for r in pairs) and
            any(r["case"] == "held worker after release" for r in pairs), "held worker order")
    require(all(e["positive_control"][k] is True for k in (
        "actual_input_change_detected", "actual_command_change_detected", "actual_history_change_detected")),
        "changed input positive control")
    corrupt = e["corruption_detection"]
    unique(corrupt, lambda r: r["case"], "duplicate corruption control")
    require(all(r["detected"] is True and r["affected_axis"] in DIFF_AXES for r in corrupt),
            "trace corruption not detected")
    return {"paired_traces": len(pairs), "paired_ticks": paired_ticks,
            "baseline_executions": e["total_baseline_executions"], "executed_ticks": e["baseline_ticks_executed"],
            "volume_exports": sum(v["observed_exports"] for v in volume),
            "volume_outcomes": dict(sorted(observed.items())),
            "volume_commands_preserved": sum(v["commands_preserved"] for v in volume),
            "volume_no_launch": sum(v["verified_no_worker_launch"] for v in volume),
            "named_trials": len(trials), "trial_storage_dispositions": counts(trials, lambda r: r["storage"]),
            "held_worker_order_witness": len(held), "trace_corruptions_detected": len(corrupt)}


def audit_runtime(e, runtime, baseline, worker):
    require(runtime["baseline_binary_sha256"] == filehash(baseline) and
            runtime["worker_binary_sha256"] == filehash(worker), "runtime binary mismatch")
    refs = runtime["trace_digests"]
    require(set(refs) == set(e["coverage"]) and all(valid_hash(v) for v in refs.values()), "runtime reference hashes")
    require(runtime["coverage"] == e["coverage"], "runtime coverage")
    pairs = runtime["pair_hashes"]
    require(len(pairs) == len(e["pairs"]), "runtime pair count")
    sizes = {}
    for p, expected in zip(pairs, e["pairs"]):
        s = p["scenario"]
        require((p["case"], s) == (expected["case"], expected["scenario"]), "runtime pair identity")
        require(p["off_sha256"] == p["on_sha256"] == refs[s], "runtime pair digest")
        require(type(p["off_bytes"]) is int and 0 < p["off_bytes"] == p["on_bytes"] and
                sizes.get(s, p["off_bytes"]) == p["off_bytes"], "runtime pair size")
        sizes[s] = p["off_bytes"]
    ledgers = runtime["volume_ledger_hashes"]
    require(set(unique(ledgers, lambda r: r["scenario"], "runtime ledger duplicate")) == set(refs) and
            all(valid_hash(r["head"]) and valid_hash(r["file_sha256"]) for r in ledgers), "runtime ledger identities")
    changed = runtime["positive_control_differences"]
    require(valid_hash(runtime["perturbed_trace_sha256"]) and
            runtime["perturbed_trace_sha256"] != refs["nominal"] and
            changed["equal_bytes"] is False and changed["equal_sha256"] is False and
            all(0 < changed[k] <= e["coverage"]["nominal"]["ticks"] for k in (
                "command_differences", "state_history_differences", "raw_input_differences", "whole_tick_differences")),
            "runtime positive control")
    return {"paired_hashes_and_sizes_verified": len(pairs), "reference_scenarios": len(refs),
            "ledger_identity_records": len(ledgers), "binary_identities_verified": 2,
            "actual_changed_input_detected": True}


def mutation_controls(evidence, runtime, baseline, worker):
    # Reconcile copies, never alter original evidence; require the specific
    # rejection reason rather than counting any unrelated exception as a pass.
    cases = []
    def reject(label, value, mutate, verify, error):
        altered = deepcopy(value)
        mutate(altered)
        try:
            verify(altered)
        except AuditError as exc:
            require(str(exc) == error, "wrong mutation rejection: " + label)
            cases.append({"case": label, "rejected": True, "reason": error})
        else:
            raise AuditError("mutation accepted: " + label)
    reject("source digest", evidence, lambda e: e[1]["source_sha256"].update({"contract.py": "0"*64}),
           reconcile_hashes, "source digest mismatch")
    reject("stage1 count", evidence[1], lambda e: e.update(named_cases=e["named_cases"]+1),
           audit_stage1, "stage1 case count")
    reject("stage2 blocked worker launch", evidence[2],
           lambda e: e["fault_injection"]["blocked_cases"][0].update(worker_launched=True),
           audit_stage2, "ineligible worker launch")
    reject("stage3 false agreement", evidence[3],
           lambda e: e["capture"]["cases"][1]["classification"].update(outcome="AGREEMENT"),
           audit_stage3, "stage3 classification mismatch")
    reject("stage4 changed command", evidence[4], lambda e: e["pairs"][0].update(command_differences=1),
           audit_stage4, "trace difference")
    reject("stage4 changed denominator", evidence[4], lambda e: e.update(paired_ticks_compared=0),
           audit_stage4, "paired tick total")
    reject("stage4 missing command archive", evidence[4], lambda e: e["volume_exports"][0].update(commands_preserved=0),
           audit_stage4, "volume preservation")
    check = lambda r: audit_runtime(evidence[4], r, baseline, worker)
    reject("wrong worker binary", runtime, lambda r: r.update(worker_binary_sha256="0"*64),
           check, "runtime binary mismatch")
    reject("runtime missing pair", runtime, lambda r: r["pair_hashes"].pop(), check, "runtime pair count")
    reject("runtime wrong pair identity", runtime, lambda r: r["pair_hashes"][0].update(case="changed"),
           check, "runtime pair identity")
    reject("runtime matching but wrong digests", runtime,
           lambda r: r["pair_hashes"][0].update(off_sha256="0"*64, on_sha256="0"*64),
           check, "runtime pair digest")
    reject("runtime mismatched bytes", runtime, lambda r: r["pair_hashes"][0].update(on_bytes=1),
           check, "runtime pair size")
    reject("runtime vacuous positive control", runtime,
           lambda r: r["positive_control_differences"].update(command_differences=0),
           check, "runtime positive control")
    return cases


def git_scope():
    def git(*args):
        return subprocess.check_output(["git", "-C", str(ROOT), *args])
    for ancestor in (BASE, PRIOR):
        subprocess.run(["git", "-C", str(ROOT), "merge-base", "--is-ancestor", ancestor, "HEAD"], check=True)
    changed = {x.decode() for x in git("diff", "--name-only", "--no-renames", "-z", BASE, "HEAD").split(b"\0") if x}
    require(changed == SCOPE, "stacked diff scope")
    for path in IMMUTABLE:
        require(git("show", f"{PRIOR}:{path}") == (ROOT/path).read_bytes(), "prior artifact changed")
    require((ROOT/"SHADOW.md").read_bytes().startswith(git("show", f"{PRIOR}:SHADOW.md")),
            "prior architecture history rewritten")
    print(json.dumps({"base": BASE, "stage4": PRIOR, "checked_head": git("rev-parse","HEAD").decode().strip(),
                      "changed_paths": sorted(changed), "unchanged_prior_artifacts": len(IMMUTABLE)}, sort_keys=True))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--git-scope", action="store_true")
    args = p.parse_args()
    if args.git_scope:
        git_scope()
        return
    evidence = {}
    matched = {}
    for i, anchor in PINNED.items():
        raw = (HERE/f"stage{i}_evidence.json").read_bytes()
        require(digest(raw) == anchor, "prior evidence digest changed")
        profiles = ("generated",) if i == 1 else ("generated", "sanitized")
        for profile in profiles:
            require((HERE/f"stage{i}_evidence.{profile}.json").read_bytes() == raw, "prior replay mismatch")
        matched[str(i)] = list(profiles)
        evidence[i] = json.loads(raw)
    source = reconcile_hashes(evidence)
    stages = {"1": audit_stage1(evidence[1]), "2": audit_stage2(evidence[2]),
              "3": audit_stage3(evidence[3]), "4": audit_stage4(evidence[4])}
    profiles = {}
    for name, suffix in (("generated", ""), ("sanitized", "_sanitized")):
        runtime = json.loads((HERE/f"stage4_runtime.{name}.json").read_bytes())
        baseline, worker = HERE/("baseline_trace"+suffix), HERE/("replay_worker"+suffix)
        profiles[name] = audit_runtime(evidence[4], runtime, baseline, worker)
        if not suffix:
            mutations = mutation_controls(evidence, runtime, baseline, worker)
    print(json.dumps({"schema": "ai-iv.shadow.stage5.audit.v1",
                      "auditor_sha256": filehash(Path(__file__)),
                      "prior_evidence_sha256": PINNED, "strict_replay_profiles": matched,
                      "source_reconciliation": source, "stage_reconciliation": stages,
                      "runtime_artifact_checks": profiles, "mutation_controls": mutations},
                     sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
