from rest_framework.response import Response
from rest_framework.views import APIView

from . import planner
from .clients import photon
from .serializers import (
    PointSerializer,
    SearchSerializer,
    SpacingSerializer,
    TripRequestSerializer,
)


def validated(serializer_class, data):
    serializer = serializer_class(data=data)
    serializer.is_valid(raise_exception=True)
    return serializer.validated_data


class HealthView(APIView):
    def get(self, request):
        return Response({"status": "ok"})


class GeocodeView(APIView):
    throttle_scope = "geocode"

    def get(self, request):
        text = validated(SearchSerializer, request.query_params)["q"]
        return Response({"places": photon.search(text)})


class ReverseGeocodeView(APIView):
    throttle_scope = "geocode"

    def get(self, request):
        point = validated(PointSerializer, request.query_params)
        return Response(photon.describe(point["lat"], point["lon"]))


class TripListView(APIView):
    throttle_scope = "plan"

    def post(self, request):
        return Response(planner.plan_trip(validated(TripRequestSerializer, request.data)))


class TripView(APIView):
    def get(self, request, trip_id):
        spacing = validated(SpacingSerializer, request.query_params).get("spacing")
        return Response(planner.get_trip(trip_id, spacing))


class DeparturesView(APIView):
    def get(self, request, trip_id):
        return Response(planner.get_departures(trip_id))


class HeatmapView(APIView):
    def get(self, request, trip_id):
        return Response(planner.get_heatmap(trip_id))
