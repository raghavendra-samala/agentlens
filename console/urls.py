from django.urls import path
from lab import accounts, queries, views

urlpatterns = [
    path("",views.index), path("assets/<str:name>",views.asset),
    path("health/<str:probe>",views.health), path("metrics",views.metrics),
    path("auth/<str:action>",accounts.auth), path("api/projects",accounts.projects),
    path("v1/traces",views.intake),
    path("api/p/<int:pid>/settings",accounts.settings_view),
    path("api/p/<int:pid>/overview",queries.overview), path("api/p/<int:pid>/traces",queries.traces),
    path("api/p/<int:pid>/traces/<str:uid>",queries.detail), path("api/p/<int:pid>/sessions",queries.sessions),
]
