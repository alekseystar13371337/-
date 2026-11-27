# -*- coding: utf-8 -*-
"""Проверка загрузки документов: валидатор формата, ClamAV, лимит размера."""
import io, json, os
from pathlib import Path

import stand
stand.configure()

from club.models import AuditEvent, Document
from common import Session as Api, record

IDS = json.loads((Path(__file__).resolve().parent / "data" / "ids.json").read_text(encoding="utf-8"))
PASSWORD = IDS["password"]
ROWS = []


def check(name, conditions, action, expected, passed, actual, evidence=None):
    row = record(name, "ФТ-6, НФТ-3", conditions, action, expected,
                 actual, "Пройдено" if passed else "Провалено", evidence)
    ROWS.append(row)
    print(("OK   " if passed else "FAIL ") + name + " | " + actual)


def png(size=(64, 64)):
    from PIL import Image
    buffer = io.BytesIO()
    Image.new("RGB", size, (30, 120, 200)).save(buffer, format="PNG")
    return buffer.getvalue()


def minimal_pdf():
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 200 200] >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % number + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    for offset in offsets:
        out += b"%010d 00000 n \n" % offset
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, xref)
    return bytes(out)


def eicar():
    return bytes.fromhex(
        "58354f2150254041505b345c505a58353428505e2937434329377d"
        "2445494341522d5354414e444152442d414e544956495255532d"
        "544553542d46494c452124482b482a"
    )


def upload(client, athlete, filename, mime, content, title="Проверочный документ"):
    return client.json("POST", "/api/documents",
                       form=[("athlete", str(athlete)), ("kind", "agreement"), ("title", title)],
                       raw=[("file", filename, mime, content)])


def count():
    return Document.objects.count(), AuditEvent.objects.filter(action="document.upload").count()


def main():
    admin = Api()
    assert admin.login("admin_a", PASSWORD) == 200
    athlete = IDS["athletes"]["child1"]

    baseline = count()
    status, data, _ = upload(admin, athlete, "valid.png", "image/png", png())
    after = count()
    check("F-01", "PNG 64x64, ClamAV включён", "POST /api/documents", "201, строка в БД и событие загрузки",
          status == 201 and after[0] == baseline[0] + 1 and after[1] == baseline[1] + 1,
          "HTTP %d, документов %d, событий %d" % (status, after[0], after[1]))

    status, data, _ = upload(admin, athlete, "document.pdf", "application/pdf", minimal_pdf())
    pdf_ok = count()[0] == after[0] + 1
    check("F-02", "PDF без активных элементов", "POST /api/documents", "201, файл принят",
          status == 201 and pdf_ok, "HTTP %d, принят=%s" % (status, pdf_ok))

    before = count()
    status, data, _ = upload(admin, athlete, "broken.png", "image/png", png()[:60])
    check("F-03", "PNG обрезан на 60 байт", "POST /api/documents", "400 от валидатора, строки нет",
          status == 400 and count() == before, "HTTP %d, сообщение: %s" % (status, (data or {}).get("error", "")))

    status, data, _ = upload(admin, athlete, "broken.pdf", "application/pdf", b"%PDF-1.7\ntruncated")
    check("F-04", "PDF без xref и %%EOF", "POST /api/documents", "400, строки нет",
          status == 400 and count() == before, "HTTP %d" % status)

    status, data, _ = upload(admin, athlete, "picture.png", "image/png", b"not an image at all")
    check("F-05", "Текст под именем picture.png", "POST /api/documents", "400, строки нет",
          status == 400 and count() == before, "HTTP %d" % status)

    status, data, _ = upload(admin, athlete, "eicar.png", "image/png", eicar())
    check("F-06", "Сигнатура EICAR под именем PNG", "POST /api/documents", "400 от ClamAV, строки нет",
          status == 400 and "антивирус" in (data or {}).get("error", "").lower() and count() == before,
          "HTTP %d, сообщение: %s" % (status, (data or {}).get("error", "")))

    status, data, _ = upload(admin, athlete, "empty.png", "image/png", b"")
    check("F-07", "Пустой файл", "POST /api/documents", "400, строки нет",
          status == 400 and count() == before, "HTTP %d" % status)

    big = b"\x89PNG\r\n\x1a\n" + b"0" * (8 * 1024 * 1024)
    status, data, _ = upload(admin, athlete, "big.png", "image/png", big)
    check("F-08", "Файл 8 МБ + 8 байт", "POST /api/documents", "400, строки нет",
          status == 400 and count() == before, "HTTP %d, сообщение: %s" % (status, (data or {}).get("error", "")))

    print("")
    print("Всего проверок: %d, пройдено: %d" % (len(ROWS), sum(r["status"] == "Пройдено" for r in ROWS)))
    out = Path(__file__).resolve().parent / "results" / "files.json"
    out.write_text(json.dumps(ROWS, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()