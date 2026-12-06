"""FOUND-01 machine checks (z3 + exact arithmetic).

These checks cover small, finite models of the formal core's proof obligations and
counterexamples. They are sanity checks for reviewers, not proofs of a system.
Run with:  python3 check_core.py      (requires: pip install z3-solver)
Each check prints PASS/FAIL against its expected solver result.
"""
from fractions import Fraction as F
from z3 import Bool, Bools, And, Or, Not, Solver, sat, unsat, BoolVal

N = 3  # employee slots in the toy world; slot = potential tuple (closed toy universe)


def world(tag):
    """A toy source state: per slot, present / in dept X / admin / visible-to-p0."""
    return [dict(present=Bool(f"{tag}_p{i}"), dept=Bool(f"{tag}_d{i}"),
                 admin=Bool(f"{tag}_a{i}"), vis=Bool(f"{tag}_v{i}")) for i in range(N)]


def claim_no_admin(w):
    """phi: no present employee in dept X has admin."""
    return Not(Or([And(e["present"], e["dept"], e["admin"]) for e in w]))


def pred_query(w, visible_only=False):
    """Boolean scope query q = EXISTS e: present AND dept=X AND admin (optionally RLS-filtered)."""
    return Or([And(e["present"], e["dept"], e["admin"], e["vis"] if visible_only else BoolVal(True))
               for e in w])


results = []


def check(name, solver, expected):
    r = solver.check()
    ok = (r == expected)
    results.append(ok)
    print(f"{'PASS' if ok else 'FAIL'}  {name}: solver={r} expected={expected}")
    if r == sat:
        m = solver.model()
        print("      witness:", sorted((str(d), m[d]) for d in m.decls() if m[d] == True)[:12])


# C1 phantom: observation = the records previously returned (slots 0,1 in dept X, not admin).
D, D2 = world("D"), world("D2")
s = Solver()
for i in (0, 1):  # recorded rows unchanged
    for k in ("present", "dept", "admin"):
        s.add(D[i][k] == D2[i][k])
    s.add(D[i]["present"], D[i]["dept"], Not(D[i]["admin"]))
s.add(Not(D[2]["present"]))                      # slot 2 absent at derivation
s.add(claim_no_admin(D), Not(claim_no_admin(D2)))  # claim true then false
check("C1 record-ID observation is insufficient for absence (phantom insert)", s, sat)

# T1 instance: observation = answer of the predicate scope query; equal answers => equal claim.
s = Solver()
s.add(pred_query(D) == pred_query(D2))
s.add(claim_no_admin(D) != claim_no_admin(D2))
check("T1 predicate-query observation is sufficient (no counterexample)", s, unsat)

# C3 filtered derivation: query evaluated over p0-visible rows only (silent RLS), claim over source.
s = Solver()
s.add(Not(pred_query(D, visible_only=True)))   # p0 observes: no admin
s.add(Not(claim_no_admin(D)))                  # but the source has one
check("C3 authorization-filtered observation does not support the claim", s, sat)

# C5 rule/version change: same observations, new derivation rule (role 'owner' implies admin).
owner = Bools(" ".join(f"o{i}" for i in range(N)))
s = Solver()
old = claim_no_admin(D)
new = Not(Or([And(e["present"], e["dept"], Or(e["admin"], owner[i])) for i, e in enumerate(D)]))
s.add(old != new)
check("C5 equal observations, changed derivation version f -> f' can change the claim", s, sat)

# C2 open world: available state satisfies claim while the (latent) world does not.
W = world("W")
s = Solver()
for i in range(N):  # available is a subset of world (open-world): present_D => present_W, same attrs
    s.add(D[i]["present"] == And(W[i]["present"], D[i]["present"]))
    s.add(D[i]["dept"] == W[i]["dept"], D[i]["admin"] == W[i]["admin"])
s.add(claim_no_admin(D), Not(claim_no_admin(W)))
check("C2 claim true of source, false of world without a completeness contract", s, sat)
s.add(And([D[i]["present"] == W[i]["present"] for i in range(N)]))  # completeness contract on region
check("C2' with a completeness contract (region equality) the gap disappears", s, unsat)

# ---- exact arithmetic (no benchmarks) ----
def expected_cost(c_v, c_r, p, c_w=0, k=1):
    return F(c_w, k) + c_v + (1 - p) * c_r

arith = []
arith.append(("Constitution example", expected_cost(200, 10000, F(8, 10)), F(2200)))
arith.append(("WE1 cached recompute", expected_cost(200, 2800, F(8, 10)), F(760)))
arith.append(("WE1 costly absence validation", expected_cost(1500, 2800, F(8, 10)), F(2060)))
arith.append(("WE1 low reuse p=.3", expected_cost(1500, 2800, F(3, 10)), F(3460)))
arith.append(("WE1 break-even p*", F(1500, 2800), F(15, 28)))
arith.append(("WE3 churn p=.4", expected_cost(100, 150, F(4, 10), c_w=20, k=1), F(210)))


def posterior(prior, lr_list):
    odds = F(prior) / (1 - F(prior))
    for lr in lr_list:
        odds *= lr
    return odds / (1 + odds)

lr = F(9, 10) / F(1, 10)
arith.append(("Bayes one positive", posterior(F(1, 10), [lr]), F(1, 2)))
arith.append(("Bayes two independent positives", posterior(F(1, 10), [lr, lr]), F(9, 10)))


def lr_second(rho):
    """Second report is a copy of the first with prob rho, otherwise independent."""
    return (rho + (1 - rho) * F(9, 10)) / (rho + (1 - rho) * F(1, 10))

arith.append(("Bayes copied second report (rho=1)", posterior(F(1, 10), [lr, lr_second(F(1))]), F(1, 2)))
arith.append(("Bayes half-dependent (rho=.5)", posterior(F(1, 10), [lr, lr_second(F(1, 2))]), F(19, 30)))

for name, got, want in arith:
    ok = got == want
    results.append(ok)
    print(f"{'PASS' if ok else 'FAIL'}  {name}: {got} (= {float(got):.4f}) expected {want}")

print(f"\n{sum(results)}/{len(results)} checks passed")
raise SystemExit(0 if all(results) else 1)
