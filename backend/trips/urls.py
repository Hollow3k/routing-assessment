from django.urls import path

from . import views

urlpatterns = [
    path("health", views.HealthView.as_view()),
    path("geocode", views.GeocodeView.as_view()),
    path("geocode/reverse", views.ReverseGeocodeView.as_view()),
    path("trips", views.TripListView.as_view()),
    path("trips/<slug:trip_id>", views.TripView.as_view()),
    path("trips/<slug:trip_id>/departures", views.DeparturesView.as_view()),
    path("trips/<slug:trip_id>/heatmap", views.HeatmapView.as_view()),
]
