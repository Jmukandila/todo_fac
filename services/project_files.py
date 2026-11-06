import os
from uuid import uuid4

from flask import current_app
from werkzeug.utils import secure_filename


DELIVERABLE_EXTENSIONS = {
    "doc", "docx", "jpg", "jpeg", "md", "pdf", "png", "ppt", "pptx",
    "txt", "xls", "xlsx", "zip",
}


class UploadValidationError(ValueError):
    pass


def store_project_file(upload, allowed_extensions, require_pdf_signature=False):
    original_name = secure_filename(upload.filename or "")
    if not original_name:
        raise UploadValidationError("Le nom du fichier est invalide.")

    extension = original_name.rsplit(".", 1)[-1].lower() if "." in original_name else ""
    if extension not in allowed_extensions:
        extensions = ", ".join(sorted(allowed_extensions))
        raise UploadValidationError(f"Format de fichier non autorisé. Formats acceptés : {extensions}.")

    if require_pdf_signature:
        signature = upload.stream.read(5)
        upload.stream.seek(0)
        if signature != b"%PDF-":
            raise UploadValidationError("Le fichier sélectionné n'est pas un PDF valide.")

    storage_name = str(uuid4())
    upload_folder = current_app.config["PROJECT_UPLOAD_FOLDER"]
    os.makedirs(upload_folder, exist_ok=True)
    upload.save(os.path.join(upload_folder, storage_name))
    return original_name, storage_name


def remove_project_file(storage_name):
    if not storage_name:
        return
    try:
        os.remove(os.path.join(current_app.config["PROJECT_UPLOAD_FOLDER"], storage_name))
    except FileNotFoundError:
        return
    except OSError:
        current_app.logger.exception("Unable to remove stored project file %s", storage_name)
