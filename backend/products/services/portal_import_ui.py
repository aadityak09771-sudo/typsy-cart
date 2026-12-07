import io
import os
import shutil
import tempfile
import uuid
import zipfile

from django.contrib import messages
from django.http import HttpResponse
from django.shortcuts import redirect, render

from products.models import Category
from products.services.excel_importer import (
    commit_excel_import,
    generate_import_error_excel,
    generate_sample_excel_template,
    parse_and_validate_excel,
)
from products.services.zip_importer import ZipProductImporter, sanitize_zip_path

_IMG_EXTS = (".jpg", ".jpeg", ".png", ".webp", ".gif", ".svg")


def handle_portal_sample_excel(request):
    buf = generate_sample_excel_template()
    resp = HttpResponse(
        buf.getvalue(),
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    resp["Content-Disposition"] = 'attachment; filename="tipsycart_products_import_template.xlsx"'
    return resp


def handle_portal_import_errors(request, *, import_url_name: str):
    token = request.GET.get("token", "").strip()
    import_data = request.session.get(f"portal_excel_import_{token}") if token else None
    if not import_data or not import_data.get("invalid_rows"):
        messages.warning(request, "No error rows found to download.")
        return redirect(import_url_name)
    buf = generate_import_error_excel(import_data["invalid_rows"])
    resp = HttpResponse(
        buf.getvalue(),
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    resp["Content-Disposition"] = 'attachment; filename="tipsycart_import_errors.xlsx"'
    return resp


def handle_portal_excel_import(
    request,
    *,
    template_name: str,
    base_context: dict,
    import_url_name: str,
    confirm_url_name: str,
    sample_url_name: str,
    error_url_name: str,
    allow_category_creation: bool = False,
):
    ctx_base = {
        **base_context,
        "import_url_name": import_url_name,
        "confirm_url_name": confirm_url_name,
        "sample_url_name": sample_url_name,
        "error_url_name": error_url_name,
        "allow_category_creation": allow_category_creation,
    }
    if request.method != "POST":
        return render(request, template_name, ctx_base)

    all_files = []
    for k in ("excel_file", "zip_file", "zip_images_file", "files"):
        all_files.extend(request.FILES.getlist(k))

    if not all_files:
        return render(request, template_name, {
            **ctx_base,
            "error_message": "Please select a valid .xlsx Excel file or .zip package to upload.",
        })

    excel_upload = None
    zip_upload = None
    for f in all_files:
        fn = f.name.lower()
        if fn.endswith((".xlsx", ".xls", ".csv")) and not excel_upload:
            excel_upload = f
        elif fn.endswith(".zip") and not zip_upload:
            zip_upload = f

    token = f"tc_pimp_{uuid.uuid4().hex[:12]}"
    image_files_map = {}
    excel_bytes = None
    temp_img_dir = None

    try:
        if zip_upload:
            zf = zipfile.ZipFile(zip_upload)
            temp_img_dir = os.path.join(tempfile.gettempdir(), f"tc_portal_imgs_{token}")
            os.makedirs(temp_img_dir, exist_ok=True)
            for info in zf.infolist():
                if info.is_dir() or "__macosx" in info.filename.lower() or info.filename.startswith("."):
                    continue
                base_name = os.path.basename(sanitize_zip_path(info.filename)).strip()
                _, ext = os.path.splitext(base_name.lower())
                if ext in _IMG_EXTS:
                    img_data = zf.read(info.filename)
                    with open(os.path.join(temp_img_dir, base_name.lower()), "wb") as f_img:
                        f_img.write(img_data)
                    image_files_map[base_name.lower()] = img_data
                elif not excel_upload and ext in (".xlsx", ".xls"):
                    excel_bytes = zf.read(info.filename)

        if excel_upload:
            excel_bytes = excel_upload

        if not excel_bytes:
            if temp_img_dir and os.path.exists(temp_img_dir):
                shutil.rmtree(temp_img_dir, ignore_errors=True)
            return render(request, template_name, {
                **ctx_base,
                "error_message": "No valid .xlsx Excel file found in the upload or ZIP archive.",
            })

        excel_stream = io.BytesIO(excel_bytes) if isinstance(excel_bytes, (bytes, bytearray)) else excel_bytes
        result = parse_and_validate_excel(excel_stream, image_files_map=image_files_map)
    except Exception as exc:
        if temp_img_dir and os.path.exists(temp_img_dir):
            shutil.rmtree(temp_img_dir, ignore_errors=True)
        return render(request, template_name, {
            **ctx_base,
            "error_message": f"Failed to process file: {exc}",
        })

    if not result.get("success"):
        if temp_img_dir and os.path.exists(temp_img_dir):
            shutil.rmtree(temp_img_dir, ignore_errors=True)
        return render(request, template_name, {
            **ctx_base,
            "error_message": result.get("error", "Could not parse Excel file."),
        })

    request.session[f"portal_excel_import_{token}"] = {
        "valid_rows": result["valid_rows"],
        "invalid_rows": result["invalid_rows"],
    }
    if temp_img_dir:
        request.session[f"portal_excel_import_imgdir_{token}"] = temp_img_dir

    return render(request, template_name, {
        **ctx_base,
        "preview": True,
        "token": token,
        "stats": {
            "valid_count": result.get("valid_rows_count", len(result["valid_rows"])),
            "error_count": result.get("invalid_rows_count", len(result["invalid_rows"])),
        },
        "valid_rows": result["valid_rows"],
        "invalid_rows": result["invalid_rows"],
        "warnings": result.get("warnings", []),
        "image_count": len(image_files_map),
    })


def handle_portal_excel_confirm(
    request,
    *,
    import_url_name: str,
    redirect_url_name: str,
    submitted_by_user,
    vendor=None,
    allow_category_creation: bool = False,
    force_pending: bool = True,
):
    if request.method != "POST":
        return redirect(import_url_name)

    token = request.POST.get("token", "").strip()
    auto_cats = allow_category_creation and (request.POST.get("auto_create_categories") == "on")
    import_data = request.session.get(f"portal_excel_import_{token}") if token else None
    if not import_data or not import_data.get("valid_rows"):
        messages.error(request, "Import session expired. Please re-upload your Excel file.")
        return redirect(import_url_name)

    temp_img_dir = request.session.get(f"portal_excel_import_imgdir_{token}")
    image_files_map = {}
    if temp_img_dir and os.path.exists(temp_img_dir):
        for fname in os.listdir(temp_img_dir):
            fpath = os.path.join(temp_img_dir, fname)
            if os.path.isfile(fpath):
                with open(fpath, "rb") as f_img:
                    image_files_map[fname.lower()] = f_img.read()

    stats = commit_excel_import(
        import_data["valid_rows"],
        auto_create_missing_categories=auto_cats,
        image_files_map=image_files_map,
        submitted_by_user=submitted_by_user,
        vendor=vendor,
        force_pending=force_pending,
        allow_category_creation=allow_category_creation,
        allow_update_existing=False,
    )

    if temp_img_dir and os.path.exists(temp_img_dir):
        shutil.rmtree(temp_img_dir, ignore_errors=True)
    request.session.pop(f"portal_excel_import_{token}", None)
    request.session.pop(f"portal_excel_import_imgdir_{token}", None)

    created = stats.get("created", 0)
    skipped = stats.get("skipped", 0)
    variants = stats.get("variants_created", 0)
    msg = f"Bulk import submitted: {created} new product(s)"
    if variants:
        msg += f", {variants} variant(s)"
    if skipped:
        msg += f" ({skipped} existing store item(s) skipped)"
    msg += " — Pending Admin approval before going live." if force_pending else "."
    if stats.get("errors"):
        messages.warning(request, f"{msg} Warnings: {len(stats['errors'])} row(s).")
    else:
        messages.success(request, msg)
    return redirect(redirect_url_name)


def handle_portal_zip_import(
    request,
    *,
    template_name: str,
    base_context: dict,
    zip_url_name: str,
    redirect_url_name: str,
    submitted_by_user,
    vendor=None,
    allow_category_creation: bool = False,
    force_pending: bool = True,
):
    categories = [(c.name, c.name) for c in Category.objects.filter(is_active=True, approval_status="approved").order_by("name")]
    ctx_base = {
        **base_context,
        "zip_url_name": zip_url_name,
        "category_choices": categories,
        "allow_category_creation": allow_category_creation,
    }
    if request.method != "POST":
        return render(request, template_name, ctx_base)

    action = request.POST.get("action", "preview")
    default_category = request.POST.get("default_category", "Daily Essentials")
    default_stock = request.POST.get("default_stock", "50")

    if action == "preview":
        uploaded_file = request.FILES.get("zip_file")
        if not uploaded_file or not uploaded_file.name.lower().endswith(".zip"):
            return render(request, template_name, {
                **ctx_base,
                "fatal_error": "Please select a valid .zip archive file containing an Excel/CSV sheet and product images.",
            })

        token = f"tc_pzip_{submitted_by_user.id}_{uuid.uuid4().hex[:12]}"
        temp_zip_path = os.path.join(tempfile.gettempdir(), f"{token}.zip")
        try:
            with open(temp_zip_path, "wb") as f:
                for chunk in uploaded_file.chunks():
                    f.write(chunk)
            with open(temp_zip_path, "rb") as zf_stream:
                importer = ZipProductImporter(
                    zf_stream,
                    default_category=default_category,
                    default_stock=default_stock,
                )
                analysis = importer.parse_and_validate()
        except Exception as exc:
            if os.path.exists(temp_zip_path):
                os.remove(temp_zip_path)
            return render(request, template_name, {**ctx_base, "fatal_error": str(exc)})

        return render(request, template_name, {
            **ctx_base,
            "preview": True,
            "cached_token": token,
            "selected_category": default_category,
            "selected_stock": default_stock,
            **analysis,
        })

    if action == "confirm":
        token = request.POST.get("cached_token", "").strip()
        temp_zip_path = os.path.join(tempfile.gettempdir(), f"{token}.zip") if token else None
        if not temp_zip_path or not os.path.exists(temp_zip_path):
            messages.error(request, "ZIP import session expired. Please upload the ZIP file again.")
            return redirect(zip_url_name)

        try:
            stock_int = int(default_stock) if str(default_stock).isdigit() else None
            with open(temp_zip_path, "rb") as zf_stream:
                importer = ZipProductImporter(
                    zf_stream,
                    default_category=default_category,
                    default_stock=default_stock,
                )
                result = importer.execute_import(
                    selected_category=default_category,
                    default_stock=stock_int,
                    submitted_by_user=submitted_by_user,
                    vendor=vendor,
                    force_pending=force_pending,
                    allow_category_creation=allow_category_creation,
                )
            messages.success(
                request,
                f"ZIP import submitted {result['imported_count']} product(s) for Admin approval "
                f"({result['skipped_duplicates']} duplicate(s) skipped).",
            )
        except Exception as exc:
            messages.error(request, f"ZIP import failed: {exc}")
        finally:
            if os.path.exists(temp_zip_path):
                os.remove(temp_zip_path)
        return redirect(redirect_url_name)

    return redirect(zip_url_name)
