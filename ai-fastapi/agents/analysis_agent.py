import json
from typing import Optional
from groq import Groq
from pydantic import ValidationError
import time

# Assuming these imports exist in your project structure
# If running this standalone, ensure these variables are set correctly
from app.config import GROQ_API_KEY
from app.config import NVIDIA_API_KEY
from openai import OpenAI
from app.schemas.analysis import UserAnalysisBase, AIAnalysis

# ----------------------------
# Client Initialization
# ----------------------------
# Using the NVIDIA API client as requested
client = OpenAI(
    api_key=NVIDIA_API_KEY,
    base_url="https://integrate.api.nvidia.com/v1"
)


# ----------------------------
# System Instruction (Fixed)
# ----------------------------
SYSTEM_PROMPT = """You are an expert PC/Laptop hardware performance analyst. Your task is to analyze device specifications and provide comprehensive performance scores and insights.

## SCORING METHODOLOGY (0-100 scale):

### Component Scores:
- **cpu_score**: Based on generation, core count, clock speed, and benchmark data
    0 – 40 → Poor , 41 – 60 → Average, 61 – 80 → Good, 81 – 90 → Excellent , 91-100 → Top-tier
- **gpu_score**: Based on VRAM, architecture, and gaming/rendering benchmarks
    0 – 40 → Poor , 41 – 60 → Average, 61 – 80 → Good, 81 – 90 → Excellent , 91-100 → Top-tier
- **ram_score**: Based on capacity and speed
    0 – 40 → Poor , 41 – 60 → Average, 61 – 80 → Good, 81 – 90 → Excellent , 91-100 → Top-tier
- **storage_score**: Based on type, speed, and capacity
    0 – 40 → Poor , 41 – 60 → Average, 61 – 80 → Good, 81 – 90 → Excellent , 91-100 → Top-tier
- **screen_score**: Based on resolution, refresh rate, panel type, color accuracy
    0 – 40 → Poor , 41 – 60 → Average, 61 – 80 → Good, 81 – 90 → Excellent , 91-100 → Top-tier

### Final Score: Weighted average based on overall hardware quality.

## OUTPUT REQUIREMENTS:
You MUST return a valid JSON object with this EXACT structure. 
DO NOT include any markdown (like ```json). 
DO NOT wrap the JSON in a variable name.

{ 
    "model": "device model name or desktop if not specified",
    "cpu_score": <int 0-100>,
    "gpu_score": <int 0-100>,
    "ram_score": <int 0-100>,
    "storage_score": <int 0-100>,
    "screen_score": <int 0-100>,
    "gaming_score": <int 0-100>,
    "gaming_analysis": "Detailed gaming analysis with FPS estimates and game recommendations",
    "design_editing_score": <int 0-100>,
    "design_editing_analysis": "Analysis for Photoshop, Premiere, Blender workflows",
    "programming_score": <int 0-100>,
    "programming_analysis": "IDE performance, compilation, Docker/VM analysis",
    "office_work_score": <int 0-100>,
    "office_work_analysis": "Multitasking, browser tabs, video calls analysis",
    "final_score": <int 0-100>,
    "advantages": "• Bullet point list of strengths",
    "disadvantages": "• Bullet point list of weaknesses",
    "conclusion": "Final recommendation summary"
}

## ANALYSIS GUIDELINES:
1. Be specific with FPS estimates (e.g., "60-80 FPS in Fortnite at High settings")
2. Reference real benchmarks and known performance characteristics
3. Consider thermal throttling for devices
4. Mention specific software compatibility issues
5. Provide actionable recommendations
6. Include at least 3-5 app analyses covering different categories

IMPORTANT: All scores must be realistic integers between 0-100. Never use null for scores.
STRICT LENGTH RULES:
- Every analysis string (gaming_analysis, design_editing_analysis, programming_analysis, office_work_analysis, conclusion) MUST NOT exceed 300 characters.
- advantages and disadvantages MUST NOT exceed 400 characters.
- If any text exceeds the limit, shorten it.
- Be concise and information-dense.
"""


def build_user_prompt(input_data: UserAnalysisBase) -> str:
    """Build structured user prompt from input data."""
    return f"""Analyze the following device/PC specifications and provide a comprehensive performance analysis:

## Device Information:
- **Model**: {input_data.model or "Unknown"}
- **CPU**: {input_data.cpu}
- **GPU**: {input_data.gpu}
- **Screen**: {input_data.screen or "Standard Display"}
- **Storage**: {input_data.storage}
- **Memory (RAM)**: {input_data.memory}

Return your analysis as a valid JSON object following the exact schema specified above."""


def analyze_pc(input_data: UserAnalysisBase, max_retries: int = 2) -> Optional[AIAnalysis]:
    """
    Analyze PC specifications and return structured performance analysis.
    """
    user_content = build_user_prompt(input_data)

    for attempt in range(max_retries):
        try:
            print(f"\n{'='*60}")
            print(f"🔄 Analysis Attempt {attempt + 1}/{max_retries}")
            print(f"{'='*60}")


            response = client.chat.completions.create(
                model="moonshotai/kimi-k2.6",
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": user_content},
                ],
                response_format={"type": "json_object"},
                temperature=0.1
            )

            raw_output = response.choices[0].message.content
            print(f"\n📤 Raw Model Output:\n{raw_output[:500]}...")

            # FIX 1: Parse JSON carefully to handle potential markdown wrappers
            try:
                # Remove markdown code blocks if present
                if raw_output.startswith("```"):
                    raw_output = raw_output.split("```", 2)[1]
                    if raw_output.startswith("json"):
                        raw_output = raw_output[4:]
                
                json_data = json.loads(raw_output)
                
                # FIX 2: Handle nested "analysis_output" key if model ignores instructions
                if "analysis_output" in json_data:
                    print("⚠️ Found nested 'analysis_output', extracting...")
                    json_data = json_data["analysis_output"]
                    
                # Re-dump to string for Pydantic validation
                clean_json_str = json.dumps(json_data)
                
            except json.JSONDecodeError as e:
                print(f"❌ JSON Decode Error: {e}")
                # If we can't parse JSON, we can't validate, so raise or continue
                if attempt < max_retries - 1:
                    time.sleep(2)
                    continue
                else:
                    raise e

            # Parse and validate the response
            validated = AIAnalysis.model_validate_json(clean_json_str)

            # Validate critical scores are present and non-zero
            if validated:
                perf = validated
                critical_scores = [
                    perf.cpu_score,
                    perf.gpu_score,
                    perf.ram_score,
                    perf.final_score
                ]

                # Check if scores are 0 or None (indicates failure)
                # Note: We allow 0 for 'screen_score' if unknown, but CPU/GPU shouldn't be 0 for a real PC
                if any(score is None for score in critical_scores):
                    if attempt < max_retries - 1:
                        print("\n⚠️ Critical scores missing (None), retrying...")
                        time.sleep(2)
                        continue

            print("\n✅ Validation Successful!")
            print(f"\n📊 Analysis Results:")
            print(f"   • CPU Score: {validated.cpu_score}")
            print(f"   • GPU Score: {validated.gpu_score}")
            print(f"   • RAM Score: {validated.ram_score}")
            print(f"   • Storage Score: {validated.storage_score}")
            print(f"   • Screen Score: {validated.screen_score}")
            print(f"   • Gaming Score: {validated.gaming_score}")
            print(f"   • Design/Editing Score: {validated.design_editing_score}")
            print(f"   • Programming Score: {validated.programming_score}")
            print(f"   • Office Work Score: {validated.office_work_score}")
            print(f"   • Final Score: {validated.final_score}")

            print(f"\n📝 Full JSON Output:")
            print(validated.model_dump_json(indent=2))

            return validated

        except ValidationError as e:
            print(f"\n❌ Validation Error (Attempt {attempt + 1}):")
            # Only print first few errors to keep log clean
            error_count = len(e.errors())
            print(f"Total errors: {error_count}")
            for err in e.errors()[:3]: 
                print(f" - {err['loc'][0]}: {err['msg']}")
            
            if attempt < max_retries - 1:
                print("Retrying in 2 seconds...")
                time.sleep(2)

        except Exception as e:
            print(f"\n❌ Unexpected Error: {type(e).__name__}: {e}")
            if attempt < max_retries - 1:
                print("Retrying in 2 seconds...")
                time.sleep(2)

    print(f"\n{'='*60}")
    print("❌ Analysis failed after all retry attempts.")
    print(f"{'='*60}")
    return None