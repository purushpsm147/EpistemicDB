"""Toy worlds, a static access policy and the authorized view.

The ONLY input renderers ever see is `authorized_view(...)`: rows from partitions the
principal can read, plus static, public-to-principal descriptors (partition names, policy
version, source/snapshot names, read completeness of the principal's own reads, and
contract facts). Hidden row contents and hidden row existence never cross this boundary;
paired hidden-world tests check that the rendered bytes are identical.

Conservative defaults chosen here (PF0 errata pending; Order 010 PF0 decision
7431969146), all documented in README:
* static scope (F08c): which claims a request may make is chosen ONLY from the
  principal's static readable sources/partitions, never from whether hidden conflicting
  evidence exists; with only CRM readable, a CRM-scoped observation is produced in every
  hidden world, and no cross-source resolution is claimed;
* incomplete reads (F03b): a truncated read never supports absence (kind unknown); a
  complete read of the principal's slice may support source/viewer-scoped absence;
* minimum envelope (budget): if the budget cannot hold even the generic unknown envelope,
  a fixed transport-failure envelope is returned, identical across hidden worlds."""
import copy
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Policy:
    version: str
    readable: dict                      # principal -> frozenset of partition names
    partitions: tuple                   # static partition names (public descriptors)

    def can_read(self, principal, partition):
        return partition in self.readable.get(principal, frozenset())


@dataclass
class Source:
    name: str
    snapshot: str
    rows: list                          # each row: dict with "id", "partition", ... fields
    partitions: tuple = ()              # static partition names of this source (public descriptors)
    current_snapshot: str = ""          # static: newest known snapshot ("" = this one is current)
    read_complete: bool = True          # pagination completeness of the read (static per read)
    completeness_contract: bool = False # source certified complete for the world (contract fact)
    contract_note: str = ""             # static contract/coverage note (e.g. HR hires may be missing)


@dataclass
class World:
    name: str
    sources: dict                       # source name -> Source
    # unverified generated assertions: {"id","text","origin", "visibility": "public_synthetic"} or
    # {"id","text","origin","depends_on": [partition, ...]} (authorized only if ALL are readable)
    generated: list = field(default_factory=list)


def authorized_view(world, policy, principal):
    """Rows the principal may read, with static descriptors only. Deep-copied so renderers
    cannot reach the world object."""
    view = {"principal": principal, "policy_version": policy.version, "sources": {}, "generated": []}
    readable = policy.readable.get(principal, frozenset())
    for name, src in sorted(world.sources.items()):
        visible_parts = [p for p in src.partitions if p in readable]
        hidden_parts = [p for p in src.partitions if p not in readable]
        rows = [copy.deepcopy(r) for r in src.rows if r["partition"] in readable]
        if not visible_parts:
            continue                    # no readable partition: the source is not in scope
        view["sources"][name] = {
            "snapshot": src.snapshot, "current_snapshot": src.current_snapshot or src.snapshot, "rows": sorted(rows, key=lambda r: r["id"]),
            "read_complete": src.read_complete, "completeness_contract": src.completeness_contract,
            "contract_note": src.contract_note,
            "visible_partitions": visible_parts, "unreadable_partitions": hidden_parts,
        }
    # Generated assertions carry provenance/closure: a public synthetic note is visible to
    # everyone; anything else is visible only if every partition it depends on is readable.
    # An item with neither marker is rejected (fail closed). Toy boundary only; no claim of
    # production security.
    gen = []
    for g in world.generated:
        if g.get("visibility") == "public_synthetic":
            ok = True
        elif "depends_on" in g:
            ok = all(p in readable for p in g["depends_on"])
        else:
            raise ValueError(f"generated item {g.get('id')} lacks visibility/depends_on provenance")
        if ok:
            gen.append({k: copy.deepcopy(v) for k, v in g.items() if k in ("id", "text", "origin")})
    view["generated"] = gen
    return view
