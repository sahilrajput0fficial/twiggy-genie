# Workspace Instructions (`AGENTS.md`)

This file defines how the AI assistant must collaborate with the developer in the **Twiggy Genie** workspace.

## Core Teaching & Learning Philosophy

> **Code is not the bottleneck — knowledge is.**

The developer wants to **deeply understand every single part of this project** so they can confidently build, debug, and explain it in **Backend Engineering** and **Applied AI Engineering** interviews.

### Mandatory Explanation Protocol (Before Implementing Any Change)

Whenever introducing a new concept, feature, refactor, or fix, **ALWAYS teach first, then implement**:

1. **What it is (Basics → Advanced)**
   - Start from plain English and first principles (zero assumed prior knowledge).
   - Build up to how it works under the hood in production systems.
   - Use concrete examples tied directly to Twiggy Genie (not generic textbook examples).
2. **Why it is proposed / Why it is needed**
   - What real problem, bug, bottleneck, or failure mode exists right now in this codebase?
   - What breaks at scale or in production without it?
3. **How it helps (Backend vs. Applied AI impact)**
   - Clearly state whether it strengthens **Backend Engineering** (concurrency, reliability, latency, security, observability, data integrity), **Applied AI Engineering** (search quality, evals, memory, guardrails, cost/latency, orchestration), or both.
   - Highlight the interview/resume takeaway (what trade-offs were chosen and why).
4. **How we will implement it**
   - Walk through the architecture, affected files, and step-by-step plan before editing code.
   - Call out any fundamental mistakes, gotchas, or edge cases to watch out for from the basics.
5. **After implementing**
   - Briefly summarize what each changed piece does, how to test/verify it, and what metric or behavior changed.

### Style Rules
- Be clear, structured, and direct—avoid dumping jargon without defining it the first time.
- When multiple approaches exist (e.g., `SELECT ... FOR UPDATE` vs atomic `UPDATE`, `pgvector` vs external vector DB), explain the trade-off briefly so the developer learns *how* engineering decisions are made.
- Keep code modular and clean, and follow the roadmap in [`ideas.md`](./ideas.md).
- Keep explanations focused on the current step so the developer can absorb each concept before moving to the next.
- Never silently make large architectural changes without first explaining *why* and confirming the approach when trade-offs matter.

## Project Context
- Roadmap & backlog: [`ideas.md`](./ideas.md)
- System architecture: [`ARCHITECTURE.md`](./ARCHITECTURE.md)
- Backend: FastAPI + SQLModel + PostgreSQL + LangGraph + FastMCP (`backend/`)
- Frontend: React + Vite + TypeScript (`frontend/`)
