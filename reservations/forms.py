"""Module 4 - forms with input validation (errors appear under the field)."""
import re

from django import forms

from .models import MAX_SEATS_PER_BOOKING, ReservationStatus
from .services import ReservationError, check_can_book, normalize_ticket_code


class SeatsForm(forms.Form):
    """Book seats on a trip, or change the seats of a pending request."""

    seats = forms.IntegerField(
        label="Number of seats",
        min_value=1,
        max_value=MAX_SEATS_PER_BOOKING,
        initial=1,
        error_messages={
            "required": "Enter the number of seats.",
            "invalid": "Enter a whole number.",
            "min_value": "Choose at least 1 seat.",
            "max_value": f"You can book at most {MAX_SEATS_PER_BOOKING} seats at once.",
        },
        widget=forms.NumberInput(attrs={"inputmode": "numeric", "min": 1, "max": MAX_SEATS_PER_BOOKING}),
    )

    def __init__(self, *args, trip, user, reservation=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.trip, self.user, self.reservation = trip, user, reservation
        if reservation is not None and not self.is_bound:
            self.initial["seats"] = reservation.seats

    def clean_seats(self):
        seats = self.cleaned_data["seats"]
        try:
            check_can_book(self.user, self.trip, seats, ignore=self.reservation)
        except ReservationError as error:
            raise forms.ValidationError(str(error))
        return seats

    def full_clean(self):
        super().full_clean()
        if "seats" in self.errors:
            self.fields["seats"].widget.attrs.update(
                {"aria-invalid": "true", "aria-describedby": "id_seats_error"}
            )


class ReservationFilterForm(forms.Form):
    """Search + status filter for the lists."""

    q = forms.CharField(required=False, max_length=100)
    status = forms.ChoiceField(
        required=False,
        choices=[("", "All statuses")] + list(ReservationStatus.choices),
    )


# --------------------------------------------------------------------------- #
# Sprint 2 · advanced filters (admin list, exports) - same idea as users.forms.UserFilterForm
# --------------------------------------------------------------------------- #
SORT_CHOICES = [
    ("newest", "Newest booking first"),
    ("oldest", "Oldest booking first"),
    ("departure", "Departure: soonest first"),
    ("-departure", "Departure: latest first"),
    ("seats", "Most seats first"),
]


class ReservationAdvancedFilterForm(forms.Form):
    """Read from request.GET. A bad value is ignored by queries.filter_reservations, never an error page."""

    q = forms.CharField(required=False, max_length=100)
    status = forms.ChoiceField(required=False, choices=[("", "All statuses")] + list(ReservationStatus.choices))
    route = forms.CharField(required=False, max_length=100)
    driver = forms.CharField(required=False, max_length=100)
    date_from = forms.DateField(required=False, widget=forms.DateInput(attrs={"type": "date"}))
    date_to = forms.DateField(required=False, widget=forms.DateInput(attrs={"type": "date"}))
    seats = forms.IntegerField(required=False, min_value=1, max_value=MAX_SEATS_PER_BOOKING)
    sort = forms.ChoiceField(required=False, choices=SORT_CHOICES)

    def clean(self):
        data = super().clean()
        start, end = data.get("date_from"), data.get("date_to")
        if start and end and start > end:
            self.add_error("date_to", "The end date must be after the start date.")
        return data


class TicketCodeForm(forms.Form):
    """Sprint 2 · 4.4 - the driver types the 8-character code printed under the QR code."""

    code = forms.CharField(
        label="Ticket code", max_length=20,
        error_messages={"required": "Enter the ticket code."},
        widget=forms.TextInput(attrs={"class": "scan-code-input", "autocomplete": "off", "autocapitalize": "characters",
                                      "placeholder": "e.g. 9F3A1C7B", "maxlength": 20}),
    )

    def clean_code(self):
        code = normalize_ticket_code(self.cleaned_data["code"])
        if not re.fullmatch(r"[0-9A-F]{8}", code):
            raise forms.ValidationError("A ticket code has 8 characters: digits 0-9 and letters A-F.")
        return code
