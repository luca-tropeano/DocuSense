import csv
import io
import json
import re
import uuid
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Document, User
from app.schemas import (
    CompareIn,
    CompareOut,
    CompareRow,
    ExcelAnalysisIn,
    ExcelAnalysisOut,
    ExtractIn,
    ExtractOut,
    QuizCheckIn,
    QuizCheckOut,
    QuizIn,
    QuizItem,
    QuizOut,
    SourceRef,
)
from app.services.access import get_accessible_document
from app.services.excel import analyze_workbook, preview_workbook
from app.services.ollama import OllamaError, generate
from app.services.rag import JSON_SYSTEM_PROMPT, SearchResult, retrieve

FALLBACK_COMPARE = "Non ho trovato elementi sufficienti per un confronto affidabile."


def _clean_source(source: object, known_ids: set[uuid.UUID]) -> SourceRef | None:
    if not isinstance(source, dict):
        return None
    filename = str(source.get("document_filename") or "documento")
    location = str(source.get("location") or "Documento")
    content = str(source.get("content") or "")[:600]
    raw_id = source.get("document_id")
    document_id = None
    if isinstance(raw_id, str):
        try:
            candidate = uuid.UUID(raw_id)
            if candidate in known_ids:
                document_id = candidate
        except ValueError:
            pass
    if document_id is None and known_ids:
        document_id = next(iter(known_ids))
    if document_id is None:
        return None
    return SourceRef(
        document_id=document_id,
        document_filename=filename,
        location=location,
        content=content,
    )


def _parse_json(text: str) -> object:
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    starts = [index for index in (cleaned.find("{"), cleaned.find("[")) if index >= 0]
    ends = [index for index in (cleaned.rfind("}"), cleaned.rfind("]")) if index >= 0]
    if not starts or not ends:
        raise ValueError("Nessun JSON trovato nella risposta")
    candidate = cleaned[min(starts) : max(ends) + 1]
    return json.loads(candidate)


async def _generate_json(system: str, prompt: str) -> object:
    try:
        return _parse_json(await generate(system, prompt))
    except (OllamaError, ValueError, json.JSONDecodeError):
        stricter = f"{prompt}\n\nRestituisci esclusivamente JSON valido, senza markdown."
        return _parse_json(await generate(system, stricter))


async def _collect(
    db: AsyncSession,
    user: User,
    document_ids: list[uuid.UUID],
    query: str,
    per_document: int = 4,
) -> list[SearchResult]:
    results: list[SearchResult] = []
    if document_ids:
        for document_id in document_ids:
            await get_accessible_document(db, document_id, user)
            found = await retrieve(
                db,
                query,
                user.id,
                user.role == "admin",
                limit=per_document,
                document_id=document_id,
            )
            results.extend(found)
    else:
        results.extend(
            await retrieve(db, query, user.id, user.role == "admin", limit=12)
        )

    unique: dict[uuid.UUID, SearchResult] = {}
    for item in results:
        unique.setdefault(item.chunk_id, item)
    return list(unique.values())


async def _load_documents(
    db: AsyncSession, ids: list[uuid.UUID]
) -> dict[uuid.UUID, Document]:
    if not ids:
        return {}
    rows = await db.scalars(select(Document).where(Document.id.in_(ids)))
    return {document.id: document for document in rows.all()}


def _context(results: list[SearchResult]) -> str:
    return "\n\n".join(
        f"[DOC {item.document_id}] {item.document_filename} — {item.location}\n{item.content}"
        for item in results
    )


def _fallback_rows(documents: dict[uuid.UUID, Document], results: list[SearchResult]) -> list[CompareRow]:
    by_document: dict[uuid.UUID, SearchResult] = {}
    for item in results:
        by_document.setdefault(item.document_id, item)
    return [
        CompareRow(
            aspect="Contenuto principale",
            values={
                str(document_id): (
                    by_document[document_id].content[:300]
                    if document_id in by_document
                    else "Informazioni non disponibili"
                )
                for document_id in documents
            },
            sources=[
                SourceRef(
                    document_id=item.document_id,
                    document_filename=item.document_filename,
                    location=item.location,
                    content=item.content[:300],
                )
                for item in by_document.values()
            ],
        )
    ]


async def compare_documents(
    db: AsyncSession, user: User, payload: CompareIn
) -> CompareOut:
    query = payload.question or "requisiti, differenze e punti principali"
    results = await _collect(db, user, payload.document_ids, query, per_document=4)
    if not results:
        return CompareOut(summary=FALLBACK_COMPARE, rows=[])

    documents = await _load_documents(db, [item.document_id for item in results])
    known_ids = set(documents)
    prompt = f"""Confronta i documenti qui sotto e restituisci un JSON con questa forma:
{{"summary":"sintesi del confronto","rows":[{{"aspect":"aspetto confrontato","values":{{"<document_id>":"valore nel documento"}},"sources":[{{"document_id":"<document_id>","document_filename":"nome","location":"posizione","content":"brano"}}]}}]}}

Usa solo le informazioni presenti nel testo. In "values" usa come chiavi esattamente gli ID dei documenti mostrati.
Restituisci al massimo 8 righe. Se due documenti differiscono, spiega la differenza.

TESTO:
{_context(results)}"""

    try:
        data = await _generate_json(JSON_SYSTEM_PROMPT, prompt)
        assert isinstance(data, dict)
        summary = str(data.get("summary") or "Confronto generato dai documenti.")
        raw_rows = data.get("rows") or []
        rows: list[CompareRow] = []
        for raw in raw_rows[:8]:
            if not isinstance(raw, dict):
                continue
            values = raw.get("values") or {}
            if not isinstance(values, dict):
                values = {}
            sources = [
                source
                for source in (
                    _clean_source(item, known_ids) for item in (raw.get("sources") or [])
                )
                if source is not None
            ]
            rows.append(
                CompareRow(
                    aspect=str(raw.get("aspect") or "Aspetto"),
                    values={str(key): str(value) for key, value in values.items()},
                    sources=sources,
                )
            )
        if not rows:
            rows = _fallback_rows(documents, results)
    except (OllamaError, ValueError, AssertionError, json.JSONDecodeError):
        summary = FALLBACK_COMPARE
        rows = _fallback_rows(documents, results)

    all_sources = [source for row in rows for source in row.sources]
    return CompareOut(summary=summary, rows=rows, sources=all_sources[:20])


def _quiz_fallback(results: list[SearchResult], count: int) -> QuizOut:
    items = [
        QuizItem(
            id=f"q{index}",
            type="flashcard",
            question=f"Che informazione riporta {item.document_filename} ({item.location})?",
            options=[],
            answer=item.content[:400],
            explanation="Risposta estratta direttamente dal documento.",
            source=SourceRef(
                document_id=item.document_id,
                document_filename=item.document_filename,
                location=item.location,
                content=item.content[:400],
            ),
        )
        for index, item in enumerate(results[:count], start=1)
    ]
    return QuizOut(items=items)


async def generate_quiz(db: AsyncSession, user: User, payload: QuizIn) -> QuizOut:
    results = await _collect(
        db, user, payload.document_ids, "concetti principali e definizioni", per_document=4
    )
    if not results:
        return QuizOut(items=[])
    documents = await _load_documents(db, [item.document_id for item in results])
    known_ids = set(documents)

    type_rule = {
        "multiple": "type deve essere sempre 'multiple' con 4 opzioni",
        "open": "type deve essere sempre 'open' con options vuota",
        "flashcard": "type deve essere sempre 'flashcard' con options vuota",
        "mixed": "usa una mistura di 'multiple', 'open' e 'flashcard'",
    }[payload.kind]

    prompt = f"""Genera {payload.count} domande di verifica in italiano basate solo sul testo seguente.
{type_rule}.
Restituisci JSON: {{"items":[{{"id":"q1","type":"multiple|open|flashcard","question":"...","options":["..."],"answer":"...","explanation":"...","source":{{"document_id":"<id>","document_filename":"...","location":"...","content":"..."}}}}]}}
Ogni domanda deve avere una fonte verificabile. Non inventare informazioni.

TESTO:
{_context(results)}"""

    try:
        data = await _generate_json(JSON_SYSTEM_PROMPT, prompt)
        assert isinstance(data, dict)
        raw_items = data.get("items") or []
        items: list[QuizItem] = []
        for index, raw in enumerate(raw_items[: payload.count], start=1):
            if not isinstance(raw, dict):
                continue
            kind = raw.get("type")
            if kind not in {"multiple", "open", "flashcard"}:
                kind = "open"
            options = raw.get("options") or []
            items.append(
                QuizItem(
                    id=str(raw.get("id") or f"q{index}"),
                    type=kind,
                    question=str(raw.get("question") or "Domanda"),
                    options=[str(option) for option in options][:6],
                    answer=str(raw.get("answer") or ""),
                    explanation=str(raw.get("explanation") or ""),
                    source=_clean_source(raw.get("source"), known_ids),
                )
            )
        if not items:
            raise ValueError("Nessuna domanda generata")
        return QuizOut(items=items)
    except (OllamaError, ValueError, AssertionError, json.JSONDecodeError):
        return _quiz_fallback(results, payload.count)


async def check_answer(db: AsyncSession, user: User, payload: QuizCheckIn) -> QuizCheckOut:
    def normalized(value: str) -> str:
        return re.sub(r"\W+", " ", value.lower()).strip()

    # Confronto esatto: evita valutazioni non deterministiche del modello.
    if normalized(payload.user_answer) == normalized(payload.expected_answer):
        return QuizCheckOut(
            correct=True,
            feedback="Risposta corretta secondo la fonte.",
            source=payload.source,
        )

    source_text = payload.source.content if payload.source else ""
    prompt = f"""Valuta la risposta dell'utente rispetto alla risposta attesa.
Restituisci JSON: {{"correct": true|false, "feedback": "spiegazione breve in italiano"}}

Domanda: {payload.question}
Risposta attesa: {payload.expected_answer}
Risposta utente: {payload.user_answer}
Fonte: {source_text[:800]}"""
    try:
        data = await _generate_json(JSON_SYSTEM_PROMPT, prompt)
        assert isinstance(data, dict)
        return QuizCheckOut(
            correct=bool(data.get("correct")),
            feedback=str(data.get("feedback") or "Valutazione completata."),
            source=payload.source,
        )
    except (OllamaError, ValueError, AssertionError, json.JSONDecodeError):
        expected = re.sub(r"\W+", " ", payload.expected_answer.lower()).strip()
        given = re.sub(r"\W+", " ", payload.user_answer.lower()).strip()
        correct = bool(expected) and (
            expected in given or given in expected or len(set(expected.split()) & set(given.split())) >= 2
        )
        return QuizCheckOut(
            correct=correct,
            feedback=(
                "La risposta è coerente con la fonte."
                if correct
                else f"La risposta attesa era: {payload.expected_answer}"
            ),
            source=payload.source,
        )


def _to_csv(data: dict) -> str:
    items = None
    for key in ("items", "requirements", "results", "entities"):
        value = data.get(key)
        if isinstance(value, list):
            items = value
            break

    output = io.StringIO()
    writer = csv.writer(output)
    if items and all(isinstance(item, dict) for item in items):
        headers: list[str] = []
        for item in items:
            for key in item:
                if key not in headers:
                    headers.append(key)
        writer.writerow(headers)
        for item in items:
            writer.writerow(
                [
                    json.dumps(item.get(key), ensure_ascii=False)
                    if isinstance(item.get(key), (list, dict))
                    else item.get(key, "")
                    for key in headers
                ]
            )
        return output.getvalue()

    writer.writerow(["campo", "valore"])
    for key, value in data.items():
        writer.writerow(
            [
                key,
                json.dumps(value, ensure_ascii=False)
                if isinstance(value, (list, dict))
                else value,
            ]
        )
    return output.getvalue()


async def extract_structured(
    db: AsyncSession, user: User, payload: ExtractIn
) -> ExtractOut:
    results = await _collect(
        db, user, payload.document_ids, payload.schema_hint, per_document=5
    )
    if not results:
        return ExtractOut(data={"items": []}, csv="campo,valore\n", sources=[])

    documents = await _load_documents(db, [item.document_id for item in results])
    known_ids = set(documents)
    prompt = f"""Estrai informazioni strutturate dal testo seguente in italiano.
Istruzione dell'utente: {payload.schema_hint}
Restituisci SOLO un JSON oggetto con una chiave "items" che contenga una lista di oggetti.
Ogni oggetto deve includere "page" quando disponibile e "source" con document_id, document_filename, location e content.
Non inventare dati. Se non trovi nulla, restituisci {{"items":[]}}.

TESTO:
{_context(results)}"""

    try:
        data = await _generate_json(JSON_SYSTEM_PROMPT, prompt)
        if isinstance(data, list):
            data = {"items": data}
        if not isinstance(data, dict):
            raise ValueError("JSON non valido")
    except (OllamaError, ValueError, json.JSONDecodeError):
        data = {
            "items": [
                {
                    "document": item.document_filename,
                    "location": item.location,
                    "page": item.page_number,
                    "content": item.content[:400],
                }
                for item in results
            ]
        }

    sources: list[SourceRef] = []
    raw_items = data.get("items")
    if isinstance(raw_items, list):
        for raw in raw_items:
            if isinstance(raw, dict):
                source = _clean_source(raw.get("source"), known_ids)
                if source is not None:
                    sources.append(source)
    if not sources:
        sources = [
            SourceRef(
                document_id=item.document_id,
                document_filename=item.document_filename,
                location=item.location,
                content=item.content[:400],
            )
            for item in results[:10]
        ]

    return ExtractOut(data=data, csv=_to_csv(data), sources=sources[:20])


async def analyze_excel(
    db: AsyncSession, user: User, payload: ExcelAnalysisIn
) -> ExcelAnalysisOut:
    document = await get_accessible_document(db, payload.document_id, user)
    if document.file_type != "xlsx":
        raise ValueError("Seleziona un file Excel (.xlsx)")

    deterministic = analyze_workbook(Path(document.stored_path), payload.question)
    if deterministic:
        raw_source = deterministic["sources"][0]
        try:
            document_id = uuid.UUID(str(payload.document_id))
        except ValueError:
            document_id = document.id
        return ExcelAnalysisOut(
            answer=deterministic["answer"],
            details=deterministic["details"],
            sources=[
                SourceRef(
                    document_id=document_id,
                    document_filename=document.filename,
                    location=(
                        f"Foglio '{raw_source['sheet_name']}' · Riga {raw_source['row_number']}"
                    ),
                    content=raw_source["content"],
                )
            ],
        )

    preview = preview_workbook(Path(document.stored_path))
    results = await retrieve(
        db,
        payload.question,
        user.id,
        user.role == "admin",
        limit=4,
        document_id=payload.document_id,
    )
    prompt = f"""Rispondi alla domanda usando solo il foglio Excel qui sotto.
Restituisci JSON: {{"answer":"risposta in italiano","details":{{}}}}

Domanda: {payload.question}

ANTEPRIMA:
{preview[:6000]}

BRANI INDICIZZATI:
{_context(results)}"""
    try:
        data = await _generate_json(JSON_SYSTEM_PROMPT, prompt)
        assert isinstance(data, dict)
        answer = str(data.get("answer") or "Non trovo la risposta nei documenti caricati.")
        details = data.get("details") or {}
    except (OllamaError, ValueError, AssertionError, json.JSONDecodeError):
        answer = "Non trovo la risposta nei documenti caricati."
        details = {}

    sources = [
        SourceRef(
            document_id=item.document_id,
            document_filename=item.document_filename,
            location=item.location,
            content=item.content[:400],
        )
        for item in results
    ]
    return ExcelAnalysisOut(answer=answer, details=details, sources=sources)
