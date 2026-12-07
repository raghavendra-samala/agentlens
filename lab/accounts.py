from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.db import IntegrityError, transaction
from django.http import JsonResponse

from .http import body, endpoint
from .models import Key, Membership, Project, Workspace
from .telemetry import issue_key, label


@transaction.atomic
def workspace(user, name):
    space = Workspace.objects.create(name=name)
    Membership.objects.create(user=user, workspace=space)
    return Project.objects.create(workspace=space, name="Default project")


@endpoint("POST", public=True)
def auth(request, action):
    data = body(request)
    if action == "logout":
        logout(request)
        return {"ok": True}
    username, password = label(data, "username", 120), label(data, "password", 512)
    if action == "register":
        validate_password(password)
        try:
            with transaction.atomic():
                user = User.objects.create_user(username=username, password=password)
                workspace(user, username + "'s workspace")
        except IntegrityError:
            raise ValueError("Username unavailable")
    elif action == "login":
        user = authenticate(request, username=username, password=password)
        if user is None:
            return JsonResponse({"error": "Invalid credentials"}, status=401)
    else:
        raise ValueError("Unknown action")
    login(request, user)
    return {"ok": True}


@endpoint("GET", "POST")
def projects(request):
    if request.method == "POST":
        data = body(request)
        name = label(data, "name", 120)
        if data.get("workspace_id"):
            membership = Membership.objects.filter(
                user=request.user, workspace_id=data["workspace_id"], role="owner"
            ).first()
            if not membership:
                return JsonResponse({"error": "Owner access required"}, status=403)
            item = Project.objects.create(workspace=membership.workspace, name=name)
        else:
            item = workspace(request.user, name)
        return {"id": item.pk}
    return {
        "user": request.user.username,
        "projects": list(
            Project.objects.filter(workspace__membership__user=request.user)
            .values("id", "name", "workspace_id", "workspace__name")
            .order_by("id")
        ),
    }


@endpoint("GET", "POST", project=True, owner=True)
def settings_view(request, project):
    if request.method == "GET":
        return {"keys": list(project.key_set.values("id", "prefix", "revoked"))}
    data = body(request)
    action = data.get("action")
    if action == "issue":
        return {"secret": issue_key(project)}
    if action == "revoke":
        if not Key.objects.filter(project=project, pk=data["id"]).update(revoked=True):
            raise ValueError("Unknown key")
    elif action == "rename":
        project.name = label(data, "name", 120)
        project.save(update_fields=["name"])
    elif action == "member":
        role = data.get("role")
        user = User.objects.filter(username=data.get("username")).first()
        if role not in ("viewer", "editor") or not user or user == request.user:
            raise ValueError("Choose an existing account and editor or viewer role")
        if Membership.objects.filter(workspace=project.workspace, user=user, role="owner").exists():
            raise ValueError("Cannot change workspace owner")
        Membership.objects.update_or_create(workspace=project.workspace, user=user, defaults={"role": role})
    else:
        raise ValueError("Unknown action")
    return {"ok": True}
