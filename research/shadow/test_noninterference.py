"""Actual baseline-core trace equality under isolated offline shadow trials."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from dataclasses import dataclass
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import tempfile
import time
from unittest import mock

import ledger
from contract import SNAPSHOT_SCHEMA, canonical_bytes
from ledger import Code, GENESIS, LedgerError, append, capture, verify
from replay import MAX_STDOUT, MAX_STDERR
from test_contract import fixture, change, check
from test_replay import inputs, query
from test_ledger import oracle_line, reference

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent.parent
SOURCE="0ad992fe75bd98a259dc4a20ed1467759f03ad9a"
SCENARIOS=("nominal","malformed","accounting")
TICKS=64
MAX_TRACE=8*1024*1024
COMMAND_KEYS={"infusion_ml_per_min","confidence","rationale","safety_override","warning_flags"}
STATE_KEYS=("estimated","routed","clean","validated","history","forecast")
ACCOUNT_KEYS=("volume_pre_reset","volume_before","volume_after","reset")
CORE_FILES=("src/simulation_engine.hpp","src/simulation_engine.cpp",
            "src/StateEstimator.hpp","src/StateEstimator.cpp","src/AdaptiveController.hpp",
            "src/AdaptiveController.cpp","src/SafetyMonitor.hpp","src/SafetyMonitor.cpp",
            "src/precision_spine/PrecisionSpine.hpp","src/precision_spine/PrecisionSpine.cpp",
            "src/precision_spine/TreatmentFlow.hpp","src/domains/metabojoint_domain.hpp",
            "src/iv_system_types.hpp","src/config_defaults.hpp","src/Utils.hpp")


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


@dataclass(frozen=True,slots=True)
class Trace:
    raw: bytes

    @property
    def digest(self):
        return sha(self.raw)

    def view(self):
        rows=[json.loads(line) for line in self.raw.split(b"\n")[:-1]]
        return rows[0],rows[1:]


def actual_trace(binary,scenario,perturb=False):
    # Trusted, finite harness produces stdout only after independent core run.
    # It receives no observation path, reference result, stdin or ledger state.
    args=[str(binary),scenario]+(["perturb"] if perturb else [])
    with tempfile.TemporaryDirectory(prefix="shadow-baseline-") as cwd, tempfile.TemporaryFile() as out:
        run=subprocess.run(args,stdin=subprocess.DEVNULL,stdout=out,stderr=subprocess.PIPE,
                           cwd=cwd,timeout=20)
        check(run.returncode==0 and not run.stderr,("baseline failed",scenario,run.returncode,run.stderr[:500]))
        check(0<out.tell()<=MAX_TRACE,"baseline trace size")
        out.seek(0);raw=out.read(MAX_TRACE+1)
    t=Trace(raw);header,rows=t.view()
    check(raw.endswith(b"\n") and header=={"schema":"ai-iv.shadow.baseline.trace.v1",
            "scenario":scenario,"source_commit":SOURCE,"ticks":TICKS,"perturb":perturb},
          ("trace header",header))
    check(len(rows)==TICKS and [r["tick"] for r in rows]==list(range(TICKS)),"trace ticks")
    return t


def coverage(trace):
    header,rows=trace.view()
    hist=[];previous=0.0;flags=Counter()
    valid_count=forecast_count=zero_count=reset_count=0; max_history=0
    keys={"tick","logical_ms","dt_minutes","reset","raw_valid","raw","measurement","estimated",
          "routed","clean","validated","history","forecast","prior_rate","command",
          "volume_pre_reset","volume_before","volume_after","vault"}
    prior_rate=0.4
    for r in rows:
        check(set(r)==keys and len(r["raw"])==14 and len(r["measurement"])==14,
              "complete trace row")
        check(len(r["estimated"])==len(r["validated"])==13 and
              len(r["routed"])==len(r["clean"])==5 and len(r["vault"])==3,"state fields")
        check(set(r["command"])==COMMAND_KEYS,"command fields")
        check(float(r["prior_rate"])==prior_rate,"actual prior command not propagated")
        rate=float(r["command"]["infusion_ml_per_min"])
        check(math.isfinite(rate) and rate>=0 and math.isfinite(float(r["command"]["confidence"])),
              "malformed output trace")
        prior_rate=rate
        valid=r["estimated"][11]
        check(type(valid) is bool and type(r["raw_valid"]) is bool,"validity type")
        if valid:
            hist=(hist+[r["estimated"]])[-50:]
            valid_count+=1
        else:
            hist=[]
            check(r["forecast"] is None and rate==0 and
                  "INVALID_SIMULATION_INPUT" in r["command"]["warning_flags"],"invalid observation not withheld")
        check(r["history"]==hist,"independent public-history recurrence")
        max_history=max(max_history,len(hist))
        forecast_count+=r["forecast"] is not None
        zero_count+=rate==0
        reset_count+=r["reset"]
        flags.update(r["command"]["warning_flags"].split())
        before=float(r["volume_before"]);after=float(r["volume_after"])
        check(float(r["volume_pre_reset"])==previous,"accounting pre-reset continuity")
        check(before==(0.0 if r["reset"] else previous),"accounting reset continuity")
        dt=float(r["dt_minutes"])
        # Compare arithmetic independently with a tight rounding tolerance;
        # exact trace equivalence is tested separately byte-for-byte.
        expected=before+rate*dt if dt>0 else before
        check(math.isclose(after,expected,rel_tol=2e-15,abs_tol=2e-15),"accounting recurrence")
        previous=after
    scenario=header["scenario"]
    if scenario=="nominal":
        check(valid_count==TICKS and max_history==50 and forecast_count==60,"nominal coverage")
    if scenario=="malformed":
        check([r["tick"] for r in rows if not r["raw_valid"]]==[5,11,18,25,32],"malformed cases")
        for i in (5,11,18,25,32):
            check(not rows[i]["history"] and len(rows[i+1]["history"])==1,"history clear/recovery")
        for i in (39,40):
            check(rows[i]["raw_valid"] and len(rows[i]["history"])>=5 and rows[i]["forecast"] is None,
                  "time-order rejection")
        check(rows[44]["forecast"] is not None,"time-order recovery")
    if scenario=="accounting":
        check(flags["VOLUME_BUDGET_LIMITED"]>0 and flags["VOLUME_BUDGET_EXHAUSTED"]>0 and
              flags["RATE_CHANGE_PREEMPTED"]>0 and reset_count==3,"accounting branch coverage")
        for i in (14,15,32,33):
            check("INVALID_SIMULATION_INPUT" in rows[i]["command"]["warning_flags"] and
                  float(rows[i]["command"]["infusion_ml_per_min"])==0,"invalid accounting")
        for i in (16,34,52):
            check(rows[i]["reset"] and float(rows[i]["volume_before"])==0 and
                  float(rows[i]["command"]["infusion_ml_per_min"])>0,"accounting reset recovery")
    return {"ticks":len(rows),"valid_estimates":valid_count,
            "invalid_estimates":len(rows)-valid_count,"max_public_history":max_history,
            "forecast_present_ticks":forecast_count,"zero_command_ticks":zero_count,
            "explicit_resets":reset_count,"warning_counts":dict(sorted(flags.items())),
            "history_and_accounting_oracles_passed":True}


def differences(left,right):
    lh,l=left.view();rh,r=right.view()
    check(len(l)==len(r)==TICKS,"pair length")
    return {"equal_bytes":left.raw==right.raw,"equal_sha256":left.digest==right.digest,
            "command_differences":sum(x["command"]!=y["command"] for x,y in zip(l,r)),
            "state_history_differences":sum(any(x[k]!=y[k] for k in STATE_KEYS) for x,y in zip(l,r)),
            "accounting_differences":sum(any(x[k]!=y[k] for k in ACCOUNT_KEYS) for x,y in zip(l,r)),
            "raw_input_differences":sum(x["raw"]!=y["raw"] for x,y in zip(l,r)),
            "whole_tick_differences":sum(x!=y for x,y in zip(l,r))}


def volume_snapshot(trace,row):
    header,_=trace.view()
    # Source run identity commits to the complete immutable trace, retaining
    # exact original command text and all metadata within the existing schema.
    value={"schema":SNAPSHOT_SCHEMA,
           "source":{"kind":"VOLUME_SIMULATOR","commit":header["source_commit"],
                     "run_id":"s4-"+header["scenario"]+"-"+trace.digest,"tick":row["tick"]},
           "observation_valid":row["raw_valid"] and row["validated"][11],
           "original_command":deepcopy(row["command"]),"claim":None,"scope":None}
    raw=canonical_bytes(value)
    return raw,sha(raw)


def evidence_projection(e):
    v=e.view()
    c=v["classification"];r=v["replay"];engine=r["engine"]
    return {"outcome":c["outcome"],"classification_reason":c["reason"],
            "evaluation":r["evaluation"],"eligibility":r["eligibility"]["status"],
            "eligibility_reason":r["eligibility"]["reason"],
            "engine_gate":engine["gate"] if engine else None,
            "engine_reason":engine["reason"] if engine else None,
            "failure":r["failure"]}


def verify_append(path,head,event):
    ex,line=oracle_line(head,event)
    actual=append(path,head,event)
    check(actual==ex,"independently calculated ledger head")
    return actual,line


def run_campaign(baseline,worker):
    wh=sha(worker.read_bytes())
    off={s:actual_trace(baseline,s) for s in SCENARIOS}
    branches={s:coverage(t) for s,t in off.items()}
    pairs=[];runtime_pairs=[];faults=[];exports=[];runtime_ledger=[]
    baseline_runs=len(off)
    root_trace_hashes={s:t.digest for s,t in off.items()}

    def pair(label,s,observed=None):
        nonlocal baseline_runs
        if observed is None:
            observed=actual_trace(baseline,s)
        baseline_runs+=1
        diff=differences(off[s],observed)
        check(diff["equal_bytes"] and diff["equal_sha256"]
              and all(diff[k]==0 for k in diff if k.endswith("differences")),
              ("NONINTERFERENCE MISMATCH",label,s,diff))
        pairs.append({"case":label,"scenario":s,"ticks_compared":TICKS,**diff})
        runtime_pairs.append({"case":label,"scenario":s,"off_sha256":off[s].digest,
                              "on_sha256":observed.digest,"off_bytes":len(off[s].raw),
                              "on_bytes":len(observed.raw)})
        return observed

    with tempfile.TemporaryDirectory(prefix="shadow-stage4-") as tmp:
        root=Path(tmp)
        # Test probe: an eligible amount record really launches this anchored
        # marker executable. Every actual volume record must leave it untouched.
        marker=root/"volume-worker-launched";probe=root/"volume-worker-probe"
        probe.write_text("#!/usr/bin/env python3\nimport sys\nsys.stdin.buffer.read()\n"+
                         f"open({str(marker)!r},'w').write('launched')\nsys.exit(7)\n")
        probe.chmod(0o700);probe_hash=sha(probe.read_bytes())
        control=capture(*inputs(fixture()),probe,probe_hash)
        check(control.view()["replay"]["failure"]=="NONZERO_EXIT" and marker.read_text()=="launched",
              "volume no-launch probe positive control")
        marker.unlink()
        # Export every tick of every authoritative completed baseline trace.
        # Separate ledgers keep the bounded Stage 3 record cap explicit.
        for s,t in off.items():
            path=root/(s+".jsonl");head=GENESIS;prefix=b""; outcomes=Counter()
            _,rows=t.view();expected=[]
            for row in rows:
                snap,h=volume_snapshot(t,row)
                e=capture(snap,h,None,probe,probe_hash)
                p=evidence_projection(e)
                want="NOT_COMPARABLE" if row["raw_valid"] and row["validated"][11] else "INCONCLUSIVE"
                check(p["outcome"]==want and p["evaluation"]=="NOT_EVALUATED" and
                      e.view()["replay"]["worker_sha256"] is None and p["engine_gate"] is None
                      and not marker.exists(),
                      ("representational boundary",s,row["tick"],p))
                check(e.view()["snapshot"]["record"]["original_command"]==row["command"]
                      and canonical_bytes(e.view()["snapshot"]["record"])==snap,
                      "actual original command was not preserved")
                outcomes[p["outcome"]]+=1
                head,line=verify_append(path,head,e);prefix+=line;expected.append(e)
            reopened=verify(path,head)
            check(reopened.entries==tuple(expected) and reopened.raw==prefix and
                  t.digest==root_trace_hashes[s],"export/ledger changed completed trace")
            for row,e in zip(rows,reopened.entries):
                check(e.view()["snapshot"]["record"]["original_command"]==row["command"],
                      "reopened actual command mismatch")
            exports.append({"scenario":s,"observed_exports":len(expected),
                            "commands_preserved":len(expected),"verified_ledger_entries":head.count,
                            "verified_no_worker_launch":len(expected),
                            "outcome_counts":dict(sorted(outcomes.items()))})
            runtime_ledger.append({"scenario":s,"head":head.tail_sha256,"file_sha256":sha(prefix)})
            pair("completed trace export and ledger",s)

        # A matched synthetic amount context is not a volume-controller
        # command or baseline claim. It exercises actual worker outcomes.
        f=fixture();raw,h,q=inputs(f)
        fault_path=root/"fault-events.jsonl";fault_head=GENESIS;fault_prefix=b""
        def keep(event):
            nonlocal fault_head,fault_prefix
            fault_head,line=verify_append(fault_path,fault_head,event)
            fault_prefix+=line
            check(verify(fault_path,fault_head).raw==fault_prefix,"fault evidence persistence")
        def trial(label,event,expected_outcome,expected_failure=None,engine_reason=None):
            p=evidence_projection(event)
            check(p["outcome"]==expected_outcome and p["failure"]==expected_failure,
                  ("fault classification",label,p))
            if engine_reason is not None:
                check(p["engine_reason"]==engine_reason,("engine reason",label,p))
            keep(event)
            s=SCENARIOS[len(faults)%len(SCENARIOS)]
            faults.append({"case":label,"evidence":p,"storage":"COMMITTED"})
            pair(label,s)
        def synthetic(data=f,truth="SATISFIED",path=worker,anchor=wh,timeout=5.0):
            rr,hh,qq=inputs(data);ref,rh=reference(hh,qq,truth)
            return capture(rr,hh,qq,path,anchor,ref,rh,timeout_s=timeout)

        disagreement=synthetic()
        trial("actual synthetic structural disagreement",disagreement,"DISAGREEMENT",
              engine_reason="structural_no_common_constant_drive")
        trial("actual synthetic agreement",synthetic(truth="VIOLATED"),"AGREEMENT",
              engine_reason="structural_no_common_constant_drive")
        trial("actual mathematical unknown",synthetic(query(f,10**9,0,1)),"INCONCLUSIVE",
              engine_reason="arithmetic_domain_exceeded")
        first=off["nominal"].view()[1][0];snap,_=volume_snapshot(off["nominal"],first)
        trial("invalid observed trace anchor",capture(snap,"0"*64,None,worker,wh),"INCONCLUSIVE")
        malformed=off["malformed"].view()[1][5];snap,sh=volume_snapshot(off["malformed"],malformed)
        trial("invalid observed telemetry",capture(snap,sh,None,worker,wh),"INCONCLUSIVE")
        ref,rh=reference(h,q,"SATISFIED")
        trial("unqualified reference anchor",capture(raw,h,q,worker,wh,ref,"0"*64),"INCONCLUSIVE")
        trial("worker unavailable",synthetic(path=root/"missing",anchor=wh),"REPLAY_FAILED","WORKER_UNAVAILABLE")

        def script(name,body):
            p=root/name
            p.write_text("#!/usr/bin/env python3\nimport os,signal,sys,time\n"
                         "sys.stdin.buffer.read()\n"+body+"\n")
            p.chmod(0o700)
            return p,sha(p.read_bytes())

        stale=("SHADOW_LINEAR_RESULT_V1\n"+"0"*64+"\n"+"0"*64+
               "\nUNKNOWN\narithmetic_domain_exceeded\nexact_linear_family\n-\n-\n-\n-\n-\n0\n0\n0\n").encode()
        for label, body, reason, timeout in (
            ("worker nonzero exit","sys.exit(7)","NONZERO_EXIT",3.0),
            ("worker signal","os.kill(os.getpid(),signal.SIGTERM)","SIGNAL_EXIT",3.0),
            ("worker deadline","time.sleep(30)","TIMEOUT",0.5),
            ("malformed reply","sys.stdout.write('bogus\\n')","INVALID_REPLY",3.0),
            ("stale reply",f"sys.stdout.buffer.write({stale!r})","REPLY_IDENTITY_MISMATCH",3.0),
            ("stdout cap",f"sys.stdout.buffer.write(b'x'*{MAX_STDOUT+1})","STDOUT_LIMIT",3.0),
            ("stderr cap",f"sys.stderr.buffer.write(b'x'*{MAX_STDERR+1})","STDERR_LIMIT",3.0),
        ):
            p,ph=script("fault-"+str(len(faults)),body)
            trial(label,synthetic(path=p,anchor=ph,timeout=timeout),"REPLAY_FAILED",reason)

        # Deterministic synchronization, not latency measurement: the worker
        # announces it started, waits for a release file, and cannot return
        # a result until the baseline has completed. Independent process.
        ready=root/"worker-ready";release=root/"worker-release"
        p,ph=script("held-worker",f"open({str(ready)!r},'w').write('ready')\n"
                    f"while not os.path.exists({str(release)!r}): time.sleep(0.01)\nsys.exit(7)")
        with ThreadPoolExecutor(max_workers=1) as pool:
            future=pool.submit(synthetic,path=p,anchor=ph,timeout=10.0)
            try:
                end=time.monotonic()+6
                while not ready.exists() and not future.done() and time.monotonic()<end:
                    time.sleep(0.01)
                check(ready.exists() and not future.done(),"held worker did not start")
                concurrent=actual_trace(baseline,"nominal")
                check(not future.done() and not release.exists(),"baseline did not complete while worker held")
                pair("baseline completed while held worker pending","nominal",concurrent)
            finally:
                release.write_text("release")
            held=future.result(timeout=12)
        check(held.view()["replay"]["failure"]=="NONZERO_EXIT","held worker result")
        keep(held)
        faults.append({"case":"held worker concurrent execution","evidence":evidence_projection(held),
                       "storage":"COMMITTED","baseline_completed_before_worker_release":True})
        pair("held worker after release","nominal")

        # Storage fault injections run against the real existing ledger and a
        # previously captured actual replay event, not a fabricated result.
        stored=disagreement
        def storage_trial(label,code,operation,verify_after):
            try: operation()
            except LedgerError as ex:
                check(ex.code is code,("storage disposition",label,ex.code,code))
                verify_after(ex)
            else: raise AssertionError("storage fault did not occur: "+label)
            s=SCENARIOS[len(faults)%len(SCENARIOS)]
            faults.append({"case":label,"evidence":evidence_projection(stored),
                           "storage":code.value})
            pair(label,s)
        previous=fault_path.read_bytes()
        def unchanged(_):
            check(fault_path.read_bytes()==previous and verify(fault_path,fault_head).head==fault_head,
                  "storage failure modified verified prefix")
        storage_trial("stale ledger head",Code.HEAD_MISMATCH,
                      lambda:append(fault_path,GENESIS,stored),unchanged)
        corrupt=root/"corrupt.jsonl";corrupt.write_bytes(previous[:-1])
        storage_trial("corrupt ledger",Code.CORRUPT_LEDGER,
                      lambda:append(corrupt,fault_head,stored),
                      lambda _:check(corrupt.read_bytes()==previous[:-1],"corruption silently repaired"))
        lock=fault_path.with_name("."+fault_path.name+".lock")
        with lock.open("rb") as locked:
            fcntl.flock(locked,fcntl.LOCK_EX|fcntl.LOCK_NB)
            storage_trial("ledger contention",Code.LOCK_BUSY,
                          lambda:append(fault_path,fault_head,stored),unchanged)
        cap=root/"cap.jsonl";caphead=GENESIS;capraw=b""
        for _ in range(ledger.MAX_ENTRIES):
            caphead,line=oracle_line(caphead,stored);capraw+=line
        cap.write_bytes(capraw)
        storage_trial("ledger record limit",Code.LIMIT_EXCEEDED,
                      lambda:append(cap,caphead,stored),
                      lambda _:check(cap.read_bytes()==capraw,"cap overwrote prefix"))
        def rename_failure():
            with mock.patch("ledger.os.replace",side_effect=OSError("fixture rename failure")):
                return append(fault_path,fault_head,stored)
        storage_trial("pre-replacement storage failure",Code.STORAGE_FAILURE,rename_failure,unchanged)

        candidate,line=oracle_line(fault_head,stored)
        real_fsync=os.fsync;calls=0
        def directory_failure(fd):
            nonlocal calls
            calls+=1
            if calls==2:raise OSError("fixture directory sync failure")
            return real_fsync(fd)
        def uncertain(ex):
            check(ex.candidate_head==candidate and fault_path.read_bytes()==previous+line
                  and verify(fault_path,candidate).entries[-1]==stored,"uncertain commit evidence")
            try:verify(fault_path,fault_head)
            except LedgerError as e:check(e.code is Code.HEAD_MISMATCH,"old anchor")
            else:raise AssertionError("old anchor accepted uncertain append")
        # Keep injection narrowly scoped to append; baseline stays actual and
        # directory-visible candidate is not promoted to a durable head.
        def uncertain_append():
            with mock.patch("ledger.os.fsync",side_effect=directory_failure):
                return append(fault_path,fault_head,stored)
        storage_trial("post-replacement uncertain durability",Code.COMMIT_UNCERTAIN,
                      uncertain_append,uncertain)
        check(sha(stored.raw)==sha(disagreement.raw),"captured event changed")
        # Old trace hashes and all original bytes survive all observer faults.
        check(all(t.digest==root_trace_hashes[s] for s,t in off.items()),"trace mutation")

    # Positive controls: actual changed exogenous fixture and deliberate
    # stored-copy corruption. The comparator must detect both, not just hash.
    perturbed=actual_trace(baseline,"nominal",perturb=True);baseline_runs+=1
    changed=differences(off["nominal"],perturbed)
    check(not changed["equal_bytes"] and not changed["equal_sha256"] and
          changed["command_differences"]>0 and changed["state_history_differences"]>0
          and changed["raw_input_differences"]>0,("vacuous actual control",changed))
    negative=[]
    for label,field,mutate in (
        ("command corruption","command_differences",lambda r:r["command"].update(rationale="changed")),
        ("history corruption","state_history_differences",lambda r:r["history"][0].__setitem__(0,"0")),
        ("accounting corruption","accounting_differences",lambda r:r.update(volume_after="0")),
        ("forecast corruption","state_history_differences",lambda r:r.update(forecast=None)),
    ):
        header,rows=off["nominal"].view()
        mutate(rows[10])
        bad=Trace(b"".join(canonical_bytes(v) for v in [header,*rows]))
        d=differences(off["nominal"],bad)
        check(not d["equal_bytes"] and not d["equal_sha256"] and d[field]>0,
              ("comparator missed corruption",label,d))
        negative.append({"case":label,"detected":True,"affected_axis":field})
    actual_runtime={"baseline_binary_sha256":sha(baseline.read_bytes()),
                    "worker_binary_sha256":wh,"trace_digests":root_trace_hashes,
                    "pair_hashes":runtime_pairs,"volume_ledger_hashes":runtime_ledger,
                    "perturbed_trace_sha256":perturbed.digest,"positive_control_differences":changed,
                    "coverage":branches}
    # Exclude platform-dependent continuous numeric values/hashes from frozen
    # evidence only after exact same-build equality and independent checks.
    portable_branches={s:{k:v for k,v in b.items()} for s,b in branches.items()}
    observed={"baseline_off_executions":len(off),"total_baseline_executions":baseline_runs,
              "paired_trace_comparisons":len(pairs),
              "paired_ticks_compared":sum(p["ticks_compared"] for p in pairs),
              "baseline_ticks_executed":baseline_runs*TICKS,
              "coverage":portable_branches,"pairs":pairs,"volume_exports":exports,
              "volume_no_launch_marker_positive_control":True,
              "fault_trials":faults,"fault_trial_count":len(faults),
              "positive_control":{"actual_input_change_detected":not changed["equal_bytes"],
                                  "actual_command_change_detected":changed["command_differences"]>0,
                                  "actual_history_change_detected":changed["state_history_differences"]>0},
              "corruption_detection":negative}
    return observed,actual_runtime


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--baseline",type=Path,required=True)
    p.add_argument("--worker",type=Path,required=True)
    p.add_argument("--runtime-out",type=Path,required=True)
    args=p.parse_args()
    observed,runtime=run_campaign(args.baseline.resolve(strict=True),args.worker.resolve(strict=True))
    paths=["baseline_trace.cpp","test_noninterference.py","contract.py","replay.py",
           "ledger.py","test_contract.py","test_replay.py","test_ledger.py",
           "stage1_evidence.json","stage2_evidence.json","stage3_evidence.json"]
    hashes={str((HERE/n).relative_to(ROOT)):sha((HERE/n).read_bytes()) for n in paths}
    hashes.update({n:sha((ROOT/n).read_bytes()) for n in CORE_FILES})
    evidence={"schema":"ai-iv.shadow.stage4.observed.v1","source_sha256":hashes,**observed}
    args.runtime_out.write_text(json.dumps(runtime,sort_keys=True,indent=2)+"\n")
    print(json.dumps(evidence,sort_keys=True,indent=2))


if __name__=="__main__":
    main()
