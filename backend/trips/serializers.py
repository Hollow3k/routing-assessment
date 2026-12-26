from datetime import datetime

from django.utils.dateparse import parse_datetime
from rest_framework import serializers

SPACINGS = (10, 25, 50)
MAX_FLEX_DAYS = 7
MAX_FLEX_HOURS = 12  # more would overlap the next day
MAX_LOAD_LB = 45_000  # with a 35,000 lb empty truck, the 80,000 lb federal limit


class DepartureField(serializers.Field):
    """ISO date and time. Without an offset it means local time at the origin."""

    def to_internal_value(self, data):
        try:
            value = parse_datetime(data) if isinstance(data, str) else None
        except ValueError:
            value = None
        if value is None:
            raise serializers.ValidationError("Use a date and time like 2027-01-05T08:00.")
        return value

    def to_representation(self, value: datetime):
        return value.isoformat()


class PlaceSerializer(serializers.Serializer):
    label = serializers.CharField(max_length=300)
    lat = serializers.FloatField(min_value=-85, max_value=85)
    lon = serializers.FloatField(min_value=-180, max_value=180)


class TripRequestSerializer(serializers.Serializer):
    origin = PlaceSerializer()
    destination = PlaceSerializer()
    departure = DepartureField()
    load_weight_lb = serializers.IntegerField(min_value=1, max_value=MAX_LOAD_LB)
    spacing_miles = serializers.ChoiceField(choices=SPACINGS, default=25)
    flex_days = serializers.IntegerField(min_value=0, max_value=MAX_FLEX_DAYS, default=0)
    flex_hours = serializers.IntegerField(min_value=0, max_value=MAX_FLEX_HOURS, default=0)


class SpacingSerializer(serializers.Serializer):
    spacing = serializers.ChoiceField(choices=SPACINGS, required=False)


class PointSerializer(serializers.Serializer):
    lat = serializers.FloatField(min_value=-85, max_value=85)
    lon = serializers.FloatField(min_value=-180, max_value=180)


class SearchSerializer(serializers.Serializer):
    q = serializers.CharField(min_length=2, max_length=200)
