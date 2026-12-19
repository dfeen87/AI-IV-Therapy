#!/usr/bin/env python3
"""Independent synthetic-model reference; no patient data or decision authority."""
from __future__ import annotations
import argparse
from fractions import Fraction as F
import hashlib
import json
import math
from pathlib import Path
import random

Q=F(100)
A=(F(1),F(1,2),F(1),F(0))
M=(F(1,2),F(1),F(1,2),F(1,2))
B=(F(0),F(3,2),F(1,3),F(2,3))
C=(F(17,20),F(13,20),F(7,10),F(0))
MODELS={"A":A,"M":M,"B":B,"C":C}
K,V=F(100),F(200,3)

def require(condition,label):
    if not condition: raise AssertionError(label)

def invariants(rates):
    k10,k21,k12,k20=rates
    return k10+k21,k12+k20,k12*k21

def transfer_signature(rates):
    a,b,c=invariants(rates)
    return b,a+b,a*b-c

def exact_linear_equilibrium(rates,drive):
    a,b,c=invariants(rates)
    d=a*b-c
    require(d>0,"nondegenerate stable fixture")
    return b*drive/d,rates[1]*drive/d

def exact_family(signature,prior=None):
    b,a_plus_b,d=signature
    a=a_plus_b-b;c=a*b-d
    require(a>0 and b>0 and c>0 and d>0,"nondegenerate stable nonnegative exact family")
    lo,hi=c/b,a
    if prior is not None:
        lo,hi=max(lo,a-prior[1]),min(hi,a-prior[0])
    require(lo<=hi,"nonempty exact family")
    return lo,hi

def exact_saturation(drive):
    if drive>=V:return None
    y=K*drive/(V-drive)
    x=(drive+y/3)/F(3,2)
    marginal=V*K/(K+y)**2
    require(V*y/(K+y)==drive,"saturable mass balance")
    require(F(3,2)*x-y/3==drive,"saturable exchange balance")
    return x,y,marginal

def exact_checks():
    signatures={name:transfer_signature(r) for name,r in MODELS.items()}
    target_signature=(F(1),F(5,2),F(1))
    require(all(signatures[n]==target_signature for n in ("A","M","B")),"twins")
    require(signatures["C"]!=target_signature,"foil")
    lo,hi=exact_family(target_signature)
    restricted=exact_family(target_signature,(F(2,5),F(4,5)))
    require((lo,hi)==(A[1],B[1]),"exact family endpoints")
    require(hi/lo==3 and restricted[1]/restricted[0]==F(11,7),"gain ambiguity")
    q,band=F(50),(F(30),F(60))
    l,u=lo/target_signature[2],hi/target_signature[2]
    exact_envelope=(q*l,q*u)
    require(exact_envelope==(F(25),F(75)),"family enclosure")
    require(band[0]*u>band[1]*l,"no common constant drive")
    require(F(20)*u==band[1]*l,"closed boundary")
    rl,ru=restricted
    require(band[0]*ru<=band[1]*rl,"prior permits common constant drive")
    constrained=(F(48)*rl,F(48)*ru)
    require(band[0]<=constrained[0]<=constrained[1]<=band[1],"restricted candidate")
    s=exact_saturation(q);aeq=exact_linear_equilibrium(A,q)
    require(s is not None,"finite equilibrium")
    require(s[1]/aeq[1]==12 and s[0]/aeq[0]==2,"nonlinear ratios")
    require((V/K)/s[2]==16 and s[2]==F(1,24),"restoring loss")
    require(exact_saturation(V) is None and exact_saturation(F(70)) is None,"no finite equilibrium")
    require(V/K==B[3],"local Jacobian at origin only")
    ladder={}
    for r in (F(10),F(30),q):
        eq=exact_saturation(r)
        ladder[str(r)]={"equilibrium":list(map(str,eq[:2])),
                        "marginal_restoring":str(eq[2]),
                        "hidden_ratio_to_A":str(eq[1]/exact_linear_equilibrium(A,r)[1])}
    return {"signature_by_model":{n:list(map(str,v)) for n,v in signatures.items()},
        "continuous_family_k21":list(map(str,(lo,hi))),"structural_gain_ratio":str(hi/lo),
        "candidate_envelope":list(map(str,exact_envelope)),
        "no_common_constant_drive":band[0]*u>band[1]*l,
        "prior_restricted_k21":list(map(str,restricted)),
        "prior_gain_ratio":str(restricted[1]/restricted[0]),
        "restricted_candidate_envelope":list(map(str,constrained)),
        "saturation_equilibrium_fixtures":ladder,
        "no_finite_equilibrium_at_or_above_capacity":exact_saturation(V) is None and exact_saturation(F(70)) is None,
        "local_jacobian_equality_at_origin":V/K==B[3],
        "nonlinear_hidden_ratio_at_fixture":str(s[1]/aeq[1]),
        "marginal_restoring_collapse":str((V/K)/s[2])}

def rhs_linear(rates):
    k10,k21,k12,k20=map(float,rates)
    def rhs(x,y,u):
        return (-(k10+k21)*x+k12*y+u,k21*x-(k12+k20)*y,k10*x+k20*y)
    return rhs

def rhs_saturable(x,y,u):
    e=float(V)*y/(float(K)+y); exchange=1.5*x-y/3
    return u-exchange,exchange-e,e

def rk4(rhs,initial,times,drive,step):
    """Subdivide each output interval; track cumulative elimination as a state."""
    x,y,removed=initial;t=0.;out=[]
    for endpoint in times:
        require(endpoint>=t,"ordered times")
        if endpoint==t:
            out.append((x,y,removed));continue
        n=max(1,math.ceil((endpoint-t)/step));h=(endpoint-t)/n
        for j in range(n):
            tj=t+j*h
            u1,uh,u4=drive(tj),drive(tj+h/2),drive(tj+h)
            ax,ay,ae=rhs(x,y,u1)
            bx,by,be=rhs(x+ax*h/2,y+ay*h/2,uh)
            cx,cy,ce=rhs(x+bx*h/2,y+by*h/2,uh)
            dx,dy,de=rhs(x+cx*h,y+cy*h,u4)
            x+=h*(ax+2*bx+2*cx+dx)/6
            y+=h*(ay+2*by+2*cy+dy)/6
            removed+=h*(ae+2*be+2*ce+de)/6
        require(all(math.isfinite(z) and z>=-1e-10 for z in (x,y,removed)),"finite nonnegative states")
        t=endpoint;out.append((x,y,removed))
    return out

def close_grid(coarse,fine,tolerance=1e-5):
    require(len(coarse)==len(fine) and len(fine)>0,"matched nonempty grid")
    error=max(abs(a-b) for p,q in zip(coarse,fine) for a,b in zip(p,q))
    require(error<tolerance,f"step-halving convergence: {error}")
    return error

def rounded(x):return round(x,10)
def error_value(x):return float(f"{x:.8g}")

def numeric_checks():
    tpeak=math.log(4)/1.5
    def bolus_closed(t,k21):
        return (float(Q)*(2*math.exp(-2*t)+math.exp(-0.5*t))/3,
                float(Q)*float(k21)*(math.exp(-0.5*t)-math.exp(-2*t))/1.5)
    times=sorted([0.25,0.5,tpeak,1.0,1.5,4.0,8.0]);peak_i=times.index(tpeak)
    all_bolus={n:rk4(rhs_linear(r),(float(Q),0.,0.),times,lambda _:0.,0.0025) for n,r in MODELS.items()}
    bolus_error=max(abs(p[i]-bolus_closed(t,MODELS[n][1])[i])
                    for n in ("A","M","B") for t,p in zip(times,all_bolus[n]) for i in (0,1))
    require(bolus_error<1e-6,"closed-form/RK4 agreement")
    mass_residual=max(abs(sum(p)-float(Q)) for series in all_bolus.values() for p in series)
    require(mass_residual<1e-8,"bolus mass balance")
    foil_sparse=[abs(all_bolus["C"][i][0]/all_bolus["A"][i][0]-1)
                 for i,t in enumerate(times) if t in (0.25,0.5,1.,1.5)]
    require(max(foil_sparse)<0.05,"sparse tolerance")
    def wave(t):return 50+25*math.sin(0.8*t)+15*math.cos(2.3*t)
    def wave_integral(t):return 50*t+25*(1-math.cos(0.8*t))/0.8+15*math.sin(2.3*t)/2.3
    grid=[i/20 for i in range(481)]
    fine_wave={n:rk4(rhs_linear(r),(0.,0.,0.),grid,wave,0.005) for n,r in MODELS.items()}
    convergence=close_grid(rk4(rhs_linear(A),(0.,0.,0.),grid,wave,0.01),fine_wave["A"])
    equivalent_gap=max(abs(x[0]-y[0]) for n in ("M","B") for x,y in zip(fine_wave["A"],fine_wave[n]))
    foil_abs_gap=max(abs(x[0]-y[0]) for x,y in zip(fine_wave["A"],fine_wave["C"]))
    foil_rel_gap=max(abs(x[0]-y[0])/x[0] for x,y in zip(fine_wave["A"][1:],fine_wave["C"][1:]))
    wave_mass_residual=max(abs(sum(p)-wave_integral(t)) for s in fine_wave.values() for t,p in zip(grid,s))
    require(equivalent_gap<1e-7 and foil_rel_gap>0.1,"declared waveform separation")
    require(wave_mass_residual<1e-6,"waveform mass balance")
    samples=[2.,4.,8.,12.,18.];dyn={};noise_inputs={}
    for q in (10.,30.,50.,70.):
        grid2=sorted(set(samples+[6.,24.,48.]+([800.] if q==50. else [])))
        coarse=rk4(rhs_saturable,(0.,0.,0.),grid2,lambda _:q,0.01)
        fine=rk4(rhs_saturable,(0.,0.,0.),grid2,lambda _:q,0.005)
        err=close_grid(coarse,fine)
        residual=max(abs(sum(p)-q*t) for t,p in zip(grid2,fine))
        require(residual<1e-5,"saturable mass balance")
        linear=rk4(rhs_linear(A),(0.,0.,0.),grid2,lambda _:q,0.005)
        if q==50.:
            eq=exact_saturation(F(50))
            require(eq is not None and max(abs(fine[-1][i]-float(eq[i])) for i in (0,1))<1e-6,"long-horizon equilibrium")
        if q==70.:
            t=grid2[-1];x,y,_=fine[-1]
            require(x+y>=(q-float(V))*t,"super-capacity mass lower bound")
        if q in (10.,30.):
            obs=[grid2.index(t) for t in samples]
            noise_inputs[q]=([linear[i][0] for i in obs],[fine[i][0] for i in obs])
        dyn[str(int(q))]={"sampled_states":{str(int(t)):[rounded(p[0]),rounded(p[1])] for t,p in zip(grid2,fine)},
                           "step_halving_max_abs_error":error_value(err),"max_mass_balance_residual":error_value(residual)}
    lam=(-15+math.sqrt(209))/16
    require(abs(lam*lam+15*lam/8+1/16)<1e-14,"Jacobian eigenvalue residual")
    return {"method":"classical RK4; analytic linear reference; step halving; finite-sample checks",
        "bolus_peak_time":rounded(tpeak),
        "bolus_hidden_peaks":{n:rounded(all_bolus[n][peak_i][1]) for n in ("A","M","B")},
        "bolus_max_abs_closed_form_error":error_value(bolus_error),
        "bolus_max_abs_mass_residual":error_value(mass_residual),
        "foil_sparse_relative_errors":list(map(rounded,foil_sparse)),
        "waveform_horizon":24,"waveform_sample_count":len(grid),
        "waveform_max_equivalent_plasma_gap":error_value(equivalent_gap),
        "waveform_max_foil_abs_gap":rounded(foil_abs_gap),"waveform_max_foil_relative_gap":rounded(foil_rel_gap),
        "waveform_step_halving_max_abs_error":error_value(convergence),
        "waveform_max_mass_balance_residual":error_value(wave_mass_residual),
        "nonlinear_trajectories":dyn,"slow_eigenvalue":rounded(lam),
        "slow_time_constant":rounded(-1/lam),"slow_time_constant_ratio":rounded(-0.5/lam)},noise_inputs

def wilson(k,n):
    z=1.959963984540054;p=k/n;d=1+z*z/n
    center=(p+z*z/(2*n))/d;half=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/d
    return [rounded(max(0.,center-half)),rounded(min(1.,center+half))]

def detector_checks(means):
    # New explicitly declared protocol; original article seed/statistic not supplied.
    seed_calibration=17071;ncal=20000;ntest=2000
    rng=random.Random(seed_calibration)
    calibration=sorted(sum(rng.gauss(0,1)**2 for _ in range(5)) for _ in range(ncal))
    threshold=calibration[math.ceil(0.99*ncal)-1]
    def count(null,truth,seed):
        rng=random.Random(seed);detections=0
        for _ in range(ntest):
            values=[rng.gauss(mu,0.05*mu) for mu in truth]
            statistic=sum(((obs-mu)/(0.05*mu))**2 for obs,mu in zip(values,null))
            detections+=statistic>threshold
        return detections
    result={}
    for i,q in enumerate((10.,30.)):
        null,alt=means[q];seed_null=17100+2*i;seed_alt=seed_null+1
        fp=count(null,null,seed_null);tp=count(null,alt,seed_alt)
        result[str(int(q))]={"null_seed":seed_null,"alternative_seed":seed_alt,
          "null_trials":ntest,"alternative_trials":ntest,"false_positives":fp,"true_detections":tp,
          "missed_detections":ntest-tp,"empirical_fpr":rounded(fp/ntest),"empirical_power":rounded(tp/ntest),
          "fpr_wilson95":wilson(fp,ntest),"power_wilson95":wilson(tp,ntest),
          "max_sampled_relative_separation":rounded(max(abs(a-b)/a for a,b in zip(null,alt)))}
        require(0<=fp<=ntest and 0<=tp<=ntest,"executed denominators")
        require(fp/ntest<0.03,"held-out null calibration sanity bound")
    require(result["30"]["empirical_power"]>result["10"]["empirical_power"],"relative separation")
    return {"protocol":"Known linear null; independent 5% Gaussian relative observations; squared standardized residuals; independent empirical 99th-percentile calibration and held-out trials",
        "calibration_seed":seed_calibration,"calibration_trials":ncal,"calibrated_threshold":rounded(threshold),
        "nominal_fpr":0.01,"observation_times":[2,4,8,12,18],"scenarios":result,
        "qualification":"Independent detector reconstruction, not exact reproduction of undisclosed protocol; no clinical or safe-probing inference."}

def build_evidence():
    exact=exact_checks();numerical,means=numeric_checks()
    return {"schema_version":1,"source_sha256":hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            "domain":"isolated synthetic amount/time fixtures; no real treatment, command or patient data",
            "exact":exact,"numerical":numerical,"detector":detector_checks(means)}

def compare(expected,actual,path="$"):
    if isinstance(expected,dict):
        require(isinstance(actual,dict) and expected.keys()==actual.keys(),f"keys differ: {path}")
        for k in expected:compare(expected[k],actual[k],f"{path}.{k}")
    elif isinstance(expected,list):
        require(isinstance(actual,list) and len(expected)==len(actual),f"array differs: {path}")
        for i,(a,b) in enumerate(zip(expected,actual)):compare(a,b,f"{path}[{i}]")
    elif type(expected) is float:
        require(isinstance(actual,(float,int)) and math.isclose(expected,actual,abs_tol=2e-8,rel_tol=1e-8),f"float differs: {path}: {expected} vs {actual}")
    else:require(type(expected) is type(actual) and expected==actual,f"value differs: {path}: {expected} vs {actual}")

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument("--output",type=Path);mode.add_argument("--check",type=Path)
    args=parser.parse_args();evidence=build_evidence()
    if args.check:
        compare(json.loads(args.check.read_text()),evidence)
        print("Exact, numerical and statistical reference evidence matched (declared float tolerance).")
    elif args.output:
        args.output.write_text(json.dumps(evidence,indent=2,sort_keys=True)+"\n")
        print(f"Wrote {args.output}")
    else:print(json.dumps(evidence,indent=2,sort_keys=True))

if __name__=="__main__":main()
