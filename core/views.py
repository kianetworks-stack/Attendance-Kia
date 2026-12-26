import csv
from datetime import date, timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .models import Attendance, Project, User


def _coordinate(value, limit):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if -limit <= number <= limit:
        return number
    return None


@login_required
def home(request):
    open_record = Attendance.objects.filter(
        user=request.user, check_out__isnull=True
    ).first()
    context = {
        "open_record": open_record,
        "recent": Attendance.objects.filter(user=request.user)[:10],
        "projects": Project.objects.filter(is_active=True).order_by("name"),
        "is_field": request.user.work_type == User.WorkType.FIELD,
         "is_manager": _is_manager(request.user),
    }
    return render(request, "core/home.html", context)


@login_required
@require_POST
def check_in(request):
    user = request.user
    if Attendance.objects.filter(user=user, check_out__isnull=True).exists():
        messages.error(request, "You are already checked in.")
        return redirect("home")

    lat = _coordinate(request.POST.get("lat"), 90)
    lng = _coordinate(request.POST.get("lng"), 180)

    project = None
    project_id = request.POST.get("project")
    if project_id:
        project = Project.objects.filter(pk=project_id, is_active=True).first()

    if user.work_type == User.WorkType.FIELD:
        if lat is None or lng is None:
            messages.error(
                request,
                "Location is required. Allow location access in your browser and try again.",
            )
            return redirect("home")
        if project is None:
            messages.error(request, "Please select a project.")
            return redirect("home")

    Attendance.objects.create(
        user=user,
        project=project,
        check_in=timezone.now(),
        check_in_lat=lat,
        check_in_lng=lng,
    )
    messages.success(request, "Checked in.")
    return redirect("home")


@login_required
@require_POST
def check_out(request):
    user = request.user
    record = Attendance.objects.filter(user=user, check_out__isnull=True).first()
    if record is None:
        messages.error(request, "You are not checked in.")
        return redirect("home")

    lat = _coordinate(request.POST.get("lat"), 90)
    lng = _coordinate(request.POST.get("lng"), 180)

    if user.work_type == User.WorkType.FIELD and (lat is None or lng is None):
        messages.error(
            request,
            "Location is required. Allow location access in your browser and try again.",
        )
        return redirect("home")

    record.check_out = timezone.now()
    record.check_out_lat = lat
    record.check_out_lng = lng
    record.save()
    messages.success(request, "Checked out.")
    return redirect("home")
def _is_manager(user):
        return user.is_superuser or user.role in (User.Role.MANAGER, User.Role.ADMIN)


def _require_manager(user):
    if not _is_manager(user):
        raise PermissionDenied


@login_required
def team(request):
    _require_manager(request.user)
    try:
        day = date.fromisoformat(request.GET.get("date", ""))
    except ValueError:
        day = timezone.localdate()

    records = Attendance.objects.filter(check_in__date=day).select_related(
        "user", "project"
    )
    by_user = {}
    for record in records:
        by_user.setdefault(record.user_id, []).append(record)

    rows = []
    people = User.objects.filter(is_active=True, is_superuser=False).order_by(
        "first_name", "username"
    )
    for person in people:
        recs = by_user.get(person.id, [])
        if not recs:
            status = "Absent"
        elif any(r.check_out is None for r in recs):
            status = "Checked in"
        else:
            status = "Checked out"
        worked = sum(
            ((r.check_out - r.check_in) for r in recs if r.check_out), timedelta()
        )
        rows.append(
            {
                "person": person,
                "status": status,
                "records": recs,
                "hours": round(worked.total_seconds() / 3600, 2),
            }
        )

    present = sum(1 for row in rows if row["status"] != "Absent")
    context = {
        "day": day,
        "rows": rows,
        "present": present,
        "absent": len(rows) - present,
        "total": len(rows),
    }
    return render(request, "core/team.html", context)


@login_required
def export_month(request):
    _require_manager(request.user)
    try:
        year, month = (int(part) for part in request.GET.get("month", "").split("-"))
        start = date(year, month, 1)
    except ValueError:
        start = timezone.localdate().replace(day=1)
    end = (start.replace(day=28) + timedelta(days=4)).replace(day=1)

    records = (
        Attendance.objects.filter(check_in__date__gte=start, check_in__date__lt=end)
        .select_related("user", "project")
        .order_by("user__username", "check_in")
    )

    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = (
        f'attachment; filename="attendance_{start:%Y-%m}.csv"'
    )
    response.write("\ufeff")  # lets Excel read non-English names correctly
    writer = csv.writer(response)
    writer.writerow(
        [
            "Employee", "Username", "Date", "Project", "Check in", "Check out",
            "Hours", "Check-in lat", "Check-in lng", "Check-out lat", "Check-out lng",
        ]
    )
    for r in records:
        cin = timezone.localtime(r.check_in)
        cout = timezone.localtime(r.check_out) if r.check_out else None
        hours = (
            round((r.check_out - r.check_in).total_seconds() / 3600, 2)
            if r.check_out
            else ""
        )
        writer.writerow(
            [
                str(r.user),
                r.user.username,
                cin.strftime("%Y-%m-%d"),
                r.project.name if r.project else "",
                cin.strftime("%H:%M"),
                cout.strftime("%H:%M") if cout else "",
                hours,
                r.check_in_lat if r.check_in_lat is not None else "",
                r.check_in_lng if r.check_in_lng is not None else "",
                r.check_out_lat if r.check_out_lat is not None else "",
                r.check_out_lng if r.check_out_lng is not None else "",
            ]
        )
    return response