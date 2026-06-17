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

def create_latex_pdf(questions, total_marks, title, grade, tutor_name, job_id):
    template_path = "templates/template.tex"
    if not os.path.exists(template_path):
        raise Exception(f"Template not found at {template_path}")
        
    with open(template_path, "r") as f:
        template_content = f.read()

    # Build Section B Questions (Short Answer)
    # The new template uses \saq and \subq macros inside an enumerate environment.
    questions_tex = "\\begin{enumerate}\n"
    for q in questions:
        body = q.get("question_text", "")
        parts = q.get("parts", [])
        q_marks = q.get("marks", 0)
        
        if parts:
            # If there are parts, the main question usually has no space (it's just a preamble)
            questions_tex += f"\\saq{{{sanitize_latex(body)}}}{{{q_marks}}}{{0cm}}\n"
            questions_tex += "\\begin{enumerate}[label=(\\alph*)]\n"
            for p in parts:
                p_text = p.get("part_text", "")
                p_marks = p.get("marks", 1)
                # Space in cm based on marks. 1.5cm per mark is usually enough for working out.
                space = f"{p_marks * 1.5}cm" 
                questions_tex += f"  \\subq{{{sanitize_latex(p_text)}}}{{{p_marks}}}{{{space}}}\n"
            questions_tex += "\\end{enumerate}\n"
        else:
            # If no parts, provide space for the main question
            space = f"{q_marks * 1.5}cm"
            questions_tex += f"\\saq{{{sanitize_latex(body)}}}{{{q_marks}}}{{{space}}}\n"
    questions_tex += "\\end{enumerate}\n"

    # Replace variables in the template
    # Clean grade string (remove "Year " if it exists, as template adds it)
    display_grade = grade.replace("Year", "").replace("year", "").strip()
    
    content = template_content
    content = content.replace("\\newcommand{\\subjectname}{Mathematics}", f"\\newcommand{{\\subjectname}}{{{tex_escape(title)}}}")
    content = content.replace("\\newcommand{\\yearlevel}{12}", f"\\newcommand{{\\yearlevel}}{{{tex_escape(display_grade)}}}")
    content = content.replace("\\newcommand{\\totalmarks}{100 marks}", f"\\newcommand{{\\totalmarks}}{{{total_marks} marks}}")
    
    # Estimate time: 1.5 minutes per mark, rounded to nearest 5
    estimated_time = max(15, round(total_marks * 1.5 / 5) * 5)
    content = content.replace("\\newcommand{\\timeallowed}{60 minutes}", f"\\newcommand{{\\timeallowed}}{{{estimated_time} minutes}}")

    # Inject Section B content
    # Look for the Section B enumerate block (commented out in the template)
    start_comment = "% \\begin{enumerate}"
    end_comment = "% \\end{enumerate}"
    
    if start_comment in content and end_comment in content:
        # Simple string replacement if possible, otherwise use more complex logic
        # To be safe and handle potential whitespace, let's find the range.
        start_idx = content.find(start_comment)
        end_idx = content.find(end_comment) + len(end_comment)
        content = content[:start_idx] + questions_tex + content[end_idx:]
    else:
        # Fallback: if the template doesn't have the comments exactly as expected
        content = content.replace("Show all working.", f"Show all working.\n\n{questions_tex}")

    # Update Section title with total marks
    content = content.replace("Short Answer Questions", f"Short Answer Questions ({total_marks} marks)")

    tex_filename = f"output_{job_id}.tex"
    with open(tex_filename, "w", encoding="utf-8") as f:
        f.write(content)

    pdf_path = f"output_{job_id}.pdf"
    compilation_error = None
    try:
        # Use xelatex as required by the template's font features.
        subprocess.run(["xelatex", "-interaction=nonstopmode", tex_filename], check=True, capture_output=True)
    except subprocess.CalledProcessError:
        if os.path.exists(pdf_path):
            log_filename = f"output_{job_id}.log"
            if os.path.exists(log_filename):
                with open(log_filename, "r", errors="replace") as log_file:
                    log_lines = log_file.readlines()
                    extracted_errors = [line.strip() for line in log_lines if line.startswith("!")]
                    if extracted_errors:
                        compilation_error = " | ".join(extracted_errors[:2])
        else:
            raise Exception("LaTeX compilation failed completely. Ensure xelatex and required fonts are installed.")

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
        pdf_path, comp_err = create_latex_pdf(questions, current_marks, req.title, req.grade, req.tutor_name, job_id)
        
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
