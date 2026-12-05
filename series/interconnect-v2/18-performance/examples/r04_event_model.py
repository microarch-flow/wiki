"""Small, executable store-and-forward event model for Wiki article R04.

Time is in integer ns. Each directed link has a 16 B/ns serializer,
1 ns propagation, and dedicated receiver slots (one whole packet each).
Router forwarding starts no earlier than 1 ns after the entire packet arrives.
Local delivery can occur on the arrival edge. Each outgoing link is independent;
a multicast copy can feed multiple outputs in parallel (assumed replication/read
bandwidth). This is NOT a flit/VC pipeline or a complete real protocol. It represents
packet-level contention and finite receiver capacity.
"""
from collections import defaultdict
from dataclasses import dataclass, field
from heapq import heappop, heappush
from itertools import count


@dataclass
class Packet:
    name: str
    size: int
    root: str
    children: dict
    destinations: set
    priority: int = 0             # explicit tie-break between eligible packets
    can_admit: object = None       # optional producer/Outstanding predicate
    on_admit: object = None        # optional producer state change
    can_accept: object = None      # optional endpoint service predicate
    on_accept: object = None       # optional endpoint action on local acceptance

    @classmethod
    def paths(cls, name, size, paths, **hooks):
        """Construct a rooted tree from explicit paths; not a routing algorithm."""
        children, parents, destinations = defaultdict(list), {}, set()
        if not paths or not paths[0]:
            raise ValueError("at least one nonempty path is required")
        root = paths[0][0]
        if size <= 0 or size % 16:
            raise ValueError("this model requires positive, 16 B-aligned packets")
        for path in paths:
            if not path or path[0] != root or len(set(path)) != len(path):
                raise ValueError("each path must be simple and share its root")
            destinations.add(path[-1])
            for u, v in zip(path, path[1:]):
                if v in parents and parents[v] != u:
                    raise ValueError("paths must form a tree, not reconverge")
                parents[v] = u
                if v not in children[u]:
                    children[u].append(v)
        return cls(name, size, root, dict(children), destinations, **hooks)


@dataclass
class Link:
    capacity: int
    credit: int
    busy: bool = False
    in_flight: int = 0             # F: reserved before complete arrival
    occupied: int = 0              # Q: arrived and not yet released
    initial_held: int = 0          # Q subset from state outside this workload
    returning: int = 0             # releases whose credit is still in flight


@dataclass
class Copy:
    packet: Packet
    node: str
    ingress: object
    ready: int
    branches: dict
    local_pending: bool


class Fabric:
    def __init__(self, edges, slots=None, gates=None, source_slots=2, slot_bytes=80):
        slots, gates = slots or {}, gates or {}
        self.links = {}
        self.source_limit, self.slot_bytes = source_slots, slot_bytes
        self.source_used = defaultdict(int)
        self.pending = defaultdict(list)   # finite workload intents, not HW buffers
        self.copies = {}
        self.events = []
        self.serial, self.copy_serial = count(), count()
        self.t = 0
        self.running = False
        self.trace = []                  # (time, kind, packet name, resource)
        self.delivered = {}              # (packet name, destination) -> timestamp
        self.consumer_start = {}
        for e in edges:
            cap, gate = slots.get(e, 2), gates.get(e, 0)
            if cap <= 0 or gate < 0:
                raise ValueError("positive slot capacities and nonnegative gate times")
            self.links[e] = Link(cap, 0 if gate else cap,
                                 occupied=cap if gate else 0, initial_held=cap if gate else 0)
            if gate:
                # Prior-state receiver occupancy, outside this workload. The
                # prescribed release at gate-1 produces normal 1 ns feedback.
                self.event(gate-1, "initial_release", e)

    def log(self, kind, packet="", resource=""):
        self.trace.append((self.t, kind, packet, resource))

    def event(self, when, kind, *args):
        if when < self.t or (self.running and when == self.t):
            raise ValueError("scheduled events must advance time once running")
        heappush(self.events, (when, next(self.serial), kind, args))

    def after(self, delay, callback):
        if delay <= 0:
            raise ValueError("callbacks must have positive delay")
        self.event(self.t + delay, "callback", callback)

    def release_at(self, when, packet):
        self.event(when, "release", packet)

    def submit(self, packet):
        """Release a workload intent. Actual source admission is a later phase."""
        if packet.size > self.slot_bytes:
            raise ValueError("packet exceeds one receiver/source slot")
        self.pending[packet.root].append((self.t, packet.priority, packet.name, packet))
        self.log("RELEASE", packet.name, packet.root)

    def new_copy(self, packet, node, ingress, ready):
        k = next(self.copy_serial)
        self.copies[k] = Copy(packet, node, ingress, ready,
                              {v: "pending" for v in packet.children.get(node, ())},
                              node in packet.destinations)
        if ready > self.t:
            self.event(ready, "wake")
        return k

    def retire_if_done(self, k):
        c = self.copies[k]
        if c.local_pending or any(v != "done" for v in c.branches.values()):
            return
        del self.copies[k]
        p = c.packet.name
        if c.ingress is None:
            self.source_used[c.node] -= 1
            self.log("SOURCE_FREE", p, c.node)
        else:
            l = self.links[c.ingress]
            l.occupied -= 1
            l.returning += 1
            self.log("SLOT_FREE", p, c.ingress)
            self.event(self.t + 1, "credit", c.ingress, p)

    def commit(self, kind, args):
        """Apply already-scheduled events; handlers register only later events."""
        if kind == "wake":
            return
        if kind == "release":
            self.submit(args[0])
        elif kind == "initial_release":
            e = args[0]
            l = self.links[e]
            count = l.initial_held
            assert count > 0
            l.initial_held = 0
            l.occupied -= count
            l.returning += count
            for _ in range(count):
                self.log("INITIAL_RELEASE", "<initial>", e)
                self.event(self.t + 1, "credit", e, "<initial>")
        elif kind == "credit":
            edge, p = args
            l = self.links[edge]
            l.returning -= 1
            l.credit += 1
            self.log("CREDIT", p, edge)
        elif kind == "tx_end":
            k, edge = args
            l, c = self.links[edge], self.copies[k]
            l.busy = False
            c.branches[edge[1]] = "done"
            self.log("TX_END", c.packet.name, edge)
            self.retire_if_done(k)
        elif kind == "arrive":
            p, edge = args
            l = self.links[edge]
            l.in_flight -= 1
            l.occupied += 1
            self.log("ARRIVE", p.name, edge)
            self.new_copy(p, edge[1], edge, self.t + 1)
        elif kind == "callback":
            args[0](self)
        else:
            raise ValueError(kind)

    def candidate_order(self):
        """Explicit priority, readiness time, packet identity and node tie-break."""
        return sorted(self.copies, key=lambda k: (self.copies[k].packet.priority,
                      self.copies[k].ready, self.copies[k].packet.name, self.copies[k].node))

    def accept_local(self):
        """Accept in the explicit local priority order, updating service state."""
        for k in self.candidate_order():
            c = self.copies[k]
            p = c.packet
            if not c.local_pending:
                continue
            if p.can_accept and not p.can_accept(self, p, c.node):
                continue
            c.local_pending = False
            key = (p.name, c.node)
            assert key not in self.delivered
            self.delivered[key] = self.t
            self.log("LOCAL_ACCEPT", p.name, c.node)
            if p.on_accept:
                p.on_accept(self, p, c.node)
            self.retire_if_done(k)

    def admit_sources(self):
        for node in sorted(self.pending):
            queue = self.pending[node]
            # FIFO by release time; ties explicitly use packet priority/name.
            queue.sort(key=lambda item: item[:3])
            while queue and self.source_used[node] < self.source_limit:
                p = queue[0][3]
                if p.can_admit and not p.can_admit(self, p):
                    break
                queue.pop(0)
                self.source_used[node] += 1
                k = self.new_copy(p, node, None, self.t)
                self.log("ADMIT", p.name, node)
                if p.on_admit:
                    p.on_admit(self, p)
                # Local delivery was an earlier phase. If root also consumes,
                # wake next tick rather than silently running that phase again.
                if self.copies[k].local_pending:
                    self.event(self.t + 1, "wake")

    def arbitrate_and_start(self):
        # Collect winners from one stable snapshot using explicit priorities
        # and deterministic tie-breaks, not calendar insertion order.
        winners = {}
        for k in self.candidate_order():
            c = self.copies[k]
            if c.ready > self.t:
                continue
            for v, state in c.branches.items():
                e = (c.node, v)
                l = self.links[e]
                if (state == "pending" and not l.busy and l.credit
                        and e not in winners):
                    winners[e] = k
        # Resources are disjoint per directed output and receiver; because
        # replication bandwidth is assumed sufficient, a copy may win twice.
        for e, k in winners.items():
            c, l = self.copies[k], self.links[e]
            assert c.branches[e[1]] == "pending" and l.credit > 0 and not l.busy
            c.branches[e[1]] = "inflight"
            l.busy = True
            l.credit -= 1
            l.in_flight += 1
            finish = self.t + c.packet.size // 16
            self.log("START", c.packet.name, e)
            self.event(finish, "tx_end", k, e)
            self.event(finish + 1, "arrive", c.packet, e)

    def check(self):
        for e, l in self.links.items():
            assert min(l.credit, l.in_flight, l.occupied, l.returning) >= 0, e
            assert l.credit + l.in_flight + l.occupied + l.returning == l.capacity, e
            assert 0 <= l.initial_held <= l.occupied, e
            assert l.occupied == l.initial_held + sum(c.ingress == e for c in self.copies.values()), e
            # Audit actual pending event ownership (teaching code, not a fast simulator).
            assert l.in_flight == sum(kind == "arrive" and args[1] == e
                                      for _, _, kind, args in self.events), e
            assert l.returning == sum(kind == "credit" and args[0] == e
                                      for _, _, kind, args in self.events), e
            assert int(l.busy) == sum(kind == "tx_end" and args[1] == e
                                      for _, _, kind, args in self.events), e
        for node, n in self.source_used.items():
            assert 0 <= n <= self.source_limit, node
            assert n == sum(c.ingress is None and c.node == node
                            for c in self.copies.values()), node

    def run(self):
        self.running = True
        while self.events:
            self.t = self.events[0][0]
            # Phase 1: commit *all* due events (stable calendar order).
            while self.events and self.events[0][0] == self.t:
                _, _, kind, args = heappop(self.events)
                self.commit(kind, args)
            # Phase 2: local handoffs then finite source admission.
            self.accept_local()
            self.admit_sources()
            # Phase 3: collect legal winners, then atomically commit starts.
            self.arbitrate_and_start()
            self.check()
        if self.copies or any(self.pending.values()):
            raise RuntimeError("calendar empty with unfinished copies/intents")
        # Run to full drain, not merely last data delivery; credits can be later.
        self.check()
        assert all(l.credit == l.capacity and not l.busy for l in self.links.values())
        return self


def residual(order="CD", slots=2, permit=0):
    """R03 residual-return experiment; order sets same-time arbitration tie."""
    f = Fabric([("R2", "R1"), ("R1", "R0")],
               slots={("R2", "R1"): slots},
               gates={("R1", "R0"): permit}, slot_bytes=32)
    paths = {"C": [("R2", "R1", "R0")], "D": [("R2", "R1")]}
    for rank, p in enumerate(order):
        f.release_at(0, Packet.paths(p, 32, paths[p], priority=rank))
    return f.run()


def multicast(permit=30, compute=3):
    paths = [("R0", "R1", "R2"), ("R0", "R1", "R2", "R6"),
             ("R0", "R1", "R2", "R3", "R7")]
    edges = sorted(set(e for p in paths for e in zip(p, p[1:])))
    f = Fabric(edges, gates={("R2", "R6"): permit})
    def consume(net, packet, node):
        key = (packet.name, node)
        net.consumer_start[key] = net.t
        net.log("COMPUTE_START", packet.name, node)
        net.after(compute, lambda n: n.log("COMPUTE_END", packet.name, node))
    f.release_at(0, Packet.paths("X", 80, paths, on_accept=consume))
    return f.run()


def reads(dependent=False, count_reads=2, compute=3, outstanding=2):
    """Full unicast request -> one target service slot -> response -> consumer.
    Request admission occupies an Outstanding entry; target local acceptance
    starts 1 ns service; a completed response waits for finite source admission.
    """
    path = ("R0", "R1", "R2", "R6")
    edges = list(zip(path, path[1:])) + list(zip(path[:0:-1], path[-2::-1]))
    f = Fabric(edges, source_slots=2, slot_bytes=32)
    state = {"outstanding": 0, "target_busy": False}
    def request(i):
        def admit(net, p):
            state["outstanding"] += 1
            assert state["outstanding"] <= outstanding
        def accept(net, p, node):
            state["target_busy"] = True
            net.log("SERVICE_START", p.name, node)
            def service_done(n):
                n.log("SERVICE_END", p.name, node)
                def response_admit(n, response):
                    state["target_busy"] = False
                    # Local acceptance was before source admission in this tick;
                    # any waiting request may claim the service slot next edge.
                    n.event(n.t + 1, "wake")
                def result(n, response, node):
                    state["outstanding"] -= 1
                    n.consumer_start[(response.name, node)] = n.t
                    if dependent and i+1 < count_reads:
                        if compute:
                            n.after(compute, lambda n: n.submit(request(i+1)))
                        else:
                            # Synchronous local handoff can release an intent;
                            # actual injection still goes through source admission.
                            n.submit(request(i+1))
                n.submit(Packet.paths(f"resp{i}", 32, [path[::-1]],
                                     on_admit=response_admit, on_accept=result))
            net.after(1, service_done)
        return Packet.paths(f"req{i}", 16, [path],
                            can_admit=lambda n, p: state["outstanding"] < outstanding,
                            on_admit=admit,
                            can_accept=lambda n,p,node: not state["target_busy"],
                            on_accept=accept)
    for i in range(1 if dependent else count_reads):
        f.release_at(i, request(i))
    result = f.run()
    assert state["outstanding"] == 0 and not state["target_busy"]
    return result


if __name__ == "__main__":
    for label, net in [
        ("R03 C first", residual("CD")), ("R03 D first", residual("DC")),
        ("one slot", residual("CD", 1)), ("one slot, R0 permit at 8", residual("CD", 1, 8)),
        ("multicast", multicast()), ("single read", reads(count_reads=1)),
        ("independent reads", reads()), ("dependent reads", reads(True, compute=0)),
    ]:
        print(label, net.delivered, "calendar finished:", net.t)
        for e in net.trace:
            print(" ", *e)
