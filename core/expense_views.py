import csv
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Sum
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from .forms import ExpenseForm
from .models import Expense, User
from .notifications import notify
from .views import _require_manager


def _sees_all(user):
    return user.is_superuser or user.role == User.Role.ADMIN


def _reviewable(user):
    claims = Expense.objects.select_related("user", "project", "reviewed_by")
    if _sees_all(user):
        return claims
    return claims.filter(user__line_manager=user)


@login_required
def my_expenses(request):
    manager = request.user.line_manager
    if request.method == "POST":
        if manager is None:
            messages.error(
                request,
                "No line manager is assigned to you yet. Please ask the admin to assign one.",
            )
            return redirect("my_expenses")
        form = ExpenseForm(request.POST, request.FILES)
        if form.is_valid():
            expense = form.save(commit=False)
            expense.user = request.user
            expense.save()
            notify(
                manager,
                f"{request.user} submitted an expense claim of {expense.amount} "
                f"({expense.get_category_display()}).",
                reverse("review_expenses"),
            )
            messages.success(request, f"Expense submitted to {manager} for approval.")
            return redirect("my_expenses")
    else:
        form = ExpenseForm(initial={"expense_date": timezone.localdate()})

    claims = Expense.objects.filter(user=request.user).select_related("project")[:50]
    return render(request, "core/expenses.html", {"form": form, "claims": claims})


@login_required
def review_expenses(request):
    _require_manager(request.user)
    status = request.GET.get("status", Expense.Status.PENDING)
    claims = _reviewable(request.user)
    if status in Expense.Status.values:
        claims = claims.filter(status=status)
    pending_total = (
        _reviewable(request.user)
        .filter(status=Expense.Status.PENDING)
        .aggregate(total=Sum("amount"))["total"]
        or 0
    )
    context = {
        "claims": claims[:100],
        "status": status,
        "statuses": Expense.Status.choices,
        "pending_total": pending_total,
        "month": timezone.localdate(),
    }
    return render(request, "core/expense_review.html", context)


@login_required
@require_POST
def decide_expense(request, pk):
    _require_manager(request.user)
    expense = get_object_or_404(_reviewable(request.user), pk=pk)

    if expense.user_id == request.user.id:
        messages.error(request, "You cannot review your own claim.")
        return redirect("review_expenses")
    if expense.status != Expense.Status.PENDING:
        messages.error(request, "This claim has already been reviewed.")
        return redirect("review_expenses")

    action = request.POST.get("action")
    note = request.POST.get("note", "").strip()[:300]
    label = expense.get_category_display()

    if action == "approve":
        raw = request.POST.get("approved_amount", "").strip()
        try:
            approved = Decimal(raw) if raw else expense.amount
            if not approved.is_finite():
                raise InvalidOperation
            approved = approved.quantize(Decimal("0.01"))
        except InvalidOperation:
            messages.error(request, "Enter a valid approved amount.")
            return redirect("review_expenses")
        if approved <= 0 or approved > expense.amount:
            messages.error(
                request,
                "The approved amount must be more than 0 and not above the claimed "
                "amount. To refuse the whole claim, use Reject.",
            )
            return redirect("review_expenses")
        if approved < expense.amount and not note:
            messages.error(request, "Please give a reason for the deduction.")
            return redirect("review_expenses")

        expense.status = Expense.Status.APPROVED
        expense.approved_amount = approved
        if approved < expense.amount:
            text = (
                f"Your expense claim of {expense.amount} ({label}) was approved for "
                f"{approved} after a deduction of {expense.amount - approved}. "
                f"Reason: {note}"
            )
        else:
            text = f"Your expense claim of {expense.amount} ({label}) was approved in full."

    elif action == "reject":
        if not note:
            messages.error(request, "Please add a reason when rejecting a claim.")
            return redirect("review_expenses")
        expense.status = Expense.Status.REJECTED
        expense.approved_amount = None
        text = f"Your expense claim of {expense.amount} ({label}) was rejected. Reason: {note}"

    else:
        messages.error(request, "Unknown action.")
        return redirect("review_expenses")

    expense.reviewed_by = request.user
    expense.reviewed_at = timezone.now()
    expense.review_note = note
    expense.save()
    notify(expense.user, text, reverse("my_expenses"))
    messages.success(request, f"Claim {expense.get_status_display().lower()}.")
    return redirect("review_expenses")


@login_required
def receipt(request, pk):
    expense = get_object_or_404(Expense, pk=pk)
    if expense.user_id != request.user.id:
        if not _reviewable(request.user).filter(pk=pk).exists():
            raise PermissionDenied
    if not expense.receipt:
        raise Http404
    return FileResponse(expense.receipt.open("rb"))


@login_required
def export_expenses(request):
    _require_manager(request.user)
    try:
        year, month = (int(part) for part in request.GET.get("month", "").split("-"))
        start = date(year, month, 1)
    except ValueError:
        start = timezone.localdate().replace(day=1)
    end = (start.replace(day=28) + timedelta(days=4)).replace(day=1)

    claims = (
        _reviewable(request.user)
        .filter(expense_date__gte=start, expense_date__lt=end)
        .order_by("user__username", "expense_date")
    )

    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = (
        f'attachment; filename="expenses_{start:%Y-%m}.csv"'
    )
    response.write("\ufeff")
    writer = csv.writer(response)
    writer.writerow(
        [
            "Employee", "Username", "Date", "Project", "Category", "Claimed amount",
            "Approved amount", "Deduction", "Status", "Description", "Reviewed by",
            "Manager note",
        ]
    )
    for c in claims:
        writer.writerow(
            [
                str(c.user),
                c.user.username,
                c.expense_date.isoformat(),
                c.project.name if c.project else "",
                c.get_category_display(),
                c.amount,
                c.approved_amount if c.approved_amount is not None else "",
                c.deduction if c.deduction is not None else "",
                c.get_status_display(),
                c.description,
                str(c.reviewed_by) if c.reviewed_by else "",
                c.review_note,
            ]
        )
    return response