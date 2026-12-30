from __future__ import annotations

import ast
import io
import json
import os
import re
import sqlite3
import zipfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")
DATA = ROOT / "data"
DATA.mkdir(exist_ok=True)
DB = DATA / "projectmentor.db"
MAX_FILE = 15 * 1024 * 1024
MAX_TOTAL = 50 * 1024 * 1024
MAX_FILES = 350
SKIP_PARTS = {"node_modules", ".git", "dist", "build", "venv", ".venv", "__pycache__", "target"}
EXT_LANG = {".py":"Python", ".java":"Java", ".c":"C", ".h":"C/C++", ".cpp":"C++", ".cc":"C++", ".hpp":"C++", ".js":"JavaScript", ".jsx":"JavaScript/React", ".ts":"TypeScript", ".tsx":"TypeScript/React", ".html":"HTML", ".css":"CSS", ".php":"PHP", ".sql":"SQL", ".cs":"C#", ".go":"Go", ".rs":"Rust", ".md":"Markdown", ".pdf":"PDF"}
SOURCE_EXT = set(EXT_LANG) - {".md", ".pdf"}

app = FastAPI(title="ProjectMentor AI", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"], allow_methods=["*"], allow_headers=["*"])

def db():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    return conn

with db() as c:
    c.executescript("""
    CREATE TABLE IF NOT EXISTS projects(id INTEGER PRIMARY KEY, title TEXT, description TEXT, created_at TEXT, analysis TEXT);
    CREATE TABLE IF NOT EXISTS sessions(id INTEGER PRIMARY KEY, project_id INTEGER, created_at TEXT, score REAL, evaluations TEXT, FOREIGN KEY(project_id) REFERENCES projects(id));
    """)

def parse_pdf(data: bytes) -> str:
    try:
        import fitz
        doc = fitz.open(stream=data, filetype="pdf")
        return "\n".join(page.get_text() for page in doc)[:30000]
    except Exception:
        return ""

def source_summary(path: str, text: str) -> dict[str, Any]:
    ext = Path(path).suffix.lower()
    funcs: list[str] = []
    classes: list[str] = []
    endpoints: list[str] = []
    if ext == ".py":
        try:
            tree = ast.parse(text)
            funcs = [n.name for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))][:30]
            classes = [n.name for n in ast.walk(tree) if isinstance(n, ast.ClassDef)][:20]
        except SyntaxError: pass
    else:
        funcs = re.findall(r"(?:function\s+|(?:const|let|var)\s+)([A-Za-z_$][\w$]*)\s*(?:=\s*(?:async\s*)?(?:\([^)]*\)|[\w$]+)\s*=>)?", text)[:30]
        classes = re.findall(r"\bclass\s+([A-Za-z_$][\w$]*)", text)[:20]
    endpoints = re.findall(r"(?:app|router)\.(get|post|put|delete|patch)\s*\(\s*['\"]([^'\"]+)", text, re.I)[:15]
    imports = re.findall(r"(?:^import\s+([^\n;]+)|^from\s+([\w.]+)\s+import|require\(['\"]([^'\"]+))", text, re.M)
    names = sorted({next((v.strip().split()[0] for v in match if v), "") for match in imports if any(match)})[:25]
    return {"path":path, "language":EXT_LANG.get(ext, "Unknown"), "lines":len(text.splitlines()), "functions":list(dict.fromkeys(funcs)), "classes":list(dict.fromkeys(classes)), "endpoints":[f"{m.upper()} {u}" for m,u in endpoints], "imports":names, "text":text[:12000]}

def detect_frameworks(paths: list[str], texts: list[str]) -> list[str]:
    joined = "\n".join(texts).lower()
    result=[]
    rules={"React":["react", ".jsx", ".tsx"],"Angular":["@angular"],"Node.js":["node", "package.json"],"Express":["express("],"Django":["django"],"Flask":["flask"],"FastAPI":["fastapi"],"Spring Boot":["springboot", "spring-boot"],"Machine Learning":["scikit-learn", "sklearn", "tensorflow", "pytorch", "keras"],"Data Science":["pandas", "numpy", "matplotlib"],"Database / SQL":["sqlite", "mysql", "postgres", ".sql"],"IoT":["mqtt", "arduino", "raspberry pi"],"Cybersecurity":["cryptography", "bcrypt", "jwt", "oauth"]}
    for label, needles in rules.items():
        if any(n in joined for n in needles) or any(n in p.lower() for p in paths for n in needles if n.startswith(".")):
            result.append(label)
    return result

def build_analysis(title: str, description: str, files: list[dict[str,Any]]) -> dict[str,Any]:
    code=[f for f in files if Path(f["path"]).suffix.lower() in SOURCE_EXT]
    langs=sorted({f["language"] for f in code if f["language"] != "Unknown"})
    paths=[f["path"] for f in files]
    frameworks=detect_frameworks(paths,[f.get("text","") for f in files])
    components=[]
    for f in code:
        if f["functions"] or f["classes"] or f["endpoints"]:
            components.append({k:f[k] for k in ("path","functions","classes","endpoints","lines")})
    if not components:
        components=[{"path":f["path"],"functions":[],"classes":[],"endpoints":[],"lines":f["lines"]} for f in code[:12]]
    overview=description.strip() or f"{title} contains {len(code)} source files across {', '.join(langs) if langs else 'undetermined languages'}. Its purpose could not be reliably inferred from the available files."
    return {"title":title,"overview":overview,"languages":langs,"frameworks":frameworks,"file_count":len(files),"source_count":len(code),"files":paths[:80],"components":components[:40],"architecture":"Observed structure: " + (", ".join(paths[:8]) if paths else "no readable files"),"notes":["Analysis is based on uploaded file names and readable contents.","Project purpose and architecture are not inferred when evidence is insufficient.","Uploaded code was inspected as text and never executed."],"file_details":code[:80]}

def make_questions(a: dict[str,Any]) -> list[dict[str,Any]]:
    details=a["file_details"]
    if not details: return []
    result=[]
    levels=["Beginner","Beginner","Beginner","Intermediate","Intermediate","Intermediate","Advanced","Advanced","Advanced"]
    for i in range(9):
        f=details[i % len(details)]; funcs=f["functions"]; classes=f["classes"]
        target=(f"class {classes[0]}" if classes else f"function {funcs[0]}" if funcs else f"{f['path']} module")
        prompts=[f"What responsibility does {target} have in this project?",f"Walk through the main flow in {f['path']}. Which input does it receive and what does it produce?",f"What would you change in {f['path']} if the project needed to support a new use case?",f"How does {target} connect to the rest of the project?",f"Which edge case could break {f['path']}, and how would you handle it?",f"What design choice in {f['path']} affects maintainability or performance?",f"How would you test {target} and distinguish a real failure from a test setup problem?",f"If {f['path']} became a bottleneck, how would you investigate and improve it?",f"What trade-off does the implementation in {f['path']} make, and what evidence supports your choice?"]
        result.append({"id":i+1,"text":prompts[i],"difficulty":levels[i],"category":"Code understanding" if i%3==0 else "Implementation","file":f["path"],"symbol":target,"snippet":f.get("text","")[:2500],"reason":"This question is anchored to an uploaded file and a detected symbol or module.","expected":["Accurately describes the observed file or symbol", "Explains a relevant input, behavior, or responsibility", "Connects the explanation to the project context"]})
    return result

async def llm(prompt: str) -> str | None:
    key=os.getenv("OPENAI_API_KEY")
    if not key: return None
    model=os.getenv("OPENAI_MODEL","gpt-4o-mini")
    try:
        async with httpx.AsyncClient(timeout=35) as client:
            r=await client.post("https://api.openai.com/v1/chat/completions",headers={"Authorization":f"Bearer {key}"},json={"model":model,"messages":[{"role":"user","content":prompt}],"temperature":0.2})
            r.raise_for_status()
            return r.json()["choices"][0]["message"]["content"]
    except Exception as e:
        raise HTTPException(502, f"LLM request failed: {type(e).__name__}. Check API configuration and retry.")

@app.get("/api/health")
def health(): return {"ok":True,"mode":"llm" if os.getenv("OPENAI_API_KEY") else "local demo"}

@app.post("/api/projects")
async def create_project(title: str=Form(...), description: str=Form(""), files: list[UploadFile]=File(...)):
    if not title.strip(): raise HTTPException(400,"Project title is required")
    if not files: raise HTTPException(400,"Select at least one file")
    contents=[]; total=0
    for up in files:
        name=up.filename or "upload"
        if Path(name).suffix.lower()==".exe": raise HTTPException(400,"Executable files are not accepted")
        data=await up.read(MAX_FILE+1)
        if len(data)>MAX_FILE: raise HTTPException(413,f"{name} exceeds the 15 MB per-file limit")
        total+=len(data)
        if total>MAX_TOTAL: raise HTTPException(413,"Upload exceeds the 50 MB total limit")
        contents.append((name,data))
    indexed=[]
    for name,data in contents:
        if name.lower().endswith(".zip"):
            try: z=zipfile.ZipFile(io.BytesIO(data))
            except zipfile.BadZipFile: raise HTTPException(400,f"{name} is not a valid ZIP")
            entries=z.infolist()
            if len(entries)>MAX_FILES: raise HTTPException(413,"ZIP contains more than 350 entries")
            for info in entries:
                if info.is_dir(): continue
                pp=PurePosixPath(info.filename.replace("\\","/"))
                if pp.is_absolute() or ".." in pp.parts or (len(pp.parts)>1 and pp.parts[0].endswith(":")): raise HTTPException(400,"ZIP contains an unsafe path")
                if len(info.filename)>240 or info.file_size>MAX_FILE: continue
                if any(part.lower() in SKIP_PARTS for part in pp.parts): continue
                ext=Path(pp.name).suffix.lower()
                if ext not in SOURCE_EXT and ext not in {".md",".pdf",".json",".toml",".yaml",".yml"}: continue
                raw=z.read(info)
                text=parse_pdf(raw) if ext==".pdf" else raw.decode("utf-8",errors="replace")
                indexed.append(source_summary(str(pp),text) if ext in SOURCE_EXT else {"path":str(pp),"language":EXT_LANG.get(ext,"Documentation"),"lines":len(text.splitlines()),"functions":[],"classes":[],"endpoints":[],"imports":[],"text":text[:12000]})
        else:
            ext=Path(name).suffix.lower()
            if ext not in SOURCE_EXT and ext not in {".md",".pdf",".json",".toml",".yaml",".yml"}: continue
            text=parse_pdf(data) if ext==".pdf" else data.decode("utf-8",errors="replace")
            indexed.append(source_summary(Path(name).name,text) if ext in SOURCE_EXT else {"path":Path(name).name,"language":EXT_LANG.get(ext,"Documentation"),"lines":len(text.splitlines()),"functions":[],"classes":[],"endpoints":[],"imports":[],"text":text[:12000]})
    if not indexed: raise HTTPException(400,"No supported source or documentation files found")
    analysis=build_analysis(title,description,indexed)
    analysis["questions"]=make_questions(analysis)
    question_prompt="Create 8 or 9 genuinely project-specific oral viva questions from this evidence. Mix beginner, intermediate, advanced. Return JSON object {questions:[{text,difficulty,category,file,symbol,reason,expected}]} only. Every file must be copied from the supplied files list, and every expected list should contain 2-4 answer concepts grounded in supplied code. Do not invent code behavior. Evidence: " + json.dumps({"files":analysis["files"],"components":analysis["components"],"languages":analysis["languages"],"frameworks":analysis["frameworks"],"source": [{"path":f["path"],"text":f.get("text","")[:1800]} for f in analysis["file_details"][:12]]},ensure_ascii=False)[:14000]
    qraw=await llm(question_prompt)
    if qraw:
        try:
            parsed=json.loads(re.sub(r"^```(?:json)?|```$","",qraw.strip(),flags=re.I).strip())
            allowed={f["path"] for f in analysis["file_details"]}
            generated=[]
            for i,q in enumerate(parsed["questions"][:10]):
                if q.get("file") not in allowed or not q.get("text") or not isinstance(q.get("expected"),list): continue
                generated.append({"id":i+1,"text":str(q["text"]),"difficulty":q.get("difficulty","Intermediate"),"category":q.get("category","Project understanding"),"file":q["file"],"symbol":q.get("symbol","Project module"),"snippet":next(f["text"][:2500] for f in analysis["file_details"] if f["path"]==q["file"]),"reason":q.get("reason","Generated from the uploaded source evidence."),"expected":q["expected"][:5]})
            if len(generated)>=5: analysis["questions"]=generated
        except Exception: pass
    raw=await llm("Summarize this observed student project without inventing details. Return 3 concise bullets. Uploaded evidence: "+json.dumps({"title":title,"files":analysis["files"],"languages":analysis["languages"],"components":analysis["components"][:12]},ensure_ascii=False)[:14000])
    analysis["llm_summary"]=raw
    analysis["mode"]="AI-assisted" if raw or qraw else "Local analysis demo"
    with db() as c:
        cur=c.execute("INSERT INTO projects(title,description,created_at,analysis) VALUES(?,?,?,?)",(title.strip(),description,datetime.now(timezone.utc).isoformat(),json.dumps(analysis)))
        pid=cur.lastrowid
    analysis["id"]=pid
    return analysis

class EvalIn(BaseModel): project_id:int; question:dict[str,Any]; answer:str

@app.post("/api/evaluate")
async def evaluate(payload: EvalIn):
    if not payload.answer.strip(): raise HTTPException(400,"Write an answer before submitting")
    with db() as c:
        row=c.execute("SELECT analysis FROM projects WHERE id=?",(payload.project_id,)).fetchone()
    if not row: raise HTTPException(404,"Project not found")
    a=json.loads(row["analysis"]); q=payload.question
    evidence=next((f for f in a["file_details"] if f["path"]==q.get("file")),None)
    context={"question":q.get("text"),"expected_concepts":q.get("expected"),"answer":payload.answer,"source_file":q.get("file"),"source_excerpt":(evidence or {}).get("text","")[:1800]}
    raw=await llm("Evaluate this viva answer against the actual source evidence. Return JSON with score (0-10), feedback, correct_concepts array, missing_concepts array, incorrect_statements array, suggested_explanation, and category_scores object with conceptual, code, technical, problem_solving, explanation each 0-10. Reward valid explanations; flag unsupported/contradictory claims. JSON only.\n"+json.dumps(context)[:8000])
    if raw:
        try:
            data=json.loads(re.sub(r"^```(?:json)?|```$","",raw.strip(),flags=re.I).strip())
            score=max(0,min(10,float(data["score"])))
        except Exception: raise HTTPException(502,"AI response did not match the expected evaluation format")
    else:
        words=set(re.findall(r"[a-zA-Z][\w-]+",payload.answer.lower()))
        expected=q.get("expected",[]); hits=[x for x in expected if any(w in words for w in re.findall(r"[a-z]+",x.lower()) if len(w)>4)]
        score=round(min(7.0,2.5+len(payload.answer.split())/18+len(hits)*0.8),1)
        data={"score":score,"feedback":"Local demonstration rubric: answer length and concept signals were checked. Enable OPENAI_API_KEY for contextual semantic evaluation.","correct_concepts":hits,"missing_concepts":[x for x in expected if x not in hits],"incorrect_statements":[],"suggested_explanation":"Connect the detected symbol to its observed behavior, then explain one input, output, and relevant design choice.","follow_up_question":f"Which specific line or behavior in {q.get('file')} supports your explanation?","category_scores":{"conceptual":score,"code":score,"technical":score,"problem_solving":score,"explanation":score}}
    data["score"]=score; data["mode"]="AI-assisted" if raw else "Local demonstration rubric"
    return data

class SessionIn(BaseModel): project_id:int; evaluations:list[dict[str,Any]]
@app.post("/api/sessions")
def save_session(payload:SessionIn):
    if not payload.evaluations: raise HTTPException(400,"No answers to save")
    score=round(sum(float(x.get("score",0)) for x in payload.evaluations)/len(payload.evaluations)*10,1)
    with db() as c:
        cur=c.execute("INSERT INTO sessions(project_id,created_at,score,evaluations) VALUES(?,?,?,?)",(payload.project_id,datetime.now(timezone.utc).isoformat(),score,json.dumps(payload.evaluations)))
        sid=cur.lastrowid
    return {"id":sid,"score":score}

@app.get("/api/projects")
def projects():
    with db() as c: rows=c.execute("SELECT id,title,description,created_at,analysis FROM projects ORDER BY id DESC").fetchall()
    result=[]
    for r in rows:
        a=json.loads(r["analysis"]); result.append({"id":r["id"],"title":r["title"],"description":r["description"],"created_at":r["created_at"],"languages":a["languages"],"file_count":a["file_count"],"analysis":a})
    return result

@app.get("/api/sessions")
def sessions():
    with db() as c: rows=c.execute("SELECT s.*,p.title FROM sessions s JOIN projects p ON p.id=s.project_id ORDER BY s.id DESC").fetchall()
    return [{"id":r["id"],"project_id":r["project_id"],"title":r["title"],"created_at":r["created_at"],"score":r["score"],"evaluations":json.loads(r["evaluations"])} for r in rows]
