"""Unit tests for grid charge start time planning based on max current."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
import unittest
from zoneinfo import ZoneInfo

from custom_components.solar_battery_manager.engine import (
    BatteryConfig,
    DaytimeLoadSample,
    TariffScheduleConfig,
    calculate_target_soc,
    evaluate_schedule,
    next_scheduled_refresh_at,
    plan_charge_window,
)


def _history(kwh: float = 4.0) -> list[DaytimeLoadSample]:
    start = date(2026, 11, 1)
    return [DaytimeLoadSample(start + timedelta(days=i), kwh) for i in range(5)]


class TestChargePlan(unittest.TestCase):
    """Test cases for plan_charge_window."""

    def test_calculates_start_time_from_max_current(self) -> None:
        tz = ZoneInfo("Europe/Madrid")
        schedule_cfg = TariffScheduleConfig()
        # 23:55 -> freeze active for target_night_date 2026-11-26
        now = datetime(2026, 11, 25, 23, 55, tzinfo=tz)
        sched_state = evaluate_schedule(now, schedule_cfg)

        # surplus = 6.0 -> gain = 45% -> target = 60% (with margin 5%)
        # current = 40% -> delta = 20% of 12 kWh = 2.4 kWh net / 0.90 eff = 2.6667 kWh gross
        # 25 A * 51.2 V = 1.28 kW -> 2.6667 / 1.28 * 60 = 125.000... -> ceil 126 min + 15 min = 141 min
        # 08:00 - 141 min = 05:39
        cfg = BatteryConfig(usable_battery_kwh=12.0, charge_efficiency=0.90, safety_margin_soc=5.0)
        res = calculate_target_soc(
            pv_forecast_kwh=10.0,
            load_samples=_history(4.0),
            config=cfg,
            current_soc_pct=40.0,
            target_night_date=sched_state.target_night_date,
        )
        plan = plan_charge_window(
            result=res,
            schedule_state=sched_state,
            schedule_config=schedule_cfg,
            charging_current_a=25.0,
            nominal_voltage_v=51.2,
            buffer_minutes=15,
        )
        self.assertTrue(plan.is_valid)
        self.assertAlmostEqual(plan.charging_power_kw or 0.0, 1.28)
        self.assertEqual(plan.estimated_duration_minutes, 141)
        self.assertEqual(plan.window_duration_minutes, 480)
        self.assertEqual(plan.max_reachable_soc_pct, 60.0)
        self.assertIsNone(plan.warning_message)
        self.assertEqual(plan.recommended_start_at, datetime(2026, 11, 26, 5, 39, tzinfo=tz))
        self.assertTrue(plan.can_reach_target_in_window)
        self.assertFalse(plan.should_charge_now)

    def test_should_charge_now_turns_true_when_start_time_reached(self) -> None:
        tz = ZoneInfo("Europe/Madrid")
        schedule_cfg = TariffScheduleConfig()
        now = datetime(2026, 11, 26, 6, 0, tzinfo=tz)
        sched_state = evaluate_schedule(now, schedule_cfg)
        cfg = BatteryConfig(usable_battery_kwh=12.0, charge_efficiency=0.90, safety_margin_soc=5.0)
        res = calculate_target_soc(
            pv_forecast_kwh=10.0,
            load_samples=_history(4.0),
            config=cfg,
            current_soc_pct=40.0,
            target_night_date=sched_state.target_night_date,
        )
        plan = plan_charge_window(
            result=res,
            schedule_state=sched_state,
            schedule_config=schedule_cfg,
            charging_current_a=25.0,
        )
        self.assertTrue(plan.is_valid)
        self.assertTrue(plan.should_charge_now)

    def test_duration_exceeding_window_clamps_start_and_flags_warning(self) -> None:
        tz = ZoneInfo("Europe/Madrid")
        schedule_cfg = TariffScheduleConfig()
        now = datetime(2026, 11, 26, 1, 0, tzinfo=tz)
        sched_state = evaluate_schedule(now, schedule_cfg)
        cfg = BatteryConfig(usable_battery_kwh=12.0, charge_efficiency=0.90, safety_margin_soc=5.0)
        # pv = 0 -> target = 100%, current = 10% -> delta = 10.8 kWh; at 10 A (0.512 kW) > 21h
        res = calculate_target_soc(
            pv_forecast_kwh=0.0,
            load_samples=_history(4.0),
            config=cfg,
            current_soc_pct=10.0,
            target_night_date=sched_state.target_night_date,
        )
        plan = plan_charge_window(
            result=res,
            schedule_state=sched_state,
            schedule_config=schedule_cfg,
            charging_current_a=10.0,
        )
        self.assertTrue(plan.is_valid)
        self.assertFalse(plan.can_reach_target_in_window)
        self.assertEqual(plan.window_duration_minutes, 480)
        self.assertIsNotNone(plan.max_reachable_soc_pct)
        self.assertLess(plan.max_reachable_soc_pct or 100.0, 100.0)
        self.assertIsNotNone(plan.warning_message)
        self.assertIn("insufficient", (plan.warning_message or "").lower())
        self.assertIn("Warning:", plan.reason)
        self.assertEqual(plan.recommended_start_at, datetime(2026, 11, 26, 0, 0, tzinfo=tz))
        self.assertTrue(plan.should_charge_now)

    def test_exact_window_boundary_is_reachable_without_warning(self) -> None:
        tz = ZoneInfo("Europe/Madrid")
        # 2-hour window (120 min), 15 min buffer -> 105 min available = 1.75 h
        schedule_cfg = TariffScheduleConfig(
            tariff_start=time(0, 0),
            tariff_end=time(2, 0),
        )
        now = datetime(2026, 11, 26, 0, 0, tzinfo=tz)
        sched_state = evaluate_schedule(now, schedule_cfg)
        cfg = BatteryConfig(usable_battery_kwh=10.0, charge_efficiency=1.0, safety_margin_soc=0.0)
        # pv = 0 -> target = 100%, current = 50% -> delta = 5.0 kWh
        # At 56 A * 51.2 V = 2.8672 kW -> 5.0 / 2.8672 * 60 = 104.63 -> ceil 105 + 15 = 120 min
        res = calculate_target_soc(
            pv_forecast_kwh=0.0,
            load_samples=_history(4.0),
            config=cfg,
            current_soc_pct=50.0,
            target_night_date=sched_state.target_night_date,
        )
        plan = plan_charge_window(
            result=res,
            schedule_state=sched_state,
            schedule_config=schedule_cfg,
            charging_current_a=56.0,
            nominal_voltage_v=51.2,
            buffer_minutes=15,
        )
        self.assertTrue(plan.is_valid)
        self.assertEqual(plan.estimated_duration_minutes, 120)
        self.assertEqual(plan.window_duration_minutes, 120)
        self.assertTrue(plan.can_reach_target_in_window)
        self.assertIsNone(plan.warning_message)
        self.assertEqual(plan.recommended_start_at, datetime(2026, 11, 26, 0, 0, tzinfo=tz))

    def test_already_at_target_soc_needs_zero_minutes(self) -> None:
        tz = ZoneInfo("Europe/Madrid")
        schedule_cfg = TariffScheduleConfig()
        now = datetime(2026, 11, 26, 2, 0, tzinfo=tz)
        sched_state = evaluate_schedule(now, schedule_cfg)
        cfg = BatteryConfig(usable_battery_kwh=12.0)
        res = calculate_target_soc(
            pv_forecast_kwh=10.0,
            load_samples=_history(4.0),
            config=cfg,
            current_soc_pct=80.0,
            target_night_date=sched_state.target_night_date,
        )
        plan = plan_charge_window(
            result=res,
            schedule_state=sched_state,
            schedule_config=schedule_cfg,
            charging_current_a=25.0,
        )
        self.assertTrue(plan.is_valid)
        self.assertEqual(plan.estimated_duration_minutes, 0)
        self.assertFalse(plan.should_charge_now)

    def test_missing_or_zero_current_fails_safely(self) -> None:
        tz = ZoneInfo("Europe/Madrid")
        schedule_cfg = TariffScheduleConfig()
        now = datetime(2026, 11, 26, 2, 0, tzinfo=tz)
        sched_state = evaluate_schedule(now, schedule_cfg)
        cfg = BatteryConfig(usable_battery_kwh=12.0)
        res = calculate_target_soc(
            pv_forecast_kwh=10.0,
            load_samples=_history(4.0),
            config=cfg,
            current_soc_pct=40.0,
        )
        for bad_current in (None, 0.0, -5.0):
            plan = plan_charge_window(
                result=res,
                schedule_state=sched_state,
                schedule_config=schedule_cfg,
                charging_current_a=bad_current,
            )
            self.assertFalse(plan.is_valid)
            self.assertIsNone(plan.recommended_start_at)
            self.assertFalse(plan.should_charge_now)

    def test_charge_efficiency_is_applied_to_duration_and_max_reachable_soc(self) -> None:
        tz = ZoneInfo("Europe/Madrid")
        schedule_cfg = TariffScheduleConfig()
        now = datetime(2026, 12, 1, 1, 0, tzinfo=tz)
        sched_state = evaluate_schedule(now, schedule_cfg)
        # 15 kWh total, 80% efficiency, 35 A @ 51.2 V = 1.792 kW gross (1.4336 kW net).
        # Target 83% from 20% -> 63% = 9.45 kWh net / 0.80 = 11.8125 kWh gross.
        # 11.8125 / 1.792 * 60 = 395.51 -> ceil 396 min + 15 min = 411 min -> 01:09.
        cfg = BatteryConfig(usable_battery_kwh=15.0, charge_efficiency=0.80, safety_margin_soc=20.0)
        res = calculate_target_soc(
            pv_forecast_kwh=11.0,
            load_samples=_history(4.0),
            config=cfg,
            current_soc_pct=20.0,
            target_night_date=sched_state.target_night_date,
        )
        self.assertEqual(res.target_soc_pct, 83)
        plan = plan_charge_window(
            result=res,
            schedule_state=sched_state,
            schedule_config=schedule_cfg,
            charging_current_a=35.0,
            nominal_voltage_v=51.2,
            buffer_minutes=15,
        )
        self.assertTrue(plan.is_valid)
        self.assertEqual(plan.estimated_duration_minutes, 411)
        self.assertEqual(plan.recommended_start_at, datetime(2026, 12, 1, 1, 9, tzinfo=tz))
        self.assertTrue(plan.can_reach_target_in_window)

        # If efficiency drops to 60%, 465 min * (1.792 * 0.60) / 60 = 8.3328 kWh -> +55.6% -> 75.6% max
        low_eff_cfg = BatteryConfig(
            usable_battery_kwh=15.0, charge_efficiency=0.60, safety_margin_soc=20.0
        )
        res_low = calculate_target_soc(
            pv_forecast_kwh=11.0,
            load_samples=_history(4.0),
            config=low_eff_cfg,
            current_soc_pct=20.0,
            target_night_date=sched_state.target_night_date,
        )
        plan_low = plan_charge_window(
            result=res_low,
            schedule_state=sched_state,
            schedule_config=schedule_cfg,
            charging_current_a=35.0,
            nominal_voltage_v=51.2,
            buffer_minutes=15,
        )
        self.assertFalse(plan_low.can_reach_target_in_window)
        self.assertEqual(plan_low.max_reachable_soc_pct, 75.6)

    def test_next_scheduled_refresh_at_targets_start_and_window_end(self) -> None:
        tz = ZoneInfo("Europe/Madrid")
        schedule_cfg = TariffScheduleConfig()
        cfg = BatteryConfig(usable_battery_kwh=12.0, charge_efficiency=0.90, safety_margin_soc=5.0)
        res = calculate_target_soc(
            pv_forecast_kwh=10.0,
            load_samples=_history(4.0),
            config=cfg,
            current_soc_pct=40.0,
            target_night_date=date(2026, 11, 26),
        )

        # Before recommended_start_at (05:39) inside window -> schedules 05:39:01
        now_before_start = datetime(2026, 11, 26, 5, 36, 51, tzinfo=tz)
        sched_before = evaluate_schedule(now_before_start, schedule_cfg)
        plan_before = plan_charge_window(
            result=res,
            schedule_state=sched_before,
            schedule_config=schedule_cfg,
            charging_current_a=25.0,
        )
        self.assertEqual(
            next_scheduled_refresh_at(schedule_state=sched_before, charge_plan=plan_before),
            datetime(2026, 11, 26, 5, 39, 1, tzinfo=tz),
        )

        # Once start time is reached -> schedules window_end_at + 1s (08:00:01)
        now_at_start = datetime(2026, 11, 26, 5, 39, 1, tzinfo=tz)
        sched_at_start = evaluate_schedule(now_at_start, schedule_cfg)
        plan_at_start = plan_charge_window(
            result=res,
            schedule_state=sched_at_start,
            schedule_config=schedule_cfg,
            charging_current_a=25.0,
        )
        self.assertTrue(plan_at_start.should_charge_now)
        self.assertEqual(
            next_scheduled_refresh_at(schedule_state=sched_at_start, charge_plan=plan_at_start),
            datetime(2026, 11, 26, 8, 0, 1, tzinfo=tz),
        )

        # When already latched before recommended_start_at -> schedules window_end_at + 1s
        self.assertEqual(
            next_scheduled_refresh_at(
                schedule_state=sched_before,
                charge_plan=plan_before,
                charge_latched=True,
            ),
            datetime(2026, 11, 26, 8, 0, 1, tzinfo=tz),
        )

        # Outside window with invalid plan -> None
        now_day = datetime(2026, 11, 26, 12, 0, tzinfo=tz)
        sched_day = evaluate_schedule(now_day, schedule_cfg)
        invalid_plan = plan_charge_window(
            result=res,
            schedule_state=sched_day,
            schedule_config=schedule_cfg,
            charging_current_a=0.0,
        )
        self.assertIsNone(
            next_scheduled_refresh_at(schedule_state=sched_day, charge_plan=invalid_plan)
        )


if __name__ == "__main__":
    unittest.main()
