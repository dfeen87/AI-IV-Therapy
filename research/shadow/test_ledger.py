"""Independent truth table, actual replay capture and storage fault qualification."""
import argparse
from collections import Counter
from dataclasses import FrozenInstanceError
import fcntl
import hashlib
import json
import os
from pathlib import Path
import tempfile
from unittest import mock

import ledger
from ledger import (Code, Event, GENESIS, Head, LedgerError, MAX_ENTRIES,
                    MAX_FILE, MAX_LINE, REFERENCE_SCHEMA, append, capture, verify)
from test_contract import canonical_bytes, change, check, fixture, volume
from test_replay import inputs, query

HERE=Path(__file__).resolve().parent
MARK="unvalidated-raw-test-only-DO-NOT-RETAIN"


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def independent_bytes(value):
    # independent expression of the documented canonical JSON wire rules
    return (json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=True,
                       allow_nan=False)+"\n").encode("ascii")


def oracle_line(head,event):
    data={"event":event.view(),"previous_sha256":head.tail_sha256,
          "schema":"ai-iv.shadow.ledger.entry.v1","sequence":head.count+1}
    digest=sha(independent_bytes(data))
    data["entry_sha256"]=digest
    return Head(head.count+1,digest),independent_bytes(data)


def reference(h,q,truth):
    value={"schema":REFERENCE_SCHEMA,"source":{"kind":"SYNTHETIC_REFERENCE_ASSERTION",
           "commit":"a"*40,"run_id":"independent-assertion-fixture"},
           "snapshot_sha256":h,"request_sha256":sha(q),"truth":truth}
    raw=canonical_bytes(value)
    return raw,sha(raw)


def normalize(event):
    # Live hashes are verified, but toolchain-dependent binary identities
    # (including test-only fault script paths) are excluded from frozen hash.
    v=event.view()
    worker=v["replay"]["worker_sha256"]
    if worker is not None:
        check(worker==v["worker_anchor"]["sha256"],"worker anchor mismatch")
    v["worker_anchor"]["sha256"] = ("BOUND" if v["worker_anchor"]["sha256"] else None)
    v["replay"]["worker_sha256"] = "VERIFIED" if worker is not None else None
    return v


def observe(worker,wh):
    named,events,counts=[],[],Counter()
    base=fixture()
    green=query(base,50,25,75)
    structural=base
    candidate=query(base,10,25,75)
    unknown=query(base,10**9,0,1)
    def conduct(name,data,outcome,reason,*,truth=None,ref_args=None,worker_path=worker,
                worker_hash=wh,raw_args=None,gate=None):
        raw,h,q=inputs(data) if raw_args is None else raw_args
        ref,ref_hash=reference(h,q,truth) if truth is not None else (None,None)
        if ref_args is not None:
            ref,ref_hash=ref_args
        event=capture(raw,h,q,worker_path,worker_hash,ref,ref_hash,timeout_s=5.0)
        v=event.view()
        observed=v["classification"]
        check((observed["outcome"],observed["reason"])==(outcome,reason),
              (name,observed,outcome,reason))
        actual=v["replay"]["engine"]
        check((actual["gate"] if actual else None)==gate,(name,"engine",actual))
        if actual:
            check(v["replay"]["evaluation"]=="EVALUATED" and v["replay"]["failure"] is None,
                  "no actual execution")
        if outcome=="REPLAY_FAILED":
            check(v["replay"]["evaluation"]=="FAILED" and actual is None,"fabricated gate")
        if outcome=="NOT_COMPARABLE" or reason=="SHADOW_INELIGIBLE":
            check(v["replay"]["evaluation"]=="NOT_EVALUATED"
                  and v["replay"]["worker_sha256"] is None,"ineligible launched")
        if v["snapshot"]["record"] is not None:
            check(canonical_bytes(v["snapshot"]["record"])==raw,"snapshot content changed")
        if v["request"]["record"] is not None:
            check(canonical_bytes(v["request"]["record"])==q,"request changed")
        if v["reference"]["record"] is not None:
            check(canonical_bytes(v["reference"]["record"])==ref,"reference changed")
        check(MARK.encode() not in event.raw,"invalid content retained")
        normalized=normalize(event)
        named.append({"case":name,"observed":normalized})
        events.append(event)
        counts[outcome]+=1
        return event

    # Explicit independent truth table. Reference values are declared
    # synthetic assertion fixtures, never described as executed controller.
    truth_cases=[
        ("green / satisfied",green,"SATISFIED","GREEN","AGREEMENT","MATCHED_TRUTH_VALUES"),
        ("green / violated",green,"VIOLATED","GREEN","DISAGREEMENT","CONFLICTING_TRUTH_VALUES"),
        ("green / unknown",green,"UNKNOWN","GREEN","INCONCLUSIVE","REFERENCE_UNKNOWN"),
        ("red / satisfied",structural,"SATISFIED","RED","DISAGREEMENT","CONFLICTING_TRUTH_VALUES"),
        ("red / violated",structural,"VIOLATED","RED","AGREEMENT","MATCHED_TRUTH_VALUES"),
        ("red / unknown",structural,"UNKNOWN","RED","INCONCLUSIVE","REFERENCE_UNKNOWN"),
        ("unknown / satisfied",unknown,"SATISFIED","UNKNOWN","INCONCLUSIVE","SHADOW_UNKNOWN"),
        ("unknown / violated",unknown,"VIOLATED","UNKNOWN","INCONCLUSIVE","SHADOW_UNKNOWN"),
        ("unknown / unknown",unknown,"UNKNOWN","UNKNOWN","INCONCLUSIVE","SHADOW_UNKNOWN"),
    ]
    for label,data,truth,gate,outcome,why in truth_cases:
        conduct(label,data,outcome,why,truth=truth,gate=gate)
    red=events[3].view()["replay"]["engine"]
    check(red["reason"]=="structural_no_common_constant_drive" and
          red["hidden_enclosure"]==["25","75"] and red["structural_gain_ratio"]=="3" and
          red["witness_ids"]==["linear_family_lower_endpoint","linear_family_upper_endpoint"],
          "structural witness lost")
    ev=conduct("candidate / satisfied",candidate,"DISAGREEMENT","CONFLICTING_TRUTH_VALUES",
               truth="SATISFIED",gate="RED")
    check(ev.view()["replay"]["engine"]["reason"]=="candidate_counterexample" and
          ev.view()["replay"]["engine"]["witness_ids"]==["linear_family_lower_endpoint"],
          "candidate witness lost")
    conduct("candidate / violated",candidate,"AGREEMENT","MATCHED_TRUTH_VALUES",
            truth="VIOLATED",gate="RED")
    raw,h,q=inputs(green); r,rh=reference(h,q,"SATISFIED")
    conduct("reference missing",green,"INCONCLUSIVE","REFERENCE_MISSING",gate="GREEN")
    conduct("reference unanchored",green,"INCONCLUSIVE","REFERENCE_UNANCHORED",
            ref_args=(r,None),gate="GREEN")
    conduct("reference anchor malformed",green,"INCONCLUSIVE","REFERENCE_UNANCHORED",
            ref_args=(r,MARK),gate="GREEN")
    conduct("reference digest mismatch",green,"INCONCLUSIVE","REFERENCE_DIGEST_MISMATCH",
            ref_args=(r,"0"*64),gate="GREEN")
    for label,invalid in [
        ("malformed",MARK.encode()),("duplicate",b'{"x":1,"x":2}\n'),
        ("noncanonical",b" "+r),("unknown source kind",canonical_bytes(
            change(json.loads(r),("source","kind"),"VOLUME_CONTROLLER"))),
        ("invalid truth",canonical_bytes(change(json.loads(r),("truth",),MARK))),
        ("unknown field",canonical_bytes(dict(json.loads(r),authority=MARK))),
        ("oversized",b"x"*(16_385)),("empty",b""),
    ]:
        conduct("reference "+label,green,"INCONCLUSIVE","REFERENCE_INVALID",
                ref_args=(invalid,sha(invalid)),gate="GREEN")
    for key in ("snapshot_sha256","request_sha256"):
        other=canonical_bytes(change(json.loads(r),(key,),"0"*64))
        conduct("reference stale "+key,green,"INCONCLUSIVE","REFERENCE_CONTEXT_MISMATCH",
                ref_args=(other,sha(other)),gate="GREEN")

    # Independent no-worker volume record: preserve all original command fields.
    vraw,vh,vq=inputs(volume())
    vol=conduct("volume deliberately not comparable",volume(),"NOT_COMPARABLE",
                "SHADOW_NOT_COMPARABLE",raw_args=(vraw,vh,vq),ref_args=(r,rh))
    check(vol.view()["snapshot"]["record"]["original_command"]==volume()["original_command"],
          "opaque command lost or changed")
    for label,args,outcome,why in [
        ("malformed snapshot",(MARK.encode(),sha(MARK.encode()),q),"INCONCLUSIVE","SHADOW_INELIGIBLE"),
        ("oversized snapshot",(b"x"*16_385,"0"*64,q),"INCONCLUSIVE","SHADOW_INELIGIBLE"),
        ("unanchored snapshot",(raw,None,q),"INCONCLUSIVE","SHADOW_INELIGIBLE"),
        ("wrong snapshot anchor",(raw,"0"*64,q),"INCONCLUSIVE","SHADOW_INELIGIBLE"),
        ("malformed request",(raw,h,MARK.encode()),"INCONCLUSIVE","SHADOW_INELIGIBLE"),
        ("oversized request",(raw,h,b"x"*16_385),"INCONCLUSIVE","SHADOW_INELIGIBLE"),
        ("missing request",(raw,h,None),"INCONCLUSIVE","SHADOW_INELIGIBLE"),
        ("different valid context",(raw,h,canonical_bytes(change(json.loads(q),
             ("claim","constant_drive"),"51"))),"NOT_COMPARABLE","SHADOW_NOT_COMPARABLE"),
        ("invalid observation",inputs(change(green,("observation_valid",),False)),
         "INCONCLUSIVE","SHADOW_INELIGIBLE"),
        ("unsupported catalogue",inputs(change(green,("scope","kind"),"DECLARED_FINITE_CATALOG")),
         "INCONCLUSIVE","SHADOW_INELIGIBLE"),
        ("unsupported kernel",inputs(change(green,("scope","kind"),"CONDITIONAL_LINEAR_KERNEL")),
         "INCONCLUSIVE","SHADOW_INELIGIBLE"),
    ]:
        conduct(label,green,outcome,why,raw_args=args)
    with tempfile.TemporaryDirectory(prefix="shadow-ledger-worker-") as tmp:
        path=Path(tmp)/"fault"
        path.write_text("#!/usr/bin/env python3\nimport sys\nsys.stdin.buffer.read()\nsys.exit(7)\n")
        path.chmod(0o700)
        failure=conduct("worker nonzero exit",green,"REPLAY_FAILED","SHADOW_EXECUTION_FAILED",
                        truth="SATISFIED",worker_path=path,worker_hash=sha(path.read_bytes()))
        check(failure.view()["replay"]["failure"]=="NONZERO_EXIT","lost actual failure")
        failure=conduct("worker identity mismatch",green,"REPLAY_FAILED","SHADOW_EXECUTION_FAILED",
                        truth="VIOLATED",worker_hash="0"*64)
        check(failure.view()["replay"]["failure"]=="WORKER_DIGEST_MISMATCH","lost anchor failure")

    # Frozen evidence, including nested copied source/command/engine fields.
    immutable=0
    try: vol.raw=b"corrupt"
    except FrozenInstanceError: immutable+=1
    else: raise AssertionError("event writable")
    detached=vol.view()
    detached["snapshot"]["record"]["original_command"]["infusion_ml_per_min"]="99"
    check(vol.view()["snapshot"]["record"]["original_command"]["infusion_ml_per_min"]=="2.5000",
          "view changed immutable command")
    immutable+=1
    detached=events[3].view()
    detached["replay"]["engine"]["witness_ids"].clear()
    check(len(events[3].view()["replay"]["engine"]["witness_ids"])==2,"evidence mutated")
    immutable+=1
    check(events[3].view()["snapshot"]["record"]["source"]==fixture()["source"],"lost source")
    immutable+=1
    return events,{"named_count":len(named),"truth_table_count":len(truth_cases),
                   "outcome_counts":dict(sorted(counts.items())),"immutability_checks":immutable,
                   "cases":[{"case":n["case"],"classification":n["observed"]["classification"],
                             "gate":(n["observed"]["replay"]["engine"] or {}).get("gate"),
                             "engine_reason":(n["observed"]["replay"]["engine"] or {}).get("reason"),
                             "failure":n["observed"]["replay"]["failure"],
                             "normalized_event_sha256":sha(independent_bytes(n["observed"]))}
                            for n in named]}


def storage(events,worker):
    checks=[]
    def expect(name,code,fn):
        try:
            fn()
        except LedgerError as e:
            check(e.code is code,(name,e.code,code))
            checks.append({"case":name,"observed":e.code.value})
            return e
        raise AssertionError(name+" unexpectedly succeeded")

    def pass_case(name,condition):
        check(condition,name)
        checks.append({"case":name,"observed":"PASS"})

    with tempfile.TemporaryDirectory(prefix="shadow-ledger-") as tmp:
        root=Path(tmp); path=root/"audit.jsonl"
        pass_case("empty anchored genesis",verify(path,GENESIS).head==GENESIS)
        prefix=b""; head=GENESIS
        # Persist all outcomes, with an independently calculated hash and
        # exact preserved old prefix on each append/reopen.
        for event in events:
            expected,line=oracle_line(head,event)
            actual=append(path,head,event)
            original=prefix
            prefix+=line
            v=verify(path,expected)
            check(actual==expected and v.raw==prefix and v.raw.startswith(original)
                  and v.entries[-1]==event and len(v.entries)==actual.count,
                  "append/reopen independent chain mismatch")
            head=actual
        pass_case("reopen all independently hashed records",verify(path,head).entries==tuple(events))

        old=path.read_bytes()
        expect("stale genesis append",Code.HEAD_MISMATCH,lambda:append(path,GENESIS,events[0]))
        expect("missing trusted head",Code.INVALID_HEAD,lambda:verify(path,None))
        expect("missing file with nonempty expected head",Code.HEAD_MISMATCH,
               lambda:verify(root/"missing",head))
        pass_case("stale append preserves bytes",path.read_bytes()==old)

        lines=old.splitlines(keepends=True)
        damaged=root/"damaged"
        def bad(name,data,code=Code.CORRUPT_LEDGER):
            damaged.write_bytes(data)
            expect(name,code,lambda:verify(damaged,head))
        bad("partial record truncation",old[:-1])
        bad("whole-record rollback",b"".join(lines[:-1]),Code.HEAD_MISMATCH)
        bad("record reorder",lines[1]+lines[0]+b"".join(lines[2:]))
        bad("record duplication",lines[0]+old)
        bad("extra blank line",old+b"\n")
        bad("noncanonical spacing",b" "+old)
        bad("duplicate JSON key",lines[0].replace(b'{"entry_sha256":',b'{"sequence":1,"entry_sha256":',1)+b"".join(lines[1:]))
        bad("tampered predecessor",lines[0].replace(b'"previous_sha256":"'+b"0"*64+b'"',
                                                     b'"previous_sha256":"'+b"1"*64+b'"',1)+b"".join(lines[1:]))
        bad("oversized line",b"x"*MAX_LINE+b"\n",Code.LIMIT_EXCEEDED)
        with damaged.open("wb") as f:f.truncate(MAX_FILE+1)
        expect("oversized file",Code.LIMIT_EXCEEDED,lambda:verify(damaged,head))

        # A consistent rewritten chain can be valid only under its new
        # independently supplied head. The old anchor must reject it.
        rewritten=b""; new=GENESIS
        for event in reversed(events):
            new,line=oracle_line(new,event);rewritten+=line
        bad("fully recomputed history under old anchor",rewritten,Code.HEAD_MISMATCH)
        pass_case("rewritten chain structurally valid under different head",verify(damaged,new).head==new)

        def forged(label,event,mutator):
            obj=event.view(); mutator(obj)
            # Recompute the entry hash, but not underlying semantic evidence.
            raw={"schema":"ai-iv.shadow.ledger.entry.v1","sequence":1,
                 "previous_sha256":GENESIS.tail_sha256,"event":obj}
            digest=sha(independent_bytes(raw));raw["entry_sha256"]=digest
            damaged.write_bytes(independent_bytes(raw))
            expect(label,Code.CORRUPT_LEDGER,lambda:verify(damaged,Head(1,digest)))
        forged("forged classification",events[0],
               lambda v:v["classification"].update(outcome="DISAGREEMENT"))
        forged("boolean as integer",events[0],
               lambda v:v["classification"].update(reference_context_matched=1))
        forged("forged reference truth",events[0],
               lambda v:v["reference"]["record"].update(truth="VIOLATED"))
        forged("forged actual enclosure",events[3],
               lambda v:v["replay"]["engine"].update(hidden_enclosure=["1","2"]))
        forged("forged request digest",events[3],
               lambda v:v["replay"].update(request_sha256="0"*64))
        forged("forged worker identity",events[3],
               lambda v:v["replay"].update(worker_sha256="0"*64))
        volume_event=next(e for e in events if e.view()["classification"]["reason"]=="SHADOW_NOT_COMPARABLE")
        forged("modified retained volume command",volume_event,
               lambda v:v["snapshot"]["record"]["original_command"].update(infusion_ml_per_min="99"))

        # Actual configured record-count boundary, built by independent oracle
        # without 256 repeated fsyncs. The last allowable head verifies.
        stable=capture(*inputs(volume()),worker,"0"*64)
        capped=b""; capped_head=GENESIS
        for _ in range(MAX_ENTRIES):
            capped_head,line=oracle_line(capped_head,stable);capped+=line
        damaged.write_bytes(capped)
        pass_case("record count exact cap verifies",verify(damaged,capped_head).head==capped_head)
        expect("append beyond record cap",Code.LIMIT_EXCEEDED,
               lambda:append(damaged,capped_head,stable))
        pass_case("record cap leaves prior bytes intact",damaged.read_bytes()==capped)

        # Cooperating lock is held by a separate open descriptor.
        lock=path.with_name("."+path.name+".lock")
        with lock.open("rb") as f:
            fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
            expect("competing lock",Code.LOCK_BUSY,lambda:append(path,head,stable))
        pass_case("locked append preserves old ledger",path.read_bytes()==old)
        symlink=root/"symlink";symlink.symlink_to(path)
        expect("refuse symlink ledger",Code.STORAGE_FAILURE,lambda:verify(symlink,head))
        fifo=root/"fifo";os.mkfifo(fifo)
        expect("refuse nonregular ledger",Code.STORAGE_FAILURE,lambda:verify(fifo,GENESIS))

        for label, target in (("temp creation failure","tempfile.mkstemp"),
                              ("file fsync failure","os.fsync"),
                              ("rename failure","os.replace")):
            with mock.patch("ledger."+target,side_effect=OSError("injected")):
                expect(label,Code.STORAGE_FAILURE,lambda:append(path,head,stable))
            pass_case(label+" preserves prefix",path.read_bytes()==old)
        pass_case("no orphan temp after injected pre-replace failure",
                  not list(root.glob("."+path.name+".tmp-*")))

        candidate,line=oracle_line(head,stable)
        real_fsync=os.fsync; calls=0
        def fail_directory(fd):
            nonlocal calls
            calls+=1
            if calls==2: raise OSError("injected directory fsync")
            return real_fsync(fd)
        with mock.patch("ledger.os.fsync",side_effect=fail_directory):
            error=expect("directory sync after replacement",Code.COMMIT_UNCERTAIN,
                         lambda:append(path,head,stable))
        pass_case("candidate receipt matches independent hash",error.candidate_head==candidate)
        pass_case("uncertain commit content observed",path.read_bytes()==old+line
                  and verify(path,candidate).head==candidate)
        expect("old anchor cannot silently retry uncertain append",Code.HEAD_MISMATCH,
               lambda:append(path,head,stable))
        pass_case("caller can retain original captured evidence",verify(path,candidate).entries[-1]==stable)

        # Stable no-launch chain (deliberately invalid executable anchor):
        # frozen actual hash independent of regular vs sanitized binary.
        stable_path=root/"stable.jsonl"; stable_head=GENESIS; stable_prefix=b""
        for data in (volume(),change(fixture(),("observation_valid",),False)):
            e=capture(*inputs(data),worker,"0"*64)
            check(e.view()["replay"]["worker_sha256"] is None,"stable case launched")
            ex,line=oracle_line(stable_head,e)
            stable_head=append(stable_path,stable_head,e)
            check(stable_head==ex,"stable head oracle mismatch")
            stable_prefix+=line
        pass_case("stable actual byte chain matches independent oracle",
                  verify(stable_path,stable_head).raw==stable_prefix)

    return {"observed_checks":len(checks),"cases":checks,
            "records_appended_and_reopened":len(events),"independent_chain_hash_matches":len(events),
            "record_limit_verified":MAX_ENTRIES,
            "stable_no_launch_head":stable_head.tail_sha256,
            "stable_no_launch_file_sha256":sha(stable_prefix)}


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--worker",type=Path,required=True)
    worker=p.parse_args().worker.resolve(strict=True)
    events,capture_evidence=observe(worker,sha(worker.read_bytes()))
    storage_evidence=storage(events,worker)
    paths=["ledger.py","test_ledger.py","contract.py","replay.py","test_contract.py",
           "test_replay.py","stage1_evidence.json","stage2_evidence.json","replay_worker.cpp"]
    evidence={"schema":"ai-iv.shadow.stage3.observed.v1",
              "source_sha256":{name:sha((HERE/name).read_bytes()) for name in paths},
              "capture":capture_evidence,"storage":storage_evidence}
    print(json.dumps(evidence,sort_keys=True,indent=2))


if __name__=="__main__":
    main()
