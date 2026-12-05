from datetime import datetime, timedelta
from functools import wraps
from django import forms as django_forms
from django.contrib import messages
from django.contrib.auth.models import User
from django.contrib.auth.views import LoginView
from django.core.cache import cache
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import Count, Q
from django.db.models.functions import TruncMonth
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.clickjacking import xframe_options_sameorigin
from django.views.decorators.http import require_POST
from urllib.parse import quote
from . import ai, forms, jobs, mailer, notify, sharing
from .models import (AUTHORITIES, IMPACTS, TYPES, Client, Note, SendLog, Source, Summary, Tag,
                     Template, TwoStep, Update, UserState)

def admin_only(view):
    @wraps(view)
    def inner(request, *a, **kw):
        if not request.user.is_staff:
            raise PermissionDenied
        return view(request, *a, **kw)
    return inner

class Login(LoginView):
    """Locks a user name for 15 minutes after 5 wrong passwords."""
    def _key(self):
        return "fail:" + self.request.POST.get("username", "").lower()
    def post(self, request, *a, **kw):
        if cache.get(self._key(), 0) >= 5:
            return HttpResponse("Too many wrong attempts. Try again after 15 minutes.", status=429)
        return super().post(request, *a, **kw)
    def form_invalid(self, form):
        cache.set(self._key(), cache.get(self._key(), 0) + 1, 900)
        return super().form_invalid(form)
    def form_valid(self, form):
        cache.delete(self._key())
        return super().form_valid(form)

GST_SOURCES = ["CBIC", "GSTN", "GST Council"]
GST_NOTICE = "The GST section is in the development phase."
PRESS_NOTICE = ("Press releases are not collected automatically. Please upload them manually "
                "(Upload button, available to the Admin).")

def gst_not_ready(request):
    messages.info(request, GST_NOTICE)
    return redirect("home")

def to_date(text):
    for pattern in ("%d-%m-%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(text.strip(), pattern).date()
        except ValueError:
            pass

def filtered(request, qs):
    g = request.GET
    tab = g.get("tab", "all")
    if tab in ("it", "gst"):
        qs = qs.filter(head=tab.upper())
    elif tab == "important":
        qs = qs.filter(userstate__user=request.user, userstate__important=True)
    elif tab == "due":
        qs = qs.filter(summary__due_date__gte=timezone.localdate()).order_by("summary__due_date")
    for word in g.get("q", "").split():
        s = "summary__"
        cond = Q(subject__icontains=word) | Q(number__icontains=word) | Q(pdf_text__icontains=word)
        for f in ["subject_line", "old_position", "new_position", "affected", "action", "sections",
                  "rules", "forms", "plain_summary"]:
            cond |= Q(**{s + f + "__icontains": word})
        named = UserState.objects.filter(user=request.user, nickname__icontains=word)
        cond |= Q(pk__in=named.values("update_id"))
        qs = qs.filter(cond)
    for param, field in [("authority", "authority"), ("type", "type"), ("impact", "summary__impact"),
                         ("section", "summary__sections__icontains"), ("industry", "industries__name")]:
        if g.get(param):
            qs = qs.filter(**{field: g[param]})
    for param, field in [("from", "issue_date__gte"), ("to", "issue_date__lte")]:
        d = to_date(g.get(param, ""))
        if d:
            qs = qs.filter(**{field: d})
    status = g.get("status")
    if status in ("approved", "pending"):
        qs = qs.filter(summary__approved=status == "approved")
    elif status == "read":
        qs = qs.filter(userstate__user=request.user, userstate__read=True)
    elif status == "unread":
        qs = qs.exclude(userstate__user=request.user, userstate__read=True)
    elif status in ("amended", "withdrawn"):
        qs = qs.filter(state=status)
    elif status == "manual":
        qs = qs.filter(needs_manual_review=True)
    return qs

def bars(rows):
    top = max((n for _, n in rows), default=1)
    return [(label, n, round(n * 100 / top)) for label, n in rows]

def home(request, pk=None):
    if request.GET.get("tab") == "gst" or request.GET.get("authority") in GST_SOURCES:
        return gst_not_ready(request)
    if request.GET.get("type") == "Press release":
        messages.info(request, PRESS_NOTICE)
    today = timezone.localdate()
    base = Update.objects.select_related("summary")
    items = list(filtered(request, base).distinct())
    states = {s.update_id: s for s in UserState.objects.filter(user=request.user)}
    for u in items:
        u.mine = states.get(u.id)
    selected = get_object_or_404(base, pk=pk) if pk else (items[0] if items else None)
    if selected:
        selected.mine = states.get(selected.id)
    cards = [("Today", base.filter(issue_date=today).count(), f"from={today:%d-%m-%Y}&to={today:%d-%m-%Y}"),
             ("This Week", base.filter(issue_date__gte=today - timedelta(days=today.weekday())).count(),
              f"from={today - timedelta(days=today.weekday()):%d-%m-%Y}"),
             ("High Impact", base.filter(summary__impact="High").count(), "impact=High"),
             ("Pending Review", base.filter(summary__approved=False).count(), "status=pending"),
             ("Upcoming Due Dates", base.filter(summary__due_date__gte=today).count(), "tab=due")]
    months = Update.objects.annotate(m=TruncMonth("issue_date")).values("m").annotate(n=Count("id")).order_by("m")
    by = lambda f: bars([(r[f], r["n"]) for r in Update.objects.values(f).annotate(n=Count("id")).order_by("-n")])
    query = request.GET.copy()
    query.pop("tab", None)
    return render(request, "desk/home.html", {
        "items": items, "u": selected, "opened": bool(pk), "cards": cards, "g": request.GET,
        "tabs": [("all", "All"), ("it", "Income Tax"), ("gst", "GST"), ("due", "Due Dates"), ("important", "★ My Important")],
        "tab": request.GET.get("tab", "all"), "query": query.urlencode(), "full_query": request.GET.urlencode(),
        "authorities": AUTHORITIES, "types": TYPES, "impacts": IMPACTS, "industries": Tag.objects.all(),
        "statuses": ["unread", "read", "pending", "approved", "amended", "withdrawn", "manual"],
        "charts": [("Updates by month", bars([(r["m"].strftime("%m-%Y"), r["n"]) for r in months][-12:])),
                   ("By source", by("authority")), ("By type", by("type"))],
        "sources": Source.objects.exclude(name__in=GST_SOURCES)})

def back(request, default="home"):
    url = request.POST.get("next", "")
    if url_has_allowed_host_and_scheme(url, {request.get_host()}):
        return redirect(url)
    return redirect(default)

@require_POST
def mark(request, pk, what):
    if what not in ("read", "important"):
        raise Http404
    state, _ = UserState.objects.get_or_create(user=request.user, update=get_object_or_404(Update, pk=pk))
    setattr(state, what, not getattr(state, what))
    state.save()
    return back(request)

@require_POST
def flag(request, pk):
    """Marks an update important for this user, with an optional easy-to-remember name."""
    state, _ = UserState.objects.get_or_create(user=request.user, update=get_object_or_404(Update, pk=pk))
    state.important = True
    state.nickname = request.POST.get("nickname", "").strip()[:80]
    state.save()
    return back(request)

@require_POST
def add_note(request, pk):
    u = get_object_or_404(Update, pk=pk)
    text = request.POST.get("text", "").strip()
    if text:
        Note.objects.create(update=u, author=request.user, text=text)
    return redirect("detail", pk)

@admin_only
def edit(request, pk):
    u = get_object_or_404(Update, pk=pk)
    form = forms.SummaryForm(request.POST or None, instance=u.summary)
    if request.method == "POST" and form.is_valid():
        s = form.save(commit=False)
        if form.changed_data:
            s.approved, s.approved_by, s.approved_at = False, None, None
        s.save()
        messages.success(request, "Saved. Changed summaries need approval.")
        return redirect("detail", pk)
    return render(request, "desk/form.html", {"form": form, "title": "Edit summary", "subtitle": u.subject, "u": u})

@admin_only
@require_POST
def approve(request, pk):
    u = get_object_or_404(Update, pk=pk)
    s = u.summary
    if (u.needs_manual_review or s.warnings) and not request.POST.get("checked"):
        messages.error(request, "Tick the box to confirm you checked the PDF yourself.")
    else:
        s.approved, s.approved_by, s.approved_at = True, request.user, timezone.now()
        s.save()
        messages.success(request, "Summary approved.")
    return redirect("detail", pk)

@admin_only
def upload(request):
    if request.method == "POST" and request.POST.get("head") == "GST":
        return gst_not_ready(request)
    form = forms.ManualForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        u = form.save(commit=False)
        if u.pdf:
            u.pdf_text, u.needs_manual_review = sharing.read_pdf(u.pdf.file)
            u.pdf.file.seek(0)
        else:
            u.needs_manual_review = True
        u.save()
        form.save_m2m()
        Summary.objects.create(update=u, subject_line=u.subject)
        messages.success(request, "Added. Use AI draft on this page, or fill the summary by hand.")
        return redirect("detail", u.pk)
    return render(request, "desk/form.html", {"form": form, "title": "Upload PDF or link", "multipart": True})

@xframe_options_sameorigin
def pdf(request, pk):
    u = get_object_or_404(Update, pk=pk)
    if not u.pdf:
        raise Http404
    return FileResponse(u.pdf.open("rb"), content_type="application/pdf")

@admin_only
@require_POST
def attach(request, pk):
    u = get_object_or_404(Update, pk=pk)
    f = request.FILES.get("pdf")
    if not f or f.size > 20 * 1024 * 1024 or f.read(5) != b"%PDF-":
        messages.error(request, "Choose a PDF file of up to 20 MB.")
    else:
        f.seek(0)
        u.pdf_text, u.needs_manual_review = sharing.read_pdf(f)
        f.seek(0)
        u.pdf.save(f"attached-{u.pk}.pdf", f)
        Summary.objects.filter(update=u).update(approved=False, approved_by=None, approved_at=None)
        messages.success(request, "PDF attached.")
    return redirect("detail", pk)

@admin_only
@require_POST
def ai_draft(request, pk):
    u = get_object_or_404(Update, pk=pk)
    try:
        ai.draft(u)
        messages.success(request, "AI draft ready. Check it against the PDF before approving.")
    except ai.AIError as e:
        messages.error(request, str(e))
    return redirect("detail", pk)

@admin_only
def ai_manual(request, pk):
    """Free fallback: copy the prompt into any AI chat and paste the reply back."""
    u = get_object_or_404(Update, pk=pk)
    reply = request.POST.get("reply", "")
    if request.method == "POST":
        try:
            ai.apply(u, reply)
            messages.success(request, "Draft saved. Check it against the PDF before approving.")
            return redirect("detail", pk)
        except ai.AIError as e:
            messages.error(request, str(e))
    return render(request, "desk/ai.html", {"u": u, "prompt": ai.build_prompt(u), "reply": reply})

@admin_only
@require_POST
def check_now(request):
    jobs.wake.set()
    messages.success(request, "Check requested. Refresh the page in a few minutes.")
    return redirect("home")

def dispatch(request, kind, channel, people, updates, subject, body, test):
    """Sends email, or prepares WhatsApp messages for the user to send by hand. Returns (done, failed)."""
    def personal(name):
        text = body.replace("{client_name}", name)
        if kind == "client" and channel == "email":
            text += "\n\nTo stop receiving these updates, reply to this email with STOP."
        return text
    def record(client, name, result):
        log = SendLog.objects.create(client=client, recipient=name, channel=channel, subject=subject,
                                     body=personal(name), by=request.user, result=result[:60])
        log.updates.set(updates)
    if channel == "whatsapp":
        for client, name, _ in people:
            record(client, name, WA_PENDING)
        return len(people), 0
    files = mailer.official_pdfs(updates) if request.POST.get("attach") else []
    done = failed = 0
    with mailer.connection() as send:
        for client, name, address in people:
            try:
                send(address, ("[TEST] " if test else "") + subject, personal(name), files)
            except mailer.MailError as e:
                failed += 1
                record(client, name, f"Failed: {e}")
            else:
                done += 1
                if not test:
                    record(client, name, "Sent")
    if test and failed:
        raise mailer.MailError("The test email could not be sent. See the send log.")
    return done, failed

def chosen_updates(request):
    ids = [i for i in request.GET.getlist("id") + request.POST.getlist("id") if i.isdigit()]
    return list(Update.objects.select_related("summary").filter(pk__in=ids))

@admin_only
def share(request):
    kind = "staff" if request.GET.get("kind", request.POST.get("kind")) == "staff" else "client"
    updates = chosen_updates(request)
    if not updates:
        messages.error(request, "Select at least one update.")
        return redirect("home")
    blocked = [u for u in updates if kind == "client" and not u.summary.approved]
    if blocked:
        return render(request, "desk/blocked.html", {"blocked": blocked, "ids": updates}, status=403)
    template = get_object_or_404(Template, kind=kind)
    subject, body = sharing.compose(template, updates)
    comments = ""
    if request.method == "POST":
        subject = request.POST.get("subject", subject)[:200]
        body = request.POST.get("body", body).replace("\r\n", "\n")
        comments = request.POST.get("comments", "").replace("\r\n", "\n")
        raw_body, body = body, sharing.add_comments(body, comments)
        if request.POST.get("do") == "pdf":
            response = HttpResponse(sharing.make_pdf(subject, body.replace("{client_name}", "Client")),
                                    content_type="application/pdf")
            response["Content-Disposition"] = 'attachment; filename="tax-update.pdf"'
            return response
        channel = "whatsapp" if request.POST.get("channel") == "whatsapp" else "email"
        test = request.POST.get("do") == "test"
        if kind == "client":
            ids = [i for i in request.POST.getlist("client") if i.isdigit()]
            people = [(c, c.name, c.email if channel == "email" else c.mobile)
                      for c in Client.objects.filter(pk__in=ids, is_sample=False) if c.can_receive(channel)]
        else:
            ids = [i for i in request.POST.getlist("staff") if i.isdigit()]
            people = [(None, s.username, s.email) for s in User.objects.filter(pk__in=ids, is_active=True)
                      if channel == "whatsapp" or s.email]
        problem = None
        if any(u.is_sample for u in updates):
            problem = "Sample updates cannot be sent."
        elif test:
            channel, people = "email", [(None, request.user.username, request.user.email)]
            if not request.user.email:
                problem = "Add your email address on the Team page first."
        elif not people:
            problem = "No eligible recipient selected for this channel."
        elif len(people) > 100:
            problem = "Select 100 recipients or fewer at a time."
        if not problem:
            try:
                done, failed = dispatch(request, kind, channel, people, updates, subject, body, test)
            except mailer.MailError as e:
                problem = str(e)
        if problem:
            messages.error(request, problem)
            body = raw_body
        elif test:
            messages.success(request, f"Test email sent to {request.user.email} only.")
            body = raw_body
        else:
            if kind == "client" and len(updates) == 1:
                chosen = [i for i in request.POST.getlist("industry") if i.isdigit()]
                if chosen:
                    updates[0].industries.set(Tag.objects.filter(pk__in=chosen))
            if channel == "whatsapp":
                messages.success(request, f"{done} WhatsApp message(s) prepared. Open each one below, press send "
                                          "in WhatsApp, then mark it sent.")
            else:
                messages.success(request, f"Email sent to {done} recipient(s).")
                if failed:
                    messages.error(request, f"{failed} email(s) failed. See the send log.")
            return redirect("log")
    if request.method == "POST":
        industries = {int(i) for i in request.POST.getlist("industry") if i.isdigit()}
        ticked = {int(i) for i in request.POST.getlist("client") if i.isdigit()}
    else:
        industries = {t.id for u in updates for t in u.industries.all()}
        ticked = None
    clients = list(Client.objects.prefetch_related("profiles"))
    for c in clients:
        ids = [p.id for p in c.profiles.all()]
        c.industry_ids = " ".join(map(str, ids))
        c.email_ok, c.wa_ok = c.can_receive("email"), c.can_receive("whatsapp")
        matched = bool(industries.intersection(ids))
        c.ticked = c.pk in ticked if ticked is not None else matched and c.email_ok
    return render(request, "desk/share.html", {
        "kind": kind, "updates": updates, "subject": subject, "body": body, "clients": clients,
        "comments": comments, "tags": Tag.objects.all(), "chosen": industries,
        "all_clients": bool(request.POST.get("all_clients")),
        "channel": request.POST.get("channel", "email"), "team": User.objects.filter(is_active=True)})

def download(request, pk):
    """Internal study copy, available to every signed-in user."""
    u = get_object_or_404(Update.objects.select_related("summary"), pk=pk)
    subject, body = sharing.compose(get_object_or_404(Template, kind="staff"), [u])
    response = HttpResponse(sharing.make_pdf(subject, body.replace("{client_name}", "Team")),
                            content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="update-{u.pk}-internal.pdf"'
    return response

@admin_only
def clients(request):
    return render(request, "desk/clients.html", {"clients": Client.objects.prefetch_related("profiles")})

@admin_only
def client_edit(request, pk=None):
    obj = get_object_or_404(Client, pk=pk) if pk else None
    if request.method == "POST" and obj and request.POST.get("do") == "delete":
        obj.delete()
        messages.success(request, "Client deleted. Past send log entries keep the name and message.")
        return redirect("clients")
    form = forms.ClientForm(request.POST or None, instance=obj)
    if request.method == "POST" and form.is_valid():
        form.save()
        return redirect("clients")
    return render(request, "desk/form.html", {"form": form, "title": "Client", "deletable": bool(obj)})

@admin_only
def templates(request, kind="client"):
    obj = get_object_or_404(Template, kind=kind)
    form = forms.TemplateForm(request.POST or None, instance=obj)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Template saved.")
        return redirect("template", kind)
    return render(request, "desk/form.html", {"form": form, "title": f"{obj.get_kind_display()} template",
                                              "template_help": True})

WA_PENDING = "Prepared for WhatsApp - not yet sent"

@admin_only
def log(request):
    rows = list(SendLog.objects.select_related("by", "client").prefetch_related("updates__summary")[:300])
    for r in rows:
        if r.result != WA_PENDING:
            continue
        r.pending = True
        if r.client is None and r.updates.all() and r.recipient in set(User.objects.values_list("username", flat=True)):
            number = ""
        elif r.client and r.client.can_receive("whatsapp") and all(u.summary.approved for u in r.updates.all()):
            number = "".join(ch for ch in r.client.mobile if ch.isdigit())
            number = "91" + number if len(number) == 10 else number
        else:
            r.blocked = True
            continue
        r.link = f"https://wa.me/{number}?text={quote(r.body)}"
    return render(request, "desk/log.html", {"rows": rows})

@admin_only
@require_POST
def log_sent(request, pk):
    r = get_object_or_404(SendLog, pk=pk, result=WA_PENDING)
    r.result = f"Sent by WhatsApp (confirmed {timezone.localtime():%d-%m %H:%M})"
    r.save()
    return redirect("log")

@admin_only
def alerts(request):
    if request.method == "POST":
        try:
            if not request.user.email:
                raise mailer.MailError("Add your email address on the Team page first.")
            now = timezone.now()
            n = notify.digest("On-demand", now - timedelta(days=7), now, [request.user], by=request.user)
            messages.success(request, f"Sent to {request.user.email}: {n} update(s).")
        except mailer.MailError as e:
            messages.error(request, str(e))
        return redirect("alerts")
    cfg = mailer.config()
    return render(request, "desk/alerts.html", {"address": cfg and cfg[0], "people": notify.team(), "state": notify.load()})

@admin_only
def team(request):
    form = forms.TeamForm(request.POST or None)
    if request.method == "POST":
        toggle = request.POST.get("toggle", "")
        if toggle.isdigit():
            other = get_object_or_404(User, pk=toggle)
            if other != request.user:
                other.is_active = not other.is_active
                other.save()
            return redirect("team")
        person = request.POST.get("person", "")
        if person.isdigit():
            field = django_forms.EmailField(required=False)
            try:
                email = field.clean(request.POST.get("email", ""))
            except ValidationError:
                messages.error(request, "Enter a valid email address.")
            else:
                User.objects.filter(pk=person).update(email=email)
                messages.success(request, "Email saved.")
            return redirect("team")
        reset = request.POST.get("reset", "")
        if reset.isdigit() and int(reset) != request.user.pk:
            TwoStep.objects.filter(user_id=reset).delete()
            messages.success(request, "Two-step sign-in reset. The person sets it up at the next sign-in.")
            return redirect("team")
        if form.is_valid():
            form.save()
            return redirect("team")
    return render(request, "desk/team.html", {"form": form, "people": User.objects.order_by("username")})
