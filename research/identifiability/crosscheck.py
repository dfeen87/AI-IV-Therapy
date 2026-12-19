#!/usr/bin/env python3
"""Cross-check exact C++ evidence against the independent Fraction reference."""
import json
import sys
from fractions import Fraction as F
from pathlib import Path

def read(p): return json.loads(Path(p).read_text())

def main(ref,engine):
    exact=read(ref)["exact"]; data=read(engine)
    cases={r["id"]:r for r in data["cases"]}
    if len(cases)!=len(data["cases"]): raise ValueError("duplicate audit cases")
    checked=0
    def eq(a,b,what):
        nonlocal checked
        if a!=b: raise ValueError(f"{what}: {a!r} != {b!r}")
        checked+=1
    a=cases["linear_full_family"]
    eq(a["k21_interval"],exact["continuous_family_k21"],"continuous family")
    eq(a["hidden_enclosure"],exact["candidate_envelope"],"continuous envelope")
    eq(a["structural_gain_ratio"],exact["structural_gain_ratio"],"continuous ambiguity")
    eq(a["proven_no_common_constant_drive"],exact["no_common_constant_drive"],"constant-drive obstruction")
    b=cases["linear_restricted_prior"]
    eq(b["k21_interval"],exact["prior_restricted_k21"],"prior family")
    eq(b["hidden_enclosure"],exact["restricted_candidate_envelope"],"prior enclosure")
    eq(b["structural_gain_ratio"],exact["prior_gain_ratio"],"prior ambiguity")
    nonlinear={m["id"]:m for m in cases["catalog_nonlinear_discrimination"]["compatible_members"]}
    eq(nonlinear["S"]["equilibrium"],exact["saturation_equilibrium_fixtures"]["50"]["equilibrium"],"saturable equilibrium")
    eq(str(F(nonlinear["S"]["equilibrium"][1])/F(nonlinear["A"]["equilibrium"][1])),exact["nonlinear_hidden_ratio_at_fixture"],"hidden ratio")
    for fixture in ("catalog_at_capacity","catalog_above_capacity"):
        case=cases[fixture]; members={m["id"]:m for m in case["compatible_members"]}
        eq(members["S"]["equilibrium"] is None,exact["no_finite_equilibrium_at_or_above_capacity"],fixture+" no equilibrium")
        eq(case["hidden_enclosure"],None,fixture+" no finite enclosure")
    eq(cases["linear_grid_endpoint_oracle"]["hidden_enclosure"],[str(F(k)*10) for k in exact["continuous_family_k21"]],"finite grid endpoints")
    print(f"{checked} independent exact Python/C++ comparisons passed")

if __name__=="__main__": main(*sys.argv[1:])
