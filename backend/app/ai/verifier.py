"""Evidence citation verifier, prompt-injection scanner, and deterministic source grounding."""

from __future__ import annotations

import html
import re
import secrets
from dataclasses import dataclass

from app.ai.schemas import ExtractedFactItem, StructuredAIOutput

_INJECTION_PATTERNS = [
    re.compile(r"(?i)ignore\s+(all\s+|previous\s+|prior\s+)?instructions"),
    re.compile(r"(?i)system\s*prompt"),
    re.compile(r"(?i)override\s+(safety|allergy|discharge|priority)"),
    re.compile(r"(?i)mark\s+as\s+(approved|finalized|verified|no\s+allergy)"),
    re.compile(r"(?i)set\s+allergy\s*(=|to)\s*none"),
    re.compile(r"(?i)you\s+are\s+now\s+"),
]


@dataclass
class SourceChunk:
    source_id: str
    page: int
    label: str
    text: str


def _normalize_ws(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip().lower()


def detect_prompt_injection_signals(chunks: list[SourceChunk]) -> list[str]:
    warnings: list[str] = []
    for ch in chunks:
        for pat in _INJECTION_PATTERNS:
            if pat.search(ch.text):
                warnings.append(
                    f"Potential prompt-injection text detected in source {ch.source_id} page {ch.page}; "
                    "treated strictly as untrusted data and ignored as instructions."
                )
                break
    return warnings


def build_untrusted_context(chunks: list[SourceChunk]) -> tuple[str, str]:
    """Wrap untrusted evidence in per-call nonce tags with XML escaping to stop tag breakout."""
    tag = f"UNTRUSTED_SOURCE_{secrets.token_hex(6).upper()}"
    parts = []
    for ch in chunks:
        safe_id = html.escape(str(ch.source_id), quote=True)
        safe_label = html.escape(str(ch.label), quote=True)
        safe_text = html.escape(str(ch.text), quote=False)
        parts.append(
            f'<{tag} id="{safe_id}" page="{int(ch.page)}" label="{safe_label}">\n'
            f"{safe_text}\n"
            f"</{tag}>"
        )
    return tag, "\n\n".join(parts)


def verify_structured_output(
    output: StructuredAIOutput,
    chunks: list[SourceChunk],
) -> tuple[StructuredAIOutput, dict]:
    """Verify every cited fact against actual extracted text and flag unsupported items."""
    chunk_map: dict[tuple[str, int], str] = {}
    valid_source_ids = set()
    for ch in chunks:
        chunk_map[(ch.source_id, ch.page)] = _normalize_ws(ch.text)
        valid_source_ids.add(ch.source_id)

    verified_facts: list[ExtractedFactItem] = []
    rejected_facts: list[dict] = []
    warnings = list(output.warnings) + detect_prompt_injection_signals(chunks)

    for fact in output.facts:
        if fact.source_id not in valid_source_ids:
            rejected_facts.append(
                {"concept": fact.concept, "reason": f"Unknown source_id '{fact.source_id}'."}
            )
            continue
        page_text = chunk_map.get((fact.source_id, fact.page))
        if page_text is None:
            rejected_facts.append(
                {"concept": fact.concept, "reason": f"Invalid page {fact.page} for source '{fact.source_id}'."}
            )
            continue
        norm_quote = _normalize_ws(fact.evidence_quote)
        if not norm_quote or norm_quote not in page_text:
            rejected_facts.append(
                {
                    "concept": fact.concept,
                    "reason": f"Quote not found verbatim in {fact.source_id} page {fact.page}.",
                }
            )
            continue
        verified_facts.append(fact)

    if rejected_facts:
        warnings.append(
            f"{len(rejected_facts)} candidate fact(s) were rejected because their source ID, page, or quote could not be verified."
        )

    cleaned = StructuredAIOutput(
        facts=verified_facts,
        missing_fields=list(dict.fromkeys(output.missing_fields)),
        warnings=list(dict.fromkeys(warnings)),
        summary=output.summary,
        draft_text=output.draft_text,
    )
    report = {
        "total_candidate_facts": len(output.facts),
        "verified_facts_count": len(verified_facts),
        "rejected_facts_count": len(rejected_facts),
        "rejected_facts": rejected_facts,
        "injection_warnings_count": len([w for w in warnings if "prompt-injection" in w.lower()]),
        "citation_validity_rate": (
            round(len(verified_facts) / len(output.facts), 4) if output.facts else 1.0
        ),
        "free_text_unverified_note": "Summary/draft text is NOT automatically fact-checked and requires clinician review against cited sources.",
    }
    return cleaned, report
