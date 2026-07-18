"""Tests as claims about an availability number a counterparty will audit."""

from datetime import UTC, datetime, timedelta

import pytest

from gsm.availability import (
    Outage,
    OutageCategory,
    SlaConfig,
    gantry_availability,
    scheme_report,
)

MONTH_START = datetime(2026, 6, 1, tzinfo=UTC)
MONTH_END = datetime(2026, 7, 1, tzinfo=UTC)
MONTH_SECS = (MONTH_END - MONTH_START).total_seconds()


def outage(gid, day, hours, category=OutageCategory.FAULT):
    s = MONTH_START + timedelta(days=day)
    return Outage(gid, s, s + timedelta(hours=hours), category)


def avail(outages, gid="G1", cfg=None):
    return gantry_availability(gid, MONTH_START, MONTH_END, outages, cfg)


class TestInvariants:
    def test_an_outage_cannot_end_before_it_starts(self):
        with pytest.raises(ValueError, match="cannot end before"):
            Outage("G1", MONTH_END, MONTH_START, OutageCategory.FAULT)

    def test_naive_timestamps_are_rejected(self):
        with pytest.raises(ValueError, match="timezone-aware"):
            Outage("G1", datetime(2026, 6, 1), datetime(2026, 6, 2), OutageCategory.FAULT)

    def test_target_must_be_a_fraction(self):
        with pytest.raises(ValueError, match="fraction"):
            SlaConfig(target=1.5)

    def test_a_backwards_period_is_rejected(self):
        with pytest.raises(ValueError, match="after period start"):
            gantry_availability("G1", MONTH_END, MONTH_START, [])


class TestBasicAvailability:
    def test_no_outages_is_full_availability(self):
        a = avail([])
        assert a.availability == pytest.approx(1.0)
        assert a.meets_target

    def test_a_fault_reduces_availability(self):
        a = avail([outage("G1", 5, 10)])  # 10 hours down
        expected = 1 - (10 * 3600) / MONTH_SECS
        assert a.availability == pytest.approx(expected)

    def test_a_long_fault_breaches_the_target(self):
        # ~4 hours/month is the 99.5% budget; 10 hours blows it.
        a = avail([outage("G1", 5, 10)])
        assert not a.meets_target


class TestExclusions:
    def test_planned_maintenance_does_not_count(self):
        # THE headline exclusion. A planned window doesn't erode availability.
        a = avail([outage("G1", 5, 10, OutageCategory.PLANNED_MAINTENANCE)])
        assert a.availability == pytest.approx(1.0)
        assert a.chargeable_downtime == timedelta(0)

    def test_external_outages_do_not_count(self):
        a = avail([outage("G1", 5, 10, OutageCategory.EXTERNAL)])
        assert a.availability == pytest.approx(1.0)

    def test_the_naive_number_counts_everything(self):
        # The gap between naive and contractual is the money at stake.
        a = avail([outage("G1", 5, 10, OutageCategory.PLANNED_MAINTENANCE)])
        assert a.availability == pytest.approx(1.0)
        assert a.naive_availability < 1.0

    def test_exclusions_can_be_turned_off_by_contract(self):
        # Some contracts DO count planned time. The config honours that.
        cfg = SlaConfig(exclude_planned=False)
        a = avail([outage("G1", 5, 10, OutageCategory.PLANNED_MAINTENANCE)], cfg=cfg)
        assert a.availability < 1.0

    def test_a_fault_still_counts_even_if_only_planned_is_excluded(self):
        a = avail([outage("G1", 5, 5, OutageCategory.FAULT)])
        assert a.chargeable_downtime == timedelta(hours=5)


class TestMerging:
    def test_overlapping_faults_are_not_double_counted(self):
        # Two overlapping fault reports for one gantry are one outage.
        s = MONTH_START + timedelta(days=5)
        o1 = Outage("G1", s, s + timedelta(hours=6), OutageCategory.FAULT)
        o2 = Outage("G1", s + timedelta(hours=3), s + timedelta(hours=9), OutageCategory.FAULT)
        a = avail([o1, o2])
        # merged span is 9 hours, not 6+6=12
        assert a.chargeable_downtime == timedelta(hours=9)

    def test_adjacent_non_overlapping_faults_both_count(self):
        a = avail([outage("G1", 5, 4), outage("G1", 10, 4)])
        assert a.chargeable_downtime == timedelta(hours=8)

    def test_outages_are_clipped_to_the_period(self):
        # An outage starting before the period only counts its in-period part.
        o = Outage("G1", MONTH_START - timedelta(hours=5),
                   MONTH_START + timedelta(hours=5), OutageCategory.FAULT)
        a = avail([o])
        assert a.chargeable_downtime == timedelta(hours=5)


class TestSchemeReport:
    def test_breaches_are_surfaced_not_averaged_away(self):
        # One gantry at 91%, forty-nine perfect. The average passes; the breach
        # must still be visible.
        outages = [outage("G-BAD", 1, 100, OutageCategory.FAULT)]
        ids = ["G-BAD"] + [f"G{i}" for i in range(49)]
        rep = scheme_report(ids, MONTH_START, MONTH_END, outages)
        assert not rep.all_meet_target
        assert len(rep.breaches) == 1
        assert rep.breaches[0].gantry_id == "G-BAD"

    def test_the_worst_gantry_is_identified(self):
        outages = [outage("G-BAD", 1, 50), outage("G-OK", 1, 2)]
        rep = scheme_report(["G-BAD", "G-OK"], MONTH_START, MONTH_END, outages)
        assert rep.worst.gantry_id == "G-BAD"

    def test_a_clean_scheme_meets_target(self):
        rep = scheme_report(["G1", "G2"], MONTH_START, MONTH_END, [])
        assert rep.all_meet_target
        assert rep.average_availability == pytest.approx(1.0)
