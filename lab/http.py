import json
from functools import wraps

from django.core.exceptions import RequestDataTooBig, ValidationError
from django.http import JsonResponse

from .models import Membership, Project


def body(request):
    data = json.loads(request.body, parse_constant=lambda _: invalid("Invalid number"))
    if not isinstance(data, dict):
        raise ValueError("Expected JSON object")
    return data


def invalid(message):
    raise ValueError(message)


def endpoint(*methods, project=False, owner=False, public=False):
    def decorate(func):
        @wraps(func)
        def wrapper(request, *args, **kwargs):
            if request.method not in methods:
                return JsonResponse(
                    {"error": "Method not allowed"}, status=405, headers={"Allow": ", ".join(methods)}
                )
            if not public and not request.user.is_authenticated:
                return JsonResponse({"error": "Sign in required"}, status=401)
            if project:
                membership = Membership.objects.filter(
                    user=request.user, workspace__project__id=kwargs["pid"]
                ).first()
                if not membership:
                    return JsonResponse({"error": "Project unavailable"}, status=404)
                if request.method != "GET" and (
                    membership.role == "viewer" or owner and membership.role != "owner"
                ):
                    return JsonResponse({"error": "Insufficient permissions"}, status=403)
                kwargs["project"] = Project.objects.get(pk=kwargs.pop("pid"), workspace=membership.workspace)
            try:
                result = func(request, *args, **kwargs)
                return result if hasattr(result, "status_code") else JsonResponse(result, safe=False)
            except RequestDataTooBig:
                return JsonResponse({"error": "Body too large"}, status=413)
            except (ValueError, TypeError, KeyError, ValidationError, RecursionError, OverflowError) as exc:
                message = "; ".join(exc.messages) if isinstance(exc, ValidationError) else str(exc)
                return JsonResponse({"error": message[:240]}, status=400)

        return wrapper

    return decorate
