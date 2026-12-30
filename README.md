# ProjectMentor AI

ProjectMentor AI is a local ideathon prototype for P08, “Understand Your Own Project?”. It maps uploaded code to project-specific viva questions, lets a student explain one question at a time, and builds an indicative report from the answers.

## Architecture

```mermaid
flowchart LR
  U[Student or faculty browser] -->|React / Vite| F[ProjectMentor frontend]
  F -->|JSON and multipart upload| A[FastAPI]
  A --> V[Validate files and safe ZIP paths]
  V --> I[Text index and static code inspection]
  I --> Q[File-grounded question set]
  A -. optional server-side LLM .-> L[OpenAI-compatible Chat Completions API]
  A --> D[(SQLite metadata and sessions)]
  F --> R[Interactive viva and Recharts report]
```

The backend extracts ZIP entries in memory after rejecting absolute paths and `..` traversal. It never writes or executes submitted code. A local analysis mode works without credentials. If `OPENAI_API_KEY` is configured, the prototype calls an OpenAI-compatible Chat Completions endpoint for a project summary and semantic answer evaluation; questions remain grounded in detected files and symbols.

## Run locally

Requirements: Node.js 20+, Python 3.10+.

### 1. Backend

```powershell
cd backend
py -m venv .venv
..venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
# Optional: add OPENAI_API_KEY and OPENAI_MODEL to backend/.env
uvicorn main:app --reload --port 8000
```

The backend loads `backend/.env` automatically at startup.

### 2. Frontend

In another terminal from the repository root:

```powershell
npm install
npm run dev
```

Open `http://localhost:5173`. SQLite is created at `backend/data/projectmentor.db` on first startup. The frontend expects the API at `http://127.0.0.1:8000`.

## Demo flow

1. Upload `samples/java-student-manager` as a ZIP, title it “Campus Student Manager”, and observe Java plus the detected classes and methods.
2. Start the viva; open the code context for any prompt, write an explanation, submit it, and review the rubric feedback.
3. Finish the viva and open the report to see the score calculated from the saved per-answer evaluations.
4. Repeat with `samples/python-ml-explorer` as a ZIP. Questions anchor to `train_model.py` and the dataset, split, pipeline, and evaluation symbols found in its code.
5. Open Faculty view to compare submitted projects and completed reports.

Create sample ZIPs by right-clicking either sample project folder and choosing **Send to → Compressed (zipped) folder**, or use PowerShell `Compress-Archive`.

## Tested formats and limitations

Implemented upload/index support: ZIP archives and individual Java, Python, C/C++, JavaScript/JSX, TypeScript/TSX, HTML, CSS, PHP, SQL, C#, Markdown, PDF, JSON, TOML, YAML, and YML files. PDF text extraction uses PyMuPDF. The two included demo projects are Java and Python source trees. Other formats/frameworks are detected by extension and text signatures; they have not been validated with a full test corpus. The prototype has not measured detection accuracy or processing-time metrics.

Python AST inspection currently extracts function and class names. Other languages use lightweight text pattern detection, so symbols and framework detection can be incomplete. Question generation selects real files and detected symbols but uses a locally generated prompt template set; it is not a claim that an LLM generated every question. The no-key evaluation mode is a clearly-labelled demonstration heuristic, not semantic assessment. Configure a key for LLM-assisted evaluation. Authentication and per-student access isolation are not implemented in this shared local prototype; do not upload confidential code.

## Safety and ethics

- Uploaded source is inspected as text and never executed.
- ZIP entries are checked against path traversal; file size and total upload limits apply.
- The prototype stores project analysis and viva answers in local SQLite. Delete the DB file to clear demo data.
- The LLM key stays on the backend. When configured, relevant project metadata and answer/source excerpts are sent to that provider; only upload authorized, non-confidential material.
- Scores are AI-generated indicative learning signals, not definitive judgments, plagiarism claims, or measures of student ability. Faculty should use them to support a conversation.
- Sample student names and project content are synthetic. No accuracy or impact percentages are asserted.

## Success metrics to measure in a pilot

Track upload completion rate, language/framework detection correctness against manually labelled projects, faculty-rated question relevance, evaluator agreement across repeated answers, median processing time, and student usefulness feedback. Establish a labelled baseline before reporting any percentage.

## Five-minute presentation outline

1. **Problem (1 min):** Students can produce a project without being able to explain their implementation; faculty need a fair, project-specific starting point.
2. **Solution and architecture (1 min):** Upload files, index what is actually present, map prompts back to code, and keep project metadata and session results in local SQLite.
3. **AI/data approach (1 min):** Static file inspection, technology signatures, source-linked prompts, optional server-side LLM evaluation, and answer-level concept gaps. Explain clearly when local demo mode is active.
4. **Live demo (1 min):** Upload Java sample, open a code-linked question, submit an answer, show feedback, then point out that the Python project produces different file anchors.
5. **Impact and limits (1 min):** Self-directed practice and faculty context; privacy, indicative scores, no code execution; next steps include a labelled evaluation set and student-scoped access controls.

## Possible judge questions

- **How is this universal?** The indexer handles multiple source extensions and mixed-language projects; signatures can surface common frameworks. Coverage is best-effort and must be validated on more repositories.
- **How do you keep questions grounded?** Every prompt is attached to an uploaded path and detected symbol/module, and the viva can show that file excerpt. Unknown details are not asserted as detected facts.
- **Is the score reliable?** It is an indicative prototype signal. Local mode is only a demonstration rubric; LLM mode compares the answer with expected concepts and source evidence. Neither replaces faculty judgment.
- **What about privacy?** Local mode stores data in SQLite on the running machine. With an LLM key, selected project evidence and answer text leave the machine for the configured provider. The shared prototype has no account isolation.
- **Does it run student code?** No. Files are decoded and inspected as text; ZIP traversal and size limits are checked.
- **How will you assess impact?** Measure upload success, detection correctness, question relevance, evaluation consistency, time, and student feedback on a manually reviewed pilot. No results are claimed yet.

## AI disclosure

This prototype may use a configured LLM provider for project summarization and answer evaluation. UI questions and the local heuristic can run without an LLM; these paths are labelled in the application.
