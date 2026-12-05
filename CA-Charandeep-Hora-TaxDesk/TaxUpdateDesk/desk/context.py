from django.conf import settings
from django.db.models import Max
from . import backup, notify
from .models import Source, Update

def common(request):
    ctx = {"FIRM_NAME": settings.FIRM_NAME, "FIRM_LINE": settings.FIRM_LINE}
    if request.user.is_authenticated and (not settings.TWO_STEP or request.session.get("two_step") == request.user.pk):
        unread = Update.objects.exclude(userstate__user=request.user, userstate__read=True)
        ctx.update(unread_count=unread.count(), alerts=unread.filter(summary__impact="High")[:8],
                   failed_sources=[s for s in Source.objects.exclude(name__in=["CBIC", "GSTN", "GST Council"]) if s.alert or (s.failed and not s.automated)],
                   sample_mode=Update.objects.filter(is_sample=True).exists(),
                   last_refresh=Source.objects.aggregate(t=Max("last_checked"))["t"])
        if request.user.is_staff:
            ctx["mail_error"] = notify.load().get("error")
            ctx["backup_warning"] = backup.warning(settings.DATA_DIR)
    return ctx
