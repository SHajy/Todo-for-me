from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect
from django.views.decorators.http import require_POST

from apps.accounts import selectors as account_selectors
from apps.accounts import services as account_services
from apps.ui.onboarding import create_sample_tasks

__all__ = ["LoginView", "logout_view"]


class LoginView(auth_views.LoginView):
    template_name = "ui/login.html"
    redirect_authenticated_user = True

    def form_valid(self, form):
        user = form.get_user()
        if account_selectors.has_two_factor(user):  # TOTP only when the user turned it on
            account_services.begin_two_factor(self.request, user, self.get_success_url())
            return redirect("accounts:login_2fa")
        first_login = form.get_user().last_login is None
        response = super().form_valid(form)
        if first_login:
            create_sample_tasks(form.get_user())
        return response


@login_required
@require_POST
def logout_view(request):
    from django.contrib.auth import logout
    logout(request)
    return redirect("ui:login")
