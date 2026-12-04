"""FOUND-01 Part II machine checks (z3). Toy finite models of the extension lemmas.

These are sanity checks of proof obligations and counterexamples, not proofs of a system.
Run with:  python3 check_extensions.py      (requires: pip install z3-solver)
"""
from z3 import (Bool, Bools, Int, Ints, Real, Reals, And, Or, Not, Implies, If, Solver,
                ForAll, sat, unsat, BoolVal, Sum)

results = []


def check(name, s, expected):
    r = s.check()
    ok = r == expected
    results.append(ok)
    print(f"{'PASS' if ok else 'FAIL'}  {name}: solver={r} expected={expected}")


N = 3  # tuple slots


def row(tag, i):
    # present, in-region attribute (dept = X), payload attribute (admin)
    return dict(p=Bool(f"{tag}_p{i}"), d=Bool(f"{tag}_d{i}"), a=Bool(f"{tag}_a{i}"))


def in_region(r):          # region R: dept = X (theta over tuples)
    return And(r["p"], r["d"])


def region_equal(A, B):    # D|R = D'|R (membership and payload of tuples inside R)
    return And([And(in_region(A[i]) == in_region(B[i]),
                    Implies(in_region(A[i]), A[i]["a"] == B[i]["a"])) for i in range(N)])


def one_write(A, B, k):
    """B differs from A only in slot k (a single insert/delete/update)."""
    return And([And(A[i]["p"] == B[i]["p"], A[i]["d"] == B[i]["d"], A[i]["a"] == B[i]["a"])
                for i in range(N) if i != k])


A = [row("A", i) for i in range(N)]
B = [row("B", i) for i in range(N)]

# X1: token implementation that bumps only on insert/delete of in-region tuples (ignores updates)
#     misses an update that MOVES a tuple into the region (dept Y -> X).
s = Solver()
s.add(one_write(A, B, 0))
s.add(A[0]["p"], B[0]["p"])                              # an update, not insert/delete
bump_insdel = And(A[0]["p"] != B[0]["p"], Or(in_region(A[0]), in_region(B[0])))
s.add(Not(bump_insdel), Not(region_equal(A, B)))
check("X1 insert/delete-only token misses region-entering update", s, sat)

# X2: row-level rule 'bump if the OLD or the NEW version of the written row is in R and the row changed'
#     (E001a RVC-style, old and new key). No bump => region unchanged.
s = Solver()
s.add(one_write(A, B, 0))
changed = Or(A[0]["p"] != B[0]["p"], A[0]["d"] != B[0]["d"], A[0]["a"] != B[0]["a"])
bump_oldnew = And(changed, Or(in_region(A[0]), in_region(B[0])))
s.add(Not(bump_oldnew), Not(region_equal(A, B)))
check("X2 old-or-new-version token: no bump implies region unchanged", s, unsat)

# X3: coarsening is sound: region R (dept=X and admin) inside R' (dept=X); equal on R' => equal on R.
def in_R_fine(r):
    return And(r["p"], r["d"], r["a"])

s = Solver()
s.add(region_equal(A, B))
s.add(Not(And([in_R_fine(A[i]) == in_R_fine(B[i]) for i in range(N)])))
check("X3 equality on a coarser region implies equality on the finer region", s, unsat)

# X4: DAG with parents validated at different snapshots can yield a child value true at neither snapshot.
x1, y1, x2, y2 = Ints("x1 y1 x2 y2")
s = Solver()
s.add(x1 + y1 == 2, x2 + y2 == 2)                        # invariant (transfer between x and y)
for v in (x1, y1, x2, y2):
    s.add(Or(v == 0, v == 2))
p1_at_s1 = x1 >= 1                                       # parent 1 validated at snapshot s1
p2_at_s2 = y2 >= 1                                       # parent 2 validated at snapshot s2
child_mixed = And(p1_at_s1, p2_at_s2)
s.add(child_mixed, Not(And(x1 >= 1, y1 >= 1)), Not(And(x2 >= 1, y2 >= 1)))
check("X4 mixed-snapshot parents give a child true at no snapshot", s, sat)

# X5: early cutoff / composition: child = f(own scope answer, parent value); equal both => equal child.
qa, qb = Bools("qa qb")
pa, pb = Bools("pa pb")
s = Solver()
f = lambda q, p: And(q, Not(p))                          # any fixed function would do
s.add(qa == qb, pa == pb, f(qa, pa) != f(qb, pb))
check("X5 equal own-scope answers and equal parent values imply equal child", s, unsat)
s = Solver()
s.add(pa == pb, f(qa, pa) != f(qb, pb))                  # parent equal but own scope changed
check("X5' parent valid is not enough when the child's own scope changed", s, sat)

# X6: validator ordering exchange argument (independent conclusiveness q_i, costs c_i > 0):
#     order (1,2) is no worse than (2,1) iff c1*q2 <= c2*q1  (i.e. ascending c/q).
c1, c2, q1, q2 = Reals("c1 c2 q1 q2")
s = Solver()
dom = And(c1 > 0, c2 > 0, q1 > 0, q1 <= 1, q2 > 0, q2 <= 1)
cost12 = c1 + (1 - q1) * c2
cost21 = c2 + (1 - q2) * c1
s.add(dom, Not((cost12 <= cost21) == (c1 * q2 <= c2 * q1)))
check("X6 cheapest-first by c/q ratio (adjacent exchange) holds", s, unsat)

# X7: authorization closure. Child summary derived from parent claim whose scope p cannot read.
#     Checking only the child's direct scope serves it; checking the closure denies.
read_child_scope, read_parent_scope = Bools("read_child_scope read_parent_scope")
s = Solver()
direct_rule = read_child_scope
closure_rule = And(read_child_scope, read_parent_scope)
s.add(direct_rule, Not(read_parent_scope))               # served by direct rule, parent unreadable
check("X7 direct-scope authorization can serve a value derived from unreadable data", s, sat)
s.add(closure_rule)
check("X7' closure rule denies in that case", s, unsat)

print(f"\n{sum(results)}/{len(results)} checks passed")
raise SystemExit(0 if all(results) else 1)
