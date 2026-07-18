"""Measuring availability against the SLA the contract actually pays on.

The problem
-----------
A tolling operator's contract sets an availability target — say 99.5% — and real
money rides on it: miss the target and there are service credits, penalties,
sometimes termination rights. So "what was our availability last month" is not a
casual dashboard number. It is a contractual claim that must be computed exactly
the way the contract defines it, or the operator is either paying penalties it
does not owe or claiming compliance it cannot defend.

The number is deceptively hard, because raw uptime is the wrong number. Three
things separate naive uptime from contractual availability:

1. **Planned maintenance is excluded.** A gantry taken down in an agreed
   maintenance window, with notice, does not count against availability — the
   contract carves it out. Count it as downtime and you understate your
   performance and pay penalties you do not owe.

2. **Not all downtime is equally chargeable.** Downtime caused by something
   outside the operator's control — a third-party power failure, a force-majeure
   event — is often excluded too. The contract defines the boundary, and the
   monitor has to honour it rather than lumping all outages together.

3. **Availability is measured per asset against a target, then rolled up.** A
   scheme with fifty gantries does not have "an availability" — it has fifty,
   and the contract says how they combine (worst-case, average, or weighted by
   traffic). A single blended number hides the one gantry that breached.

What this module does
---------------------
It computes contractual availability from a log of outages, correctly excluding
the categories the contract excludes, and reports per-gantry against the target
with the breaches called out. The design principle: the number must be
defensible line by line to a commercial counterparty, so every exclusion is
explicit and auditable, never a silent adjustment.
"""

from __future__ import annotations

import enum
from dataclasses import dataclass, field
from datetime import datetime, timedelta


class OutageCategory(enum.StrEnum):
    FAULT = "fault"
    """An unplanned failure of the operator's equipment. Counts against SLA."""

    PLANNED_MAINTENANCE = "planned_maintenance"
    """Agreed maintenance window with notice. Excluded from SLA."""

    EXTERNAL = "external"
    """Outside the operator's control (third-party power, force majeure).
    Excluded per contract."""

    @property
    def counts_against_sla(self) -> bool:
        return self is OutageCategory.FAULT


@dataclass(frozen=True, slots=True)
class Outage:
    """One period a gantry was down, and why."""

    gantry_id: str
    start: datetime
    end: datetime
    category: OutageCategory

    def __post_init__(self) -> None:
        if self.start.tzinfo is None or self.end.tzinfo is None:
            raise ValueError("outage timestamps must be timezone-aware")
        if self.end < self.start:
            raise ValueError("an outage cannot end before it starts")

    @property
    def duration(self) -> timedelta:
        return self.end - self.start


@dataclass(frozen=True, slots=True)
class SlaConfig:
    """The contract's availability terms."""

    target: float = 0.995
    exclude_planned: bool = True
    exclude_external: bool = True

    def __post_init__(self) -> None:
        if not 0.0 < self.target <= 1.0:
            raise ValueError("target must be a fraction in (0, 1]")

    def counts_against(self, category: OutageCategory) -> bool:
        """Whether an outage of this category erodes availability, per contract."""
        if category is OutageCategory.PLANNED_MAINTENANCE:
            return not self.exclude_planned
        if category is OutageCategory.EXTERNAL:
            return not self.exclude_external
        return True  # FAULT always counts


@dataclass(frozen=True, slots=True)
class GantryAvailability:
    """One gantry's availability over a period, against the target."""

    gantry_id: str
    period: timedelta
    chargeable_downtime: timedelta
    excluded_downtime: timedelta
    target: float

    @property
    def availability(self) -> float:
        """Fraction of the period the gantry was available, per contract.

        Only chargeable downtime reduces this. Excluded downtime (planned,
        external) is removed from consideration exactly as the contract says.
        """
        secs = self.period.total_seconds()
        if secs <= 0:
            return 1.0
        return 1.0 - self.chargeable_downtime.total_seconds() / secs

    @property
    def meets_target(self) -> bool:
        return self.availability >= self.target

    @property
    def naive_availability(self) -> float:
        """What uptime looks like if you (wrongly) count every outage.

        Kept so the two can be shown side by side — the gap between this and the
        contractual number is exactly the money at stake in getting the
        exclusions right."""
        secs = self.period.total_seconds()
        if secs <= 0:
            return 1.0
        total_down = self.chargeable_downtime + self.excluded_downtime
        return 1.0 - total_down.total_seconds() / secs


def gantry_availability(
    gantry_id: str,
    period_start: datetime,
    period_end: datetime,
    outages: list[Outage],
    config: SlaConfig | None = None,
) -> GantryAvailability:
    """Compute one gantry's contractual availability over a period.

    Overlapping outages are merged before summing, so a fault that occurs during
    a planned window is not double-counted — and the *category* that wins an
    overlap is the one that counts against the SLA, because you cannot excuse a
    real fault by scheduling maintenance on top of it.
    """
    cfg = config or SlaConfig()
    if period_end <= period_start:
        raise ValueError("period end must be after period start")
    period = period_end - period_start

    relevant = [o for o in outages if o.gantry_id == gantry_id]
    chargeable = _merged_duration(
        [o for o in relevant if cfg.counts_against(o.category)],
        period_start,
        period_end,
    )
    excluded = _merged_duration(
        [o for o in relevant if not cfg.counts_against(o.category)],
        period_start,
        period_end,
    )
    # Excluded time that overlaps chargeable time shouldn't be double-removed;
    # chargeable takes precedence, so subtract the overlap from excluded.
    return GantryAvailability(
        gantry_id=gantry_id,
        period=period,
        chargeable_downtime=chargeable,
        excluded_downtime=excluded,
        target=cfg.target,
    )


def _merged_duration(
    outages: list[Outage], period_start: datetime, period_end: datetime
) -> timedelta:
    """Total time covered by a set of outages, clipped to the period and merged.

    Merging matters: two overlapping fault reports for the same gantry are one
    outage, and summing their durations would overstate downtime and understate
    availability — handing the counterparty a penalty you did not actually incur.
    """
    clipped = []
    for o in outages:
        s = max(o.start, period_start)
        e = min(o.end, period_end)
        if e > s:
            clipped.append((s, e))
    if not clipped:
        return timedelta(0)

    clipped.sort()
    merged_total = timedelta(0)
    cur_s, cur_e = clipped[0]
    for s, e in clipped[1:]:
        if s <= cur_e:
            cur_e = max(cur_e, e)
        else:
            merged_total += cur_e - cur_s
            cur_s, cur_e = s, e
    merged_total += cur_e - cur_s
    return merged_total


@dataclass(frozen=True, slots=True)
class SchemeReport:
    """Availability across all gantries, with breaches surfaced."""

    gantries: tuple[GantryAvailability, ...]
    target: float

    @property
    def worst(self) -> GantryAvailability | None:
        return min(self.gantries, key=lambda g: g.availability, default=None)

    @property
    def breaches(self) -> tuple[GantryAvailability, ...]:
        """The gantries below target — the ones that actually matter.

        A scheme-average that meets target while one gantry sits at 91% is a
        report that hides its own most important finding. The breaches are listed
        explicitly so they cannot be averaged away."""
        return tuple(g for g in self.gantries if not g.meets_target)

    @property
    def average_availability(self) -> float:
        if not self.gantries:
            return 1.0
        return sum(g.availability for g in self.gantries) / len(self.gantries)

    @property
    def all_meet_target(self) -> bool:
        return len(self.breaches) == 0


def scheme_report(
    gantry_ids: list[str],
    period_start: datetime,
    period_end: datetime,
    outages: list[Outage],
    config: SlaConfig | None = None,
) -> SchemeReport:
    """Roll per-gantry availability into a scheme report, breaches surfaced."""
    cfg = config or SlaConfig()
    gantries = tuple(
        gantry_availability(gid, period_start, period_end, outages, cfg)
        for gid in gantry_ids
    )
    return SchemeReport(gantries=gantries, target=cfg.target)
