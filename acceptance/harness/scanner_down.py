# -*- coding: utf-8 -*-
"""Отказ сканера: загрузка при остановленном ClamAV."""
import io, json
from pathlib import Path

import stand
stand.configure()

from club.models import Document
from common import Session as Api, record

IDS = json.loads((Path(__file__).resolve().parent / "data" / "ids.json").read_text(encoding="utf-8"))


def png():
    from PIL import Image
    buffer = io.BytesIO()
    Image.new("RGB", (32, 32), (200, 60, 60)).save(buffer, format="PNG")
    return buffer.getvalue()


def main():
    client = Api()
    assert client.login("admin_a", IDS["password"]) == 200
    before = Document.objects.count()
    status, data, _ = client.json("POST", "/api/documents",
                                  form=[("athlete", str(IDS["athletes"]["child1"])), ("kind", "agreement"), ("title", "Отказ сканера")],
                                  raw=[("file", "clean.png", "image/png", png())])
    after = Document.objects.count()
    passed = status == 503 and after == before
    print("HTTP %d, документов было %d, стало %d, ответ: %s" % (status, before, after, (data or {}).get("error")))
    record("F-09", "ФТ-6, НФТ-3", "ClamAV остановлен, DEMO=1", "POST /api/documents с чистым PNG",
           "503, документ не сохранён", "HTTP %d, документов %d" % (status, after),
           "Пройдено" if passed else "Провалено", {"document_count": after})
    Path(__file__).resolve().parent.joinpath("results", "scanner_down.json").write_text(
        json.dumps({"status": status, "count": after, "passed": passed}, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()