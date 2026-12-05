"""R06 teaching design sweep: fixed return-plane workload on R04/R05 model.

Run beside r04_event_model.py and r05_verify_event_model.py. This compares
only the explicitly installed directed *response* routes, not a complete
bidirectional Mesh, requests, or DRAM service. Scores and energies below use
explicit invented teaching coefficients; they are not physical measurements.
All packets are 32 B (4 B useful data per returned read); each of the two
sources releases a finite set of intents at t=0 and has two source slots.
The same arbitration priority (C before D, then the R04 ready-time/ID rule),
serializer bandwidth and processing/feedback times are used in every case.
"""
from collections import Counter
from dataclasses import dataclass

from r04_event_model import Fabric, Packet
from r05_verify_event_model import Spec, verify_trace


SHARED = {"C": ("R6", "R2", "R1", "R0"),
          "D": ("R7", "R3", "R2", "R1")}
SEPARATE = {"C": ("R6", "R5", "R4", "R0"),
            "D": SHARED["D"]}
HOTSPOT = ("R2", "R1")
PACKET_BYTES = 32
SOURCE_SLOTS = 2


@dataclass(frozen=True)
class Candidate:
    name: str
    routes: dict
    default_slots: int
    extra_hotspot: bool = False

    @property
    def edges(self):
        return sorted({e for path in self.routes.values() for e in zip(path, path[1:])})

    @property
    def slots(self):
        return {e: (2 if self.extra_hotspot and e == HOTSPOT else self.default_slots)
                for e in self.edges}

    @property
    def nodes(self):
        return sorted({node for path in self.routes.values() for node in path})


CANDIDATES = (
    Candidate("shared-1", SHARED, 1),
    Candidate("shared-selective", SHARED, 1, True),
    Candidate("shared-2", SHARED, 2),
    Candidate("separate-1", SEPARATE, 1),
    Candidate("separate-2", SEPARATE, 2),
)


def validate_candidate(candidate):
    """Conservative legality screen for this fixed-path, return-only model.

    Acyclic selected-channel dependencies are required here. This is not a
    proof for an arbitrary full-system routing/VC/endpoint protocol.
    """
    expected = {"C": ("R6", "R0"), "D": ("R7", "R1")}
    if set(candidate.routes) != set(expected):
        raise ValueError("candidate must preserve both response flows")
    for flow, path in candidate.routes.items():
        if not path or (path[0], path[-1]) != expected[flow] or len(set(path)) != len(path):
            raise ValueError("wrong or repeated endpoint/path node")
        for u, v in zip(path, path[1:]):
            a, b = int(u[1:]), int(v[1:])
            if (not 0 <= a < 16 or not 0 <= b < 16 or
                    abs(a//4-b//4)+abs(a%4-b%4) != 1):
                raise ValueError("non-adjacent Mesh connection")
    if any(type(n) is not int or n <= 0 for n in candidate.slots.values()):
        raise ValueError("positive integral receiver slots required")
    # Selected path resource dependencies, one vertex per directed channel.
    dependencies = {e: set() for e in candidate.edges}
    for path in candidate.routes.values():
        edges = list(zip(path, path[1:]))
        for a, b in zip(edges, edges[1:]):
            dependencies[a].add(b)
    visiting, visited = set(), set()
    def walk(e):
        if e in visiting:
            raise ValueError("selected channel dependency cycle")
        if e in visited:
            return
        visiting.add(e)
        for downstream in dependencies[e]:
            walk(downstream)
        visiting.remove(e)
        visited.add(e)
    for e in dependencies:
        walk(e)


def run_candidate(candidate, count_per_source=16):
    """Run an unchanged finite workload, and validate the fully drained trace.

    Count installed resources from the candidate even when they are lightly
    used. Count traffic from observed START events; separately derive the
    required traffic from explicit packet paths. Physical cost is not inferred.
    """
    if type(count_per_source) is not int or count_per_source < 1:
        raise ValueError("positive packet count required")
    validate_candidate(candidate)
    fabric = Fabric(candidate.edges, slots=candidate.slots,
                    source_slots=SOURCE_SLOTS, slot_bytes=PACKET_BYTES)
    specs = {}
    required_bytes = Counter()
    flows = {}
    for priority, (flow, path) in enumerate(sorted(candidate.routes.items())):
        for i in range(count_per_source):
            p = f"{flow}{i:03d}"
            specs[p] = Spec(PACKET_BYTES, (path,))
            flows[p] = flow
            for e in zip(path, path[1:]):
                required_bytes[e] += PACKET_BYTES
            fabric.release_at(0, Packet.paths(p, PACKET_BYTES, [path], priority=priority))
    trace = fabric.run().trace
    verify_trace(trace, specs, slots=candidate.slots, source_limit=SOURCE_SLOTS,
                 slot_bytes=PACKET_BYTES, expected_release={p: 0 for p in specs})
    transmitted_bytes = Counter()
    last_by_flow = {}
    hop_transmissions = 0
    credit_returns = 0
    for t, kind, p, res in trace:
        if kind == "START":
            transmitted_bytes[res] += specs[p].size
            hop_transmissions += 1
        elif kind == "CREDIT" and p != "<initial>":
            credit_returns += 1
        elif kind == "LOCAL_ACCEPT":
            flow = flows[p]
            last_by_flow[flow] = max(t, last_by_flow.get(flow, 0))
    if credit_returns != hop_transmissions:
        raise ValueError("this workload requires one ordinary credit return per hop transfer")
    if transmitted_bytes != required_bytes:
        raise ValueError("observed edge bytes differ from route contract")
    batch_finish = max(last_by_flow.values())
    network_drain = max(t for t, _, _, _ in trace)
    if network_drain != fabric.t:
        raise ValueError("this workload must drain with final traced resource event")
    row = {
        "candidate": candidate.name,
        "packets_per_source": count_per_source,
        "batch_finish_ns": batch_finish,
        "network_drain_ns": network_drain,
        "last_by_flow_ns": last_by_flow,
        "installed_nodes": len(candidate.nodes),
        "installed_links": len(candidate.edges),
        "receiver_slots": sum(candidate.slots.values()),
        "source_slots": SOURCE_SLOTS * len(candidate.routes),
        "edge_bytes": dict(sorted(transmitted_bytes.items())),
        "byte_hops": sum(transmitted_bytes.values()),
        "max_edge_bytes": max(transmitted_bytes.values()),
        "peak_capacity_lower_bound_ns": max(transmitted_bytes.values()) // 16,
        "hop_transmissions": hop_transmissions,
        "ordinary_credit_returns": credit_returns,
        "trace": trace,
    }
    row.update(cost_proxy(row))
    return row


def cost_proxy(row):
    """Hypothetical scores, not a physical implementation/PPA estimate.

    Installed N routers, L directed serializers, S receiver slots. Common
    source slots, endpoint/NI etc. are excluded. Link + receiver write + read
    costs 0.4+0.2+0.2 = 0.8 pJ per byte-hop; each ordinary credit adds 2 pJ.
    Background is charged through complete network drain (mW * ns = pJ).
    """
    n, l, s = row["installed_nodes"], row["installed_links"], row["receiver_slots"]
    area = 2*n + l + 0.25*s
    p0 = round(0.5*n + 0.2*l + 0.05*s, 2)
    dynamic = round(0.8*row["byte_hops"] + 2*row["ordinary_credit_returns"], 2)
    background = round(p0*row["network_drain_ns"], 2)
    energy = round(dynamic+background, 2)
    return {
        "area_proxy": area,
        "background_power_mw": p0,
        "dynamic_energy_pj": dynamic,
        "background_energy_pj": background,
        "energy_pj": energy,
        "average_power_mw": energy / row["network_drain_ns"],
    }


def pareto(rows, dimensions=("area_proxy", "batch_finish_ns", "energy_pj")):
    """Minimize all listed objectives, retaining equal objective vectors."""
    def dominates(a, b):
        return (all(a[k] <= b[k] for k in dimensions) and
                any(a[k] < b[k] for k in dimensions))
    return [b["candidate"] for b in rows if not any(dominates(a,b) for a in rows)]



def sweep(count_per_source=16):
    return [run_candidate(c, count_per_source) for c in CANDIDATES]


def demonstrate():
    for n in (16, 1):
        print(f"\n{n} packet(s) per source, all valid complete traces:")
        print("candidate           finish  drain C-last D-last nodes links rx-slots src-slots  B-hop bound")
        rows = sweep(n)
        for row in rows:
            print(f"{row['candidate']:19s} {row['batch_finish_ns']:6d} {row['network_drain_ns']:6d}"
                  f" {row['last_by_flow_ns']['C']:6d} {row['last_by_flow_ns']['D']:6d}"
                  f" {row['installed_nodes']:5d} {row['installed_links']:5d} {row['receiver_slots']:8d}"
                  f" {row['source_slots']:9d} {row['byte_hops']:6d}"
                  f" {row['peak_capacity_lower_bound_ns']:5d}")
            print("  " + "  ".join(f"{u}->{v}: {b} B" for (u,v), b in row["edge_bytes"].items()))
        print("Teaching-only hypothetical cost scores:")
        print("candidate             A    P0(mW)    E_dyn(pJ)    E_bg(pJ)     E(pJ)  P_avg(mW)")
        for row in rows:
            print(f"{row['candidate']:19s} {row['area_proxy']:6.2f}"
                  f" {row['background_power_mw']:9.2f} {row['dynamic_energy_pj']:12.2f}"
                  f" {row['background_energy_pj']:11.2f} {row['energy_pj']:10.2f}"
                  f" {row['average_power_mw']:10.3f}")
        print("Pareto (min area score, batch finish, energy): " + ", ".join(pareto(rows)))
        if n == 16:
            feasible = [r for r in rows if r["area_proxy"] <= 20 and r["batch_finish_ns"] <= 120]
            print("Feasible at area score <=20 and W1 finish <=120 ns: " +
                  ", ".join(r["candidate"] for r in feasible))
            print("Minimum-energy feasible candidate: " +
                  min(feasible, key=lambda r:r["energy_pj"])["candidate"])
            print("Minimum-latency feasible candidate: " +
                  min(feasible, key=lambda r:r["batch_finish_ns"])["candidate"])


if __name__ == "__main__":
    demonstrate()
