from django.urls import path

from jobs.views import handoff, history, job_detail, jobs

from .views import health

urlpatterns = [
    path("health/", health, name="health"),
    path("api/handoff/", handoff, name="handoff"),
    path("api/jobs/", jobs, name="jobs"),
    path("api/jobs/<str:job_id>/", job_detail, name="job-detail"),
    path("api/jobs/<str:job_id>/history/", history, name="job-history"),
]
