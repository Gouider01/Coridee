"""Module 1 - User management · Sprint 2  ·  Owner: Alaaeddine Guouider

Queries shared by the users list, the statistics page and the exports, so that
what an administrator sees is exactly what they export.
"""
from django.db.models import Q
from django.db.models.functions import Lower

from .forms import UserFilterForm
from .models import User

SEARCH_FIELDS = ("first_name", "last_name", "email", "city")
SORT_ORDER = {
    "newest": ["-date_joined"],
    "oldest": ["date_joined"],
    "name": [Lower("last_name"), Lower("first_name")],
    "-name": [Lower("last_name").desc(), Lower("first_name").desc()],
}


def members():
    """Every account that still exists (deleted accounts are anonymised and kept out)."""
    return User.objects.filter(deleted_at__isnull=True)


def _search(people, q):
    """Advanced search: every word must match one of the fields (AND between words,
    OR between fields). Phone numbers are also matched with the spaces removed."""
    words = q.split()
    if not words:
        return people
    phone = Q(phone_number__icontains="".join(words))
    each_word = Q()
    for word in words:
        any_field = Q()
        for field in SEARCH_FIELDS:
            any_field |= Q(**{f"{field}__icontains": word})
        each_word &= any_field | Q(phone_number__icontains=word)
    return people.filter(each_word | phone)


def filter_users(params):
    """Turn the GET parameters into (queryset, form). A value that does not validate
    (unknown type, bad date…) is simply ignored instead of raising an error."""
    form = UserFilterForm(params or None)
    form.is_valid()
    data = getattr(form, "cleaned_data", {}) if form.is_bound else {}
    people = members().select_related("verified_by")

    people = _search(people, (data.get("q") or "").strip())
    if data.get("type"):
        people = people.filter(user_type=data["type"])
    if data.get("status"):
        people = people.filter(account_status=data["status"])
    if data.get("identity") == "verified":
        people = people.filter(identity_verified=True)
    elif data.get("identity") == "pending":
        people = people.filter(identity_verified=False).exclude(user_type=User.UserType.ADMINISTRATOR)
    if data.get("email") == "confirmed" and hasattr(User, "email_confirmed"):
        people = people.filter(email_confirmed=True)
    elif data.get("email") == "unconfirmed" and hasattr(User, "email_confirmed"):
        people = people.filter(email_confirmed=False)
    if data.get("city"):
        people = people.filter(city__icontains=data["city"].strip())
    if data.get("joined_from"):
        people = people.filter(date_joined__date__gte=data["joined_from"])
    if data.get("joined_to"):
        people = people.filter(date_joined__date__lte=data["joined_to"])

    return people.order_by(*SORT_ORDER.get(data.get("sort") or "newest"), "pk"), form


def active_filters(form):
    """[(label, shown value), …] for the filter chips above the list."""
    if not form.is_bound:
        return []
    chips = []
    for name, value in form.cleaned_data.items():
        if not value or name == "sort":
            continue
        field = form.fields[name]
        if hasattr(field, "choices"):
            value = dict(field.choices).get(value, value)
        elif hasattr(value, "strftime"):
            value = value.strftime("%d/%m/%Y")
        chips.append((field.label, value))
    return chips


def _month_starts(today, count=12):
    """First day of each of the last `count` months, oldest first (current month last)."""
    year, month = today.year, today.month
    starts = []
    for _ in range(count):
        starts.append(today.replace(year=year, month=month, day=1))
        month -= 1
        if month == 0:
            year, month = year - 1, 12
    return starts[::-1]


def user_stats():
    """Story 1.7 · figures for the statistics page and the PDF report."""
    from django.db.models import Count
    from django.db.models.functions import TruncMonth
    from django.utils import timezone

    T = User.UserType
    everyone = members()
    by_type = dict(everyone.order_by().values_list("user_type").annotate(n=Count("pk")))
    to_check = everyone.exclude(user_type=T.ADMINISTRATOR)
    verified = to_check.filter(identity_verified=True).count()
    needing_check = to_check.count()

    today = timezone.localdate()
    starts = _month_starts(today)
    rows = (everyone.filter(date_joined__date__gte=starts[0])
            .annotate(m=TruncMonth("date_joined")).order_by().values("m", "user_type").annotate(n=Count("pk")))
    per_month = {s: {T.PASSENGER: 0, T.DRIVER: 0, T.ADMINISTRATOR: 0} for s in starts}
    for row in rows:
        key = row["m"].date() if hasattr(row["m"], "date") else row["m"]
        if key in per_month:
            per_month[key][row["user_type"]] = row["n"]
    busiest = max([sum(v.values()) for v in per_month.values()] + [1])
    months = []
    for start, counts in per_month.items():
        total = sum(counts.values())
        months.append({
            "label": start.strftime("%b %y"), "total": total,
            "passengers": counts[T.PASSENGER], "drivers": counts[T.DRIVER], "administrators": counts[T.ADMINISTRATOR],
            "pct": round(100 * total / busiest),
            "parts": [(counts[t] * 100 / total if total else 0, css)
                      for t, css in ((T.PASSENGER, "c-passenger"), (T.DRIVER, "c-driver"), (T.ADMINISTRATOR, "c-admin"))],
        })

    cities = (everyone.exclude(city="").values("city").annotate(n=Count("pk")).order_by("-n", "city")[:5])
    return {
        "total": everyone.count(),
        "passengers": by_type.get(T.PASSENGER, 0),
        "drivers": by_type.get(T.DRIVER, 0),
        "administrators": by_type.get(T.ADMINISTRATOR, 0),
        "verified": verified,
        "pending": needing_check - verified,
        "verified_pct": round(100 * verified / needing_check) if needing_check else 0,
        "suspended": everyone.filter(account_status=User.AccountStatus.SUSPENDED).count(),
        "active": everyone.filter(account_status=User.AccountStatus.ACTIVE).count(),
        "this_month": months[-1]["total"],
        "months": months,
        "by_city": [(c["city"], c["n"]) for c in cities],
    }
