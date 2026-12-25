"""
Module 2 - Gestion des véhicules
Owner: Abdallah Salhi  ·  Branch: Gestion-vehicules
"""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db.models import ProtectedError
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from users.views import admin_required
from . import exports
from .ai import fields, reader
from .forms import (
    VehicleCreateForm,
    VehicleEditForm,
    VehicleRefuseForm,
)
from .models import Document, Vehicle, document_extension_validator, validate_document_size
from .queries import active_filters, filter_vehicles, vehicle_stats

VEHICLES_PER_PAGE = 10


# --------------------------------------------------------------------------- #
# Passenger / Driver Views (Front Office)
# --------------------------------------------------------------------------- #
@login_required
def vehicle_list(request):
    """List of all vehicles owned by the logged-in user, with expiry warnings."""
    vehicles = list(
        Vehicle.objects.filter(owner=request.user)
        .prefetch_related("documents")
        .order_by("-created_at")
    )
    count = len(vehicles)
    expiry_warnings = []
    incomplete_vehicles = []
    for vehicle in vehicles:
        if not vehicle.has_all_documents():
            incomplete_vehicles.append(vehicle)
        for urgency, doc in vehicle.expiry_alerts:
            expiry_warnings.append({"vehicle": vehicle, "doc": doc, "urgency": urgency})

    urgency_rank = {"expired": 0, "urgent": 1, "soon": 2}
    expiry_warnings.sort(key=lambda item: (urgency_rank[item["urgency"]], item["doc"].days_until_expiry or 0))
    worst_urgency = expiry_warnings[0]["urgency"] if expiry_warnings else None

    return render(
        request,
        "vehicles/vehicle_list.html",
        {
            "vehicles": vehicles,
            "vehicle_count": count,
            "can_add": count < 3,
            "max_vehicles": 3,
            "expiry_warnings": expiry_warnings,
            "worst_urgency": worst_urgency,
            "incomplete_vehicles": incomplete_vehicles,
        },
    )


@login_required
def vehicle_add(request):
    """Add a new vehicle with mandatory document uploads (max 3 per user)."""
    if request.user.vehicles.count() >= 3:
        messages.error(
            request, "You already have 3 vehicles registered. You cannot add more."
        )
        return redirect("vehicles:index")

    form = VehicleCreateForm(
        request.POST or None,
        request.FILES or None,
        owner=request.user,
    )
    if request.method == "POST" and form.is_valid():
        vehicle = form.save()
        messages.success(
            request,
            f"Vehicle {vehicle.brand} {vehicle.model} ({vehicle.plate_number}) has been registered! "
            "Our team will review your documents shortly.",
        )
        return redirect("vehicles:detail", pk=vehicle.pk)

    return render(
        request,
        "vehicles/vehicle_form.html",
        {"form": form, "is_edit": False},
    )


@login_required
@require_POST
def read_document(request):
    """Sprint 3 · story 2.6 · the values read in a document, to fill the vehicle form (JSON).

    The file is read in memory and forgotten: it is saved only when the driver sends the form.
    """
    kind, file = request.POST.get("kind"), request.FILES.get("file")
    if kind not in Document.DocumentType.values or file is None:
        return JsonResponse({"error": "Choose a document first."}, status=400)
    try:
        document_extension_validator(file)
        validate_document_size(file)
        lines = reader.read_lines(file)
    except ValidationError as error:
        return JsonResponse({"error": error.messages[0]}, status=400)
    except reader.Unreadable as error:
        return JsonResponse({"error": str(error)}, status=422)
    return JsonResponse({"fields": fields.find_fields(kind, lines),
                         "looks_like": fields.looks_like(kind, lines)})


@login_required
def vehicle_detail(request, pk):
    """Display vehicle details, status, and documents."""
    vehicle = get_object_or_404(
        Vehicle.objects.select_related("owner", "verified_by").prefetch_related("documents"),
        pk=pk,
    )
    if vehicle.owner != request.user and not request.user.is_administrator:
        raise PermissionDenied

    documents = vehicle.documents.all()
    return render(
        request,
        "vehicles/vehicle_detail.html",
        {
            "vehicle": vehicle,
            "documents": documents,
            "expiry_alerts": vehicle.expiry_alerts,
            "has_all_documents": vehicle.has_all_documents(),
        },
    )


@login_required
def vehicle_edit(request, pk):
    """Edit vehicle information or update document scans."""
    vehicle = get_object_or_404(Vehicle, pk=pk)
    if vehicle.owner != request.user and not request.user.is_administrator:
        raise PermissionDenied

    form = VehicleEditForm(
        request.POST or None,
        request.FILES or None,
        instance=vehicle,
    )
    if request.method == "POST" and form.is_valid():
        was_accepted = vehicle.is_accepted
        updated_vehicle = form.save()
        if was_accepted and updated_vehicle.is_pending:
            messages.warning(
                request,
                "Vehicle details updated. Because key information or documents changed, "
                "your vehicle is pending review again.",
            )
        else:
            messages.success(request, "Vehicle information has been updated.")
        return redirect("vehicles:detail", pk=updated_vehicle.pk)

    return render(
        request,
        "vehicles/vehicle_form.html",
        {"form": form, "vehicle": vehicle, "is_edit": True},
    )


@login_required
def vehicle_delete(request, pk):
    """Delete a vehicle and its associated documents (guarded against linked trips)."""
    vehicle = get_object_or_404(Vehicle, pk=pk)
    if vehicle.owner != request.user and not request.user.is_administrator:
        raise PermissionDenied

    linked_trips_count = vehicle.trips.count() if hasattr(vehicle, "trips") else 0

    if request.method == "POST":
        plate = vehicle.plate_number
        is_admin = request.user.is_administrator
        owner_is_self = vehicle.owner == request.user
        doc_files = [doc.file for doc in vehicle.documents.all() if doc.file]
        try:
            vehicle.delete()
        except ProtectedError:
            messages.error(
                request,
                f"Vehicle {plate} cannot be deleted because it is linked to existing trips.",
            )
            if is_admin and not owner_is_self:
                return redirect("vehicles:manage_detail", pk=vehicle.pk)
            return redirect("vehicles:detail", pk=vehicle.pk)

        for file_field in doc_files:
            file_field.delete(save=False)

        messages.info(request, f"Vehicle {plate} and its documents were successfully deleted.")
        if is_admin and not owner_is_self:
            return redirect("vehicles:manage")
        return redirect("vehicles:index")

    return render(
        request,
        "vehicles/vehicle_confirm_delete.html",
        {"vehicle": vehicle, "linked_trips_count": linked_trips_count},
    )


@login_required
def document_file(request, pk):
    """Serve a private vehicle document file to its owner or an administrator."""
    doc = get_object_or_404(Document.objects.select_related("vehicle__owner"), pk=pk)
    if doc.vehicle.owner != request.user and not request.user.is_administrator:
        raise PermissionDenied

    if not doc.file:
        raise Http404

    try:
        handle = doc.file.open("rb")
    except FileNotFoundError:
        raise Http404

    response = FileResponse(handle)
    response["Cache-Control"] = "private, no-store"
    response["X-Content-Type-Options"] = "nosniff"
    return response


# --------------------------------------------------------------------------- #
# Administrator Views (Back Office)
# --------------------------------------------------------------------------- #
@admin_required
def manage_list(request):
    """Story 2.4 · admin dashboard with multi-word search, filters, sort and pagination."""
    vehicles, form = filter_vehicles(request.GET)
    page = Paginator(vehicles, VEHICLES_PER_PAGE).get_page(request.GET.get("page"))
    querystring = request.GET.copy()
    querystring.pop("page", None)
    stats = vehicle_stats()
    return render(
        request,
        "vehicles/manage/list.html",
        {
            "page": page,
            "vehicles": page.object_list,
            "form": form,
            "chips": active_filters(form),
            "querystring": querystring.urlencode(),
            "page_range": page.paginator.get_elided_page_range(page.number, on_each_side=2, on_ends=1),
            "total_count": stats["total"],
            "pending_count": stats["pending"],
            "accepted_count": stats["accepted"],
            "refused_count": stats["refused"],
            "expired_count": stats["documents_expired"],
            "expiring_soon_count": stats["expiring_soon"],
        },
    )


@admin_required
def manage_export(request, fmt):
    """Story 6.1 · export the filtered vehicles list (every page) as CSV, Excel or PDF."""
    if fmt not in ("csv", "xlsx", "pdf"):
        raise Http404("Unknown export format.")
    vehicles, form = filter_vehicles(request.GET)
    if fmt == "csv":
        return exports.export_csv(vehicles)
    if fmt == "xlsx":
        return exports.export_xlsx(vehicles)
    return exports.export_pdf(vehicles, vehicle_stats(vehicles), active_filters(form), request.user)


@admin_required
def manage_detail(request, pk):
    """Admin inspection view for a vehicle and its uploaded documents."""
    vehicle = get_object_or_404(
        Vehicle.objects.select_related("owner", "verified_by").prefetch_related("documents"),
        pk=pk,
    )
    documents = vehicle.documents.all()
    return render(
        request,
        "vehicles/manage/detail.html",
        {
            "vehicle": vehicle,
            "documents": documents,
            "expiry_alerts": vehicle.expiry_alerts,
            "has_all_documents": vehicle.has_all_documents(),
        },
    )


@admin_required
@require_POST
def manage_accept(request, pk):
    """Admin action to approve a vehicle and promote its owner to Driver."""
    vehicle = get_object_or_404(Vehicle.objects.select_related("owner"), pk=pk)
    vehicle.accept(admin=request.user)
    messages.success(
        request,
        f"Vehicle {vehicle.plate_number} has been approved! "
        f"{vehicle.owner.get_full_name()} is now recognized as a verified driver.",
    )
    return redirect("vehicles:manage_detail", pk=vehicle.pk)


@admin_required
def manage_refuse(request, pk):
    """Admin action to refuse a vehicle with a required reason."""
    vehicle = get_object_or_404(Vehicle.objects.select_related("owner"), pk=pk)
    form = VehicleRefuseForm(request.POST or None)

    if request.method == "POST" and form.is_valid():
        reason = form.cleaned_data["reason"]
        trips_cancelled, _ = vehicle.refuse(reason=reason, admin=request.user)
        msg = f"Vehicle {vehicle.plate_number} has been refused. Reason recorded."
        if trips_cancelled:
            msg += f" {trips_cancelled} upcoming trip(s) were cancelled and passengers notified."
        messages.warning(request, msg)
        return redirect("vehicles:manage_detail", pk=vehicle.pk)

    return render(
        request,
        "vehicles/manage/refuse.html",
        {"vehicle": vehicle, "form": form},
    )
