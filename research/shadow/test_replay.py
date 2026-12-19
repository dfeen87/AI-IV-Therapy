"""Independent exact oracle and observed offline process-boundary tests."""
import argparse
from collections import Counter
from copy import deepcopy
from dataclasses import FrozenInstanceError, asdict
from fractions import Fraction as F
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

from contract import Status, canonical_bytes
from replay import (Evaluation, Failure, MAX_EXECUTABLE, MAX_STDERR, MAX_STDOUT,
                    replay)
from test_contract import fixture, volume, request_for, change, check

HERE = Path(__file__).resolve().parent
ENGINE = HERE.parent / "identifiability"


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def anchor(path):
    return sha(path.read_bytes())


def inputs(f):
    raw = canonical_bytes(f)
    return raw, sha(raw), canonical_bytes(request_for(f, raw))


def run(f, worker, worker_hash, **kw):
    return replay(*inputs(f), worker, worker_hash, **kw)


def normalize(r):
    # The actual executable SHA is checked per invocation but excluded from
    # cross-toolchain evidence. Everything about the evaluation is retained.
    return {
        "eligibility": asdict(r.eligibility), "evaluation": r.evaluation,
        "request_sha256": r.request_sha256, "failure": r.failure,
        "worker_identity_verified": r.worker_sha256 is not None,
        "engine": asdict(r.engine) if r.engine is not None else None,
    }


def oracle(f):
    # Independent exact derivation in terms of k10: 0 <= k10 <= d/b.
    # Bounded grid chosen so the separate C++ rational intermediates fit.
    sig = f["scope"]["signature"]
    b, d = F(sig["b"]), F(sig["determinant"])
    a = F(sig["a_plus_b"]) - b
    left_k10, right_k10 = F(0), d/b
    prior = f["scope"]["independent_k10_prior"]
    if prior is not None:
        left_k10 = max(left_k10, F(prior["lo"]))
        right_k10 = min(right_k10, F(prior["hi"]))
    check(left_k10 <= right_k10, "oracle fixture has empty prior")
    k_low, k_high = a-right_k10, a-left_k10
    claim = f["claim"]
    drive = F(claim["constant_drive"])
    low, high = k_low*drive/d, k_high*drive/d
    target_lo, target_hi = F(claim["target"]["lo"]), F(claim["target"]["hi"])
    # A constant drive must simultaneously lie in two half-lines.
    minimum_drive = target_lo*d/k_low
    maximum_drive = target_hi*d/k_high
    obstructed = minimum_drive > maximum_drive
    if obstructed:
        gate, reason = "RED", "structural_no_common_constant_drive"
        witnesses = ("linear_family_lower_endpoint", "linear_family_upper_endpoint")
    elif target_lo <= low <= high <= target_hi:
        gate, reason, witnesses = "GREEN", "enclosed", ()
    else:
        gate, reason = "RED", "candidate_counterexample"
        witnesses = tuple(w for w, c in (
            ("linear_family_lower_endpoint", low < target_lo),
            ("linear_family_upper_endpoint", high > target_hi)) if c)
    return {
        "gate": gate, "reason": reason, "scope": "exact_linear_family",
        "hidden_enclosure": (str(low), str(high)),
        "k21_interval": (str(k_low), str(k_high)),
        "structural_gain_ratio": str(k_high/k_low),
        "proven_no_common_constant_drive": obstructed,
        "conditional_on_external_kernel": False,
        "witness_ids": witnesses,
    }


def with_prior(f, lo, hi):
    f = deepcopy(f)
    f["scope"]["independent_k10_prior"] = {"lo": str(lo), "hi": str(hi)}
    f["scope"]["prior_origin"] = "DECLARED_INDEPENDENT_SYNTHETIC_PRIOR"
    return f


def query(f, drive, lo, hi):
    f = deepcopy(f)
    f["claim"]["constant_drive"] = str(drive)
    f["claim"]["target"] = {"lo": str(lo), "hi": str(hi)}
    return f


def checked(f, worker, worker_hash, expected):
    raw, h, req = inputs(f)
    result = replay(raw, h, req, worker, worker_hash, timeout_s=5.0)
    check(result.eligibility.status is Status.COMPARABLE and
          result.eligibility.snapshot_sha256 == h and result.request_sha256 == sha(req)
          and result.worker_sha256 == worker_hash, ("identity or eligibility", result))
    check(result.evaluation is Evaluation.EVALUATED and result.failure is None
          and result.engine is not None, ("worker did not evaluate", result))
    check(asdict(result.engine) == expected, ("oracle mismatch", f, result.engine, expected))
    check(raw == canonical_bytes(f) and req == canonical_bytes(request_for(f, raw)),
          "source bytes changed")
    check(set(asdict(result.engine)) == set(expected), "unexpected engine fields")
    return result


def actual_engine(worker, worker_hash):
    f = fixture()
    named = []
    for label, data in [
        ("structural obstruction", f),
        ("enclosed with equality", query(f, 50, 25, 75)),
        ("candidate lower witness", query(f, 10, 10, 40)),
        ("candidate upper witness", query(f, 100, 0, 100)),
        ("candidate lower witness with wider feasible target", query(f, 50, 30, 100)),
        ("zero drive zero target", query(f, 0, 0, 0)),
        ("independent restricted prior", with_prior(query(f, 50, 30, 60), F(2,5), F(4,5))),
        ("prior meets feasible endpoint", with_prior(query(f, 50, 25, 25), 1, 1)),
        ("prior zero endpoint", with_prior(query(f, 50, 75, 75), 0, 0)),
        ("structural equality is feasible despite candidate failure", query(f, 10, 25, 75)),
    ]:
        r = checked(data, worker, worker_hash, oracle(data))
        named.append({"case": label, **normalize(r)})
    unknown = {
        "gate":"UNKNOWN", "reason":"arithmetic_domain_exceeded",
        "scope":"exact_linear_family", "hidden_enclosure":None,
        "k21_interval":None, "structural_gain_ratio":None,
        "proven_no_common_constant_drive":False,
        "conditional_on_external_kernel":False, "witness_ids":(),
    }
    large = change(f, ("scope","signature"), {"b":"500000000","a_plus_b":"1000000000",
                                             "determinant":"1"})
    for label, data in [
        ("arithmetic overflow at hidden endpoint", query(f, 10**9, 0, 1)),
        ("bounded denominator edge", query(f, F(1,10**9), 0, 1)),
        ("arithmetic overflow inside signature", large),
    ]:
        r = checked(data, worker, worker_hash, unknown)
        named.append({"case": label, **normalize(r)})

    # Deterministic independent exact oracle grid; all outcomes are executed.
    rows, counts = [], Counter()
    for a in (F(1), F(3,2), F(2)):
        for b in (F(1), F(2)):
            for d in (a*b/4, a*b/2, a*b*3/4):
                base = change(f, ("scope","signature"),
                              {"b": str(b), "a_plus_b":str(a+b), "determinant":str(d)})
                for model in (base, with_prior(base, 0, 0),
                              with_prior(base, d/(2*b), d/b)):
                    for drive in (0, 3):
                        for lo, hi in ((0,0), (0,10), (1,2)):
                            data = query(model, drive, lo, hi)
                            r = checked(data, worker, worker_hash, oracle(data))
                            counts[(r.engine.gate, r.engine.reason)] += 1
                            rows.append(normalize(r))
    return named, {
        "observed_cases": len(rows),
        "observed_rows_sha256": sha(canonical_bytes(rows)),
        "outcome_counts": [{"gate":g,"reason":r,"observed":n}
                           for (g,r),n in sorted(counts.items())],
    }


def direct_protocol(worker):
    """Independent wire builder exercises C++ input boundary directly."""
    _, h, req = inputs(fixture())
    fields = ["SHADOW_EXACT_LINEAR_V1", h, sha(req), "1", "5/2", "1",
              "50", "30", "60", "NONE", "-", "-"]
    def wire(values):
        return ("\n".join(values)+"\n").encode()
    def edit(i, value):
        copy = fields[:]
        copy[i] = value
        return wire(copy)
    raw = wire(fields)

    def execute(blob):
        # Known local worker, already bounded by its own finite response shape.
        return subprocess.run([str(worker)], input=blob, capture_output=True, timeout=5)

    success = execute(raw)
    check(success.returncode == 0 and success.stderr == b"", "direct protocol failed")
    result = success.stdout.decode("ascii").splitlines()
    check(result[:6] == ["SHADOW_LINEAR_RESULT_V1", h, sha(req), "RED",
                        "structural_no_common_constant_drive","exact_linear_family"],
          "direct protocol did not preserve IDs/result")
    good_response = success.stdout
    cases = []
    for name, invalid in [
        ("bad protocol", edit(0, "SHADOW_EXACT_LINEAR_V2")),
        ("short snapshot identity", edit(1, "0"*63)),
        ("uppercase request identity", edit(2, "A"*64)),
        ("nonhex snapshot identity", edit(1, "z"*64)),
        ("negative rational", edit(3, "-1")),
        ("unreduced rational", edit(4, "10/4")),
        ("zero denominator", edit(5, "1/0")),
        ("out of range numerator", edit(6, "1000000001")),
        ("out of range denominator", edit(7, "1/1000000001")),
        ("superlong rational", edit(6, "9"*100)),
        ("decimal rational", edit(6, "50.0")),
        ("multi slash", edit(6, "1/2/3")),
        ("leading zero", edit(6, "050")),
        ("unknown prior flag", edit(9,"TRUE")),
        ("none with prior data", edit(10,"0")),
        ("bounded with missing endpoints", edit(9,"BOUNDED")),
        ("missing field", wire(fields[:-1])),
        ("extra field", wire(fields+["extra"])),
        ("missing final LF", raw[:-1]),
        ("extra LF", raw+b"\n"),
        ("oversized frame", b"x"*1025+b"\n"),
        ("embedded NUL", raw.replace(b"50",b"5\x000",1)),
        ("CRLF", raw.replace(b"\n",b"\r\n")),
        ("non-ASCII", raw+b"\xff"),
        ("empty", b""),
    ]:
        obs = execute(invalid)
        check(obs.returncode == 2 and obs.stdout == b""
              and obs.stderr == b"invalid shadow replay request\n",
              ("direct malformed boundary", name, obs))
        cases.append({"case":name,"exit_code":obs.returncode,
                      "stdout_bytes":len(obs.stdout),"stderr_bytes":len(obs.stderr)})
    # A mathematically invalid but well-formed wire is evaluated by the
    # engine as UNKNOWN, not forcibly rewritten by the process wrapper.
    for name, data, cause in [
        ("invalid signature through direct wire", edit(3, "0"), "invalid_query"),
        ("inverted target through direct wire", edit(7,"61"), "invalid_query"),
    ]:
        obs = execute(data)
        reply = obs.stdout.decode("ascii").splitlines()
        check(obs.returncode == 0 and obs.stderr == b"" and reply[3:6] ==
              ["UNKNOWN",cause,"exact_linear_family"] and reply[6:] ==
              ["-","-","-","-","-","0","0","0"], (name, obs))
        cases.append({"case":name,"exit_code":obs.returncode,
                      "gate":reply[3],"reason":reply[4]})
    return {"cases":cases, "observed_cases":len(cases),
            "valid_response_sha256":sha(good_response)}, good_response


def faults(worker, worker_hash, response):
    f = fixture()
    raw, h, req = inputs(f)
    cases, blocked = [], []
    with tempfile.TemporaryDirectory(prefix="shadow-stage2-") as tmp:
        root = Path(tmp)
        marker = root/"launched"
        def script(name, body):
            path = root/name
            # Trusted, test-only executable; input is consumed before fault.
            path.write_text("#!/usr/bin/env python3\nimport os,signal,sys,time\n"
                            "sys.stdin.buffer.read()\n"+body+"\n", encoding="utf-8")
            path.chmod(0o700)
            return path, anchor(path)

        probe, ph = script("marker", f"open({str(marker)!r},'w').write('launched')\nsys.exit(7)")
        test = replay(raw,h,req,probe,ph)
        check(test.evaluation is Evaluation.FAILED and test.failure is Failure.NONZERO_EXIT
              and marker.read_text() == "launched", "marker positive control")
        cases.append({"case":"marker positive control",**normalize(test)})
        marker.unlink()

        def assert_blocked(label, data, digest, request, status):
            r = replay(data,digest,request,probe,ph)
            check(r.eligibility.status is status and r.evaluation is Evaluation.NOT_EVALUATED
                  and r.worker_sha256 is None and r.request_sha256 is None and r.engine is None
                  and r.failure is None and not marker.exists(), ("launched despite gate",label,r))
            blocked.append({"case":label, "worker_launched":marker.exists(),**normalize(r)})

        v = canonical_bytes(volume())
        assert_blocked("volume not comparable",v,sha(v),req,Status.NOT_COMPARABLE)
        assert_blocked("wrong snapshot anchor",raw,"0"*64,req,Status.UNKNOWN)
        assert_blocked("malformed snapshot",b"{",sha(b"{"),req,Status.UNKNOWN)
        assert_blocked("missing request",raw,h,None,Status.UNKNOWN)
        assert_blocked("wrong request digest",raw,h,
                       canonical_bytes(dict(request_for(f,raw),snapshot_sha256="0"*64)),Status.UNKNOWN)
        different = request_for(query(f,51,30,60),raw)
        assert_blocked("different valid proposition",raw,h,canonical_bytes(different),Status.NOT_COMPARABLE)
        invalid = canonical_bytes(change(f,("observation_valid",),False))
        assert_blocked("invalid observation",invalid,sha(invalid),req,Status.UNKNOWN)
        invalid = canonical_bytes(change(f,("scope","kind"),"DECLARED_FINITE_CATALOG"))
        assert_blocked("unsupported catalog",invalid,sha(invalid),req,Status.UNKNOWN)
        invalid = canonical_bytes(change(f,("scope","kind"),"CONDITIONAL_LINEAR_KERNEL"))
        assert_blocked("unsupported kernel",invalid,sha(invalid),req,Status.UNKNOWN)

        def failed(label,path,expected,reason,timeout=3.0, verified=True):
            r = replay(raw,h,req,path,expected,timeout_s=timeout)
            check(r.eligibility.status is Status.COMPARABLE and r.request_sha256 == sha(req)
                  and r.evaluation is Evaluation.FAILED and r.failure is reason
                  and r.engine is None and (r.worker_sha256 is not None) == verified,
                  ("failure outcome",label,r,reason))
            if verified:
                check(r.worker_sha256==expected, "incorrect worker anchor")
            cases.append({"case":label,**normalize(r)})

        failed("missing worker anchor",probe,None,Failure.INVALID_WORKER_ANCHOR,verified=False)
        failed("malformed worker anchor",probe,"x",Failure.INVALID_WORKER_ANCHOR,verified=False)
        failed("wrong worker digest",probe,"0"*64,Failure.WORKER_DIGEST_MISMATCH,verified=False)
        failed("missing executable",root/"absent",ph,Failure.WORKER_UNAVAILABLE,verified=False)
        regular=root/"not-executable";regular.write_text("test")
        failed("not executable",regular,anchor(regular),Failure.WORKER_UNAVAILABLE,verified=False)
        fifo = root/"fifo";os.mkfifo(fifo)
        failed("nonregular worker",fifo,ph,Failure.WORKER_UNAVAILABLE,verified=False)
        huge=root/"oversized";huge.touch();huge.chmod(0o700)
        with huge.open("wb") as handle: handle.truncate(MAX_EXECUTABLE+1)
        failed("worker byte cap",huge,ph,Failure.WORKER_TOO_LARGE,verified=False)
        for i,bad in enumerate((0, 11, float("nan"), float("inf"), True, 10**1000)):
            failed("invalid timeout "+str(i),probe,ph,Failure.INVALID_TIMEOUT,
                   timeout=bad,verified=False)
        check(not marker.exists(),"worker launched before config validation")

        invalid=root/"bad-image";invalid.write_text("not a valid executable image");invalid.chmod(0o700)
        failed("exec format failure",invalid,anchor(invalid),Failure.LAUNCH_FAILED)
        for label, body, cause, timeout in [
            ("exit nonzero","sys.exit(5)",Failure.NONZERO_EXIT,3.0),
            ("signal exit","os.kill(os.getpid(),signal.SIGTERM)",Failure.SIGNAL_EXIT,3.0),
            ("stdout cap",f"sys.stdout.buffer.write(b'x'*{MAX_STDOUT+1})",Failure.STDOUT_LIMIT,3.0),
            ("stderr cap",f"sys.stderr.buffer.write(b'x'*{MAX_STDERR+1})",Failure.STDERR_LIMIT,3.0),
            ("unexpected diagnostics",f"sys.stdout.buffer.write({response!r});sys.stderr.write('noise')",
             Failure.UNEXPECTED_STDERR,3.0),
            ("nonzero with otherwise valid reply",f"sys.stdout.buffer.write({response!r});sys.exit(5)",
             Failure.NONZERO_EXIT,3.0),
            ("empty reply","pass",Failure.INVALID_REPLY,3.0),
            ("invalid ascii","sys.stdout.buffer.write(b'\\xff\\n')",Failure.INVALID_REPLY,3.0),
        ]:
            p, hworker=script("fault-"+str(len(cases)),body)
            failed(label,p,hworker,cause,timeout)

        # A known-started child must be killed and reaped after a timeout.
        # Use a PID marker in the test-only process, not elapsed-time claims.
        pid_marker = root/"timeout-pid"
        p, hworker = script("timeout-child", f"open({str(pid_marker)!r},'w').write(str(os.getpid()))\ntime.sleep(30)")
        failed("deadline",p,hworker,Failure.TIMEOUT,1.0)
        child_pid = int(pid_marker.read_text())
        try:
            os.kill(child_pid,0)
        except ProcessLookupError:
            timeout_child_reaped = True
        else:
            raise AssertionError("deadline child still exists")

        lines=response[:-1].decode("ascii").split("\n")
        def mutated(changes):
            out=lines[:]
            for i,value in changes.items():out[i]=value
            return ("\n".join(out)+"\n").encode("ascii")
        for label, data,cause in [
            ("stale snapshot reply",mutated({1:"0"*64}),Failure.REPLY_IDENTITY_MISMATCH),
            ("stale request reply",mutated({2:"0"*64}),Failure.REPLY_IDENTITY_MISMATCH),
            ("wrong reply version",mutated({0:"SHADOW_LINEAR_RESULT_V2"}),Failure.INVALID_REPLY),
            ("unsupported amber route",mutated({3:"AMBER"}),Failure.INVALID_REPLY),
            ("foreign scope",mutated({5:"declared_finite_catalog"}),Failure.INVALID_REPLY),
            ("bad interval",mutated({6:"80"}),Failure.INVALID_REPLY),
            ("noncanonical fraction",mutated({8:"2/4"}),Failure.INVALID_REPLY),
            ("inconsistent ratio",mutated({10:"2"}),Failure.INVALID_REPLY),
            ("inconsistent structural flag",mutated({11:"0"}),Failure.INVALID_REPLY),
            ("external-kernel flag",mutated({12:"1"}),Failure.INVALID_REPLY),
            ("wrong count",mutated({13:"0"}),Failure.INVALID_REPLY),
            ("duplicate witness",mutated({15:lines[14]}),Failure.INVALID_REPLY),
            ("invalid witness",mutated({14:"invented_witness"}),Failure.INVALID_REPLY),
            ("wrong gate",mutated({3:"GREEN"}),Failure.INVALID_REPLY),
            ("incoherent unknown",mutated({3:"UNKNOWN",4:"arithmetic_domain_exceeded"}),Failure.INVALID_REPLY),
            ("coherent but incorrect endpoints",mutated({6:"50",7:"150",8:"1",9:"3"}),Failure.INVALID_REPLY),
            ("trailing field",response+b"extra\n",Failure.INVALID_REPLY),
            ("missing final LF",response[:-1],Failure.INVALID_REPLY),
        ]:
            p,hworker=script("fault-"+str(len(cases)),f"sys.stdout.buffer.write({data!r})")
            failed(label,p,hworker,cause)

        # Actual result and nested output immutable; source/request remain
        # unchanged after result creation and failed mutation attempts.
        actual=replay(raw,h,req,worker,worker_hash)
        check(actual.engine is not None, "actual result missing")
        immutable=0
        for obj,field,value in ((actual,"evaluation",Evaluation.FAILED),
                                (actual.eligibility,"status",Status.UNKNOWN),
                                (actual.engine,"gate","GREEN")):
            try:setattr(obj,field,value)
            except FrozenInstanceError:immutable+=1
            else:raise AssertionError("mutable replay result")
        check(type(actual.engine.witness_ids) is tuple and
              type(actual.engine.hidden_enclosure) is tuple, "mutable nested output")
        immutable+=1
        check(raw==canonical_bytes(f) and req==canonical_bytes(request_for(f,raw)),
              "input bytes altered")
        immutable+=1
    return {"blocked_cases":blocked,"blocked_count":len(blocked),
            "failure_cases":cases,"failure_count":len(cases),"immutability_checks":immutable,
            "timeout_child_reaped":timeout_child_reaped}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--worker",type=Path,required=True)
    args=parser.parse_args()
    worker=args.worker.resolve(strict=True)
    worker_hash=anchor(worker)
    named,grid=actual_engine(worker,worker_hash)
    direct,response=direct_protocol(worker)
    fault=faults(worker,worker_hash,response)
    paths=[HERE/name for name in ("contract.py","test_contract.py","replay.py",
                                  "replay_worker.cpp","test_replay.py","stage1_evidence.json")]
    paths += [ENGINE/name for name in ("verification_engine.cpp","verification_engine.hpp",
                                       "exact_rational.hpp")]
    counts=Counter((r["engine"]["gate"],r["engine"]["reason"]) for r in named)
    evidence={"schema":"ai-iv.shadow.stage2.observed.v1",
              "source_sha256":{str(p.relative_to(HERE.parent)):anchor(p) for p in paths},
              "actual_engine_named":named,"actual_engine_named_count":len(named),
              "actual_engine_named_outcome_counts":[{"gate":g,"reason":r,"observed":n}
                                                   for (g,r),n in sorted(counts.items())],
              "independent_exact_grid":grid,"direct_worker":direct,"fault_injection":fault}
    print(json.dumps(evidence,indent=2,sort_keys=True))


if __name__=="__main__":
    main()
