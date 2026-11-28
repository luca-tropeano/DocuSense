"""Analisi deterministica e anteprima dei fogli Excel."""

import io
import math
import re
from pathlib import Path

from openpyxl import load_workbook

from app.services.secure_storage import read_source


def _clean(value: object) -> str:
    return " ".join(str(value).split()) if value is not None else ""


def _tokens(text: str) -> list[str]:
    return [token for token in re.findall(r"[a-z0-9_]+", text.lower()) if len(token) > 2]


def analyze_workbook(source: Path | bytes, question: str) -> dict | None:
    """Risponde a domande numeriche semplici; restituisce None se non è sicuro."""
    workbook = load_workbook(io.BytesIO(read_source(source)), data_only=True, read_only=True)
    question_tokens = set(_tokens(question))
    lowered = question.lower()

    try:
        for sheet in workbook.worksheets:
            rows = list(sheet.iter_rows(values_only=True))
            if len(rows) < 2:
                continue
            headers = [_clean(value) for value in rows[0]]
            for column_index, header in enumerate(headers):
                if not header:
                    continue
                header_tokens = set(_tokens(header))
                if not (header_tokens & question_tokens):
                    continue

                values: list[tuple[int, float]] = []
                for row_number, row in enumerate(rows[1:], start=2):
                    value = row[column_index] if column_index < len(row) else None
                    if isinstance(value, (int, float)) and not isinstance(value, bool):
                        values.append((row_number, float(value)))
                if not values:
                    continue

                numbers = [value for _, value in values]
                rows_text = ", ".join(f"riga {number}" for number, _ in values[:5])
                details: dict = {
                    "sheet": sheet.title,
                    "column": header,
                    "count": len(numbers),
                    "rows": rows_text,
                }

                if "media" in lowered or "medio" in lowered:
                    result = sum(numbers) / len(numbers)
                    answer = f"Il valore medio di “{header}” è {result:.2f}."
                    details["operation"] = "media"
                    details["result"] = round(result, 4)
                elif "somma" in lowered or "totale" in lowered:
                    result = sum(numbers)
                    answer = f"La somma di “{header}” è {result:.2f}."
                    details["operation"] = "somma"
                    details["result"] = round(result, 4)
                elif any(word in lowered for word in ("massim", "più alto", "maggiore", "max")):
                    row_number, result = max(values, key=lambda item: item[1])
                    answer = (
                        f"Il valore massimo di “{header}” è {result:.2f} (riga {row_number})."
                    )
                    details.update(operation="massimo", result=result, row=row_number)
                elif any(word in lowered for word in ("minim", "più basso", "minore", "min")):
                    row_number, result = min(values, key=lambda item: item[1])
                    answer = (
                        f"Il valore minimo di “{header}” è {result:.2f} (riga {row_number})."
                    )
                    details.update(operation="minimo", result=result, row=row_number)
                elif "conta" in lowered or "quante" in lowered:
                    answer = f"La colonna “{header}” contiene {len(numbers)} valori numerici."
                    details.update(operation="conta", result=len(numbers))
                else:
                    sample = ", ".join(f"{value:g}" for _, value in values[:8])
                    answer = f"Valori di “{header}”: {sample}{'…' if len(values) > 8 else ''}."
                    details["operation"] = "elenco"

                return {
                    "answer": answer,
                    "details": details,
                    "sources": [
                        {
                            "sheet_name": sheet.title,
                            "row_number": values[0][0],
                            "content": f"Colonna “{header}”: {len(values)} valori numerici.",
                        }
                    ],
                }
    finally:
        workbook.close()

    return None


def preview_workbook(
    source: Path | bytes, max_rows: int = 30, max_cols: int = 12
) -> str:
    workbook = load_workbook(io.BytesIO(read_source(source)), data_only=True, read_only=True)
    sections: list[str] = []
    try:
        for sheet in workbook.worksheets:
            lines: list[str] = []
            for row_number, row in enumerate(
                sheet.iter_rows(values_only=True, max_row=max_rows, max_col=max_cols),
                start=1,
            ):
                values = [_clean(value) for value in row]
                if any(values):
                    lines.append(f"riga {row_number}: " + " | ".join(values))
            if lines:
                sections.append(
                    f"Foglio “{sheet.title}”\n" + "\n".join(lines)
                )
    finally:
        workbook.close()
    return "\n\n".join(sections)
