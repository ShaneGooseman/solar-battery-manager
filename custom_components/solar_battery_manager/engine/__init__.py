"""Pure calculation engine for Solar Battery Manager."""

from .calculator import (
    calculate_forecast_error,
    calculate_target_soc,
    check_state_freshness,
    decide_program_soc_action,
    next_scheduled_refresh_at,
    plan_charge_window,
    should_resync_program_soc,
    should_start_charge_at_idle_soc,
)
from .estimator import estimate_daytime_load
from .models import (
    BatteryConfig,
    CalculationResult,
    CalculationStatus,
    ChargeSchedulePlan,
    DaytimeLoadSample,
    DiscardedSample,
    EstimationMethod,
    LoadEstimationResult,
    ScheduleState,
    TariffScheduleConfig,
)
from .schedule import can_pause_solar_window, evaluate_schedule, is_within_solar_window

__all__ = [
    "BatteryConfig",
    "CalculationResult",
    "CalculationStatus",
    "ChargeSchedulePlan",
    "DaytimeLoadSample",
    "DiscardedSample",
    "EstimationMethod",
    "LoadEstimationResult",
    "ScheduleState",
    "TariffScheduleConfig",
    "calculate_forecast_error",
    "calculate_target_soc",
    "can_pause_solar_window",
    "check_state_freshness",
    "decide_program_soc_action",
    "estimate_daytime_load",
    "evaluate_schedule",
    "is_within_solar_window",
    "next_scheduled_refresh_at",
    "plan_charge_window",
    "should_resync_program_soc",
    "should_start_charge_at_idle_soc",
]
