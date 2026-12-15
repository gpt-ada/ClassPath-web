import json
from pathlib import Path

import numpy as np

import app.llm.constraint_extractor as llm
from app.rag.retriever import CourseRetriever

llm.MODEL_NAME = "qwen3:4b"

TERM = "2026-fall"
TOP_K = 10

INTERESTS = [
    "I want courses related to artificial intelligence.",
    "I want courses related to machine learning.",
    "I want courses related to computer networking.",
    "I want courses related to cybersecurity.",
    "I want courses related to databases.",
    "I want courses related to software engineering.",
    "I want courses related to operating systems.",
    "I want courses related to natural language processing.",
    "I want courses related to data science.",
    "I want courses related to computer vision.",
    "I want to learn how computers communicate with each other.",
    "I want to learn how computers understand human language.",
    "I want to learn how to protect computers from hackers.",
    "I want courses related to underwater robotics.",
    "I want courses related to quantum game development.",
]

retriever = CourseRetriever()

indices = [
    i
    for i, course in enumerate(retriever.courses)
    if course["term"] == TERM
]

embeddings = retriever.embeddings[indices]
norms = np.linalg.norm(embeddings, axis=1)


def semantic_search(query):
    vector = retriever.embed_query(query)

    scores = (embeddings @ vector) / (
        norms * np.linalg.norm(vector) + 1e-10
    )

    ranked = np.argsort(scores)[::-1]

    results = []
    seen = set()

    for i in ranked:
        course = retriever.courses[indices[i]]
        course_id = course["course_id"]

        if course_id in seen:
            continue

        seen.add(course_id)

        results.append({
            "course_id": course_id,
            "title": course.get("title", "Unknown"),
            "score": float(scores[i]),
        })

    return results


def print_results(label, results):
    print(f"\n{label}")

    for result in results:
        print(
            f"  {result['course_id']} | "
            f"{result['title']} | "
            f"{result['score']:.4f}"
        )


def compare_thresholds(results):
    if not results:
        return {}

    highest = results[0]["score"]

    thresholds = {
        "Fixed 0.64": 0.64,
        "Adaptive 80%": min(0.64, highest * 0.80),
        "Adaptive 85%": min(0.64, highest * 0.85),
        "Adaptive 90%": min(0.64, highest * 0.90),
        "Adaptive 90% + floor": max(
            0.50, min(0.64, highest * 0.90)
        ),
    }

    comparison = {}

    for name, threshold in thresholds.items():

        accepted = [
            result
            for result in results[:TOP_K]
            if result["score"] >= threshold
        ]

        comparison[name] = {
            "threshold": threshold,
            "count": len(accepted),
            "accepted": accepted,
        }

        print(
            f"  {name:<25} "
            f"Threshold: {threshold:.4f} | "
            f"Accepted: {len(accepted)}"
        )

    return comparison


records = []

print(f"Model: {llm.MODEL_NAME}")
print(f"Semester: {TERM}")
print(f"Eligible catalog entries: {len(indices)}")
print(f"Total requests: {len(INTERESTS)}")

for i, interest_request in enumerate(INTERESTS, 1):

    prompt = (
        f"For Fall 2026, {interest_request} "
        "I need CSCI 235 and want 12 to 16 credits. "
        "I cannot attend classes on Fridays "
        "or before 10 AM."
    )

    print("\n" + "=" * 80)
    print(f"TEST {i}/{len(INTERESTS)}")
    print(prompt)
    print("=" * 80)

    try:
        interpretation = llm.interpret_request(prompt)
        interests = interpretation.academic_interests

        print(f"\nExtracted interests: {interests}")

        full_results = semantic_search(prompt)

        print_results(
            "FULL REQUEST - TOP 10",
            full_results[:TOP_K]
        )

        record = {
            "test": i,
            "prompt": prompt,
            "intended_interest": interest_request,
            "extracted_interests": interests,
            "full_request": full_results[:TOP_K],
            "interest_results": [],
        }

        for interest in interests:

            results = semantic_search(interest)

            print_results(
                f"EXTRACTED INTEREST: {interest}",
                results[:TOP_K]
            )

            print("\nTHRESHOLD COMPARISON")

            comparison = compare_thresholds(results)

            record["interest_results"].append({
                "interest": interest,
                "top_10": results[:TOP_K],
                "all_ranked_courses": results,
                "threshold_results": comparison,
            })

        records.append(record)

    except Exception as error:

        print(f"FAILED: {error}")

        records.append({
            "test": i,
            "prompt": prompt,
            "error": str(error),
        })


output = {
    "model": llm.MODEL_NAME,
    "term": TERM,
    "requests": len(INTERESTS),
    "top_k": TOP_K,
    "records": records,
}

Path("semantic_benchmark_results.json").write_text(
    json.dumps(output, indent=2),
    encoding="utf-8",
)

print("\n" + "=" * 80)
print("BENCHMARK COMPLETE")
print("Saved to semantic_benchmark_results.json")
print("=" * 80)