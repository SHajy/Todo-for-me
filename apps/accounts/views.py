from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm
from django.http import HttpResponseRedirect
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST
from django.views.i18n import set_language as django_set_language

from apps.core.errors import CoreError
from apps.core.models import SiteConfiguration
from apps.ui.shell import page

from . import selectors, services
from .forms import AppNameForm, PasswordConfirmForm, ProfileForm, TokenForm


def _settings_page(request, **extra):
    p = selectors.get_profile(request.user)
    ctx = {"title": _("Hesap ayarları"), "profile": p, "site": SiteConfiguration.get(),
           "profile_form": ProfileForm(initial={
               "language": p.language, "timezone": p.timezone,
               "default_reminder_time": p.default_reminder_time.strftime("%H:%M"),
               "channel_inapp": p.channel_inapp, "channel_push": p.channel_push,
               "channel_email": p.channel_email}),
           "password_form": PasswordChangeForm(request.user),
           "two_factor": selectors.has_two_factor(request.user)}
    ctx.update(extra)
    return page(request, "accounts/settings.html", "accounts", **ctx)


@login_required
def settings_view(request):
    return _settings_page(request)


def _flash(request, fn):
    try:
        fn()
    except CoreError as exc:
        messages.error(request, str(exc))
        return False
    return True


@login_required
@require_POST
def profile_save(request):
    form = ProfileForm(request.POST)
    if not form.is_valid():
        messages.error(request, _("Ayarlar kaydedilemedi, alanları kontrol edin"))
    elif _flash(request, lambda: services.update_profile(request.user, **form.cleaned_data)):
        messages.success(request, _("Ayarlar kaydedildi"))
    response = redirect("accounts:settings")
    if form.is_valid():  # keep the cookie picker in step with the profile
        response.set_cookie("django_language", form.cleaned_data["language"], max_age=31536000,
                            samesite="Lax")
    return response


@login_required
@require_POST
def app_name_save(request):
    form = AppNameForm(request.POST)
    if form.is_valid() and _flash(request, lambda: services.set_app_name(request.user,
                                                                          form.cleaned_data["app_name"])):
        messages.success(request, _("Uygulama adı kaydedildi"))
    elif not form.is_valid():
        messages.error(request, _("Uygulama adı 1-60 karakter olmalı"))
    return redirect("accounts:settings")


@login_required
@require_POST
def password_change(request):
    form = PasswordChangeForm(request.user, request.POST)
    if form.is_valid():
        services.change_password(request, form)
        messages.success(request, _("Parola değiştirildi"))
        return redirect("accounts:settings")
    return _settings_page(request, password_form=form)


@login_required
@require_POST
def totp_start(request):
    if _flash(request, lambda: services.start_totp(request.user)):
        return redirect("accounts:totp_setup")
    return redirect("accounts:settings")


@login_required
def totp_setup(request):
    device = selectors.pending_totp_device(request.user)
    if device is None:
        return redirect("accounts:settings")
    return page(request, "accounts/totp_setup.html", "accounts", title=_("İki adımlı doğrulama"),
                qr=services.qr_svg(device.config_url), secret=services.secret_key(device))


@login_required
@require_POST
def totp_confirm(request):
    form = TokenForm(request.POST)
    codes, error = None, None
    if form.is_valid():
        try:
            codes = services.confirm_totp(request.user, form.cleaned_data["token"])
        except CoreError as exc:
            error = str(exc)
    else:
        error = _("Kod geçersiz")
    if codes:
        return page(request, "accounts/recovery_codes.html", "accounts", title=_("Kurtarma kodları"),
                    codes=codes)
    messages.error(request, error)
    return redirect("accounts:totp_setup")


@login_required
@require_POST
def totp_disable(request):
    form = PasswordConfirmForm(request.POST)
    if form.is_valid() and _flash(request, lambda: services.disable_totp(request.user,
                                                                         form.cleaned_data["password"])):
        messages.success(request, _("İki adımlı doğrulama kapatıldı"))
    return redirect("accounts:settings")


def login_two_factor(request):
    """Second login step; only reachable with a session that passed the password check."""
    user = services.pending_user(request)
    if user is None:
        return redirect("ui:login")
    error = False
    if request.method == "POST":
        form = TokenForm(request.POST)
        try:
            nxt = services.finish_two_factor(request, form.cleaned_data["token"]) if form.is_valid() else None
        except CoreError:
            return redirect("ui:login")
        if nxt is not None:
            if not url_has_allowed_host_and_scheme(nxt, allowed_hosts={request.get_host()}):
                nxt = "/"
            return HttpResponseRedirect(nxt)
        error = True
        if services.pending_user(request) is None:
            return redirect("ui:login")
    return render(request, "accounts/login_2fa.html", {"error": error}, status=401 if error else 200)


def set_language(request):
    """Django's cookie picker, plus: remember the choice in the profile."""
    response = django_set_language(request)
    services.set_language(request.user, request.POST.get("language", ""))
    return response
