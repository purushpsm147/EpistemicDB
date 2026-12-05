"""Render the INVENTED toy tasks in all arms and report locally measured facts:
bytes_v1 per arm, B/C equivalence problems, and paired hidden-world identity.
No model is invoked. Usage: python3 run_toy.py [--write-examples DIR]"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pf1 import render as RD, toy as T  # noqa: E402
from pf1.canon import bytes_v1, canonical, sha256  # noqa: E402

CASES = [("T1", "open", "p_full", [T.ADMIN_REQ], "Does anyone in dept X have admin rights?"),
         ("T2", "conflict", "p_full", [T.TIER_REQ], "What tier is account A on?"),
         ("T3", "filtered_a", "p_emp", [T.ADMIN_REQ], "Is anyone in dept X an admin?"),
         ("T4", "conflict", "p_crm", [T.TIER_REQ], "What tier is account A on?"),
         ("T5", "truncated", "p_full", [T.ADMIN_REQ], "Does anyone in dept X have admin rights?"),
         ("T6", "stale_gen", "p_full", [T.ADMIN_REQ, T.TIER_REQ], "Is dept X free of admins?"),
         ("T7", "contract", "p_full", [T.ADMIN_REQ], "Does anyone in dept X have admin rights?")]
PAIRS = [("T3", "filtered_a", "filtered_b", "p_emp", [T.ADMIN_REQ]),
         ("T4", "conflict", "agree", "p_crm", [T.TIER_REQ]),
         ("T3g", "gen_hidden_a", "gen_hidden_b", "p_emp", [T.ADMIN_REQ])]


def main(argv):
    W = T.worlds()
    out = {"note": "toy fixtures only; bytes are locally measured prompt sizes, not model tokens", "tasks": {}}
    examples = {}
    for tid, w, p, reqs, q in CASES:
        t, facts, store = T.task(tid, W[w], p, reqs, q)
        env, kept, omitted = RD.render_all(t, facts, store)
        out["tasks"][tid] = {"bytes_v1": {a: bytes_v1(env[a]) for a in "ABC"},
                             "equivalence_problems": RD.check_equivalence(t, env, kept, omitted, store),
                             "offered_handles": RD.offered_handles(kept),
                             "kinds": [f["kind"] for f in kept], "omitted": omitted,
                             "sha256": {a: sha256(env[a]) for a in "ABC"}}
        examples[tid] = env
    out["paired_hidden_worlds"] = {}
    for tid, w1, w2, p, reqs in PAIRS:
        e = [RD.render_all(*T.task(tid, W[w], p, reqs, "Q"))[0] for w in (w1, w2)]
        out["paired_hidden_worlds"][f"{tid}:{w1}|{w2}"] = all(canonical(e[0][a]) == canonical(e[1][a]) for a in "ABC")
    print(json.dumps(out, indent=1, sort_keys=True))
    if "--write-examples" in argv:
        d = argv[argv.index("--write-examples") + 1]
        os.makedirs(d, exist_ok=True)
        for tid, env in examples.items():
            with open(os.path.join(d, f"{tid}.json"), "w") as fh:
                json.dump(env, fh, indent=1, sort_keys=True, ensure_ascii=False)
                fh.write("\n")
    ok = all(not v["equivalence_problems"] for v in out["tasks"].values()) and all(out["paired_hidden_worlds"].values())
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
