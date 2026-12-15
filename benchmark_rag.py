
import json
import time
import io
from contextlib import redirect_stdout
from unittest.mock import patch

from app.llm import constraint_extractor as llm

llm.MODEL_NAME = "qwen3:4b"

# 30 requests across 6 categories
groups = {
    "Explicit IDs": [
        "I need CSCI 235.",
        "I need CSCI 260.",
        "I need CSCI 350.",
        "I need CSCI 235 and CSCI 260.",
        "I need CSCI 160 and would prefer CSCI 235.",
    ],
    "Explicit names": [
        "I need Artificial Intelligence.",
        "I need Natural Language Processing.",
        "I need Data Communications and Networks.",
        "I would prefer Computer Theory 1.",
        "I need Artificial Intelligence and would prefer Natural Language Processing.",
    ],
    "Single interest": [
        "I want courses related to artificial intelligence.",
        "I want courses related to machine learning.",
        "I want courses related to computer networking.",
        "I want courses related to cybersecurity.",
        "I want courses related to databases.",
    ],
    "Multiple interests": [
        "I want courses related to artificial intelligence and networking.",
        "I want courses related to machine learning and computer vision.",
        "I want courses related to databases and cybersecurity.",
        "I want courses related to software engineering and operating systems.",
        "I want courses related to natural language processing and data science.",
    ],
    "Mixed": [
        "I need CSCI 235 and would prefer Natural Language Processing. I also want courses related to artificial intelligence.",
        "I need CSCI 260 and want courses related to networking.",
        "I need CSCI 350 and want courses related to machine learning.",
        "I need CSCI 235 and want courses related to databases.",
        "I need CSCI 160 and want courses related to software engineering.",
    ],
    "Invalid or ambiguous": [
        "I need CSCI 99999.",
        "I would prefer a course called Intergalactic Software Engineering.",
        "I need CSCI 235 and would prefer CSCI 99999.",
        "I want courses related to underwater robotics.",
        "I want courses related to quantum game development.",
    ],
}

tests = [
    (category, f"For Fall 2026, {request} I want 12 to 16 credits.")
    for category, requests in groups.items()
    for request in requests
]

records = []

resolver = llm.CourseResolver()

stats = {
    mode: {
        "candidates": 0,
        "valid_ids": 0,
        "offered": 0,
        "empty": 0,
        "failed": 0,
        "time": 0.0,
    }
    for mode in ["LLM only", "Exact only", "Hybrid"]
}

# Build a set of canonical course IDs from the catalog
catalog_ids = {
    course_id
    for course_id, term in resolver.course_terms
}


def evaluate(mode, required, optional, elapsed, term):
    courses = list(dict.fromkeys(required + optional))

    valid = sum(c in catalog_ids for c in courses)

    offered = sum(
        (c, term) in resolver.course_terms
        for c in courses
    )

    records.append({
        "test": i,
        "category": category,
        "prompt": prompt,
        "mode": mode,
        "required": required,
        "optional": optional,
        "candidates": len(courses),
        "valid_ids": valid,
        "offered": offered,
        "empty": not courses,
        "failed": False,
        "time": elapsed,
        "term": term,
    })

    s = stats[mode]

    s["candidates"] += len(courses)
    s["valid_ids"] += valid
    s["offered"] += offered
    s["empty"] += int(not courses)
    s["time"] += elapsed

    print(f"\n{mode}:")
    print(f"  Required: {required}")
    print(f"  Optional: {optional}")
    print(f"  Candidate courses: {len(courses)}")
    print(f"  Valid course IDs: {valid}/{len(courses)}")
    print(f"  Offered in {term}: {offered}/{len(courses)}")
    print(f"  Retrieval time: {elapsed:.2f}s")


for i, (category, prompt) in enumerate(tests, 1):
    print("\n" + "=" * 72)
    print(f"TEST {i}/{len(tests)}")
    print(f"Category: {category}")
    print(prompt)
    print("=" * 72, flush=True)

    # Interpret each request once so all three configurations
    # receive the same LLM output.
    try:
        with redirect_stdout(io.StringIO()):
            request = llm.interpret_request(prompt)

    except Exception as error:
        for mode in stats:
            stats[mode]["failed"] += 1

            records.append({
                "test": i,
                "category": category,
                "prompt": prompt,
                "mode": mode,
                "failed": True,
                "error": str(error),
            })

        print(f"Interpretation FAILED: {error}")
        continue

    print(f"\nExtracted interests: {request.academic_interests}")

    # A: LLM interpretation without retrieval
    evaluate(
        "LLM only",
        request.required,
        request.optional,
        0.0,
        "2026-fall",
    )

    # B: Exact matching only
    # C: Hybrid exact and semantic matching
    for mode in ["Exact only", "Hybrid"]:

        interpretation = request.model_copy(deep=True)

        # Disable semantic retrieval for exact-only testing
        if mode == "Exact only":
            interpretation.academic_interests = []

        start = time.perf_counter()

        try:
            with patch.object(
                llm,
                "interpret_request",
                return_value=interpretation,
            ):
                with redirect_stdout(io.StringIO()):
                    result = llm.extract_constraints(prompt)

            elapsed = time.perf_counter() - start

            evaluate(
                mode,
                result.required,
                result.optional,
                elapsed,
                result.term,
            )

        except Exception as error:
            stats[mode]["failed"] += 1

            records.append({
                "test": i,
                "category": category,
                "prompt": prompt,
                "mode": mode,
                "failed": True,
                "error": str(error),
            })

            print(f"\n{mode}: FAILED - {error}")


# Print aggregate results
print("\n" + "=" * 82)
print("FINAL RAG ABLATION RESULTS")
print("=" * 82)

print(
    f"{'Configuration':<16}"
    f"{'Courses':>9}"
    f"{'Valid IDs':>12}"
    f"{'Offered':>10}"
    f"{'Empty':>8}"
    f"{'Failed':>8}"
    f"{'Time':>10}"
)

for mode, s in stats.items():
    print(
        f"{mode:<16}"
        f"{s['candidates']:>9}"
        f"{s['valid_ids']:>12}"
        f"{s['offered']:>10}"
        f"{s['empty']:>8}"
        f"{s['failed']:>8}"
        f"{s['time']:>9.2f}s"
    )


# Save results for graph generation
with open(
    "rag_ablation_results_30.json",
    "w",
    encoding="utf-8",
) as f:
    json.dump(
        {
            "model": llm.MODEL_NAME,
            "requests": len(tests),
            "summary": stats,
            "records": records,
        },
        f,
        indent=2,
    )

print("\nResults saved to rag_ablation_results_30.json")
