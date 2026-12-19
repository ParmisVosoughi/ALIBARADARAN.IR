from django.urls import path

from . import views

app_name = "conference"
urlpatterns = [
    path("panel", views.scanner_panel, name="scanner_panel"),
    path("scanners", views.scanner_accounts, name="scanner_accounts"),
    path("<int:seminar_id>/price", views.price_info, name="price"),
    path("ticket/<str:token>", views.ticket, name="ticket"),
    path("scan/<str:token>", views.scan, name="scan"),
    path("<int:seminar_id>/registrations", views.registrations, name="registrations"),
    path("<int:seminar_id>/attendance.xlsx", views.attendance_export, name="attendance_export"),
    path("registrations/<int:reg_id>/check-in", views.check_in, name="check_in"),
    path("registrations/<int:reg_id>/status", views.set_status, name="status"),
    path("registrations/<int:reg_id>/receipt", views.receipt, name="receipt"),
]
