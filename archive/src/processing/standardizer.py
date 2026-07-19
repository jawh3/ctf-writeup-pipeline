import json
import re
import requests
from datetime import datetime

# --- Configuration ---
VLLM_API_URL = "http://localhost:8000/v1/chat/completions"

STANDARDIZATION_PROMPT = """
You are an expert CTF Writeup Analyzer.
Your goal is to extract structured data from the provided writeup.

You MUST output strictly valid JSON with the following schema:
{
    "status": "success",
    "goal": "A one-sentence summary of the challenge goal",
    "complexity": "Easy | Medium | Hard",
    "steps": ["Step 1", "Step 2", "Step 3"],
    "tools": ["Tool 1", "Tool 2"],
    "extracted_code": [
        {
            "language": "python",
            "description": "Short description of what this code does",
            "content": "The actual code snippet"
        }
    ],
    "flag": "The flag if found, else null"
}

Rules:
1. **EXTRACT EVERYTHING:** Your job is to find the solution steps. Read through any headers, metadata, or noise until you find the writeup text.
2. **NO SKIPPING:** Do not skip the document. If you see text describing a challenge and a solution, extract it.
3. **Multiple Writeups:** If there are multiple solutions, extract the first complete one.
4. **Tools:** List any software, libraries, or commands mentioned (e.g., "gdb", "pwntools", "ropper").
5. **JSON Only:** Do not output any text before or after the JSON.
"""

def get_running_model_name():
    """Fetches the exact model name currently running on vLLM."""
    try:
        response = requests.get("http://localhost:8000/v1/models")
        if response.status_code == 200:
            data = response.json()
            return data['data'][0]['id']
    except Exception:
        pass
    return "Qwen/Qwen3-Coder-30B-A3B-Instruct-FP8" # Fallback

def clean_json_output(text):
    """
    Cleans LLM output to ensure it is valid JSON.
    Removes Markdown code fences and checks for trailing commas.
    """
    # Remove markdown code blocks (```json ... ```)
    text = re.sub(r'^```json\s*', '', text, flags=re.MULTILINE)
    text = re.sub(r'^```\s*', '', text, flags=re.MULTILINE)
    text = re.sub(r'\s*```$', '', text, flags=re.MULTILINE)
    
    return text.strip()

def standardize_writeup(content):
    """
    Sends the writeup to the local vLLM server and returns a standardized dict.
    """
    # Use larger context for Qwen3 (100k chars ~ 25-30k tokens)
    truncated_content = content[:100000]
    
    payload = {
        "model": get_running_model_name(),
        "messages": [
            {"role": "system", "content": STANDARDIZATION_PROMPT},
            {"role": "user", "content": f"Here is the writeup to analyze:\n\n{truncated_content}"}
        ],
        "temperature": 0.1,
        "max_tokens": 8192
    }

    try:
        response = requests.post(VLLM_API_URL, json=payload)
        response.raise_for_status()
        
        result_text = response.json()['choices'][0]['message']['content']
        cleaned_json = clean_json_output(result_text)
        
        return json.loads(cleaned_json)
        
    except json.JSONDecodeError:
        print(f"Error: LLM did not return valid JSON. First 100 chars: {result_text[:100]}")
        return None
    except Exception as e:
        print(f"Standardization API Error: {e}")
        return None
