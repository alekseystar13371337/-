import json
from pathlib import Path

root = Path(__file__).resolve().parent.parent / "results"
data = json.loads((root / "coverage_final.json").read_text(encoding="utf-8"))
files = {name.split("backend\\")[-1].replace("\\", "/"): item for name, item in data["files"].items()}
groups = {
    "Права доступа и API": ["club/views.py", "club/http.py"],
    "Семейные связи": ["club/clients.py"],
    "Запись на тренировки": ["club/bookings.py"],
    "Документы": ["club/files.py"],
    "Подписки": ["club/subscriptions.py"],
    "Интеграции": ["club/marketing.py"],
    "Модели данных": ["club/models.py"],
    "Настройки": ["sportadmin/settings.py"],
}

def percent(summary):
    total = summary["num_statements"] + summary["num_branches"]
    covered = summary["covered_lines"] + summary["covered_branches"]
    return round(100 * covered / total, 2) if total else 100.0

out = {}
for group, names in groups.items():
    summary = {"num_statements": 0, "covered_lines": 0, "num_branches": 0, "covered_branches": 0, "missing": []}
    for name in names:
        item = files[name]["summary"]
        for key in ("num_statements", "covered_lines", "num_branches", "covered_branches"):
            summary[key] += item[key]
        summary["missing"].extend(files[name].get("missing_lines", []))
    summary["percent"] = percent(summary)
    out[group] = summary

out["Итого"] = {"num_statements": data["totals"]["num_statements"], "covered_lines": data["totals"]["covered_lines"],
    "num_branches": data["totals"]["num_branches"], "covered_branches": data["totals"]["covered_branches"],
    "percent": percent(data["totals"]),
    "line_percent": round(100 * data["totals"]["covered_lines"] / data["totals"]["num_statements"], 2),
    "branch_percent": round(100 * data["totals"]["covered_branches"] / data["totals"]["num_branches"], 2),
    "missing": []}
(root / "coverage_summary.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
for key, value in out.items():
    print(key, value.get("covered_lines"), "/", value.get("num_statements"), "ветви", value.get("covered_branches"), "/", value.get("num_branches"), value.get("percent"))