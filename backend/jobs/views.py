import json
import re

from django.core.exceptions import RequestDataTooBig, TooManyFieldsSent, ValidationError
from django.db import DatabaseError, InterfaceError
from django.http import HttpResponse, JsonResponse

from .handoff import morning_handoff
from .models import Job
from .queries import job_data, list_jobs
from .services import (
    CreatedJobDeleted,
    IdempotencyConflict,
    append_status,
    create_or_replay_job,
    delete_job,
)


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


def _list_parameters(query):
    for key, values in query.lists():
        if key not in {"limit", "cursor", "status"} or len(values) != 1:
            raise ValidationError("Unknown or repeated query parameter.")
    params = query.dict()
    if "limit" in params:
        if not re.fullmatch(r"[1-9][0-9]?", params["limit"]):
            raise ValidationError("Limit must be an integer from 1 to 50.")
        params["limit"] = int(params["limit"])
    return params


def _method_not_allowed(allowed):
    return JsonResponse(
        {"error": "Method not allowed."}, status=405, headers={"Allow": allowed}
    )


def _jobs_unavailable(request):
    # The connection can fail after PostgreSQL commits but before it acknowledges.
    if request.method == "GET":
        message = "Job list unavailable."
    elif request.method == "POST" and "Idempotency-Key" in request.headers:
        message = "Creation outcome uncertain. Retry only with the same Idempotency-Key and name."
    else:
        message = "Write outcome uncertain. Check the current jobs before retrying."
    return JsonResponse({"error": message}, status=503)


def handoff(request):
    if request.method != "GET":
        return _method_not_allowed("GET")
    if request.META.get("QUERY_STRING"):
        return JsonResponse({"error": "No query parameters are supported."}, status=400)
    try:
        return JsonResponse(morning_handoff())
    except (DatabaseError, InterfaceError):
        return JsonResponse({"error": "Handoff unavailable."}, status=503)


def jobs(request):
    try:
        if request.method == "GET":
            return JsonResponse(list_jobs(**_list_parameters(request.GET)))
        if request.method != "POST":
            return _method_not_allowed("GET, POST")
        if request.content_type != "application/json":
            return JsonResponse({"error": "Expected application/json."}, status=415)
        key = request.headers.get("Idempotency-Key")
        job, replayed = create_or_replay_job(_json_field(request, "name"), key)
    except (DatabaseError, InterfaceError):
        return _jobs_unavailable(request)
    except IdempotencyConflict:
        return JsonResponse({"error": "Key used for a different job name."}, status=409)
    except CreatedJobDeleted:
        return JsonResponse({"error": "The original job was deleted."}, status=410)
    except TooManyFieldsSent:
        return JsonResponse({"error": "Too many query parameters."}, status=400)
    except ValidationError as exc:
        return JsonResponse({"error": exc.messages[0]}, status=400)
    data = job_data(job)
    if key is not None:
        data["replayed"] = replayed
    return JsonResponse(data, status=200 if replayed else 201)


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
    except (DatabaseError, InterfaceError):
        return _jobs_unavailable(request)
    except Job.DoesNotExist:
        return JsonResponse({"error": "Job not found."}, status=404)
    except ValidationError as exc:
        return JsonResponse({"error": exc.messages[0]}, status=400)
    return JsonResponse(job_data(job))
