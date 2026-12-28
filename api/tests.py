from django.test import SimpleTestCase

from .engine import optimize_dispatch


class DispatchTests(SimpleTestCase):
    def test_charging_uses_cheapest_available_slot(self) -> None:
        rows = [
            dict(load_kw=0, pv_kw=0, import_eur_kwh=price, export_eur_kwh=0)
            for price in (0.5, 0.1)
        ]
        battery = dict(
            capacity_kwh=10,
            reserve_kwh=0,
            soc_kwh=5,
            charge_kw=0,
            discharge_kw=0,
            efficiency=1,
        )
        plan = optimize_dispatch(
            rows, battery, [{"start": 0, "end": 2, "max_kw": 4, "required_kwh": 1}]
        )
        self.assertEqual(plan["ev_kw"], [[0.0, 4.0]])
