from django.urls import include, path
from rest_framework import routers

from . import views
from .comparisons.gmn.views import GMNComparisonView
from .comparisons.gmw.views import GMWComparisonView
from .workflow_views import (
    WorkflowRunResultView,
    WorkflowRunResumeView,
    WorkflowRunStatusView,
)

app_name = "api"

router = routers.DefaultRouter()
router.register("users", views.UserViewSet, basename="user")
router.register("organisations", views.OrganisationViewSet, basename="organisation")
router.register("importtasks", views.ImportTaskViewSet, basename="importtask")
router.register(
    "objectimporttasks", views.ObjectImportTaskViewSet, basename="objectimporttask"
)
router.register("uploadtasks", views.UploadTaskViewSet, basename="uploadtask")
router.register("bulkuploads", views.BulkUploadViewSet, basename="bulkupload")


urlpatterns = [
    path("", views.APIOverview.as_view(), name="overview"),
    path("localhost-redirect", views.LocalHostRedirectView.as_view(), name="localhost"),
    path("gmn/", include("gmn.urls", namespace="gmn")),
    path("gmw/", include("gmw.urls", namespace="gmw")),
    path("gar/", include("gar.urls", namespace="gar")),
    path("gld/", include("gld.urls", namespace="gld")),
    path("frd/", include("frd.urls", namespace="frd")),
    path("guf/", include("guf.urls", namespace="guf")),
    path("gpd/", include("gpd.urls", namespace="gpd")),
    path(
        "uploadtasks/overview/",
        views.UploadTaskOverviewList.as_view(),
        name="uploadtask-overview",
    ),
    path(
        "uploadtasks/xmlupload/",
        views.RawXMLUploadView.as_view(),
        name="uploadtask-xml-upload",
    ),
    path(
        "uploadtask/correction/gld/",
        include("api.corrections.gld.urls"),
    ),
    path(
        "uploadtasks/gmn/<str:gmn_id>/comparison/",
        GMNComparisonView.as_view(),
        name="gmn-comparison",
    ),
    path(
        "uploadtasks/gmw/<str:gmw_id>/comparison/",
        GMWComparisonView.as_view(),
        name="gmw-comparison",
    ),
    path(
        "workflowruns/<uuid:uuid>/",
        WorkflowRunStatusView.as_view(),
        name="workflowrun-status",
    ),
    path(
        "workflowruns/<uuid:uuid>/result/",
        WorkflowRunResultView.as_view(),
        name="workflowrun-result",
    ),
    path(
        "workflowruns/<uuid:uuid>/resume/",
        WorkflowRunResumeView.as_view(),
        name="workflowrun-resume",
    ),
]

urlpatterns += router.urls
