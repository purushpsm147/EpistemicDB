; FOUND-01 Theorem 1 (core step only): conditional soundness of deterministic reuse.
; If the claim value g factors through the scope queries q via a fixed derivation f
; (assumption A1 sufficiency + A2 fixed f), then equal query answers (A5) imply equal claim values.
; This is a tautology of function composition. It is NOT a proof of any system:
; all content lies in establishing A1, A3, A4, A5 and A6 (see FOUNDATION.md §2).
; Expected result: unsat (no counterexample exists under the assumptions).

(set-logic UF)
(declare-sort State 0)
(declare-sort Ans 0)   ; the tuple of answers to all scope queries, including empty answers
(declare-sort Val 0)
(declare-fun q (State) Ans)
(declare-fun f (Ans) Val)
(declare-fun g (State) Val)

; A1 (sufficiency on the admissible class; here every State is admissible)
(assert (forall ((s State)) (= (g s) (f (q s)))))

(declare-const D State)
(declare-const D2 State)
; A5: answers to the SAME scope queries are equal at the two states
(assert (= (q D) (q D2)))
; negated conclusion
(assert (not (= (g D) (g D2))))
(check-sat)
