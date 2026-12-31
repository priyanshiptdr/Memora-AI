"""Reproducible 18-pair retrieval evaluation script for Phase 3 RAG."""

import math
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

os.environ.setdefault("DATABASE_URL", "sqlite+pysqlite:///:memory:")
os.environ.setdefault("JWT_SECRET_KEY", "eval-only-secret-key-at-least-32-characters-long")

from app.services.chunking_service import chunk_document_pages

_DIM = 768


def _lexical_hash_embed(texts: list[str]) -> list[list[float]]:
    vectors: list[list[float]] = []
    for text in texts:
        vec = [0.0] * _DIM
        for tok in re.findall(r"[a-z0-9]+", text.lower()):
            idx = sum(ord(c) * (i + 1) for i, c in enumerate(tok)) % _DIM
            vec[idx] += 1.0
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        vectors.append([v / norm for v in vec])
    return vectors


def _cosine(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b))


CORPUS_PAGES: list[tuple[int, str]] = [
    (1, "Arrays store elements in contiguous memory locations with O(1) random access."),
    (2, "Singly linked lists use nodes with pointers allowing O(1) insertion at the head."),
    (3, "Stacks follow LIFO order using push and pop operations in constant time."),
    (4, "Queues follow FIFO order and circular buffers avoid shifting elements."),
    (5, "Binary search halves the sorted search interval each step in O(log n) time."),
    (6, "Merge sort uses divide and conquer with guaranteed O(n log n) worst-case time."),
    (7, "Quicksort selects a pivot and partitions elements with O(n log n) average runtime."),
    (8, "Hash tables map keys using hash functions and handle collisions with chaining."),
    (9, "Binary search trees store smaller keys left and larger keys right."),
    (10, "AVL trees maintain balance factor in {-1, 0, 1} using single and double rotations."),
    (11, "Heaps are complete binary trees used to implement priority queues efficiently."),
    (12, "Breadth-first search explores graph vertices level by level using a queue."),
    (13, "Depth-first search traverses graph paths deeply using recursion or a stack."),
    (14, "Dijkstra algorithm computes shortest paths on graphs with non-negative edge weights."),
    (15, "Dynamic programming caches overlapping subproblem results via memoization or tabulation."),
    (16, "TCP establishes reliable connections via a three-way handshake: SYN, SYN-ACK, ACK."),
    (17, "Virtual memory maps virtual pages to physical frames using page tables and TLB."),
    (18, "ACID properties ensure atomicity, consistency, isolation, and durability in databases."),
]

EVAL_PAIRS: list[tuple[str, int]] = [
    ("How do arrays achieve O(1) random access?", 1),
    ("Which structure uses node pointers for O(1) head insertion?", 2),
    ("Explain LIFO push and pop operations.", 3),
    ("Why do circular buffers improve FIFO queues?", 4),
    ("What is the time complexity of binary search on sorted data?", 5),
    ("Which sorting algorithm guarantees O(n log n) worst-case complexity?", 6),
    ("How does quicksort use a pivot to partition elements?", 7),
    ("How do hash tables resolve collisions using chaining?", 8),
    ("Where are smaller and larger keys placed in a binary search tree?", 9),
    ("How do AVL trees maintain their balance factor?", 10),
    ("Why are heaps used for priority queues?", 11),
    ("Which traversal explores graph levels using a queue?", 12),
    ("How does depth-first search traverse a graph?", 13),
    ("When does Dijkstra algorithm find shortest paths?", 14),
    ("What is memoization in dynamic programming?", 15),
    ("Describe the TCP three-way handshake steps.", 16),
    ("How do page tables and TLB support virtual memory?", 17),
    ("What do the ACID database properties stand for?", 18),
]


def main() -> None:
    chunks = chunk_document_pages(CORPUS_PAGES)
    chunk_vecs = _lexical_hash_embed([c.content for c in chunks])
    query_vecs = _lexical_hash_embed([q for q, _ in EVAL_PAIRS])

    top1_hits = 0
    top3_hits = 0
    for idx, ((question, expected_page), q_vec) in enumerate(zip(EVAL_PAIRS, query_vecs), start=1):
        ranked = sorted(
            ((chunk.page_number, _cosine(q_vec, c_vec)) for chunk, c_vec in zip(chunks, chunk_vecs)),
            key=lambda item: item[1],
            reverse=True,
        )
        top1_page = ranked[0][0]
        top3_pages = [p for p, _ in ranked[:3]]
        hit1 = top1_page == expected_page
        hit3 = expected_page in top3_pages
        top1_hits += int(hit1)
        top3_hits += int(hit3)
        print(f"{idx:02d}. expected=p.{expected_page:02d} top1=p.{top1_page:02d} top3={top3_pages} hit@1={hit1}")

    total = len(EVAL_PAIRS)
    print(f"Hit@1: {top1_hits}/{total} ({top1_hits / total:.1%})")
    print(f"Hit@3: {top3_hits}/{total} ({top3_hits / total:.1%})")


if __name__ == "__main__":
    main()
