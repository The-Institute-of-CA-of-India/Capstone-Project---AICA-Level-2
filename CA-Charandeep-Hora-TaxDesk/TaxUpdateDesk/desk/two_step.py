from django.conf import settings
from django.contrib import messages
from django.core.cache import cache
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.safestring import mark_safe
from . import totp
from .models import TwoStep

class TwoStepMiddleware:
    """A password alone opens nothing: the session must also pass the code check."""
    def __init__(self, get_response):
        self.get_response = get_response
    def __call__(self, request):
        user = request.user
        if (settings.TWO_STEP and user.is_authenticated and request.session.get("two_step") != user.pk
                and request.path not in (reverse("two_step"), reverse("logout"), reverse("login"))):
            return redirect("two_step")
        return self.get_response(request)

def qr(text):
    try:
        import segno
    except ImportError:
        return ""
    return mark_safe(segno.make(text).svg_inline(scale=5, light="#ffffff"))

def view(request):
    user = request.user
    if request.session.get("two_step") == user.pk:
        return redirect("home")
    row, _ = TwoStep.objects.get_or_create(user=user)
    if not row.secret:
        row.secret = totp.new_secret()
        row.save()
    tries = f"code:{user.pk}"
    if request.method == "POST":
        if cache.get(tries, 0) >= 5:
            return HttpResponse("Too many wrong codes. Try again after 15 minutes.", status=429)
        entered = request.POST.get("code", "").replace(" ", "")
        step = totp.match(row.secret, entered, row.last_step)
        used = totp.digest(entered)
        if step or (row.confirmed and used in row.backups.split()):
            first = not row.confirmed
            codes = totp.backup_codes() if first else []
            if first:
                row.confirmed, row.backups = True, " ".join(map(totp.digest, codes))
            if step:
                row.last_step = step
            else:
                row.backups = " ".join(b for b in row.backups.split() if b != used)
                messages.info(request, f"Backup code used. {len(row.backups.split())} left.")
            row.save()
            cache.delete(tries)
            request.session.cycle_key()
            request.session["two_step"] = user.pk
            if first:
                return render(request, "desk/backup_codes.html", {"codes": codes})
            return redirect("home")
        cache.set(tries, cache.get(tries, 0) + 1, 900)
        messages.error(request, "That code is not correct. Check that the phone's time is set automatically.")
    context = {"setup": not row.confirmed}
    if not row.confirmed:
        context.update(secret=row.secret, qr=qr(totp.uri(row.secret, user.username, "Tax Update Desk")))
    return render(request, "desk/two_step.html", context)
