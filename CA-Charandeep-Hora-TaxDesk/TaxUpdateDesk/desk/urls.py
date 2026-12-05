from django.contrib.auth.decorators import login_not_required
from django.contrib.auth.views import LogoutView
from django.urls import path
from . import two_step, views
urlpatterns = [
    path("", views.home, name="home"),
    path("update/<int:pk>/", views.home, name="detail"),
    path("update/<int:pk>/mark/<str:what>/", views.mark, name="mark"),
    path("update/<int:pk>/flag/", views.flag, name="flag"),
    path("update/<int:pk>/note/", views.add_note, name="note"),
    path("update/<int:pk>/edit/", views.edit, name="edit"),
    path("update/<int:pk>/approve/", views.approve, name="approve"),
    path("update/<int:pk>/pdf/", views.pdf, name="pdf"),
    path("update/<int:pk>/download/", views.download, name="download"),
    path("update/<int:pk>/attach/", views.attach, name="attach"),
    path("update/<int:pk>/ai/", views.ai_draft, name="ai_draft"),
    path("update/<int:pk>/ai/manual/", views.ai_manual, name="ai_manual"),
    path("check/", views.check_now, name="check_now"),
    path("upload/", views.upload, name="upload"),
    path("share/", views.share, name="share"),
    path("clients/", views.clients, name="clients"),
    path("clients/new/", views.client_edit, name="client_new"),
    path("clients/<int:pk>/", views.client_edit, name="client"),
    path("templates/", views.templates, name="templates"),
    path("templates/<str:kind>/", views.templates, name="template"),
    path("verify/", two_step.view, name="two_step"),
    path("log/", views.log, name="log"),
    path("log/<int:pk>/sent/", views.log_sent, name="log_sent"),
    path("alerts/", views.alerts, name="alerts"),
    path("team/", views.team, name="team"),
    path("login/", login_not_required(views.Login.as_view()), name="login"),
    path("logout/", LogoutView.as_view(), name="logout"),
]
