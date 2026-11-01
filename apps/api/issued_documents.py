"""Validate and retain an institution's original certificate without modifying its bytes."""
import io
from pathlib import PurePath
import zipfile
from xml.etree import ElementTree

import olefile
import pymupdf
from fastapi import HTTPException
from gridfs import GridFS

from upload_store import document_hash

MAX_DOCUMENT_BYTES = 20 * 1024 * 1024
WORD_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def validate_document(content, filename):
    filename = PurePath((filename or "").replace("\\", "/")).name
    extension = PurePath(filename).suffix.lower()
    if not content:
        raise HTTPException(status_code=422, detail="Choose a non-empty certificate file.")
    if len(content) > MAX_DOCUMENT_BYTES:
        raise HTTPException(status_code=413, detail="Certificate files must be 20 MB or smaller.")
    try:
        if extension == ".pdf" and content.startswith(b"%PDF"):
            with pymupdf.open(stream=content, filetype="pdf") as document:
                if document.needs_pass or not 1 <= document.page_count <= 100:
                    raise ValueError("Use an unencrypted PDF with 1–100 pages.")
            mime = "application/pdf"
        elif extension == ".docx" and zipfile.is_zipfile(io.BytesIO(content)):
            with zipfile.ZipFile(io.BytesIO(content)) as document:
                if sum(item.file_size for item in document.infolist()) > 50 * 1024 * 1024:
                    raise ValueError("The expanded Word document is too large.")
                if any(item.flag_bits & 1 for item in document.infolist()) or "word/vbaProject.bin" in document.namelist():
                    raise ValueError("Use an unencrypted Word document without macros.")
                types = document.read("[Content_Types].xml")
                body = document.read("word/document.xml")
                if len(body) > 10 * 1024 * 1024 or len(types) > 1024 * 1024:
                    raise ValueError("The Word document structure is too large.")
                root = ElementTree.fromstring(body)
                ElementTree.fromstring(types)
                if root.tag != "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}document":
                    raise ValueError("The file does not contain a Word document.")
            mime = WORD_MIME
        elif extension == ".doc" and olefile.isOleFile(io.BytesIO(content)):
            with olefile.OleFileIO(io.BytesIO(content)) as document:
                if not document.exists("WordDocument") or not (document.exists("0Table") or document.exists("1Table")):
                    raise ValueError("The file does not contain a Word document.")
                if document.exists("EncryptedPackage"):
                    raise ValueError("Use an unencrypted Word document.")
                header = document.openstream("WordDocument").read(12)
                if len(header) < 12 or int.from_bytes(header[10:12], "little") & 0x0100:
                    raise ValueError("Use an unencrypted Word document.")
            mime = "application/msword"
        else:
            raise ValueError("Upload a valid PDF, DOC or DOCX certificate.")
    except (ValueError, OSError, KeyError, zipfile.BadZipFile, ElementTree.ParseError, pymupdf.FileDataError) as exc:
        raise HTTPException(status_code=422, detail=f"Invalid certificate file: {exc}") from None
    return {"filename": filename, "content_type": mime, "size": len(content), "sha256": document_hash(content)}


def save_document(db, cert_id, content, metadata):
    file_id = "issued:" + cert_id
    GridFS(db, collection="uploaded_files").put(
        content, _id=file_id, filename=metadata["filename"], content_type=metadata["content_type"],
    )
    return file_id
