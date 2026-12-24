import json

from django.core.exceptions import RequestDataTooBig, ValidationError
from django.http import JsonResponse

from .models import StatusType
from .services import create_job


def _unique_fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Duplicate JSON field")
    return fields


def jobs(request):
    if request.method != "POST":
        return JsonResponse(
            {"error": "Only POST is supported."}, status=405, headers={"Allow": "POST"}
        )
    if request.content_type != "application/json":
        return JsonResponse({"error": "Expected application/json."}, status=415)

    try:
        data = json.loads(request.body.decode("utf-8"), object_pairs_hook=_unique_fields)
    except (ValueError, RecursionError, RequestDataTooBig):
        return JsonResponse({"error": "Invalid JSON body."}, status=400)
    if not isinstance(data, dict) or data.keys() != {"name"}:
        return JsonResponse({"error": "Expected only the name field."}, status=400)

    try:
        job = create_job(data["name"])
    except ValidationError as exc:
        return JsonResponse({"error": exc.messages[0]}, status=400)

    return JsonResponse(
        {
            "id": job.id,
            "name": job.name,
            "created_at": job.created_at.isoformat(),
            "updated_at": job.updated_at.isoformat(),
            "current_status": StatusType.PENDING,
        },
        status=201,
    )
