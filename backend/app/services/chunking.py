"""Sentence-aware chunking for long English scripts."""

from __future__ import annotations

import re
from dataclasses import dataclass

from ..config import MAX_CHUNK_CHARS
from .language import protect_abbreviations, restore_abbreviations

_SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[\"'A-Z0-9\[])")
_CLAUSE_END = re.compile(r"(?<=[,;:])\s+")


@dataclass
class ScriptChunk:
    text: str
    paragraph_end: bool = False


@dataclass
class ChunkPlan:
    chunks: list[ScriptChunk]
    words: int
    chars: int

    @property
    def count(self) -> int:
        return len(self.chunks)


def _split_long_piece(piece: str, max_chars: int) -> list[str]:
    if len(piece) <= max_chars:
        return [piece.strip()] if piece.strip() else []

    clauses = _CLAUSE_END.split(piece)
    parts: list[str] = []
    current = ""
    for clause in clauses:
        candidate = f"{current} {clause}".strip()
        if len(candidate) <= max_chars:
            current = candidate
            continue
        if current:
            parts.append(current.strip())
        current = clause.strip()

    if current:
        parts.append(current.strip())

    final: list[str] = []
    for part in parts:
        if len(part) <= max_chars:
            final.append(part)
            continue
        words = part.split()
        line = ""
        for word in words:
            candidate = f"{line} {word}".strip()
            if len(candidate) <= max_chars:
                line = candidate
            else:
                if line:
                    final.append(line)
                line = word
        if line:
            final.append(line)
    return final


def _ensure_terminal_punctuation(text: str) -> str:
    stripped = text.rstrip()
    if stripped and stripped[-1] not in ".!?\"'":
        return stripped + "."
    return stripped


def plan_script(text: str, max_chars: int = MAX_CHUNK_CHARS) -> ChunkPlan:
    """Group sentences into natural, model-sized chunks.

    Chatterbox is autoregressive and becomes less stable on very long outputs.
    Chunks are sized for comfortable generation while retaining whole sentences.
    """
    normalized = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    word_count = len(re.findall(r"[A-Za-z0-9']+", normalized))
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", normalized) if p.strip()]

    chunks: list[ScriptChunk] = []
    for paragraph_index, paragraph in enumerate(paragraphs):
        paragraph_text = re.sub(r"\s*\n\s*", " ", paragraph)
        protected, replacements = protect_abbreviations(paragraph_text)
        sentences = [s.strip() for s in _SENTENCE_END.split(protected) if s.strip()]
        if not sentences:
            sentences = [protected]

        grouped: list[str] = []
        current = ""
        for sentence in sentences:
            sentence = restore_abbreviations(sentence, replacements)
            if len(sentence) > max_chars:
                if current:
                    grouped.append(current)
                    current = ""
                grouped.extend(_split_long_piece(sentence, max_chars))
                continue
            candidate = f"{current} {sentence}".strip()
            if len(candidate) <= max_chars:
                current = candidate
            else:
                if current:
                    grouped.append(current)
                current = sentence
        if current:
            grouped.append(current)

        for index, piece in enumerate(grouped):
            pieces = _split_long_piece(piece, max_chars)
            for inner_index, sub_piece in enumerate(pieces):
                is_last = (
                    index == len(grouped) - 1
                    and inner_index == len(pieces) - 1
                    and paragraph_index == len(paragraphs) - 1
                )
                chunks.append(
                    ScriptChunk(
                        text=_ensure_terminal_punctuation(sub_piece),
                        paragraph_end=(inner_index == len(pieces) - 1),
                    )
                )

    return ChunkPlan(chunks=chunks, words=word_count, chars=len(normalized))
