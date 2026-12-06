"""Toy/dev worlds, a static access policy and the authorized view (PF0 frozen at ce4ea61).

The ONLY input renderers ever see is `authorized_view(...)`: rows from partitions the
principal can read plus static, public-to-principal descriptors (partition names, policy
version, source/snapshot names, read completeness of the principal's own read, contract
facts and the static source contract). Hidden row contents and existence never cross this
boundary; paired hidden-world tests check that rendered bytes are identical.

Every read of a world goes through `World.read_source`, which counts reads, so tests can
assert that a below-minimum budget or a generic deny is decided before any data access.

Fixture schema is validated on construction (`validate_world`); toy generated metadata
(visibility / depends_on) is trusted TEST input, not production transitive authorization."""
import copy
from dataclasses import dataclass, field

ROW_KEYS_REQUIRED = {"id", "partition"}
GENERATED_KEYS = {"id", "text", "origin", "visibility", "depends_on"}


@dataclass(frozen=True)
class Policy:
    version: str
    readable: dict                      # principal -> frozenset of partition names
    partitions: tuple                   # static partition names (public descriptors)

    def readable_by(self, principal):
        return frozenset(self.readable.get(principal, frozenset()))


@dataclass
class Source:
    name: str
    snapshot: str
    rows: list                          # each row: dict with globally unique "id" and "partition"
    partitions: tuple = ()              # static partition names of this source
    current_snapshot: str = ""          # static newest verified snapshot ("" = this one)
    read_complete: bool = True          # completeness of the read of the principal's slice
    completeness_contract: bool = False # certified current world coverage (contract fact)
    contract_note: str = ""             # static coverage note


@dataclass
class World:
    name: str
    sources: dict                       # source name -> Source
    generated: list = field(default_factory=list)
    reads: int = 0                      # instrumentation: number of source reads

    def read_source(self, name):
        self.reads += 1
        return self.sources[name]


def validate_world(world, policy):
    """Fixture schema check; raises ValueError on any malformed fixture."""
    ids = set()
    for name, s in world.sources.items():
        if name != s.name:
            raise ValueError(f"source key {name} != name {s.name}")
        if not s.partitions or any(p not in policy.partitions for p in s.partitions):
            raise ValueError(f"source {name}: partitions must be non-empty static policy partitions")
        for r in s.rows:
            if not ROW_KEYS_REQUIRED <= set(r):
                raise ValueError(f"source {name}: row lacks id/partition")
            if r["partition"] not in s.partitions:
                raise ValueError(f"row {r['id']} in undeclared partition")
            if r["id"] in ids:
                raise ValueError(f"duplicate row id {r['id']}")
            ids.add(r["id"])
    for g in world.generated:
        if not {"id", "text", "origin"} <= set(g) or not set(g) <= GENERATED_KEYS:
            raise ValueError(f"generated item {g.get('id')} has a malformed schema")
        if ("visibility" in g) == ("depends_on" in g):
            raise ValueError(f"generated item {g['id']} needs exactly one of visibility/depends_on")
        if "visibility" in g and g["visibility"] != "public_synthetic":
            raise ValueError(f"generated item {g['id']}: unknown visibility")
        if "depends_on" in g and (not g["depends_on"] or any(p not in policy.partitions for p in g["depends_on"])):
            raise ValueError(f"generated item {g['id']}: depends_on must name static partitions")
    return True


def has_access(policy, principal):
    """Static: does the principal hold ANY readable partition under this policy version?"""
    return bool(policy.readable_by(principal))


def authorized_view(world, policy, principal):
    """Rows the principal may read, with static descriptors only (deep copies)."""
    validate_world(world, policy)
    view = {"principal": principal, "policy_version": policy.version, "sources": {}, "generated": []}
    readable = policy.readable_by(principal)
    for name in sorted(world.sources):
        static = world.sources[name]
        visible_parts = [p for p in static.partitions if p in readable]
        hidden_parts = [p for p in static.partitions if p not in readable]
        if not visible_parts:
            # static fact only: the source is registered but outside this principal's access
            view["sources"][name] = {"readable": False, "snapshot": None, "rows": [],
                                     "visible_partitions": [], "unreadable_partitions": hidden_parts}
            continue
        src = world.read_source(name)
        rows = [copy.deepcopy(r) for r in src.rows if r["partition"] in readable]
        view["sources"][name] = {
            "readable": True, "snapshot": src.snapshot, "current_snapshot": src.current_snapshot or src.snapshot,
            "rows": sorted(rows, key=lambda r: r["id"]), "read_complete": src.read_complete,
            "completeness_contract": src.completeness_contract, "contract_note": src.contract_note,
            "visible_partitions": visible_parts, "unreadable_partitions": hidden_parts,
        }
    for g in world.generated:
        ok = g.get("visibility") == "public_synthetic" or all(p in readable for p in g.get("depends_on", []))
        if ok:
            view["generated"].append({k: copy.deepcopy(g[k]) for k in ("id", "text", "origin")})
    return view
