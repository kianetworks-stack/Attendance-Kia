from django import forms
from django.utils import timezone

from .models import Expense, Project

MAX_RECEIPT_MB = 10


class ExpenseForm(forms.ModelForm):
    class Meta:
        model = Expense
        fields = [
            "project", "category", "amount", "expense_date", "description", "receipt",
        ]
        widgets = {
            "expense_date": forms.DateInput(
                format="%Y-%m-%d", attrs={"type": "date"}
            ),
            "receipt": forms.ClearableFileInput(attrs={"accept": "image/*"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["project"].queryset = Project.objects.filter(
            is_active=True
        ).order_by("name")
        self.fields["project"].required = False
        self.fields["project"].empty_label = "No project"

    def clean_amount(self):
        amount = self.cleaned_data["amount"]
        if amount <= 0:
            raise forms.ValidationError("Amount must be more than zero.")
        return amount

    def clean_expense_date(self):
        value = self.cleaned_data["expense_date"]
        if value > timezone.localdate():
            raise forms.ValidationError("The date cannot be in the future.")
        return value

    def clean_receipt(self):
        receipt = self.cleaned_data["receipt"]
        if receipt.size > MAX_RECEIPT_MB * 1024 * 1024:
            raise forms.ValidationError(
                f"The photo must be smaller than {MAX_RECEIPT_MB} MB."
            )
        return receipt