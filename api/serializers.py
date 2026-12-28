from math import isfinite
from typing import Any

from rest_framework import serializers

from .constants import MAX_SESSIONS, MAX_SLOTS


class FiniteFloatField(serializers.FloatField):
    def to_internal_value(self, value: object) -> float:
        number = super().to_internal_value(value)
        if not isfinite(number):
            raise serializers.ValidationError("Finite values required")
        return number


class IntervalSerializer(serializers.Serializer):
    timestamp = serializers.CharField(required=False)
    load_kw = FiniteFloatField()
    pv_kw = FiniteFloatField()
    import_eur_kwh = FiniteFloatField()
    export_eur_kwh = FiniteFloatField()


class BatteryStateSerializer(serializers.Serializer):
    capacity_kwh = FiniteFloatField(min_value=0)
    reserve_kwh = FiniteFloatField(min_value=0)
    soc_kwh = FiniteFloatField(min_value=0)
    charge_kw = FiniteFloatField(min_value=0)
    discharge_kw = FiniteFloatField(min_value=0)
    efficiency = FiniteFloatField(max_value=1)

    def validate(self, data: dict[str, float]) -> dict[str, float]:
        if (
            data["efficiency"] <= 0
            or not data["reserve_kwh"] <= data["soc_kwh"] <= data["capacity_kwh"]
        ):
            raise serializers.ValidationError("Invalid battery state")
        return data


class ChargingJobSerializer(serializers.Serializer):
    start = serializers.IntegerField(min_value=0)
    end = serializers.IntegerField(min_value=1)
    required_kwh = FiniteFloatField(min_value=0)
    max_kw = FiniteFloatField(min_value=0)


class OptimizationRequestSerializer(serializers.Serializer):
    rows = IntervalSerializer(many=True, allow_empty=False, max_length=MAX_SLOTS)
    battery = BatteryStateSerializer()
    jobs = ChargingJobSerializer(many=True, max_length=MAX_SESSIONS)

    def validate(self, data: dict[str, Any]) -> dict[str, Any]:
        for job in data["jobs"]:
            if not job["start"] < job["end"] <= len(data["rows"]):
                raise serializers.ValidationError("Session outside horizon")
        return data
