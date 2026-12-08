from django.urls import path
from orders import notification_views

urlpatterns = [
    path("", notification_views.notifications_feed_api, name="notifications_feed_api"),
    path("<int:notif_id>/read/", notification_views.notification_mark_read_api, name="notification_mark_read_api"),
    path("read-all/", notification_views.notification_mark_all_read_api, name="notification_mark_all_read_api"),
    path(
        "driver-action/<int:assignment_id>/",
        notification_views.notification_driver_action_api,
        name="notification_driver_action_api",
    ),
]
