"""Page-aware text chunking service for RAG indexing."""

from dataclasses import dataclass

from app.core.config import get_settings


@dataclass(frozen=True)
class ChunkPiece:
    """Single page-scoped text chunk derived from one document."""

    page_number: int
    chunk_index: int
    content: str
    token_estimate: int


def _split_page_text(text: str, chunk_size: int, chunk_overlap: int) -> list[str]:
    cleaned = text.strip()
    if not cleaned:
        return []
    if len(cleaned) <= chunk_size:
        return [cleaned]

    chunks: list[str] = []
    start = 0
    length = len(cleaned)
    safe_overlap = min(chunk_overlap, max(0, chunk_size // 3))

    while start < length:
        end = min(length, start + chunk_size)
        if end < length:
            # Prefer breaking on paragraph, newline, sentence, or word boundary
            window = cleaned[start:end]
            for sep in ("\n\n", "\n", ". ", "? ", "! ", " "):
                pos = window.rfind(sep)
                if pos > chunk_size // 2:
                    end = start + pos + (1 if sep == " " else len(sep))
                    break

        piece = cleaned[start:end].strip()
        if piece:
            chunks.append(piece)

        if end >= length:
            break

        next_start = max(start + 1, end - safe_overlap)
        start = next_start

    return chunks


def chunk_document_pages(
    pages: list[tuple[int, str]],
    *,
    chunk_size: int | None = None,
    chunk_overlap: int | None = None,
) -> list[ChunkPiece]:
    """Chunk a single document's pages without crossing page or document boundaries."""
    settings = get_settings()
    target_size = chunk_size or settings.CHUNK_SIZE_CHARS
    target_overlap = settings.CHUNK_OVERLAP_CHARS if chunk_overlap is None else chunk_overlap

    result: list[ChunkPiece] = []
    chunk_idx = 0

    for page_number, page_text in pages:
        for piece in _split_page_text(page_text, target_size, target_overlap):
            result.append(
                ChunkPiece(
                    page_number=page_number,
                    chunk_index=chunk_idx,
                    content=piece,
                    token_estimate=max(1, len(piece) // 4),
                )
            )
            chunk_idx += 1

    return result
