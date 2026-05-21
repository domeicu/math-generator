import os
from dotenv import load_dotenv
import logging
import json
import re
import time
import shutil
from typing import Optional, List
from tenacity import retry, stop_after_attempt, wait_exponential
from pydantic import BaseModel, Field

# Suppress warnings
logging.getLogger("pypdf").setLevel(logging.ERROR)

from langchain_community.document_loaders import PyMuPDFLoader, DirectoryLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_community.vectorstores import Chroma
from langchain.prompts import ChatPromptTemplate
from langchain_google_genai import GoogleGenerativeAIEmbeddings, ChatGoogleGenerativeAI

# Load environment variables (GOOGLE_API_KEY)
load_dotenv()

# Configuration
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PERSIST_DIRECTORY = os.path.join(SCRIPT_DIR, "db")
PAST_PAPERS_PATH = os.path.join(SCRIPT_DIR, "past_papers")
TEXTBOOKS_PATH = os.path.join(SCRIPT_DIR, "textbooks")

# 1. Pydantic Schema for Structured Output
class QuestionPart(BaseModel):
    part_text: str = Field(description="The text of this sub-part. Do not include labels like (a). Include LaTeX math where needed using \\( ... \\) or \\[ ... \\].")
    marks: int = Field(default=1, description="The marks assigned to this part.")

class WorksheetQuestion(BaseModel):
    question_text: str = Field(description="The main body of the question. If it has parts, this is the introductory text. Include all necessary LaTeX.")
    parts: Optional[List[QuestionPart]] = Field(default=None, description="A list of sub-parts if the question is broken down.")
    marks: int = Field(description="The TOTAL marks assigned to this question (sum of parts).")
    question_source: str = Field(default="", description="The specific source of the question (e.g., 'Barker 2021'). IMPORTANT: Only provide a source if the question is directly adapted from ONE specific source in the context. If the question is new, synthesizes multiple sources, or the source is unclear, leave this field as an empty string. DO NOT invent names like 'Custom Exam'.")

def validate_latex(latex_str: str) -> tuple[bool, str]:
    """
    Robust validation for LaTeX balance and common math environment errors.
    Returns (is_valid, error_message).
    """
    if not latex_str:
        return True, ""
    
    # 1. Check Braces {}
    stack = []
    for i, char in enumerate(latex_str):
        if char == '{':
            stack.append(i)
        elif char == '}':
            if not stack:
                return False, f"Unexpected closing brace '}}' at position {i}"
            stack.pop()
    if stack:
        return False, f"Unclosed opening brace '{{' at position {stack[0]}"
    
    # 2. Check \left and \right
    left_count = len(re.findall(r'\\left(?![a-zA-Z])', latex_str))
    right_count = len(re.findall(r'\\right(?![a-zA-Z])', latex_str))
    if left_count != right_count:
        return False, f"Mismatched \\left ({left_count}) and \\right ({right_count}) tags."

    # 3. Check math delimiters
    if latex_str.count('\\[') != latex_str.count('\\]'):
        return False, "Mismatched \\[ and \\] math delimiters."
    if latex_str.count('\\(') != latex_str.count('\\)'):
        return False, "Mismatched \\( and \\) math delimiters."

    return True, ""

def get_vector_store():
    embeddings = GoogleGenerativeAIEmbeddings(model="models/gemini-embedding-2")
    return Chroma(persist_directory=PERSIST_DIRECTORY, embedding_function=embeddings)

def clear_vector_store():
    if os.path.exists(PERSIST_DIRECTORY):
        print(f"Clearing vector store at {PERSIST_DIRECTORY}...")
        try:
            shutil.rmtree(PERSIST_DIRECTORY)
            print("Done.")
        except Exception as e:
            print(f"Error clearing vector store: {e}")

def initialize_vector_store(max_files: Optional[int] = None):
    """Load all PDFs and create vector store."""
    embeddings = GoogleGenerativeAIEmbeddings(model="models/gemini-embedding-2")
    
    vectorstore = Chroma(
        embedding_function=embeddings,
        persist_directory=PERSIST_DIRECTORY
    )

    text_splitter = RecursiveCharacterTextSplitter(chunk_size=1000, chunk_overlap=200)

    def process_and_add(path, glob_pattern, is_past_paper=True, limit: Optional[int] = None):
        if not os.path.exists(path):
            return 0
        
        print(f"Scanning {path}...")
        import glob
        all_files = glob.glob(os.path.join(path, glob_pattern), recursive=True)
        all_files = [f for f in all_files if f.lower().endswith(".pdf")]
        all_files.sort()
        
        if limit is not None:
            all_files = all_files[:limit]
            
        if not all_files:
            return 0

        print(f"Found {len(all_files)} files to process in {path}.")
        
        batch_docs = []
        batch_size = 100
        processed_count = 0

        def flush_batch():
            if not batch_docs:
                return
            print(f"  Adding {len(batch_docs)} chunks to vector store...")
            @retry(stop=stop_after_attempt(5), wait=wait_exponential(multiplier=1, min=4, max=60))
            def add_batch(v_store, docs):
                v_store.add_documents(docs)
            
            try:
                add_batch(vectorstore, batch_docs)
                batch_docs.clear()
                time.sleep(0.5) 
            except Exception as e:
                print(f"  Failed to add batch: {e}")

        for idx, file_path in enumerate(all_files):
            print(f"  [{idx+1}/{len(all_files)}] Processing: {os.path.basename(file_path)}")
            try:
                loader = PyMuPDFLoader(file_path)
                docs = loader.load()
                
                for doc in docs:
                    source = doc.metadata.get("source", file_path)
                    filename = os.path.basename(source)
                    clean_name = re.sub(r'\s+w\.\s+sol.*$', '', filename, flags=re.IGNORECASE)
                    clean_name = re.sub(r'\.pdf$', '', clean_name, flags=re.IGNORECASE)
                    doc.metadata["paper_source"] = clean_name.strip()
                    
                    if is_past_paper:
                        doc.metadata["type"] = "past_paper"
                        norm_source = os.path.normpath(source)
                        path_parts = norm_source.split(os.sep)
                        if "past_papers" in path_parts:
                            p_idx = path_parts.index("past_papers")
                            if len(path_parts) > p_idx + 1:
                                doc.metadata["grade"] = path_parts[p_idx+1].lower().replace("year", "Year ").strip()
                            if len(path_parts) > p_idx + 2:
                                course_part = path_parts[p_idx+2]
                                if not course_part.lower().endswith(".pdf"):
                                    doc.metadata["course"] = course_part
                    else:
                        doc.metadata["type"] = "textbook"
                        if "Year 9" in clean_name: doc.metadata["grade"] = "Year 9"
                        elif "Year 10" in clean_name: doc.metadata["grade"] = "Year 10"
                        elif "Year 11" in clean_name: doc.metadata["grade"] = "Year 11"
                        elif "Year 12" in clean_name: doc.metadata["grade"] = "Year 12"

                chunks = text_splitter.split_documents(docs)
                batch_docs.extend(chunks)
                processed_count += 1
                
                if len(batch_docs) >= batch_size:
                    flush_batch()
                    
            except Exception as e:
                print(f"  Error processing {file_path}: {e}")

        flush_batch()
        return processed_count

    total_files_processed = 0

    # Process Past Papers folder by folder
    if os.path.exists(PAST_PAPERS_PATH):
        subdirs = [os.path.join(PAST_PAPERS_PATH, d) for d in os.listdir(PAST_PAPERS_PATH) if os.path.isdir(os.path.join(PAST_PAPERS_PATH, d))]
        for subdir in sorted(subdirs):
            remaining = None if max_files is None else (max_files - total_files_processed)
            if max_files is not None and remaining <= 0:
                break
            
            count = process_and_add(subdir, "**/*.pdf", is_past_paper=True, limit=remaining)
            total_files_processed += count

    # Process Textbooks
    remaining = None if max_files is None else (max_files - total_files_processed)
    if os.path.exists(TEXTBOOKS_PATH) and (max_files is None or remaining > 0):
        process_and_add(TEXTBOOKS_PATH, "*.pdf", is_past_paper=False, limit=remaining)

    return vectorstore

llm = ChatGoogleGenerativeAI(model="gemini-2.5-flash", temperature=0.5)
structured_llm = llm.with_structured_output(WorksheetQuestion)

prompt_template = ChatPromptTemplate.from_messages([
    ("system", """You are a senior mathematics educator. Your task is to generate a high-quality math question based on the provided context.

Context from past papers/textbooks:
{context}

Target Topic: {topic}
Target Difficulty: {difficulty}
Target Marks: {marks}

Instructions:
1. Generate a question that matches the topic and difficulty.
2. The question should be worth approximately {marks} marks.
3. If the question is complex, break it into sub-parts (a, b, etc.) using the 'parts' field.
4. For 'question_text' and 'part_text':
   - Use proper LaTeX for ALL math.
   - Use \\( ... \\) for inline math and \\[ ... \\] for displayed equations.
   - DO NOT use the word "Question" or labels like "(a)" in the text fields; these will be added by the template.
5. Ensure all LaTeX is valid and balanced.

{extra_instructions}"""),
    ("human", "Generate the question.")
])

def generate_rag_question(topic: str, difficulty: str, marks: int, grade_filter: str = None) -> dict:
    vectorstore = get_vector_store()
    
    query = f"High quality {difficulty} level question about {topic} worth {marks} marks."
    
    search_kwargs = {"k": 6}
    if grade_filter:
        norm_filter = grade_filter.lower().replace("year", "Year ").strip()
        search_kwargs["filter"] = {"grade": norm_filter}
        
    docs = vectorstore.similarity_search(query, **search_kwargs)
    context = ""
    for doc in docs:
        source = doc.metadata.get("paper_source", "Unknown")
        context += f"\n--- Source: {source} ---\n{doc.page_content}\n"

    extra_instructions = ""
    for attempt in range(3):
        try:
            chain = prompt_template | structured_llm
            result = chain.invoke({
                "context": context,
                "topic": topic,
                "difficulty": difficulty,
                "marks": marks,
                "extra_instructions": extra_instructions
            })
            
            # --- COMPREHENSIVE VALIDATION ---
            errors = []
            
            # Validate main text
            v_valid, v_err = validate_latex(result.question_text)
            if not v_valid: errors.append(f"Main text: {v_err}")
            
            # Validate all parts
            if result.parts:
                for idx, part in enumerate(result.parts):
                    pv_valid, pv_err = validate_latex(part.part_text)
                    if not pv_valid:
                        errors.append(f"Part {chr(97+idx)}: {pv_err}")

            if not errors:
                return result.model_dump()
            
            # If errors, try again with guidance
            error_summary = " | ".join(errors[:2])
            print(f"LaTeX validation failed on attempt {attempt+1}: {error_summary}")
            extra_instructions = f"CRITICAL: Your previous response had LaTeX syntax errors: {error_summary}. Please ensure all {{ }}, \\( \\), \\[ \\], and \\left/\\right pairs are perfectly balanced."
            
        except Exception as e:
            print(f"Attempt {attempt} failed: {e}")
            extra_instructions = f"Error in previous attempt: {str(e)}"
            
    return {"question_text": "Error generating question.", "marks": 0}

if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == "init":
        limit = None
        if len(sys.argv) > 2:
            try:
                limit = int(sys.argv[2])
                print(f"Starting rebuild with limit: {limit} files.")
            except ValueError:
                print(f"Invalid limit: {sys.argv[2]}. Processing all files.")
        
        clear_vector_store()
        initialize_vector_store(max_files=limit)
    else:
        # Test
        res = generate_rag_question("Calculus", "Hard", 5, "Year 11")
        print(json.dumps(res, indent=2))
