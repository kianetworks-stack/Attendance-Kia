import io

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.files.base import ContentFile
from django.db import transaction
from django.http import FileResponse
from django.shortcuts import get_object_or_404, redirect
from django.utils import timezone
from django.views.decorators.http import require_POST
from PIL import Image, ImageDraw, ImageFont, ImageOps, UnidentifiedImageError

from .models import Attendance, AttendancePhoto, Project, User
from .views import _coordinate, _is_manager

MAX_UPLOAD_MB = 15


def _font(size):
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def _add_stamp(image, lines):
    width, height = image.size
    size = max(14, width // 38)
    font = _font(size)
    pad = size // 2
    line_height = size + pad // 2
    bar_height = line_height * len(lines) + pad * 2

    overlay = Image.new("RGBA", image.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    draw.rectangle([0, height - bar_height, width, height], fill=(0, 0, 0, 170))
    y = height - bar_height + pad
    for line in lines:
        draw.text((pad, y), line, font=font, fill=(255, 255, 255, 255))
        y += line_height
    return Image.alpha_composite(image.convert("RGBA"), overlay).convert("RGB")


def _stamp_lines(kind_label, moment, lat, lng, user, project):
    local = timezone.localtime(moment)
    if lat is not None and lng is not None:
        place = f"Lat {lat:.6f}  Lng {lng:.6f}"
    else:
        place = "Location not available"
    who = str(user)
    if project is not None:
        who = f"{who} | {project.name[:40]}"
    return [
        f"{kind_label} | {local:%d %b %Y %H:%M:%S}",
        place,
        who,
    ]


def _prepare_photo(upload, lines):
    """Return a resized, stamped JPEG file, or None if there is no valid image."""
    if upload is None or upload.size > MAX_UPLOAD_MB * 1024 * 1024:
        return None
    try:
        image = Image.open(upload)
        image = ImageOps.exif_transpose(image)
        image = image.convert("RGB")
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError):
        return None
    image.thumbnail((1280, 1280))
    image = _add_stamp(image, lines)
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", quality=80)
    return ContentFile(buffer.getvalue(), name="photo.jpg")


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
    project_id = request.POST.get("project", "")
    if project_id.isdigit():
        project = Project.objects.filter(pk=project_id, is_active=True).first()

    is_field = user.work_type == User.WorkType.FIELD
    uploaded = request.FILES.get("photo")
    now = timezone.now()
    photo = _prepare_photo(
        uploaded, _stamp_lines("Check-in", now, lat, lng, user, project)
    )

    if is_field:
        if lat is None or lng is None:
            messages.error(
                request,
                "Location is required. Allow location access in your browser and try again.",
            )
            return redirect("home")
        if project is None:
            messages.error(request, "Please select a project.")
            return redirect("home")
        if photo is None:
            messages.error(
                request, "A selfie is required. Please take a photo and try again."
            )
            return redirect("home")
    elif uploaded is not None and photo is None:
        messages.error(request, "That photo could not be read. Please try again.")
        return redirect("home")

    with transaction.atomic():
        record = Attendance.objects.create(
            user=user,
            project=project,
            check_in=now,
            check_in_lat=lat,
            check_in_lng=lng,
        )
        if photo is not None:
            AttendancePhoto.objects.create(
                attendance=record, kind=AttendancePhoto.Kind.IN, image=photo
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

    is_field = user.work_type == User.WorkType.FIELD
    uploaded = request.FILES.get("photo")
    now = timezone.now()
    photo = _prepare_photo(
        uploaded, _stamp_lines("Check-out", now, lat, lng, user, record.project)
    )

    if is_field:
        if lat is None or lng is None:
            messages.error(
                request,
                "Location is required. Allow location access in your browser and try again.",
            )
            return redirect("home")
        if photo is None:
            messages.error(
                request, "A selfie is required. Please take a photo and try again."
            )
            return redirect("home")
    elif uploaded is not None and photo is None:
        messages.error(request, "That photo could not be read. Please try again.")
        return redirect("home")

    with transaction.atomic():
        record.check_out = now
        record.check_out_lat = lat
        record.check_out_lng = lng
        record.save()
        if photo is not None:
            AttendancePhoto.objects.create(
                attendance=record, kind=AttendancePhoto.Kind.OUT, image=photo
            )
    messages.success(request, "Checked out.")
    return redirect("home")


@login_required
def attendance_photo(request, pk):
    photo = get_object_or_404(
        AttendancePhoto.objects.select_related("attendance"), pk=pk
    )
    if photo.attendance.user_id != request.user.id and not _is_manager(request.user):
        raise PermissionDenied
    return FileResponse(photo.image.open("rb"), content_type="image/jpeg")