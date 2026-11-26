import io
import socket
import struct

from cryptography.fernet import Fernet, InvalidToken, MultiFernet
from django.conf import settings
from PIL import Image
from pypdf import PdfReader

from .http import ApiError


def cipher():
    if not settings.DATA_KEYS:
        raise ApiError("На сервере не настроен ключ шифрования.", 503)
    try:
        return MultiFernet([Fernet(key.encode("ascii")) for key in settings.DATA_KEYS])
    except ValueError:
        raise ApiError("Проверьте настройки ключа шифрования.", 503) from None


def decrypt(value):
    try:
        return cipher().decrypt(bytes(value))
    except InvalidToken:
        raise ApiError("Не удалось расшифровать данные. Проверьте ключи сервера.", 503) from None


def scan(content):
    if not settings.CLAMAV_HOST:
        if settings.DEMO:
            return
        raise ApiError("Антивирусная проверка недоступна.", 503)
    try:
        with socket.create_connection((settings.CLAMAV_HOST, settings.CLAMAV_PORT), timeout=12) as conn:
            conn.sendall(b"zINSTREAM\0")
            for pos in range(0, len(content), 65536):
                chunk = content[pos:pos + 65536]
                conn.sendall(struct.pack("!I", len(chunk)) + chunk)
            conn.sendall(b"\0\0\0\0")
            response = bytearray()
            while len(response) < 4096 and b"\0" not in response:
                part = conn.recv(1024)
                if not part:
                    break
                response.extend(part)
    except OSError:
        raise ApiError("Антивирусная проверка временно недоступна.", 503) from None
    result = bytes(response).rstrip(b"\0\n")
    if result == b"stream: OK":
        return
    if result.endswith(b" FOUND"):
        raise ApiError("Файл не прошёл антивирусную проверку.")
    raise ApiError("Антивирус не подтвердил безопасность файла.", 503)


def validate_file(upload):
    if not upload or not 0 < upload.size <= settings.MAX_UPLOAD_BYTES:
        raise ApiError("Выберите файл размером до 8 МБ.")
    content = upload.read(settings.MAX_UPLOAD_BYTES + 1)
    if len(content) != upload.size:
        raise ApiError("Файл загружен не полностью.")
    scan(content)
    try:
        if content.startswith(b"%PDF-"):
            if b"%%EOF" not in content[-1024:]:
                raise ValueError
            pdf = PdfReader(io.BytesIO(content), strict=True)
            if pdf.is_encrypted or not 1 <= len(pdf.pages) <= 100:
                raise ValueError
            root = pdf.trailer["/Root"]
            if any(key in root for key in ("/OpenAction", "/AA", "/Names", "/AcroForm", "/AF")):
                raise ValueError
            if any("/AA" in page or "/Annots" in page or "/AF" in page for page in pdf.pages):
                raise ValueError
            return content, "application/pdf"
        with Image.open(io.BytesIO(content), formats=["PNG", "JPEG"]) as im:
            if im.width * im.height > 20_000_000 or getattr(im, "n_frames", 1) != 1:
                raise ValueError
            image_format = im.format
            im.verify()
        with Image.open(io.BytesIO(content), formats=["PNG", "JPEG"]) as im:
            output = io.BytesIO()
            im.convert("RGB").save(output, format=image_format)
        content = output.getvalue()
        if len(content) > settings.MAX_UPLOAD_BYTES:
            raise ValueError
        return content, "image/png" if image_format == "PNG" else "image/jpeg"
    except Exception:
        raise ApiError("Допустимы обычные PDF без активных элементов, PNG и JPEG.") from None
