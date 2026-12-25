"""Module 1 - User management  ·  Owner: Alaaeddine Guouider  ·  Branch: Gestion-Utilisateurs"""
from functools import wraps

from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.http import FileResponse, Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.views.decorators.http import require_POST

from trips.services import close_user_activity

from .forms import (
    AdminUserForm,
    CreateAdminForm,
    DeleteAccountForm,
    LoginForm,
    ProfileForm,
    SignUpForm,
    StyledPasswordChangeForm,
    StyledPasswordResetForm,
    StyledSetPasswordForm,
    SuspendForm,
)
from . import exports
from .ai import chatbot, risk
from .emails import send_confirmation, user_from_token
from .models import User
from .queries import active_filters, filter_users, members, user_stats


def admin_required(view):
    """Logged-in administrators only; everyone else gets the 403 page."""

    @wraps(view)
    @login_required
    def wrapper(request, *args, **kwargs):
        if not request.user.is_administrator:
            raise PermissionDenied
        return view(request, *args, **kwargs)

    return wrapper


def _not_self(request, person, action):
    if person.pk == request.user.pk:
        messages.error(request, f"You cannot {action} your own account.")
        return False
    return True


# --------------------------------------------------------------------------- #
# Visitor
# --------------------------------------------------------------------------- #
def signup(request):
    if request.user.is_authenticated:
        return redirect("users:profile")
    form = SignUpForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        user.mark_email_unconfirmed()                   # story 1.4: the visitor proves the address
        send_confirmation(request, user)
        user.check_faces()                              # story 1.8: helps the administrator verify faster
        login(request, user, backend="django.contrib.auth.backends.ModelBackend")
        messages.success(request, f"Welcome to CoRide, {user.first_name}! Your account is ready. "
                                  "Our team will check your ID soon. Confirm your e-mail with the link we sent you.")
        return redirect("users:profile")
    return render(request, "users/signup.html", {"form": form})


class LoginView(auth_views.LoginView):
    template_name = "users/login.html"
    authentication_form = LoginForm
    redirect_authenticated_user = True


class LogoutView(auth_views.LogoutView):
    next_page = reverse_lazy("home")

    def post(self, request, *args, **kwargs):
        response = super().post(request, *args, **kwargs)
        messages.info(request, "You are logged out. See you on the road!")
        return response


# ---- Story 1.10 · help chatbot, open to visitors too ------------------------------
@require_POST
def help_ask(request):
    if "open" in request.POST:                          # the chat was just opened: prepare the model
        chatbot.warm_up()
        return HttpResponse(status=204)
    question = (request.POST.get("question") or "").strip()[:chatbot.MAX_QUESTION]
    if not question:
        return JsonResponse({"error": "Type a question first."}, status=400)
    return JsonResponse(chatbot.answer(question, request.user))


# --------------------------------------------------------------------------- #
# My account
# --------------------------------------------------------------------------- #
@login_required
def profile(request):
    user = request.user
    fire_seal = False
    if user.identity_verified and user.verified_at:
        # Play the firing animation once per verification.
        stamp = user.verified_at.isoformat()
        if request.session.get("seal_seen") != stamp:
            request.session["seal_seen"] = stamp
            fire_seal = True
    return render(request, "users/profile.html", {"person": user, "fire_seal": fire_seal})


@login_required
def profile_edit(request):
    form = ProfileForm(request.POST or None, request.FILES or None, instance=request.user)
    if request.method == "POST" and form.is_valid():
        was_verified = request.user.identity_verified
        identity_changed = form.identity_changed
        email_changed = "email" in form.changed_data
        photos_changed = {"id_document_image", "selfie"} & set(form.changed_data)
        form.save()
        if photos_changed:                              # story 1.8: the old result no longer applies
            request.user.check_faces()
        if email_changed:                               # story 1.4: a new address must be confirmed again
            request.user.mark_email_unconfirmed()
            send_confirmation(request, request.user)
            messages.info(request, f"We sent a confirmation link to {request.user.email}.")
        if was_verified and identity_changed:
            messages.warning(request, "Profile saved. Because you changed your ID document, "
                                      "our team will verify your identity again.")
        else:
            messages.success(request, "Your profile has been saved.")
        return redirect("users:profile")
    return render(request, "users/profile_edit.html", {"form": form})


class PasswordChangeView(auth_views.PasswordChangeView):
    template_name = "users/password_change.html"
    form_class = StyledPasswordChangeForm
    success_url = reverse_lazy("users:profile")

    def form_valid(self, form):
        messages.success(self.request, "Your password has been changed.")
        return super().form_valid(form)


# ---- Story 1.5 · reset my password by e-mail (Django's token links, valid 1 hour) ----
class PasswordResetView(auth_views.PasswordResetView):
    template_name = "users/password_reset/form.html"
    form_class = StyledPasswordResetForm
    email_template_name = "users/password_reset/email.txt"
    subject_template_name = "users/password_reset/subject.txt"
    success_url = reverse_lazy("users:password_reset_done")


class PasswordResetDoneView(auth_views.PasswordResetDoneView):
    template_name = "users/password_reset/done.html"


class PasswordResetConfirmView(auth_views.PasswordResetConfirmView):
    template_name = "users/password_reset/confirm.html"
    form_class = StyledSetPasswordForm
    success_url = reverse_lazy("users:password_reset_complete")

    def form_valid(self, form):
        response = super().form_valid(form)
        form.user.reset_login_failures()                    # a new password also lifts the login lock (1.6)
        return response


class PasswordResetCompleteView(auth_views.PasswordResetCompleteView):
    template_name = "users/password_reset/complete.html"


# ---- Story 1.4 · confirm my e-mail ----------------------------------------------
def confirm_email(request, token):
    person = user_from_token(token)
    if person is None:
        messages.error(request, "This confirmation link is not valid: it is too old, damaged, "
                                "or made for another e-mail address. Ask for a new one from your profile.")
        return redirect("users:profile" if request.user.is_authenticated else "users:login")
    if not person.email_confirmed:
        person.confirm_email()
    messages.success(request, f"Thank you, {person.email} is confirmed.")
    return redirect("users:profile" if request.user.is_authenticated else "users:login")


@login_required
@require_POST
def resend_confirmation(request):
    if request.user.email_confirmed:
        messages.info(request, "Your e-mail address is already confirmed.")
    else:
        send_confirmation(request, request.user)
        messages.success(request, f"A new confirmation link was sent to {request.user.email}.")
    return redirect(request.POST.get("next") or "users:profile")


@login_required
def account_delete(request):
    form = DeleteAccountForm(request.user, request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = request.user
        logout(request)
        close_user_activity(user)   # cancel their upcoming trips and bookings (Modules 3-4)
        user.anonymize()
        messages.info(request, "Your account has been deleted. Your personal data and documents were erased.")
        return redirect("home")
    return render(request, "users/account_delete.html", {"form": form})


@login_required
def identity_document(request, pk, kind):
    """Serve a private ID photo or selfie to its owner or to an administrator."""
    if kind not in ("id", "selfie"):
        raise Http404
    person = get_object_or_404(User, pk=pk)
    if person.pk != request.user.pk and not request.user.is_administrator:
        raise PermissionDenied
    file = person.id_document_image if kind == "id" else person.selfie
    if not file:
        raise Http404
    try:
        handle = file.open("rb")
    except FileNotFoundError:
        raise Http404
    response = FileResponse(handle)
    response["Cache-Control"] = "private, no-store"
    response["X-Content-Type-Options"] = "nosniff"
    return response


# --------------------------------------------------------------------------- #
# Administration
# --------------------------------------------------------------------------- #
USERS_PER_PAGE = 10


@admin_required
def manage_list(request):
    """Story 1.11 · filters, advanced search, sort and pagination (10 per page)."""
    people, form = filter_users(request.GET)
    page = Paginator(people, USERS_PER_PAGE).get_page(request.GET.get("page"))
    querystring = request.GET.copy()
    querystring.pop("page", None)
    everyone = members()
    return render(request, "users/manage/list.html", {
        "page": page, "people": risk.assess(page.object_list), "form": form, "email_filter": True,
        "chips": active_filters(form), "querystring": querystring.urlencode(),
        "page_range": page.paginator.get_elided_page_range(page.number, on_each_side=2, on_ends=1),
        "total": everyone.count(),
        "verified_count": everyone.filter(identity_verified=True).count(),
        "pending_count": everyone.filter(identity_verified=False).exclude(user_type=User.UserType.ADMINISTRATOR).count(),
        "suspended_count": everyone.filter(account_status=User.AccountStatus.SUSPENDED).count(),
    })


@admin_required
def manage_stats(request):
    """Story 1.7 · user statistics by type, status, identity, city and month."""
    stats = user_stats()
    return render(request, "users/manage/stats.html", {"s": stats})


@admin_required
def manage_export(request, fmt):
    """Story 6.1 · the filtered list (every page) as CSV, Excel or a PDF report."""
    if fmt not in ("csv", "xlsx", "pdf"):
        raise Http404("Unknown export format.")
    people, form = filter_users(request.GET)
    if fmt == "csv":
        return exports.export_csv(people)
    if fmt == "xlsx":
        return exports.export_xlsx(people)
    return exports.export_pdf(people, user_stats(), active_filters(form), request.user)


@admin_required
def manage_detail(request, pk):
    person = get_object_or_404(User, pk=pk, deleted_at__isnull=True)
    fire_seal = request.GET.get("fired") == "1" and person.identity_verified
    return render(request, "users/manage/detail.html", {
        "person": person, "fire_seal": fire_seal,
        "risk": None if person.is_administrator else risk.assess_one(person),
    })


@admin_required
@require_POST
def manage_check_faces(request, pk):
    """Story 1.8 · compare the selfie with the ID photo again (or for the first time)."""
    person = get_object_or_404(User, pk=pk, deleted_at__isnull=True)
    if not (person.id_document_image and person.selfie):
        messages.error(request, "This user has not uploaded both an ID photo and a selfie yet.")
    else:
        person.check_faces()
        messages.info(request, f"Face check of {person.get_full_name()}: {person.get_face_result_display()}.")
    return redirect("users:manage_detail", pk=person.pk)


@admin_required
def manage_risk(request):
    """Story 1.9 · every member with a fake-account risk score, the riskiest first."""
    everyone = members().exclude(user_type=User.UserType.ADMINISTRATOR)
    scored = sorted(risk.assess(everyone), key=lambda pair: (-pair[1].score, -pair[0].pk))
    counts = {level: sum(r.level == level for _, r in scored) for level, _ in risk.LEVELS}
    level = request.GET.get("level")
    if level in counts:
        scored = [pair for pair in scored if pair[1].level == level]
    else:
        level = ""
    page = Paginator(scored, USERS_PER_PAGE).get_page(request.GET.get("page"))
    return render(request, "users/manage/risk.html", {
        "page": page, "level": level, "counts": counts, "total": sum(counts.values()), "levels": risk.LEVELS,
        "querystring": f"level={level}" if level else "",
        "page_range": page.paginator.get_elided_page_range(page.number, on_each_side=2, on_ends=1),
    })


@admin_required
def manage_edit(request, pk):
    person = get_object_or_404(User, pk=pk, deleted_at__isnull=True)
    form = AdminUserForm(request.POST or None, instance=person, acting_admin=request.user)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, f"{person.get_full_name()} has been updated.")
        return redirect("users:manage_detail", pk=person.pk)
    return render(request, "users/manage/edit.html", {"form": form, "person": person})


@admin_required
@require_POST
def manage_verify(request, pk):
    person = get_object_or_404(User, pk=pk, deleted_at__isnull=True)
    if not (person.id_document_image and person.selfie):
        messages.error(request, "This user has not uploaded both an ID photo and a selfie yet.")
    else:
        person.verify_identity(request.user)
        messages.success(request, f"{person.get_full_name()}'s identity is now verified.")
        return redirect(f"{reverse('users:manage_detail', args=[person.pk])}?fired=1")
    return redirect("users:manage_detail", pk=person.pk)


@admin_required
@require_POST
def manage_unverify(request, pk):
    person = get_object_or_404(User, pk=pk, deleted_at__isnull=True)
    person.unverify_identity()
    messages.info(request, f"The verification of {person.get_full_name()} has been removed.")
    return redirect("users:manage_detail", pk=person.pk)


@admin_required
def manage_suspend(request, pk):
    person = get_object_or_404(User, pk=pk, deleted_at__isnull=True)
    if not _not_self(request, person, "suspend"):
        return redirect("users:manage_detail", pk=person.pk)
    form = SuspendForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        person.suspend(form.cleaned_data["reason"])
        close_user_activity(person)
        messages.success(request, f"{person.get_full_name()} has been suspended and can no longer log in.")
        return redirect("users:manage_detail", pk=person.pk)
    return render(request, "users/manage/suspend.html", {"form": form, "person": person})


@admin_required
@require_POST
def manage_unlock(request, pk):
    """Story 1.6 · lift the 15-minute lock before it ends."""
    person = get_object_or_404(User, pk=pk, deleted_at__isnull=True)
    person.reset_login_failures()
    messages.success(request, f"{person.get_full_name()} can log in again.")
    return redirect("users:manage_detail", pk=person.pk)


@admin_required
@require_POST
def manage_reactivate(request, pk):
    person = get_object_or_404(User, pk=pk, deleted_at__isnull=True)
    person.reactivate()
    messages.success(request, f"{person.get_full_name()} has been reactivated.")
    return redirect("users:manage_detail", pk=person.pk)


@admin_required
def manage_delete(request, pk):
    person = get_object_or_404(User, pk=pk, deleted_at__isnull=True)
    if not _not_self(request, person, "delete"):
        return redirect("users:manage_detail", pk=person.pk)
    if request.method == "POST":
        name = person.get_full_name()
        close_user_activity(person)
        person.anonymize()
        messages.success(request, f"The account of {name} has been deleted.")
        return redirect("users:manage")
    return render(request, "users/manage/delete.html", {"person": person})


@admin_required
def manage_new_admin(request):
    form = CreateAdminForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        admin = form.save()
        messages.success(request, f"{admin.get_full_name()} is now an administrator.")
        return redirect("users:manage_detail", pk=admin.pk)
    return render(request, "users/manage/new_admin.html", {"form": form})
