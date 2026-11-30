"""Deterministic, platform-independent PRNG (SplitMix64).

Python's `random` module only guarantees reproducibility of random() for a
given version; we avoid it entirely so artifacts are bit-identical across
Python versions and platforms.
"""
import math

MASK = (1 << 64) - 1


class Rng:
    __slots__ = ("state",)

    def __init__(self, seed: int):
        self.state = seed & MASK

    def next_u64(self) -> int:
        self.state = (self.state + 0x9E3779B97F4A7C15) & MASK
        z = self.state
        z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & MASK
        z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & MASK
        return z ^ (z >> 31)

    def random(self) -> float:
        """Uniform in [0, 1) with 53 bits of precision."""
        return (self.next_u64() >> 11) * (1.0 / (1 << 53))

    def randint(self, lo: int, hi: int) -> int:
        """Uniform integer in [lo, hi] (inclusive), unbiased by rejection."""
        if hi < lo:
            raise ValueError("empty range")
        span = hi - lo + 1
        limit = (1 << 64) - ((1 << 64) % span)
        while True:
            x = self.next_u64()
            if x < limit:
                return lo + (x % span)

    def bernoulli(self, p: float) -> bool:
        return self.random() < p

    def choice(self, seq):
        if not seq:
            raise ValueError("empty sequence")
        return seq[self.randint(0, len(seq) - 1)]

    def shuffle(self, lst) -> None:
        for i in range(len(lst) - 1, 0, -1):
            j = self.randint(0, i)
            lst[i], lst[j] = lst[j], lst[i]

    def normal(self) -> float:
        # Box-Muller; uses only IEEE-754 basic ops + log/cos/sqrt.
        u1 = self.random()
        while u1 <= 0.0:
            u1 = self.random()
        u2 = self.random()
        return math.sqrt(-2.0 * math.log(u1)) * math.cos(2.0 * math.pi * u2)

    def lognormal(self, mu: float, sigma: float) -> float:
        return math.exp(mu + sigma * self.normal())

    def poisson(self, lam: float) -> int:
        """Knuth's method; adequate for the small per-tick rates used here."""
        if lam <= 0:
            return 0
        if lam > 30:
            # normal approximation keeps runtime bounded for large rates
            return max(0, int(round(lam + math.sqrt(lam) * self.normal())))
        L = math.exp(-lam)
        k, p = 0, 1.0
        while True:
            p *= self.random()
            if p <= L:
                return k
            k += 1

    def random_string(self, n: int) -> str:
        alphabet = "abcdefghijklmnopqrstuvwxyz0123456789"
        return "".join(alphabet[self.randint(0, 35)] for _ in range(n))
