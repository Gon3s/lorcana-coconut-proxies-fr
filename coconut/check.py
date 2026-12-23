"""Human-readable summary for a read-only Coconut catalogue check."""

from .catalog import SOURCE_COLUMNS, source_rows


def review_manifest(report: dict, english: dict, french: dict) -> dict:
    """Capture source metadata without claiming translations or official matches."""
    added = set(report["added"])
    fields = ("id", *SOURCE_COLUMNS)
    cards = [{field: row[field] for field in fields}
             for row in source_rows(english, french) if row["id"] in added]
    if {card["id"] for card in cards} != added:
        raise ValueError("New card IDs are missing from the catalog")
    labels = _labels(english, french)
    changed = [{"id": identifier, "name": labels[identifier], "changes": changes}
               for identifier, changes in report.get("changed", {}).items()]
    return {"schema": 1, "cards": cards, "changed": changed}


def _labels(english: dict, french: dict) -> dict[str, str]:
    return {row["id"]: " — ".join(part for part in (row["name_en"], row["subtitle_en"]) if part)
            for row in source_rows(english, french)}


def _change_line(identifier: str, label: str, changes: dict) -> str:
    details = []
    for field, values in changes.items():
        if field.startswith("ref_image_"):
            name = "image détaillée" if field == "ref_image_detail" else "illustration"
            details.append(f"{name} ([avant]({values['previous']}), [après]({values['incoming']}))")
        else:
            details.append(f"{field} : « {values['previous']} » → « {values['incoming']} »")
    return f"- **{identifier}** : {label} — {', '.join(details)}"


def format_check_summary(report: dict, english: dict, french: dict) -> str:
    labels = _labels(english, french)
    added = report["added"]
    lines = ["# Contrôle du catalogue Coconut", ""]
    if added:
        count = len(added)
        lines.append(f"## {count} nouvelle carte{'s' if count > 1 else ''} à relire")
        lines.append("")
        for identifier in added:
            lines.append(f"- **{identifier}** : {labels[identifier]}")
    else:
        lines.append("## Aucune nouvelle carte Coconut")
    changed = report["changed"]
    if changed:
        plural = "s" if len(changed) > 1 else ""
        lines.extend(["", f"## {len(changed)} carte{plural} modifiée{plural} à relire", ""])
        lines.extend(_change_line(identifier, labels[identifier], changes)
                     for identifier, changes in changed.items())
    lines.extend(["", "| Autres changements | Nombre / statut |", "| --- | ---: |"])
    for label, key in (
        ("Données EN ou références", "changed"),
        ("Images détaillées", "detail_image_changed"),
        ("Cartes officielles FR", "official_changes"),
        ("Cartes absentes du catalogue", "missing"),
    ):
        value = ("Non vérifiées" if key == "detail_image_changed"
                 and not report.get("detail_images_checked", False) else str(len(report[key])))
        lines.append(f"| {label} | {value} |")
    lines.extend(["", "Le rapport JSON contient les identifiants et les valeurs à comparer.", ""])
    return "\n".join(lines)
