"""Quarter-hour EV and battery scheduling via mixed integer linear programming."""

from typing import TypedDict

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import coo_matrix

from .constants import (
    BATTERY_CYCLING_PENALTY,
    FIXED_VARIABLES_PER_SLOT,
    SLOT_HOURS,
    SOLVER_TIMEOUT_SECONDS,
)


class ChargingJob(TypedDict):
    start: int
    end: int
    required_kwh: float
    max_kw: float


class DispatchPlan(TypedDict):
    battery_kw: list[float]
    ev_kw: list[list[float]]


class DispatchConstraints:
    def __init__(self) -> None:
        self.rows: list[int] = []
        self.columns: list[int] = []
        self.values: list[float] = []
        self.lower: list[float] = []
        self.upper: list[float] = []

    def add(self, terms: dict[int, float], lower: float, upper: float) -> None:
        for column, coefficient in terms.items():
            self.rows.append(len(self.lower))
            self.columns.append(column)
            self.values.append(coefficient)
        self.lower.append(lower)
        self.upper.append(upper)

    def exclusive_flows(
        self, inflow: int, outflow: int, mode: int, max_in: float, max_out: float
    ) -> None:
        self.add({inflow: 1, mode: -max_in}, -np.inf, 0)
        self.add({outflow: 1, mode: max_out}, -np.inf, max_out)

    def as_linear_constraint(self, variable_count: int) -> LinearConstraint:
        matrix = coo_matrix(
            (self.values, (self.rows, self.columns)),
            shape=(len(self.lower), variable_count),
        ).tocsc()
        return LinearConstraint(matrix, self.lower, self.upper)


def optimize_dispatch(
    rows: list[dict[str, float]], battery: dict[str, float], jobs: list[ChargingJob]
) -> DispatchPlan:
    slots = len(rows)
    variable_count = (FIXED_VARIABLES_PER_SLOT + len(jobs)) * slots
    buy, sell, charge, discharge, soc, grid_mode, battery_mode, *vehicles = np.arange(
        variable_count
    ).reshape(-1, slots)
    cost = np.zeros(variable_count)
    lower = np.zeros_like(cost)
    upper = np.full_like(cost, np.inf)
    integer = np.zeros_like(cost)
    for mode in (grid_mode, battery_mode):
        integer[mode] = 1
        upper[mode] = 1
    lower[soc] = battery["reserve_kwh"]
    upper[soc] = battery["capacity_kwh"]
    initial = battery["soc_kwh"]
    lower[soc[-1]] = upper[soc[-1]] = initial
    efficiency = battery["efficiency"]
    constraints = DispatchConstraints()
    for columns, job in zip(vehicles, jobs):
        upper[columns] = 0
        upper[columns[job["start"] : job["end"]]] = job["max_kw"]
        required = job["required_kwh"]
        constraints.add({column: SLOT_HOURS for column in columns}, required, required)
    max_ev_power = sum(job["max_kw"] for job in jobs)
    for index, row in enumerate(rows):
        cost[buy[index]] = row["import_eur_kwh"] * SLOT_HOURS
        cost[sell[index]] = -row["export_eur_kwh"] * SLOT_HOURS
        cost[charge[index]] = cost[discharge[index]] = BATTERY_CYCLING_PENALTY
        net = row["load_kw"] - row["pv_kw"]
        terms = {buy[index]: 1, sell[index]: -1, charge[index]: -1, discharge[index]: 1}
        terms.update({columns[index]: -1 for columns in vehicles})
        constraints.add(terms, net, net)
        balance = {
            soc[index]: 1,
            charge[index]: -SLOT_HOURS * efficiency,
            discharge[index]: SLOT_HOURS / efficiency,
        }
        if index:
            balance[soc[index - 1]] = -1
        previous = 0 if index else initial
        constraints.add(balance, previous, previous)
        constraints.exclusive_flows(
            charge[index],
            discharge[index],
            battery_mode[index],
            battery["charge_kw"],
            battery["discharge_kw"],
        )
        constraints.exclusive_flows(
            buy[index],
            sell[index],
            grid_mode[index],
            row["load_kw"] + battery["charge_kw"] + max_ev_power,
            row["pv_kw"] + battery["discharge_kw"],
        )
    result = milp(
        cost,
        integrality=integer,
        bounds=Bounds(lower, upper),
        constraints=constraints.as_linear_constraint(variable_count),
        options={"time_limit": SOLVER_TIMEOUT_SECONDS},
    )
    if not result.success:
        raise ValueError(result.message)
    return {
        "battery_kw": (result.x[charge] - result.x[discharge]).tolist(),
        "ev_kw": [result.x[columns].tolist() for columns in vehicles],
    }
