from django.urls import path

from . import views as v

app_name = "accounts"
urlpatterns = [
    path("", v.settings_view, name="settings"),
    path("profil/", v.profile_save, name="profile_save"),
    path("uygulama-adi/", v.app_name_save, name="app_name"),
    path("parola/", v.password_change, name="password"),
    path("2fa/baslat/", v.totp_start, name="totp_start"),
    path("2fa/kur/", v.totp_setup, name="totp_setup"),
    path("2fa/dogrula/", v.totp_confirm, name="totp_confirm"),
    path("2fa/kapat/", v.totp_disable, name="totp_disable"),
    path("giris-2fa/", v.login_two_factor, name="login_2fa"),
]
