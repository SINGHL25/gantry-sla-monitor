# Gantry SLA Monitor

**"What was our availability last month" is a contractual claim with penalties riding on it — and raw uptime is the wrong number. Count the planned maintenance as downtime and you pay penalties you don't owe.**

▶ **[Open the interactive demo](demo/index.html)** — a live fleet dashboard; toggle the contract's exclusions and watch the compliance number, and which gantries breach, move with the definition. Self-contained HTML.

![Python](https://img.shields.io/badge/python-3.12-3776AB)
![Demo](https://img.shields.io/badge/demo-runs%20in%20browser-4B90C4)
![Tests](https://img.shields.io/badge/tests-18%20passing-2da44e)
![Dependencies](https://img.shields.io/badge/dependencies-none-6e7781)

---

## The 30-second version

| | |
|---|---|
| **Problem** | An availability target (99.5%) has real money on it — service credits, penalties, termination rights. Computing it wrong means paying penalties you don't owe or claiming compliance you can't defend. Raw uptime is the wrong number. |
| **Solution** | Compute *contractual* availability: exclude planned maintenance and external outages exactly as the contract defines, merge overlapping outages so nothing's double-counted, and report per-gantry against target. |
| **Result** | A number defensible line by line to a commercial counterparty — every exclusion explicit and auditable, never a silent adjustment. Breaches are surfaced, not averaged away. 18 tests. |
| **Stack** | Python 3.12 · interactive JS dashboard demo · pytest · GitHub Actions |

---

## Three things separate uptime from availability

```mermaid
flowchart LR
    O["Outage log"] --> F{"Category?"}
    F -->|fault| CH["Chargeable<br/><i>erodes SLA</i>"]
    F -->|planned| EX["Excluded"]
    F -->|external| EX
    CH --> M["Merge overlaps<br/><i>no double-count</i>"]
    M --> A["Availability<br/>vs target"]
    A --> R["Per-gantry report<br/><i>breaches surfaced</i>"]

    style CH fill:#2a1512,stroke:#C8503E,color:#E5EAEF
    style EX fill:#132430,stroke:#4B90C4,color:#E5EAEF
    style R fill:#14261a,stroke:#43B36B,color:#E5EAEF
```

**Planned maintenance is carved out.** An agreed window with notice doesn't erode availability — count it and you understate performance:

```python
a = gantry_availability("G1", start, end, [planned_8h_outage])
a.availability        # 1.0 — excluded
a.naive_availability  # < 1.0 — what you'd wrongly report
```

The gap between `availability` and `naive_availability` is exactly the money at stake in getting the exclusions right.

**Overlapping faults are merged.** Two overlapping fault reports are one outage — summing their durations hands the counterparty a penalty you didn't incur:

```python
# two 6h faults overlapping by 3h → 9h chargeable, not 12h
a.chargeable_downtime == timedelta(hours=9)
```

**The category that wins an overlap counts against you.** You can't excuse a real fault by scheduling maintenance on top of it.

---

## Breaches are surfaced, not averaged away

A scheme with fifty gantries doesn't have "an availability" — it has fifty. One gantry at 91% while the average passes is a report hiding its own most important finding:

```python
report = scheme_report(ids, start, end, outages)
report.all_meet_target   # False
report.breaches          # (G-BAD at 91%,) — listed explicitly
report.worst             # the one to fix first
```

---

## Decisions worth defending

**Exclusions are config, not code.** Some contracts *do* count planned time — `SlaConfig(exclude_planned=False)` honours it. The definition belongs to the contract, not the tool.

**Outages are clipped to the period.** A fault spanning the month boundary only counts its in-period part — availability is a per-period claim.

**Timestamps must be timezone-aware.** A monthly availability figure computed across an ambiguous clock is a contractual number you can't defend.

---

## Run it

```bash
pip install -e '.[dev]'
pytest                    # 18 passed
open demo/index.html      # toggle exclusions, watch compliance move
```

## Sources

Original work. SLA availability accounting and maintenance-window exclusions are general service-contract engineering. No real contract terms, outage data, or scheme identifiers are used. See [docs/SOURCE-POLICY.md](docs/SOURCE-POLICY.md).

## Licence

MIT
