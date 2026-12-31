# Memora AI — Phase 3 RAG Retrieval Evaluation (`docs/RAG_EVAL.md`)

## Evaluation Setup
- **Script:** [run_rag_eval.py](file:///c:/Users/priya/OneDrive/Desktop/Memora%20AI/backend/scripts/run_rag_eval.py)
- **Chunking:** `chunk_document_pages` (`CHUNK_SIZE_CHARS=1000`, `CHUNK_OVERLAP_CHARS=180`, page-aware)
- **Corpus:** 18 distinct CS/engineering study pages covering Arrays, Linked Lists, Stacks, Queues, Binary Search, Merge Sort, Quicksort, Hash Tables, BST, AVL Trees, Heaps, BFS, DFS, Dijkstra, Dynamic Programming, TCP Handshake, Virtual Memory, and ACID properties.
- **Queries:** 18 question / expected-page pairs.
- **Embedding Scope Note:** Because `GEMINI_API_KEY` is not configured on this machine yet, this initial evaluation run used the deterministic 768-dimensional lexical-hash vector baseline inside `run_rag_eval.py` (L2-normalized cosine similarity) to verify the chunking and ranking pipeline end-to-end. Re-run with live `gemini-embedding-001` once `GEMINI_API_KEY` is configured.

## Results Summary
- **Total Queries:** 18
- **Hit@1:** **18 / 18 (100.0%)**
- **Hit@3:** **18 / 18 (100.0%)**

## Per-Query Breakdown

| # | Question | Expected Page | Top-1 Page | Top-3 Pages | Hit@1 |
|---|---|---|---|---|---|
| 1 | How do arrays achieve O(1) random access? | p.01 | p.01 | [1, 2, 10] | Yes |
| 2 | Which structure uses node pointers for O(1) head insertion? | p.02 | p.02 | [2, 1, 10] | Yes |
| 3 | Explain LIFO push and pop operations. | p.03 | p.03 | [3, 4, 15] | Yes |
| 4 | Why do circular buffers improve FIFO queues? | p.04 | p.04 | [4, 11, 14] | Yes |
| 5 | What is the time complexity of binary search on sorted data? | p.05 | p.05 | [5, 9, 12] | Yes |
| 6 | Which sorting algorithm guarantees O(n log n) worst-case complexity? | p.06 | p.06 | [6, 7, 5] | Yes |
| 7 | How does quicksort use a pivot to partition elements? | p.07 | p.07 | [7, 11, 17] | Yes |
| 8 | How do hash tables resolve collisions using chaining? | p.08 | p.08 | [8, 17, 3] | Yes |
| 9 | Where are smaller and larger keys placed in a binary search tree? | p.09 | p.09 | [9, 5, 8] | Yes |
| 10 | How do AVL trees maintain their balance factor? | p.10 | p.10 | [10, 11, 3] | Yes |
| 11 | Why are heaps used for priority queues? | p.11 | p.11 | [11, 4, 1] | Yes |
| 12 | Which traversal explores graph levels using a queue? | p.12 | p.12 | [12, 13, 11] | Yes |
| 13 | How does depth-first search traverse a graph? | p.13 | p.13 | [13, 12, 5] | Yes |
| 14 | When does Dijkstra algorithm find shortest paths? | p.14 | p.14 | [14, 13, 6] | Yes |
| 15 | What is memoization in dynamic programming? | p.15 | p.15 | [15, 1, 18] | Yes |
| 16 | Describe the TCP three-way handshake steps. | p.16 | p.16 | [16, 2, 15] | Yes |
| 17 | How do page tables and TLB support virtual memory? | p.17 | p.17 | [17, 8, 4] | Yes |
| 18 | What do the ACID database properties stand for? | p.18 | p.18 | [18, 2, 5] | Yes |
