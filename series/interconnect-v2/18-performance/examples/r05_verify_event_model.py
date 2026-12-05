"""Independent verification of the R04 teaching model (not a protocol proof).

The checker reads *only* the public trace and an independently specified
workload/initial resource contract. A small integer-tick reference handles the
two-packet residual-return experiment without a future-event calendar.
It compares the whole timestamped event multiset, not only completion times.
Place this file beside r04_event_model.py and run with Python 3.
"""
from collections import Counter, defaultdict
from dataclasses import dataclass

import r04_event_model as dut


class TraceError(Exception):
    pass


def require(ok, message):
    if not ok:
        raise TraceError(message)


@dataclass(frozen=True)
class Spec:
    size: int
    paths: tuple

    @property
    def root(self):
        return self.paths[0][0]

    @property
    def destinations(self):
        return {path[-1] for path in self.paths}

    @property
    def edges(self):
        return {e for path in self.paths for e in zip(path, path[1:])}

    @property
    def ingress(self):
        return {v: (u, v) for u, v in self.edges}


def verify_trace(trace, specs, slots=None, gates=None, source_limit=2,
                 computes=None, services=None, outstanding=None,
                 expected_release=None, slot_bytes=None):
    """Verify complete, fully drained traces of the R04 packet-level contract.

    specs maps packet IDs to independently supplied Spec(size, paths).
    gates maps edge -> visible initial credit time (all its slots initially
    occupied when positive). services maps req ID -> (response ID, service ns).
    computes maps (packet ID, destination) -> local compute duration.
    This checks identities, resources and timing, not arbitrary arbitration
    optimality, payload bits, or progress for schedules not exercised here.
    """
    slots, gates = slots or {}, gates or {}
    computes, services = computes or {}, services or {}
    all_edges = set().union(*(s.edges for s in specs.values()))
    caps = {e: slots.get(e, 2) for e in all_edges}
    require(not (set(slots)-all_edges or set(gates)-all_edges), "unknown edge in resource contract")
    require(all(type(n) is int and n > 0 for n in caps.values()), "invalid slot capacity")
    require(all(type(t) is int and t >= 0 for t in gates.values()), "invalid initial gate")
    require(source_limit > 0, "invalid source capacity")
    entries = defaultdict(list)
    prev = -1
    for t, kind, p, res in trace:
        require(type(t) is int and t >= 0 and t >= prev, "unordered/invalid time")
        prev = t
        entries[kind, p, res].append(t)

    wanted = set()

    def event(kind, p, res):
        key = kind, p, res
        wanted.add(key)
        require(len(entries.get(key, ())) == 1, f"missing/duplicate event {key}")
        return entries[key][0]

    def accept_time(p, node):
        return event("LOCAL_ACCEPT", p, node)

    # First verify that each intended tree branch is conveyed exactly once,
    # then derive timing constraints from independent packet sizes and paths.
    for p, spec in specs.items():
        require(type(spec.size) is int and spec.size > 0 and spec.size % 16 == 0, "invalid spec size")
        require(slot_bytes is None or spec.size <= slot_bytes, f"packet exceeds slot bytes {p}")
        release = event("RELEASE", p, spec.root)
        admit = event("ADMIT", p, spec.root)
        require(admit >= release, f"admission before release {p}")
        if expected_release and p in expected_release:
            require(release == expected_release[p], f"wrong release time {p}")
        for e in sorted(spec.edges):
            t = event("START", p, e)
            end = event("TX_END", p, e)
            arrive = event("ARRIVE", p, e)
            u = e[0]
            ready = admit if u == spec.root else event("ARRIVE", p, spec.ingress[u])+1
            require(t >= ready, f"start before upstream copy ready {p} {e}")
            require(end == t + spec.size//16, f"wrong serialization time {p} {e}")
            require(arrive == end+1, f"wrong propagation time {p} {e}")
        for node in spec.destinations:
            ready = admit+1 if node == spec.root else event("ARRIVE", p, spec.ingress[node])
            require(accept_time(p, node) >= ready, f"accept before data available {p} {node}")
        # Retire local/source or receiver copy only after ALL of its own
        # obligations: local accept (if any) and last bit of each outgoing copy.
        for node in {spec.root} | set(spec.ingress):
            ends = [event("TX_END", p, e) for e in spec.edges if e[0] == node]
            if node in spec.destinations:
                ends.append(accept_time(p, node))
            require(bool(ends), f"copy has no obligations {p} {node}")
            if node == spec.root:
                free = event("SOURCE_FREE", p, node)
            else:
                inc = spec.ingress[node]
                free = event("SLOT_FREE", p, inc)
                require(event("CREDIT", p, inc) == free+1, f"wrong credit delay {p} {inc}")
            require(free == max(ends), f"wrong slot lifetime {p} {node}")
    for e in all_edges:
        gate = gates.get(e, 0)
        if gate:
            for kind, t in (("INITIAL_RELEASE", gate-1), ("CREDIT", gate)):
                key = kind, "<initial>", e
                wanted.add(key)
                require(entries.get(key) == [t]*caps[e], f"wrong initial feedback {key}")
    for (p, node), delay in computes.items():
        t = accept_time(p, node)
        require(event("COMPUTE_START", p, node) == t, "consumer started before/after contract")
        require(event("COMPUTE_END", p, node) == t+delay, "wrong compute duration")
    for request, (response, duration) in services.items():
        r, s = specs[request], specs[response]
        require(r.destinations == {s.root} and s.destinations == {r.root},
                f"request/response endpoints mismatch {request}")
        start = event("SERVICE_START", request, s.root)
        end = event("SERVICE_END", request, s.root)
        require(start == accept_time(request, s.root) and end == start+duration,
                f"wrong service timing {request}")
        require(event("RELEASE", response, s.root) == end, f"response released before service {request}")
    require(set(entries) == wanted, f"unknown/unexpected events: {set(entries)-wanted}")

    # Now replay the observed execution, tracking identities as well as counts.
    # U: usable credit, F: reserved but not fully arrived, Q: arrived/held,
    # K: freed, waiting for feedback. Initial external occupancy starts in Q.
    counters = {e: [0, 0, cap, 0] if gates.get(e, 0) else [cap, 0, 0, 0]
                for e, cap in caps.items()}
    ownership = {}           # (packet, edge) -> 'F','Q','K','returned'
    busy = {}                # actual serializer owner
    residents = set()       # (packet,node) copies still alive
    source_count = Counter()
    admitted, released, started, ended, accepted = set(), set(), set(), set(), set()
    target_owner = {}        # service slot held until response source admission
    live_requests = set()
    service_finished, computing = set(), set()
    response_to_request = {response: request for request,(response,_) in services.items()}

    def move(e, old, new):
        a = counters[e]
        require(a[old] > 0, f"resource underflow on {e}")
        a[old] -= 1
        a[new] += 1
        require(min(a) >= 0 and sum(a) == caps[e], f"slot conservation on {e}")

    def check_retire(p, node):
        require((p, node) in residents, f"unowned copy released: {p} {node}")
        spec = specs[p]
        require(all((p, e) in ended for e in spec.edges if e[0] == node),
                f"released before branch last bit: {p} {node}")
        require(node not in spec.destinations or (p, node) in accepted,
                f"released before local acceptance: {p} {node}")
        residents.remove((p, node))

    last_t, phase = -1, 0
    for t, kind, p, res in trace:
        if t != last_t:
            last_t, phase = t, 0
        # Due events precede local handoffs and source admissions; no send may
        # be followed by a phase-1/2 event in the same tick. Release intents
        # may occur during a local accept callback (dependent read).
        if kind in {"TX_END", "ARRIVE", "CREDIT", "INITIAL_RELEASE", "SERVICE_END", "COMPUTE_END"}:
            require(phase == 0, f"due event after dispatch/handoff at {t}")
        elif kind in {"LOCAL_ACCEPT", "SERVICE_START", "COMPUTE_START"}:
            require(phase <= 1, f"local handoff after admission/dispatch at {t}")
            phase = 1
        elif kind == "ADMIT":
            require(phase <= 2, f"admission after dispatch at {t}")
            phase = 2
        elif kind == "START":
            phase = 3
        else:
            require(phase < 3, f"state change after dispatch at {t}")
        if p == "<initial>":
            require(kind in {"INITIAL_RELEASE", "CREDIT"}, "invalid initial event")
            move(res, 2 if kind == "INITIAL_RELEASE" else 3,
                 3 if kind == "INITIAL_RELEASE" else 0)
        elif kind == "RELEASE":
            if p in response_to_request:
                require(response_to_request[p] in service_finished, f"response before service end {p}")
            released.add(p)
        elif kind == "ADMIT":
            require(p in released and p not in admitted, f"unreleased/repeated admission {p}")
            admitted.add(p)
            source_count[res] += 1
            require(source_count[res] <= source_limit, f"source capacity {res}")
            residents.add((p,res))
            if p in services:
                live_requests.add(p)
                if outstanding is not None:
                    require(len(live_requests) <= outstanding, "outstanding limit exceeded")
            if p in response_to_request:
                req = response_to_request[p]
                require(target_owner.get(res) == req, f"wrong service slot released {req}")
                del target_owner[res]
        elif kind == "START":
            e = res
            require((p,e[0]) in residents, f"send without held copy {p} {e}")
            require(e not in busy and (p,e) not in started, f"serializer/branch conflict {p} {e}")
            move(e, 0, 1)
            busy[e] = p
            started.add((p,e))
            ownership[p,e] = "F"
        elif kind == "TX_END":
            require(busy.get(res) == p, f"wrong serializer owner {p} {res}")
            del busy[res]
            ended.add((p,res))
        elif kind == "ARRIVE":
            require(ownership.get((p,res)) == "F" and (p,res) in ended,
                    f"arrival without reserved/serialized packet {p} {res}")
            move(res, 1, 2)
            ownership[p,res] = "Q"
            residents.add((p,res[1]))
        elif kind == "LOCAL_ACCEPT":
            require((p,res) in residents and (p,res) not in accepted,
                    f"accept without live copy {p} {res}")
            accepted.add((p,res))
            if p in response_to_request:
                req = response_to_request[p]
                require(req in live_requests, f"unmatched response {p}")
                live_requests.remove(req)
        elif kind == "SOURCE_FREE":
            check_retire(p,res)
            source_count[res] -= 1
            require(source_count[res] >= 0, f"source count underflow {res}")
        elif kind == "SLOT_FREE":
            require(ownership.get((p,res)) == "Q", f"release without resident packet {p} {res}")
            check_retire(p,res[1])
            move(res, 2, 3)
            ownership[p,res] = "K"
        elif kind == "CREDIT":
            require(ownership.get((p,res)) == "K", f"unmatched credit {p} {res}")
            move(res, 3, 0)
            ownership[p,res] = "returned"
        elif kind == "SERVICE_START":
            require((p,res) in accepted and res not in target_owner, f"service slot conflict {p}")
            target_owner[res] = p
        elif kind == "SERVICE_END":
            require(target_owner.get(res) == p, f"service ended without slot {p}")
            service_finished.add(p)
        elif kind == "COMPUTE_START":
            require((p,res) in accepted, f"compute before local acceptance {p} {res}")
            computing.add((p,res))
        elif kind == "COMPUTE_END":
            require((p,res) in computing, f"unmatched compute end {p} {res}")
            computing.remove((p,res))
    require(not (busy or residents or live_requests or target_owner or computing), "not drained")
    require(all(n == 0 for n in source_count.values()), "source not drained")
    require(all(a == [caps[e],0,0,0] for e,a in counters.items()), "credit not drained")
    require(all(state == "returned" for state in ownership.values()), "unreturned reservation")
    return {key: tuple(value) for key,value in entries.items()}


S, A = ("R2","R1"), ("R1","R0")
RESIDUAL = {"C": Spec(32, (("R2","R1","R0"),)),
            "D": Spec(32, (("R2","R1"),))}
MULTICAST = {"X": Spec(80, (("R0","R1","R2"), ("R0","R1","R2","R6"),
                            ("R0","R1","R2","R3","R7")))}


def residual_tick_reference(order, capacity, permit):
    """Independent two-packet reference, advancing one integer tick at a time.

    Each serializer holds (packet, remaining ticks); one propagation register
    and a one-tick credit return register per edge. No event queue or DUT state.
    """
    trace = []
    available = {S: capacity, A: 0 if permit else 2}
    serializers = {S: None, A: None}
    wire = {S: None, A: None}
    feedback = {S: [], A: []}
    waiting = list(order)
    c_in_r1 = False
    complete = set()

    def log(t, kind, p, res):
        trace.append((t,kind,p,res))

    for t in range(100):        # bounded only for these small reference cases
        # Commit propagation and credits from prior tick registers.
        arrivals, returned = wire, feedback
        wire = {S: None, A: None}
        feedback = {S: [], A: []}
        for e in (S,A):
            for p in returned[e]:
                available[e] += 1
                log(t,"CREDIT",p,e)
            if arrivals[e] is not None:
                log(t,"ARRIVE",arrivals[e],e)
            if serializers[e] is not None:
                p, remaining = serializers[e]
                remaining -= 1
                serializers[e] = (p, remaining) if remaining else None
                if not remaining:
                    wire[e] = p
                    log(t,"TX_END",p,e)
                    if e == S:
                        log(t,"SOURCE_FREE",p,"R2")
                    else:
                        log(t,"SLOT_FREE",p,S)
                        feedback[S].append(p)
        if permit and t == permit-1:
            for _ in range(2):
                log(t,"INITIAL_RELEASE","<initial>",A)
                feedback[A].append("<initial>")
        if t == 0:
            for p in order:
                log(t,"RELEASE",p,"R2")
            for p in order:
                log(t,"ADMIT",p,"R2")
        # One waiting copy becomes eligible for onward forwarding on the tick
        # AFTER arrival. Use previous resident flag for this tick's selection.
        forward_c = c_in_r1
        if arrivals[S] == "C":
            c_in_r1 = True
        if arrivals[S] == "D":
            log(t,"LOCAL_ACCEPT","D","R1")
            log(t,"SLOT_FREE","D",S)
            feedback[S].append("D")
            complete.add("D")
        if arrivals[A] == "C":
            log(t,"LOCAL_ACCEPT","C","R0")
            log(t,"SLOT_FREE","C",A)
            feedback[A].append("C")
            complete.add("C")
        if serializers[S] is None and available[S] and waiting:
            p = waiting.pop(0)
            available[S] -= 1
            serializers[S] = (p,2)
            log(t,"START",p,S)
        if serializers[A] is None and available[A] and forward_c:
            c_in_r1 = False
            available[A] -= 1
            serializers[A] = ("C",2)
            log(t,"START","C",A)
        if complete == {"C","D"} and not any(feedback.values()) and not any(wire.values()):
            return trace
    raise TraceError("reference exceeded 100 ticks")


def verify_reads(count_reads=2, dependent=False, compute=3, outstanding=2):
    path = ("R0","R1","R2","R6")
    specs = {}
    services = {}
    for i in range(count_reads):
        req,resp = f"req{i}",f"resp{i}"
        specs[req] = Spec(16,(path,))
        specs[resp] = Spec(32,(path[::-1],))
        services[req] = (resp,1)
    trace = dut.reads(dependent, count_reads, compute, outstanding).trace
    report = verify_trace(trace,specs,services=services,outstanding=outstanding,slot_bytes=32)
    for i in range(count_reads):
        expected = report["LOCAL_ACCEPT", f"resp{i-1}", "R0"][0]+compute if dependent and i else i
        require(report["RELEASE", f"req{i}", "R0"] == (expected,), "incorrect causal release")
    return report


def _bad_trace(trace, selected, replacement):
    copy = list(trace)
    index = next(i for i,row in enumerate(copy) if selected(row))
    if replacement is None:
        copy.pop(index)
    else:
        copy[index] = replacement(copy[index])
    return sorted(copy, key=lambda r:r[0])


def one_link_burst(capacity=1, count=8):
    """Finite released intents, same teaching link; verify their complete trace."""
    edge = ("R2", "R1")
    specs = {f"P{i}": Spec(32, (edge,)) for i in range(count)}
    net = dut.Fabric([edge], slots={edge: capacity}, slot_bytes=32)
    for i, name in enumerate(specs):
        net.release_at(0, dut.Packet.paths(name, 32, [edge], priority=i))
    net.run()
    report = verify_trace(net.trace, specs, slots={edge: capacity},
                          expected_release={p: 0 for p in specs}, slot_bytes=32)
    interval = 4 if capacity == 1 else 2
    starts = [report["START", p, edge][0] for p in specs]
    require(starts == list(range(0, interval*count, interval)), "unexpected burst starts")
    require(net.t == starts[-1]+4, "unexpected burst drain")
    return net


def consumer_pause():
    """P retains the one receiver slot until an explicit consumer wake."""
    edge = ("R2", "R1")
    net = dut.Fabric([edge], slots={edge: 1}, slot_bytes=32)
    specs = {name: Spec(32, (edge,)) for name in ("P","Q")}
    net.release_at(0, dut.Packet.paths("P", 32, [edge], priority=0,
                                      can_accept=lambda n,p,node: n.t >= 8))
    net.release_at(0, dut.Packet.paths("Q", 32, [edge], priority=1))
    net.event(8, "wake")   # external consumer becomes ready, not a guessed completion
    net.run()
    report = verify_trace(net.trace, specs, slots={edge:1},
                          expected_release={"P":0,"Q":0}, slot_bytes=32)
    require(report["ARRIVE","P",edge] == (3,), "unexpected P arrival")
    require(report["LOCAL_ACCEPT","P","R1"] == (8,), "unexpected consumer timing")
    require(report["CREDIT","P",edge] == (9,) and report["START","Q",edge] == (9,),
            "Q did not wait for the real feedback")
    require(net.delivered["Q","R1"] == 12 and net.t == 13, "unexpected drain")
    return net


def blocked_ring(capacity=1):
    """Two-hop routes around a real 2x2 sub-Mesh; closed wait with one slot."""
    ring = ("R0", "R1", "R5", "R4")
    edges = [(ring[i], ring[(i+1)%4]) for i in range(4)]
    net = dut.Fabric(edges, slots={e: capacity for e in edges}, slot_bytes=16)
    specs = {}
    for i in range(4):
        name = f"P{i}"
        path = tuple(ring[(i+j)%4] for j in range(3))
        specs[name] = Spec(16, (path,))
        net.release_at(0, dut.Packet.paths(name, 16, [path]))
    if capacity == 1:
        try:
            net.run()
        except RuntimeError as err:
            require("unfinished" in str(err), "unexpected runtime error")
        else:
            raise TraceError("closed ring unexpectedly completed")
        require(net.t == 3 and len(net.copies) == 4 and not net.events,
                "unexpected blocked ring state")
        require(not net.delivered, "unexpected delivery in blocked ring")
        # Inspect the DUT here solely as a diagnostic snapshot; the fixed
        # paths and all four first-hop arrivals establish the waiting cycle.
        require(all((l.credit,l.in_flight,l.occupied,l.returning,l.busy)==(0,0,1,0,False)
                    for l in net.links.values()), "unexpected occupied slots")
    else:
        net.run()
        verify_trace(net.trace, specs, slots={e: capacity for e in edges},
                     expected_release={p: 0 for p in specs}, slot_bytes=16)
    return net


def demonstrate():
    cases = 0
    for order in ("CD","DC"):
        for capacity in (1,2):
            for permit in range(13):
                observed = dut.residual(order,capacity,permit).trace
                verify_trace(observed,RESIDUAL,{S:capacity},{A:permit},expected_release={"C":0,"D":0},slot_bytes=32)
                expected = residual_tick_reference(order,capacity,permit)
                delta = Counter(observed) - Counter(expected)
                missing = Counter(expected) - Counter(observed)
                require(not delta and not missing, f"tick reference mismatch {order,capacity,permit}: {delta}, {missing}")
                cases += 1
    print(f"PASS: {cases} residual cases; complete timestamped trace matched")
    m = dut.multicast().trace
    verify_trace(m,MULTICAST,gates={("R2","R6"):30},
                 computes={("X",v):3 for v in ("R2","R7","R6")},expected_release={"X":0},slot_bytes=80)
    for n,dep,c,ot in ((1,False,3,2),(2,False,3,2),(2,True,0,2),(2,True,3,1)):
        verify_reads(n,dep,c,ot)
    print("PASS: multicast branches/consumers, request-response/service and closed-loop admission")
    residual = dut.residual("CD",1,8).trace
    last_credit = next(r for r in reversed(residual) if r[1]=="CREDIT")
    faults = [
        ("duplicate final credit", residual+[last_credit], RESIDUAL, {S:1},{A:8},None),
        ("early credit", _bad_trace(residual, lambda r:r==last_credit,
                                     lambda r:(r[0]-1,*r[1:])),RESIDUAL,{S:1},{A:8},None),
        ("early arrival", _bad_trace(residual, lambda r:r[1:]==("ARRIVE","D",S),
                                      lambda r:(r[0]-1,*r[1:])),RESIDUAL,{S:1},{A:8},None),
        ("missing multicast local acceptance", _bad_trace(m, lambda r:r[1:]==("LOCAL_ACCEPT","X","R2"),None),
         MULTICAST,None,{("R2","R6"):30},{("X",v):3 for v in ("R2","R7","R6")}),
    ]
    for label,bad,specs,slots,gates,computes in faults:
        try:
            verify_trace(bad,specs,slots,gates,computes=computes)
        except TraceError as err:
            print(f"REJECTED {label}: {err}")
        else:
            raise TraceError(f"fault escaped: {label}")
    one_link_burst(1)
    one_link_burst(2)
    consumer_pause()
    blocked_ring(1)
    blocked_ring(2)
    print("PASS: finite bursts, consumer recovery and one-slot closed ring / two-slot drain")
    print("All validation examples passed. No claim of arbitrary protocol correctness.")


if __name__ == "__main__":
    demonstrate()
