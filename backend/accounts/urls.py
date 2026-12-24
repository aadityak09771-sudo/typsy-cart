
from django.urls import path
from . import views
from . import api_views

urlpatterns = [
    # Existing website routes
    path("register/", views.register_view, name="register"),
    path("login/", views.login_view, name="login"),
    path("logout/", views.logout_view, name="logout"),
    path("dashboard/", views.dashboard_view, name="dashboard"),
    path("switch-portal/", views.switch_portal_view, name="switch_portal"),

    # Email OTP Authentication & Password Reset endpoints
    path("auth/send-otp/", views.send_otp_view, name="send_otp"),
    path("auth/verify-otp/", views.verify_otp_view, name="verify_otp"),
    path("auth/reset-password/", views.reset_password_view, name="reset_password"),

    # Mobile app authentication APIs
    path("api/auth/send-otp/", api_views.SendOTPAPIView.as_view(), name="api_send_otp"),
    path("api/auth/verify-otp/", api_views.VerifyOTPAPIView.as_view(), name="api_verify_otp"),
    path(
        "api/auth/forgot-password/send-otp/",
        api_views.ForgotPasswordSendOTPAPIView.as_view(),
        name="api_forgot_password_send_otp",
    ),
    path(
        "api/auth/forgot-password/verify-otp/",
        api_views.ForgotPasswordVerifyOTPAPIView.as_view(),
        name="api_forgot_password_verify_otp",
    ),
    path(
        "api/auth/reset-password/",
        api_views.ResetPasswordAPIView.as_view(),
        name="api_reset_password",
    ),
    path("api/register/", api_views.RegisterAPIView.as_view(), name="api_register"),
    path("api/login/", api_views.LoginAPIView.as_view(), name="api_login"),
    path("api/logout/", api_views.LogoutAPIView.as_view(), name="api_logout"),
    path("api/profile/", api_views.ProfileAPIView.as_view(), name="api_profile"),
    path("api/my-orders/", api_views.MyOrdersAPIView.as_view(), name="api_my_orders"),

     # Push notification device registration
    path("api/push-token/", api_views.PushDeviceAPIView.as_view(), name="api_push_token"),

]
