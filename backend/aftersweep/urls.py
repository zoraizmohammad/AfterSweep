from django.urls import path

from jobs.views import jobs

from .views import health

urlpatterns = [
    path("health/", health, name="health"),
    path("api/jobs/", jobs, name="jobs"),
]
