from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import Attendance, Expense, Notification, Project, User


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    fieldsets = UserAdmin.fieldsets + (
        ("Work details", {"fields": ("role", "work_type", "phone", "line_manager")}),
    )
    add_fieldsets = UserAdmin.add_fieldsets + (
        ("Work details", {"fields": ("role", "work_type", "phone", "line_manager")}),
    )
    list_display = (
        "username", "first_name", "last_name", "role", "work_type",
        "line_manager", "is_active",
    )
    list_filter = ("role", "work_type", "is_active")


@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    list_display = ("name", "is_active")
    list_filter = ("is_active",)


@admin.register(Attendance)
class AttendanceAdmin(admin.ModelAdmin):
    list_display = ("user", "project", "check_in", "check_out")
    list_filter = ("project", "user")
    date_hierarchy = "check_in"


@admin.register(Expense)
class ExpenseAdmin(admin.ModelAdmin):
    list_display = (
        "user", "amount", "approved_amount", "category", "project", "status",
        "expense_date",
    )
    list_filter = ("status", "category", "project")
    date_hierarchy = "expense_date"


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ("user", "message", "is_read", "created_at")
    list_filter = ("is_read",)