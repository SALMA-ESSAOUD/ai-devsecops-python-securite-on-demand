from django.urls import path

from .dashboard import DashboardView
from .views import AuditLogListView

urlpatterns = [
    path("", AuditLogListView.as_view(), name="audit-list"),
    path("dashboard/", DashboardView.as_view(), name="audit-dashboard"),
]
