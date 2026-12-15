import time
import io
from contextlib import redirect_stdout
from app.llm import constraint_extractor as llm

tests = [
    (
        "For Fall 2026, I need CSCI 235 and would prefer Natural Language Processing. I've completed CSCI 135 and CSCI 150. I want AI-related courses, 12 to 16 credits, and no Fridays.",
        dict(term="2026-fall", required=["CSCI 235"],
             optional=["Natural Language Processing"],
             completed=["CSCI 135", "CSCI 150"],
             academic_interests=["artificial intelligence"],
             min_credits=12, max_credits=16, avoid_days=["Fri"])
    ),
    (
        "I need CSCI 260 in Spring 2027. No classes before 10 AM.",
        dict(term="2027-spring", required=["CSCI 260"],
             earliest_start="10:00")
    ),
    (
        "I want courses related to machine learning.",
        dict(academic_interests=["machine learning"])
    ),
    (
        "I need exactly 15 credits next semester.",
        dict(min_credits=15, max_credits=15)
    ),
    (
        "I want at least 12 credits and no Monday or Wednesday classes.",
        dict(min_credits=12, avoid_days=["Mon", "Wed"])
    ),
    (
        "For Spring 2027, I need Artificial Intelligence and would prefer Computer Vision. No more than 18 credits.",
        dict(term="2027-spring", required=["Artificial Intelligence"],
             optional=["Computer Vision"], max_credits=18)
    ),
    (
        "I've completed CSCI 135, CSCI 150 and MATH 150. I need CSCI 160.",
        dict(required=["CSCI 160"],
             completed=["CSCI 135", "CSCI 150", "MATH 150"])
    ),
    (
        "For Fall 2026, I want networking and machine learning courses.",
        dict(term="2026-fall",
             academic_interests=["networking", "machine learning"])
    ),
    (
        "I need CSCI 235 and CSCI 260. Classes should start no earlier than 9:30 AM and end by 5 PM.",
        dict(required=["CSCI 235", "CSCI 260"],
             earliest_start="09:30", latest_end="17:00")
    ),
    (
        "For Spring 2027, I need CSCI 350, preferably CSCI 39532, between 6 and 12 credits, and no Tuesday or Thursday classes.",
        dict(term="2027-spring", required=["CSCI 350"],
             optional=["CSCI 39532"], min_credits=6,
             max_credits=12, avoid_days=["Tue", "Thu"])
    ),
]

defaults = dict(
    term=None,
    required=[],
    optional=[],
    completed=[],
    academic_interests=[],
    min_credits=None,
    max_credits=None,
    earliest_start=None,
    latest_end=None,
    avoid_days=[]
)

def normalize(value):
    if isinstance(value, list):
        return sorted(str(v).strip().lower() for v in value)
    if isinstance(value, str):
        return value.strip().lower()
    return value

results = []

for model in ["qwen3:4b", "qwen3:8b"]:
    llm.MODEL_NAME = model

    correct_fields = 0
    perfect_requests = 0
    valid_requests = 0
    times = []

    print(f"\n{'=' * 60}")
    print(f"Testing {model}")
    print(f"{'=' * 60}")

    for i, (prompt, expected) in enumerate(tests, 1):
        expected = {**defaults, **expected}
        start = time.perf_counter()

        try:
            with redirect_stdout(io.StringIO()):
                result = llm.interpret_request(prompt)

            elapsed = time.perf_counter() - start
            times.append(elapsed)
            valid_requests += 1

            actual = result.model_dump()
            actual.update(actual.pop("prefs"))

            mismatches = []

            for field, value in expected.items():
                if normalize(actual.get(field)) == normalize(value):
                    correct_fields += 1
                else:
                    mismatches.append(field)

            score = len(expected) - len(mismatches)

            if not mismatches:
                perfect_requests += 1

            print(
                f"Test {i:02d}: {score}/{len(expected)} fields correct"
                f" | {elapsed:.2f}s",
                flush=True
            )

            for field in mismatches:
                print(f"  {field}:")
                print(f"    Expected: {expected[field]}")
                print(f"    Actual:   {actual.get(field)}")

        except Exception as error:
            print(f"Test {i:02d}: FAILED - {error}", flush=True)

    total = len(tests)
    total_fields = total * len(defaults)

    results.append({
        "model": model,
        "accuracy": correct_fields / total_fields * 100,
        "perfect": f"{perfect_requests}/{total}",
        "valid": f"{valid_requests}/{total}",
        "avg_time": sum(times) / len(times) if times else float("nan")
    })

print(f"\n{'=' * 72}")
print("FINAL BENCHMARK RESULTS")
print(f"{'=' * 72}")

print(f"{'Model':<12}{'Accuracy':<14}{'Perfect':<12}{'Valid':<12}{'Avg Time'}")

for r in results:
    print(
        f"{r['model']:<12}"
        f"{r['accuracy']:<13.1f}%"
        f"{r['perfect']:<12}"
        f"{r['valid']:<12}"
        f"{r['avg_time']:.2f}s"
    )
