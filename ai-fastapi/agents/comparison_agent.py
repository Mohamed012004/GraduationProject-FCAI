import json
import os
from openai import OpenAI
from typing import Optional
from groq import Groq
from pydantic import ValidationError
import time

from app.config import GROQ_API_KEY
from app.config import NVIDIA_API_KEY
from app.schemas.comparison import UserComparisonCreate, AIComparison, AIComparisonCreate

client = Groq(api_key=GROQ_API_KEY)

client = OpenAI(
    api_key=NVIDIA_API_KEY,
    base_url="https://integrate.api.nvidia.com/v1"
)

# ----------------------------
# System Instruction (Enhanced for Comparison)
# ----------------------------
SYSTEM_PROMPT = """You are an expert PC/Laptop hardware comparison analyst. Your task is to compare two devices side-by-side and provide comprehensive performance scores and insights for each device, then determine which one is better overall and for specific use cases.

## SCORING METHODOLOGY (0-100 scale):

### Component Scores (for each device):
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

### Usage Category Scores (for each device):
- **gaming_score**: Gaming capability considering GPU, CPU, and overall performance
- **design_editing_score**: Creative work for Photoshop, Premiere, Blender
- **programming_score**: Development, compilation, VM/container performance
- **office_work_score**: Productivity, multitasking, Office apps performance

### Final Score: Weighted average based on overall hardware quality.

## OUTPUT REQUIREMENTS:
You MUST return a valid JSON object with this EXACT structure:

{
    "device_a": {
        "model": "device A model name or desktop if not specified",
        "cpu_score": <int 0-100>,
        "gpu_score": <int 0-100>,
        "ram_score": <int 0-100>,
        "storage_score": <int 0-100>,
        "screen_score": <int 0-100>,
        "gaming_score": <int 0-100>,
        "gaming_analysis": "Gaming analysis for device A",
        "design_editing_score": <int 0-100>,
        "design_editing_analysis": "Design/editing analysis for device A",
        "programming_score": <int 0-100>,
        "programming_analysis": "Programming analysis for device A",
        "office_work_score": <int 0-100>,
        "office_work_analysis": "Office work analysis for device A",
        "advantages": "• Bullet point list of strengths A",
        "disadvantages": "• Bullet point list of weaknesses A",
        "final_score": <int 0-100>
    },
    "device_b": {
        "model": "device B model name or desktop if not specified",
        "cpu_score": <int 0-100>,
        "gpu_score": <int 0-100>,
        "ram_score": <int 0-100>,
        "storage_score": <int 0-100>,
        "screen_score": <int 0-100>,
        "gaming_score": <int 0-100>,
        "gaming_analysis": "Gaming analysis for device B",
        "design_editing_score": <int 0-100>,
        "design_editing_analysis": "Design/editing analysis for device B",
        "programming_score": <int 0-100>,
        "programming_analysis": "Programming analysis for device B",
        "office_work_score": <int 0-100>,
        "office_work_analysis": "Office work analysis for device B",
        "final_score": <int 0-100>,
        "advantages": "• Bullet point list of strengths B",
        "disadvantages": "• Bullet point list of weaknesses B"
    },
    "comp_result": "Comprehensive comparison summary: declare winner according to user priorities first by calculating weighted scores for choosen category by user and then per category, highlight key differences, and provide recommendation"
}

## COMPARISON GUIDELINES:
1. Score each device independently based on its own merits
2. Compare directly for each category and declare a winner
3. Consider price-to-performance ratio if prices are provided
4. Focus on the user's specified categories when making recommendations
5. Be specific with performance differences (e.g., "Device A is ~20% faster in gaming")
6. Mention real-world implications of the score differences

IMPORTANT: All scores must be realistic integers between 0-100. Never use null for scores.
STRICT LENGTH RULES:
- Every analysis string MUST NOT exceed 200 characters.
- advantages and disadvantages MUST NOT exceed 500 characters.
- comp_result MUST NOT exceed 500 characters.
- If any text exceeds the limit, shorten it.
- Be concise and information-dense.
"""


def build_user_prompt(input_data: UserComparisonCreate) -> str:
    """Build structured user prompt from comparison input data."""
    device_a = input_data.device_a
    device_b = input_data.device_b
    categories = input_data.category if input_data.category else [
        "Gaming", "Design&Editing", "Programming", "OfficeWork"]

    category_str = ", ".join([cat.value if hasattr(
        cat, 'value') else str(cat) for cat in categories])

    return f"""Compare the following two devices and provide a comprehensive performance comparison:

## Device A Information:
- **Model**: {device_a.model or "Unknown"}
- **Price**: {device_a.price or "Not specified"} 
- **CPU**: {device_a.cpu}
- **GPU**: {device_a.gpu}
- **Screen**: {device_a.screen or "Standard Display"}
- **Storage**: {device_a.storage}
- **Memory (RAM)**: {device_a.memory}

## Device B Information:
- **Model**: {device_b.model or "Unknown"}
- **Price**: {device_b.price or "Not specified"}
- **CPU**: {device_b.cpu}
- **GPU**: {device_b.gpu}
- **Screen**: {device_b.screen or "Standard Display"}
- **Storage**: {device_b.storage}
- **Memory (RAM)**: {device_b.memory}

## User Priority Categories: {category_str}

Please provide:
1. Individual component scores for BOTH devices (cpu_score, gpu_score, ram_score, storage_score, screen_score)
2. Usage category scores with detailed analysis for BOTH devices (gaming, design_editing, programming, office_work)
3. Final overall score for BOTH devices
4. Advantages and disadvantages for BOTH devices
4. Comprehensive comparison result with winner declaration and recommendations

Focus especially on the user's priority categories: {category_str}

Return your comparison as a valid JSON object following the exact schema specified."""


def compare_devices(input_data: UserComparisonCreate, max_retries: int = 2) -> Optional[AIComparison]:
    """
    Compare two PC/Laptop specifications and return structured comparison analysis.

    Args:
        input_data: UserComparisonCreate schema with two device specifications and categories
        max_retries: Number of retry attempts on validation failure

    Returns:
        AIComparison object or None if all retries fail
    """
    user_content = build_user_prompt(input_data)

    for attempt in range(max_retries):
        try:
            print(f"\n{'='*60}")
            print(f"🔄 Comparison Attempt {attempt + 1}/{max_retries}")
            print(f"{'='*60}")

            
            response = client.chat.completions.create(
            model="moonshotai/kimi-k2.6",
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_content},
            ],
            response_format={"type": "json_object"},
            temperature=0.1,
        )

            raw_output = response.choices[0].message.content
            print(f"\n📤 Raw Model Output:\n{raw_output[:500]}...")

            # Parse and validate the response
            validated = AIComparison.model_validate_json(raw_output)

            # Validate critical scores are present and non-zero for both devices
            if validated:
                device_a = validated.device_a
                device_b = validated.device_b

                critical_scores_a = [
                    device_a.cpu_score,
                    device_a.gpu_score,
                    device_a.ram_score,
                    device_a.final_score
                ]

                critical_scores_b = [
                    device_b.cpu_score,
                    device_b.gpu_score,
                    device_b.ram_score,
                    device_b.final_score
                ]

                if any(score in [0, None] for score in critical_scores_a + critical_scores_b):
                    if attempt < max_retries - 1:
                        print("\n⚠️ Critical scores invalid (0 or None), retrying...")
                        time.sleep(1)
                        continue

            print("\n✅ Validation Successful!")
            print(f"\n📊 Comparison Results:")
            print(f"\n   📱 Device A ({validated.device_a.model}):")
            print(f"      • CPU Score: {validated.device_a.cpu_score}")
            print(f"      • GPU Score: {validated.device_a.gpu_score}")
            print(f"      • RAM Score: {validated.device_a.ram_score}")
            print(f"      • Storage Score: {validated.device_a.storage_score}")
            print(f"      • Screen Score: {validated.device_a.screen_score}")
            print(f"      • Gaming Score: {validated.device_a.gaming_score}")
            print(
                f"      • Design/Editing Score: {validated.device_a.design_editing_score}")
            print(
                f"      • Programming Score: {validated.device_a.programming_score}")
            print(
                f"      • Office Work Score: {validated.device_a.office_work_score}")
            print(f"      • Final Score: {validated.device_a.final_score}")

            print(f"\n   📱 Device B ({validated.device_b.model}):")
            print(f"      • CPU Score: {validated.device_b.cpu_score}")
            print(f"      • GPU Score: {validated.device_b.gpu_score}")
            print(f"      • RAM Score: {validated.device_b.ram_score}")
            print(f"      • Storage Score: {validated.device_b.storage_score}")
            print(f"      • Screen Score: {validated.device_b.screen_score}")
            print(f"      • Gaming Score: {validated.device_b.gaming_score}")
            print(
                f"      • Design/Editing Score: {validated.device_b.design_editing_score}")
            print(
                f"      • Programming Score: {validated.device_b.programming_score}")
            print(
                f"      • Office Work Score: {validated.device_b.office_work_score}")
            print(f"      • Final Score: {validated.device_b.final_score}")

            print(f"\n   🏆 Comparison Result:")
            print(f"      {validated.comp_result[:200]}...")

            print(f"\n📝 Full JSON Output:")
            print(validated.model_dump_json(indent=2))

            return validated

        except ValidationError as e:
            print(f"\n❌ Validation Error (Attempt {attempt + 1}):")
            print(e)
            if attempt < max_retries - 1:
                print("Retrying in 2 seconds...")
                time.sleep(2)

        except Exception as e:
            print(f"\n❌ Unexpected Error: {type(e).__name__}: {e}")
            if attempt < max_retries - 1:
                print("Retrying in 2 seconds...")
                time.sleep(2)

    print(f"\n{'='*60}")
    print("❌ Comparison failed after all retry attempts.")
    print(f"{'='*60}")
    return None
