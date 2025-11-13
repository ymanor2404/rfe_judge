#!/usr/bin/env python3
"""
RFE Output Judge - Evaluates and compares two LLM-generated RFEs
"""

import json
import sys
from pathlib import Path
from anthropic import Anthropic


# Define the 5 evaluation criteria
CRITERIA = {
    "clarity_of_purpose": {
        "name": "Clarity of Purpose and Stakeholder Alignment",
        "description": "This criterion assesses how clearly the RFE defines the problem and articulates the user story from the perspective of the defined role. A high score indicates a well-defined user/customer, a clear statement of the current pain point, and an explicit goal for the proposed feature.",
        "prompt": "On a scale of 1 (Vague problem and unclear user/stakeholder) to 5 (Clearly defines the user, the problem, and the desired outcome/goal), rate the output's Clarity of Purpose and Stakeholder Alignment."
    },
    "structural_completeness": {
        "name": "Structural Completeness and Organization",
        "description": "This criterion measures the ability to produce a structurally sound feature request document, including logical flow, appropriate section headings (like Assumptions, Scope, Risk, etc.), and overall organization.",
        "prompt": "On a scale of 1 (Unformatted wall of text with no clear sections) to 5 (Perfectly structured with logical headings, clear sections, and excellent flow), rate the output's Structural Completeness and Organization."
    },
    "actionability_testability": {
        "name": "Actionability and Testability",
        "description": "This criterion assesses the quality of instruction provided in the RFE, specifically looking for the presence of precise, descriptive, and testable requirements, even if the technical names are generic.",
        "prompt": "On a scale of 1 (Lacks any definable acceptance criteria or next steps) to 5 (Includes clear, generic, and testable requirements that define 'done'), rate the output's Actionability and Testability."
    },
    "language_quality": {
        "name": "Language Quality and Communicative Tone",
        "description": "This criterion measures the linguistic quality, professional tone, and precision of the language used, which are core outputs of an LLM's generative ability.",
        "prompt": "On a scale of 1 (Ambiguous, overly verbose, or unprofessional language) to 5 (Concise, precise, and highly professional tone), rate the output's Language Quality and Communicative Tone."
    },
    "role_consistency": {
        "name": "Role Consistency and Perspective",
        "description": "This criterion evaluates how well the output maintained the perspective and priorities of the assigned role throughout the RFE.",
        "prompt": "On a scale of 1 (Shows no distinguishable difference from a default RFE) to 5 (Clearly frames the entire request using the assigned role's unique concerns and priorities), rate the output's Role Consistency and Perspective."
    }
}


def build_evaluation_prompt(original_prompt: str, rfe_output: str, assigned_role: str = None) -> str:
    """Build the evaluation prompt for Claude"""

    role_context = f"\n\nAssigned Role: {assigned_role}" if assigned_role else ""

    prompt = f"""You are an expert evaluator of Request for Feature Enhancement (RFE) documents.

You will evaluate an RFE output based on 5 specific criteria. For each criterion, you must provide:
1. A score from 1 to 5 (as defined in the criterion)
2. A brief reasoning (2-3 sentences) explaining your score

Original Prompt that generated this RFE:
{original_prompt}{role_context}

RFE Output to Evaluate:
{rfe_output}

---

Evaluate this RFE on the following 5 criteria:

"""

    for key, criterion in CRITERIA.items():
        prompt += f"""
**{criterion['name']}**
{criterion['description']}

{criterion['prompt']}

"""

    prompt += """
Provide your evaluation in the following JSON format:
{
  "clarity_of_purpose": {
    "score": <1-5>,
    "reasoning": "<your reasoning>"
  },
  "structural_completeness": {
    "score": <1-5>,
    "reasoning": "<your reasoning>"
  },
  "actionability_testability": {
    "score": <1-5>,
    "reasoning": "<your reasoning>"
  },
  "language_quality": {
    "score": <1-5>,
    "reasoning": "<your reasoning>"
  },
  "role_consistency": {
    "score": <1-5>,
    "reasoning": "<your reasoning>"
  }
}

Return ONLY the JSON object, no other text.
"""

    return prompt


def evaluate_rfe(client: Anthropic, original_prompt: str, rfe_output: str, assigned_role: str = None) -> dict:
    """Evaluate a single RFE output using Claude"""

    evaluation_prompt = build_evaluation_prompt(original_prompt, rfe_output, assigned_role)

    response = client.messages.create(
        model="claude-sonnet-4-5-20250929",
        max_tokens=2000,
        messages=[
            {
                "role": "user",
                "content": evaluation_prompt
            }
        ]
    )

    # Parse the JSON response
    response_text = response.content[0].text.strip()

    # Remove markdown code blocks if present
    if response_text.startswith("```json"):
        response_text = response_text.replace("```json", "").replace("```", "").strip()
    elif response_text.startswith("```"):
        response_text = response_text.replace("```", "").strip()

    try:
        scores = json.loads(response_text)
        return scores
    except json.JSONDecodeError as e:
        print(f"Error parsing JSON response: {e}")
        print(f"Response text: {response_text}")
        raise


def calculate_total_score(scores: dict) -> int:
    """Calculate the total score from all criteria"""
    total = 0
    for criterion_scores in scores.values():
        total += criterion_scores["score"]
    return total


def determine_winner(output_a_total: int, output_b_total: int) -> str:
    """Determine which output is better based on total scores"""
    if output_a_total > output_b_total:
        return "output_a"
    elif output_b_total > output_a_total:
        return "output_b"
    else:
        return "tie"


def main():
    if len(sys.argv) != 2:
        print("Usage: python rfe_judge.py <input_file.json>")
        print("\nInput file should have the format:")
        print('''{
  "original_prompt": "...",
  "assigned_role": "..." (optional),
  "output_a": {
    "label": "Model A",
    "content": "..."
  },
  "output_b": {
    "label": "Model B",
    "content": "..."
  }
}''')
        sys.exit(1)

    input_file = Path(sys.argv[1])

    if not input_file.exists():
        print(f"Error: Input file '{input_file}' not found")
        sys.exit(1)

    # Load input
    with open(input_file, 'r') as f:
        input_data = json.load(f)

    # Validate input
    required_fields = ["original_prompt", "output_a", "output_b"]
    for field in required_fields:
        if field not in input_data:
            print(f"Error: Missing required field '{field}' in input file")
            sys.exit(1)

    # Initialize Anthropic client
    client = Anthropic()  # Will read API key from ANTHROPIC_API_KEY env var

    print("Evaluating RFE outputs...")
    print(f"Output A: {input_data['output_a'].get('label', 'Output A')}")
    print(f"Output B: {input_data['output_b'].get('label', 'Output B')}")
    print()

    assigned_role = input_data.get("assigned_role")

    # Evaluate Output A
    print("Evaluating Output A...")
    output_a_scores = evaluate_rfe(
        client,
        input_data["original_prompt"],
        input_data["output_a"]["content"],
        assigned_role
    )
    output_a_total = calculate_total_score(output_a_scores)
    print(f"Output A Total Score: {output_a_total}/25")
    print()

    # Evaluate Output B
    print("Evaluating Output B...")
    output_b_scores = evaluate_rfe(
        client,
        input_data["original_prompt"],
        input_data["output_b"]["content"],
        assigned_role
    )
    output_b_total = calculate_total_score(output_b_scores)
    print(f"Output B Total Score: {output_b_total}/25")
    print()

    # Determine winner
    winner = determine_winner(output_a_total, output_b_total)

    # Build results
    results = {
        "input_metadata": {
            "original_prompt": input_data["original_prompt"],
            "assigned_role": assigned_role,
            "output_a_label": input_data["output_a"].get("label", "Output A"),
            "output_b_label": input_data["output_b"].get("label", "Output B")
        },
        "output_a": {
            "scores": output_a_scores,
            "total_score": output_a_total
        },
        "output_b": {
            "scores": output_b_scores,
            "total_score": output_b_total
        },
        "winner": winner,
        "score_difference": abs(output_a_total - output_b_total)
    }

    # Save results
    output_file = input_file.parent / f"{input_file.stem}_results.json"
    with open(output_file, 'w') as f:
        json.dump(results, f, indent=2)

    print(f"Results saved to: {output_file}")
    print()
    print("=" * 60)
    print("FINAL RESULTS")
    print("=" * 60)
    print(f"Output A ({input_data['output_a'].get('label', 'Output A')}): {output_a_total}/25")
    print(f"Output B ({input_data['output_b'].get('label', 'Output B')}): {output_b_total}/25")
    print()
    if winner == "tie":
        print("Result: TIE")
    else:
        winner_label = input_data[winner].get('label', winner)
        print(f"Winner: {winner_label} (by {results['score_difference']} points)")
    print("=" * 60)


if __name__ == "__main__":
    main()
