"""Module 4 - routes. `index` feeds the "My bookings" link of the top bar."""
from django.urls import path

from . import views

app_name = "reservations"

urlpatterns = [
    path("", views.index, name="index"),
    path("trips/", views.available_trips, name="available"),
    path("book/<int:trip_id>/", views.book, name="book"),
    path("requests/", views.driver_requests, name="requests"),
    path("manage/", views.manage, name="manage"),
    path("manage/export/<str:fmt>/", views.manage_export, name="manage_export"),          # 6.1
    path("manage/<int:pk>/delete/", views.manage_delete, name="manage_delete"),
    path("scan/", views.scan, name="scan"),                                                # 4.4
    path("scan/<str:code>/", views.scan_ticket, name="scan_ticket"),                       # 4.4
    path("<int:pk>/", views.detail, name="detail"),
    path("<int:pk>/edit/", views.edit, name="edit"),
    path("<int:pk>/cancel/", views.cancel, name="cancel"),
    path("<int:pk>/accept/", views.accept, name="accept"),
    path("<int:pk>/refuse/", views.refuse, name="refuse"),
    path("<int:pk>/ticket/", views.ticket, name="ticket"),                                 # 4.4
    path("<int:pk>/no-show/", views.no_show, name="no_show"),                              # 4.5
]
