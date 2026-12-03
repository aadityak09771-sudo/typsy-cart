from django.urls import path
from . import api_views

app_name = "products_admin_api"

urlpatterns = [
    path(
        "product-submissions/",
        api_views.AdminProductSubmissionsListAPIView.as_view(),
        name="submission_list",
    ),
    path(
        "product-submissions/<int:product_id>/",
        api_views.AdminProductSubmissionDetailAPIView.as_view(),
        name="submission_detail",
    ),
    path(
        "product-submissions/<int:product_id>/approve/",
        api_views.AdminApproveSubmissionAPIView.as_view(),
        name="submission_approve",
    ),
    path(
        "product-submissions/<int:product_id>/reject/",
        api_views.AdminRejectSubmissionAPIView.as_view(),
        name="submission_reject",
    ),
]
