from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel
import os
import subprocess
import uuid
import re
import random
import glob
import time
from datetime import datetime
from typing import Dict
from your_rag_script import generate_rag_question 

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# In-memory storage for job status
jobs: Dict[str, dict] = {}

class QuestionRequest(BaseModel):
    grade: str
    title: str
    topic: str
    difficulty: str
    marks: int
    tutor_name: str

def tex_escape(text):
    if not text: return ""
    conv = {
        '&': r'\&',
        '%': r'\%',
        '$': r'\$',
        '#': r'\#',
        '_': r'\_',
        '{': r'\{',
        '}': r'\}',
        '~': r'\textasciitilde{}',
        '^': r'\textasciicircum{}',
        '\\': r'\textbackslash{}',
    }
    regex = re.compile('|'.join(re.escape(str(key)) for key in sorted(conv.keys(), key=lambda item: -len(item))))
    return regex.sub(lambda match: conv[match.group()], text)

def remove_file(path: str):
    if os.path.exists(path):
        os.remove(path)

def cleanup_outputs():
    """Delete all existing output_* files to keep the directory tidy."""
    for pattern in ["output_*.pdf", "output_*.tex", "output_*.log", "output_*.aux"]:
        for file_path in glob.glob(pattern):
            try:
                os.remove(file_path)
            except Exception as e:
                print(f"Error removing {file_path}: {e}")

def sanitize_latex(text):
    if not text: return ""
    text = text.replace("\t", "\\t").replace("\n", "\\n").replace("\r", "\\r")
    text = text.replace("\theta", "\\theta").replace("\tau", "\\tau").replace("\times", "\\times")
    
    def balance_delimiters(match):
        content = match.group(0)
        lefts = len(re.findall(r'\\left(?![a-zA-Z])', content))
        rights = len(re.findall(r'\\right(?![a-zA-Z])', content))
        if lefts > rights:
            inner = match.group(1)
            inner += " \\right." * (lefts - rights)
            if content.startswith('\\['): return f"\\[{inner}\\]"
            else: return f"\\({inner}\\)"
        return content

    text = re.sub(r'\\\[(.*?)\\\]', balance_delimiters, text, flags=re.DOTALL)
    text = re.sub(r'\\\((.*?)\\\)', balance_delimiters, text, flags=re.DOTALL)

    if text.count('$$') % 2 != 0: text += '$$'
    envs = [('\\(', '\\)'), ('\\[', '\\]'), ('{', '}')]
    for start, end in envs:
        s_count, e_count = text.count(start), text.count(end)
        if s_count > e_count: text += (end * (s_count - e_count))
        elif e_count > s_count: text = (start * (e_count - s_count)) + text

    raw_dollars = len(re.findall(r'(?<!\\)\$', text))
    if raw_dollars % 2 != 0: text += '$'
    return text

def create_latex_pdf(questions, total_marks, title, tutor_name, job_id):
    template_path = "templates/template.tex"
    if not os.path.exists(template_path):
        raise Exception(f"Template not found at {template_path}")
        
    with open(template_path, "r") as f:
        template_content = f.read()

    questions_tex = ""
    for i, q in enumerate(questions):
        body = q.get("question_text", "")
        parts = q.get("parts", [])
        q_marks = q.get("marks", 0)
        final_body = sanitize_latex(body)
        if parts:
            parts_tex = "\n\\begin{enumerate}[label=(\\alph*)]\n"
            for p in parts:
                p_text = sanitize_latex(p.get("part_text", ""))
                p_marks = p.get("marks", 1)
                parts_tex += f"  \\item {p_text} \\hfill \\mbox{{({p_marks})}}\n"
            parts_tex += "\\end{enumerate}\n"
            final_body += parts_tex
        questions_tex += f"\\question{{{i+1}}}{{{q_marks}}}{{\n{final_body}\n}}\n"

    start_marker = "% --- QUESTIONS ---"
    parts = template_content.split(start_marker)
    header = parts[0] + start_marker + "\n\n"
    header = header.replace("\\newcommand{\\coursename}{Mathematics}", f"\\newcommand{{\\coursename}}{{{tex_escape(title)}}}")
    header = header.replace("\\newcommand{\\tutorname}{Domenic Seto}", f"\\newcommand{{\\tutorname}}{{{tex_escape(tutor_name)}}}")
    
    if not tutor_name or not tutor_name.strip():
        header = header.replace("\\tutorname{} | ", "")
        # Remove the Tutor line in header
        header = re.sub(r'.*Tutor: \\tutorname.*?\n', '', header)

    header = header.replace("\\newcommand{\\todaydate}{DD/MM/YYYY}", f"\\newcommand{{\\todaydate}}{{{datetime.now().strftime('%d %b %Y')}}}")
    header = header.replace("Total Marks: 10", f"Total Marks: {total_marks}")
    header = header.replace("Expected Time: 15 mins", f"Expected Time: {round(0.8 * total_marks)}--{round(1.5 * total_marks)} mins")
    
    full_tex = header + questions_tex + "\n\\end{document}"
    tex_filename = f"output_{job_id}.tex"
    with open(tex_filename, "w", encoding="utf-8") as f:
        f.write(full_tex)

    pdf_path = f"output_{job_id}.pdf"
    compilation_error = None
    try:
        subprocess.run(["pdflatex", "-interaction=nonstopmode", tex_filename], check=True, capture_output=True)
    except subprocess.CalledProcessError:
        # Check if PDF was still generated despite errors
        if os.path.exists(pdf_path):
            log_filename = f"output_{job_id}.log"
            if os.path.exists(log_filename):
                with open(log_filename, "r", errors="replace") as log_file:
                    log_lines = log_file.readlines()
                    extracted_errors = [line.strip() for line in log_lines if line.startswith("!")]
                    if extracted_errors:
                        compilation_error = " | ".join(extracted_errors[:2])
        else:
            raise Exception("LaTeX compilation failed completely.")

    for ext in ["tex", "log", "aux"]:
        p = f"output_{job_id}.{ext}"
        if os.path.exists(p): os.remove(p)

    return pdf_path, compilation_error

def run_generation_task(job_id: str, req: QuestionRequest):
    try:
        current_marks = 0
        questions = []
        max_iterations = 30 
        iterations = 0
        
        while current_marks < req.marks and iterations < max_iterations:
            # Check for cancellation
            if jobs.get(job_id, {}).get("status") == "cancelled":
                return

            remaining = req.marks - current_marks
            target_marks = min(remaining, random.randint(3, 7))
            if remaining <= 2: target_marks = remaining

            q_data = generate_rag_question(
                topic=req.topic,
                difficulty=req.difficulty,
                marks=target_marks,
                grade_filter=req.grade
            )
            
            if q_data.get("marks", 0) > 0:
                questions.append(q_data)
                current_marks += q_data["marks"]
            
            iterations += 1
            progress = min(current_marks / req.marks, 0.95)
            jobs[job_id]["progress"] = round(progress, 2)
            jobs[job_id]["message"] = f"Generated {current_marks}/{req.marks} marks..."

        if not questions:
            jobs[job_id]["status"] = "failed"
            jobs[job_id]["error"] = "Failed to generate any questions."
            return

        jobs[job_id]["message"] = "Generating PDF..."
        pdf_path, comp_err = create_latex_pdf(questions, current_marks, req.title, req.tutor_name, job_id)
        
        if comp_err:
            jobs[job_id]["status"] = "completed_with_errors"
            jobs[job_id]["error"] = f"PDF generated with LaTeX issues: {comp_err}"
        else:
            jobs[job_id]["status"] = "completed"
        
        jobs[job_id]["progress"] = 1.0
        jobs[job_id]["pdf_path"] = pdf_path
        jobs[job_id]["filename"] = f"revision_{req.title.lower().replace(' ', '_')[:20]}.pdf"
        
    except Exception as e:
        print(f"Task error: {e}")
        jobs[job_id]["status"] = "failed"
        jobs[job_id]["error"] = str(e)

@app.post("/api/generate")
async def generate_question(req: QuestionRequest, background_tasks: BackgroundTasks):
    cleanup_outputs()
    job_id = str(uuid.uuid4())
    jobs[job_id] = {
        "status": "processing",
        "progress": 0.0,
        "message": "Starting generation...",
        "pdf_path": None
    }
    background_tasks.add_task(run_generation_task, job_id, req)
    return {"job_id": job_id}

@app.get("/api/status/{job_id}")
async def get_status(job_id: str):
    if job_id not in jobs:
        raise HTTPException(status_code=404, detail="Job not found")
    return jobs[job_id]

@app.post("/api/cancel/{job_id}")
async def cancel_job(job_id: str):
    if job_id in jobs:
        jobs[job_id]["status"] = "cancelled"
        jobs[job_id]["message"] = "Generation cancelled."
        return {"message": "Job cancelled"}
    raise HTTPException(status_code=404, detail="Job not found")

@app.get("/api/download/{job_id}")
async def download_pdf(job_id: str, background_tasks: BackgroundTasks):
    if job_id not in jobs or jobs[job_id]["status"] not in ["completed", "completed_with_errors"]:
        raise HTTPException(status_code=404, detail="File not ready")
    
    pdf_path = jobs[job_id]["pdf_path"]
    filename = jobs[job_id]["filename"]
    
    if not os.path.exists(pdf_path):
        raise HTTPException(status_code=404, detail="File not found on server")
        
    background_tasks.add_task(remove_file, pdf_path)
    return FileResponse(pdf_path, media_type='application/pdf', filename=filename)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
