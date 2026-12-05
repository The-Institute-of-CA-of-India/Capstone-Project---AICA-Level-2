from django import forms
from django.contrib.auth.forms import UserCreationForm
from .models import Client, Summary, Template, Update

class DateInput(forms.DateInput):
    def __init__(self):
        super().__init__(format="%d-%m-%Y", attrs={"placeholder": "DD-MM-YYYY"})

class IndianDates:
    """All date boxes accept DD-MM-YYYY, whatever the computer's regional setting."""
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            if isinstance(field, forms.DateField):
                field.input_formats = ["%d-%m-%Y", "%d/%m/%Y"]
                field.error_messages["invalid"] = "Enter the date as DD-MM-YYYY."

class SummaryForm(IndianDates, forms.ModelForm):
    class Meta:
        model = Summary
        exclude = ["update", "drafted", "warnings", "approved", "approved_by", "approved_at"]
        widgets = {"due_date": DateInput(), **{f: forms.Textarea(attrs={"rows": 3}) for f in
                   ["old_position", "new_position", "affected", "action", "impact_reason",
                    "learning_points", "plain_summary"]}}

class ManualForm(IndianDates, forms.ModelForm):
    class Meta:
        model = Update
        fields = ["head", "authority", "type", "number", "subject", "act", "issue_date",
                  "official_link", "pdf", "industries"]
        widgets = {"issue_date": DateInput(), "industries": forms.CheckboxSelectMultiple()}
    def clean_pdf(self):
        f = self.cleaned_data.get("pdf")
        if f:
            head = f.read(5); f.seek(0)
            if head != b"%PDF-" or f.size > 20 * 1024 * 1024:
                raise forms.ValidationError("Upload a PDF file of up to 20 MB.")
        return f
    def clean(self):
        data = super().clean()
        if not data.get("pdf") and not data.get("official_link") and "pdf" not in self.errors:
            raise forms.ValidationError("Add a PDF or an official link.")
        return data

class ClientForm(IndianDates, forms.ModelForm):
    email = forms.EmailField(required=False)
    mobile = forms.RegexField(r"^\d{10,13}$", required=False, help_text="Digits only, with 91 in front")
    class Meta:
        model = Client
        fields = ["name", "email", "mobile", "profiles", "consent_email", "consent_whatsapp",
                  "consent_method", "opted_out"]
        widgets = {"profiles": forms.CheckboxSelectMultiple(), "consent_email": DateInput(),
                   "consent_whatsapp": DateInput(), "opted_out": DateInput()}
    def clean(self):
        d = super().clean()
        if (d.get("consent_email") or d.get("consent_whatsapp")) and not d.get("consent_method"):
            self.add_error("consent_method", "Record how consent was obtained.")
        return d

class TemplateForm(forms.ModelForm):
    class Meta:
        model = Template
        exclude = ["kind"]
        widgets = {f: forms.Textarea(attrs={"rows": r}) for f, r in
                   [("opening", 3), ("item", 12), ("signature", 3), ("disclaimer", 3)]}

class TeamForm(UserCreationForm):
    is_admin = forms.BooleanField(required=False, label="Admin (CA/Partner)")
    def save(self, commit=True):
        user = super().save(commit=False)
        user.is_staff = self.cleaned_data["is_admin"]
        user.save()
        return user
