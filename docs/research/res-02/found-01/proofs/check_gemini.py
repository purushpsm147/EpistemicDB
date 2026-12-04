"""Verification of selected claims from an external (Gemini) review of FOUND-01, using z3.

Toy finite models; sanity checks of the claims as restated in REVIEW_GEMINI_VERIFICATION.md.
Run with:  python3 check_gemini.py      (requires: pip install z3-solver)
"""
from z3 import Bool, Bools, Int, Ints, And, Or, Not, If, Solver, sat, unsat, Sum

results = []


def check(name, s, expected):
    r = s.check()
    ok = r == expected
    results.append(ok)
    print(f"{'PASS' if ok else 'FAIL'}  {name}: solver={r} expected={expected}")


N = 3
# Rows: present, matches scope sigma, visible to the reader u (policy), visible to the creator u0.
def rows(tag):
    return [dict(p=Bool(f"{tag}_p{i}"), m=Bool(f"{tag}_m{i}"),
                 vu=Bool(f"{tag}_vu{i}"), v0=Bool(f"{tag}_v0{i}")) for i in range(N)]


def count(rs, vis):  # O = count of matching rows in the given principal's authorized slice
    return Sum([If(And(r["p"], r["m"], r[vis]), 1, 0) for r in rs])


def slice_equal(A, B, vis):
    return And([And(And(A[i]["p"], A[i]["m"], A[i][vis]) == And(B[i]["p"], B[i]["m"], B[i][vis]))
                for i in range(N)])


S1, S2 = rows("S1"), rows("S2")
o0 = Int("o0")  # stored observation digest, computed earlier over u0's slice

# G1 (Gemini Theorem 2, value part): output = f(O(u-slice)) on a hit and on a miss alike.
#     Two states equal on u's slice give equal served values -> no counterexample.
def served(rs):
    o = count(rs, "vu")
    return If(o == o0, o0, o)  # hit returns f(o0)=o0, miss recomputes f(o)=o (f = identity)

s = Solver()
s.add(slice_equal(S1, S2, "vu"), served(S1) != served(S2))
check("G1 served VALUE depends only on u's authorized slice (Gemini Thm 2 value claim)", s, unsat)

# G1' hit/miss bit: hit iff O(u-slice) == o0 where o0 = O(u0-slice at t0). If u0 sees rows u cannot,
#      the hit bit reveals whether hidden rows contributed to o0 -> timing/cost side channel.
s = Solver()
T0 = rows("T0")  # state at creation time
s.add(o0 == count(T0, "v0"))
hit = count(S1, "vu") == o0
s.add(slice_equal(S1, T0, "vu"))                  # u's view unchanged since t0
s.add(Not(hit))                                   # yet a miss occurs
check("G1' cache hit/miss bit can depend on rows hidden from u (side channel)", s, sat)

# G2 viewer-scoped absence is not global absence: u's slice has no match, the scope does (C3 restated).
s = Solver()
s.add(count(S1, "vu") == 0, Sum([If(And(r["p"], r["m"]), 1, 0) for r in S1]) >= 1)
check("G2 absence in u's authorized slice does not imply absence in scope sigma", s, sat)

# G3 materiality needs a non-injective derivation:
#     if f is injective on reachable observations, f(O')=f(O) implies O'=O (no gain over A5).
a, b = Ints("a b")
f_inj = lambda x: 2 * x + 1
f_lossy = lambda x: If(x > 0, 1, 0)   # e.g. 'exists' over a count
s = Solver(); s.add(a != b, f_inj(a) == f_inj(b))
check("G3 injective f: equal outputs force equal observations", s, unsat)
s = Solver(); s.add(a != b, f_lossy(a) == f_lossy(b))
check("G3' lossy (many-to-one) f: observations can change while the claim is unchanged", s, sat)

# G4 write skew (Gemini counterexample 4): two approvals validated on the same snapshot.
used0, req1, req2, cap = Ints("used0 req1 req2 cap")
s = Solver()
s.add(cap == 100, used0 == 0, req1 == 60, req2 == 60)
s.add(used0 + req1 <= cap, used0 + req2 <= cap)  # each claim valid at the snapshot
s.add(used0 + req1 + req2 > cap)                 # both commit: invariant violated
check("G4 snapshot-valid claims gating writes can jointly violate an invariant (A5B)", s, sat)

# G5 data-dependent deny decisions leak: deny iff some row of category k lies in a partition u cannot
#     read (E001a-style data-dependent region membership). Two states equal on u's slice can differ in
#     the deny bit.
s = Solver()
deny = lambda rs: Or([And(r["p"], r["m"], Not(r["vu"])) for r in rs])
s.add(slice_equal(S1, S2, "vu"), deny(S1) != deny(S2))
check("G5 deny computed from data-dependent regions reveals hidden-row existence", s, sat)

# ---- Part 2 of the external review (§5 cost model and worked examples) ----
from z3 import Reals, Implies as Imp
from fractions import Fraction as F

Cret, Cm, Cv, Crec, p, al, alraw, L = Reals("Cret Cm Cv Crec p al alraw L")
dom = And(Cret >= 0, Cm >= 0, Cv >= 0, Crec > 0, p >= 0, p <= 1, al >= 0, alraw >= 0, L >= 0)
val_gem = Cret + Cm + Cv + (1 - p) * Crec + p * al * L          # Gemini's validate arm (Cm already /N)
rec = Crec + alraw * L
ineq_gem = p * Crec > Cret + Cm + Cv + (p * al - alraw) * L

# G6: Gemini's inequality is algebraically equivalent to comparing ITS two formulas.
s = Solver(); s.add(dom, (val_gem < rec) != ineq_gem)
check("G6 Gemini cost inequality matches its own expected-cost formulas (algebra)", s, unsat)

# G7: but its validate arm omits (1-p)*alraw*L (recompute after a failed validation can also be wrong).
val_fix = val_gem + (1 - p) * alraw * L
ineq_fix = p * Crec > Cret + Cm + Cv + p * (al - alraw) * L
s = Solver(); s.add(dom, (val_fix < rec) != ineq_fix)
check("G7 corrected condition p*Crec > Cret+Cm/N+Cv+p(al-alraw)L matches the corrected arms", s, unsat)
s = Solver(); s.add(dom, ineq_gem != ineq_fix)
check("G7' Gemini's and the corrected condition differ when alraw>0 and p<1", s, sat)

# Exact arithmetic of Gemini worked examples (illustrations, not benchmarks).
ex = [
    ("Ex1 validate-then-recompute", F(1, 1000) + F(2, 1000) + F(1, 1000) + F(15, 100) * F(120, 1000), F(22, 1000)),
    ("Ex1 reduction vs recompute", 1 - F(22, 1000) / F(120, 1000), F(49, 60)),          # 81.67%
    ("Ex1 blind TTL", F(1, 1000) + F(5, 100) * 5, F(251, 1000)),
    ("Ex2 EVSI incident", F(20, 100) * 2000, F(400)),
    ("Ex2 EVSI FAQ", F(20, 100) * 2, F(2, 5)),
    ("Ex3 validate-then-recompute", F(2, 10000) * 2 + F(3, 10000) + F(8, 10) * F(5, 10000), F(11, 10000)),
]
for name, got, want in ex:
    ok = got == want
    results.append(ok)
    print(f"{'PASS' if ok else 'FAIL'}  {name}: {got} (= {float(got):.4f}) expected {want}")

print(f"\n{sum(results)}/{len(results)} checks passed")
raise SystemExit(0 if all(results) else 1)
