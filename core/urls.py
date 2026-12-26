from django.urls import path

from . import attendance_views, expense_views, notification_views, views

urlpatterns = [
    path("", views.home, name="home"),
    path("check-in/", attendance_views.check_in, name="check_in"),
    path("check-out/", attendance_views.check_out, name="check_out"),
    path("attendance/photo/<int:pk>/", attendance_views.attendance_photo, name="attendance_photo"),
    path("team/", views.team, name="team"),
    path("team/export/", views.export_month, name="export_month"),
    path("notifications/", notification_views.notifications_page, name="notifications"),
    path("expenses/", expense_views.my_expenses, name="my_expenses"),
    path("expenses/review/", expense_views.review_expenses, name="review_expenses"),
    path("expenses/export/", expense_views.export_expenses, name="export_expenses"),
    path("expenses/<int:pk>/decide/", expense_views.decide_expense, name="decide_expense"),
    path("expenses/<int:pk>/receipt/", expense_views.receipt, name="receipt"),
]