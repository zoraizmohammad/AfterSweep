import json
import re

from django.core.exceptions import RequestDataTooBig, ValidationError
from django.http import HttpResponse, JsonResponse

from .models import Job
from .services import append_status, create_job, delete_job


def _unique_fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Duplicate JSON field")
    return fields


def _json_field(request, field):
    try:
        data = json.loads(request.body.decode("utf-8"), object_pairs_hook=_unique_fields)
    except (ValueError, RecursionError, RequestDataTooBig) as exc:
        raise ValidationError("Invalid JSON body.") from exc
    if not isinstance(data, dict) or data.keys() != {field}:
        raise ValidationError(f"Expected only the {field} field.")
    return data[field]


def _job_data(job):
    return {
        "id": job.id,
        "name": job.name,
        "created_at": job.created_at.isoformat(),
        "updated_at": job.updated_at.isoformat(),
        "current_status": job.current_status,
    }


def _method_not_allowed(allowed):
    return JsonResponse(
        {"error": "Method not allowed."}, status=405, headers={"Allow": allowed}
    )


def jobs(request):
    if request.method != "POST":
        return _method_not_allowed("POST")
    if request.content_type != "application/json":
        return JsonResponse({"error": "Expected application/json."}, status=415)
    try:
        job = create_job(_json_field(request, "name"))
    except ValidationError as exc:
        return JsonResponse({"error": exc.messages[0]}, status=400)
    return JsonResponse(_job_data(job), status=201)


def job_detail(request, job_id):
    # Bound the string before conversion to handle arbitrarily long IDs safely.
    pk = int(job_id) if re.fullmatch(r"[1-9][0-9]{0,18}", job_id) else None
    if pk is None or pk > 2**63 - 1:
        return JsonResponse({"error": "Job not found."}, status=404)
    try:
        if request.method == "DELETE":
            delete_job(pk)
            return HttpResponse(status=204)
        if request.method != "PATCH":
            return _method_not_allowed("PATCH, DELETE")
        if request.content_type != "application/json":
            return JsonResponse({"error": "Expected application/json."}, status=415)
        job = append_status(pk, _json_field(request, "status_type"))
    except Job.DoesNotExist:
        return JsonResponse({"error": "Job not found."}, status=404)
    except ValidationError as exc:
        return JsonResponse({"error": exc.messages[0]}, status=400)
    return JsonResponse(_job_data(job))
