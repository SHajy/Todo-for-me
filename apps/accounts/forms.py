from django import forms
from django.utils.translation import gettext_lazy as _

from . import selectors
from .models import Profile


class ProfileForm(forms.Form):
    language = forms.ChoiceField(choices=Profile.LANGUAGES)
    timezone = forms.ChoiceField(choices=[])
    default_reminder_time = forms.TimeField(input_formats=["%H:%M", "%H:%M:%S"])
    channel_inapp = forms.BooleanField(required=False)
    channel_push = forms.BooleanField(required=False)
    channel_email = forms.BooleanField(required=False)

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.fields["timezone"].choices = [(n, n) for n in selectors.timezone_choices()]
        self.fields["default_reminder_time"].error_messages["invalid"] = _("Saat geçersiz (SS:DD)")


class AppNameForm(forms.Form):
    app_name = forms.CharField(max_length=60)


class TokenForm(forms.Form):
    token = forms.CharField(max_length=20)


class PasswordConfirmForm(forms.Form):
    password = forms.CharField(max_length=200)
