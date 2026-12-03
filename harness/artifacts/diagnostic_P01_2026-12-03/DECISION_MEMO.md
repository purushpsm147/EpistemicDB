# Static decision memo: stop/narrow E001a vs formal preregistration amendment (Order 003-R10 look-ahead)

Prepared after the evidence was submitted. Static only: no implementation and no further execution. The director decides; any scientific change needs formal approval.

## Evidence available
- **Stage B STOP:** P01 `failed_r_f_report_to_director`; 0/14 cells calibrated.
- **Exploratory diagnostic:** `RESULTS.md` here.
  - At the Stage B r_mat, `p_immaterial` rises concavely to about 0.32 at r_f 16–28; no tested point reaches 0.40.
  - T1 point intervals and popular-item intervals stay low.
  - At high r_f, `p_material` falls below its band.
- **Untested:** joint points (higher r_mat with high r_f), and the other 13 cells.

## Options
| Option | What it means | All-cell implications | Cost bound (CPU) | Risks |
|---|---|---|---|---|
| **A. Stop E001a as designed** | Record that the preregistered generator could not be calibrated for P01 under the frozen procedure, with the diagnostic as supporting evidence. Carry the negative finding into the next experiment design | No cell calibrated; H1/H2 untested in E001a; the NC1 control cell (P01) is affected | 0 | Loses E001a's planned evidence; still a legitimate negative result |
| **B. Narrow E001a** (formal amendment) | Drop or replace P01, or restrict the H1 claims to cells shown to be calibratable | P01 is an H1 primary cell **and** an NC1 fail-screen cell, so dropping it changes the primary family and a negative control. The 13 other cells' reachability is unknown, so each could fail the same way | B remaining is 35,383 s. The previous conservative projection for all 14 cells was 24,591 s, made at r_f ≤ 1 cost levels. If other cells need high rates, the cost is superlinear (about 14 s per world at r_f 16 vs about 0.8 s at r_f ≤ 1), so the projection is **not valid** | Selection bias if cells are kept *because* they calibrate. The narrowing rule must be predeclared and blind to outcomes |
| **C. Amend the calibration procedure** (search interval beyond [0, 1]; explicit r_nonf coupling) | Predeclared bracket expansion for all cells | The diagnostic suggests this **alone does not reach P01's band** at the Stage B r_mat (≤ 0.324 up to r_f 28). A joint search over r_mat might, but is untested | Very high: per cell, about 20 worlds × (24 + 8) runs × up to about 14–25 s per world at high rates ≈ 9,000–16,000 s, so **14 cells exceed the 10 h B cap**. Feasible only with exactness-preserving performance work (O(n) insert ids, per-event sorts) or fewer worlds (a scientific change) | Budget infeasibility; amending after observing failure must be justified prospectively |
| **D. Redesign the generator or targets** (new preregistration, effectively E001b) | For example per-item event rates, a non-absorbing witness-row model, popularity-aware rates, or principled re-derivation of `p_immaterial` targets from first principles (not from P01's observed ceiling) | Every cell recalibrated from scratch under a new manifest; the E001a evidence is preserved as is | New budget decision; to be estimated with cost-model work first | The largest scientific change; it must not be tuned to pass |

## ENG-01 view (non-binding)
The evidence favours **A (stop E001a as designed)**, recorded as a substantive negative result: *the preregistered synthetic workload, under Zipf popularity with world-wide event rates, does not produce the preregistered immaterial-change regime for point-lookup items within the exact rate range*.

If the director wants to continue the research question, **D** (a fresh, prospectively justified design) is cleaner than **B** or **C**:
- B risks outcome-dependent narrowing.
- C's cost is likely infeasible within the 10 h cap without additional performance engineering.

Either way, the Stage A FAIL, the Stage B STOP and this diagnostic stay immutable.
