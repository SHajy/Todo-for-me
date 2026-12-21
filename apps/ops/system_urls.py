from django.urls import path

from . import views_system as v

app_name = "system"
urlpatterns = [
    path("", v.system, name="index"),
    path("yedek/", v.run_backup, name="backup"),
    path("zincir/", v.verify_chain, name="chain"),
    path("gorev/<slug:name>/", v.run_job, name="job"),
]
