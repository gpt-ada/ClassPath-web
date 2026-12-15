import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

output = Path("graphs")
output.mkdir(exist_ok=True)

plt.rcParams.update({
    "font.size": 12,
    "axes.spines.top": False,
    "axes.spines.right": False,
})

PURPLE = "#8065CD"
GRAY = "#9CA3AF"

with open("semantic_benchmark_results.json", encoding="utf-8") as f:
    data = json.load(f)

records = [
    r for r in data["records"]
    if r.get("interest_results")
]

full_scores = []
interest_scores = []
labels = []

for record in records:
    full_scores.append(record["full_request"][0]["score"])

    interest_scores.append(
        max(
            result["top_10"][0]["score"]
            for result in record["interest_results"]
        )
    )

    labels.append(
        ", ".join(record["extracted_interests"])
    )

full_scores = np.array(full_scores)
interest_scores = np.array(interest_scores)


def save(fig, ax, filename):
    ax.grid(axis="y", alpha=0.2)
    ax.set_axisbelow(True)
    fig.tight_layout()
    fig.savefig(
        output / filename,
        dpi=300,
        bbox_inches="tight"
    )
    plt.close(fig)


# GRAPH 1: Average maximum similarity

fig, ax = plt.subplots(figsize=(7, 5))

bars = ax.bar(
    ["Full Request", "Extracted Interest"],
    [full_scores.mean(), interest_scores.mean()],
    color=[GRAY, PURPLE]
)

ax.bar_label(bars, fmt="%.3f", padding=5)
ax.set_ylim(0, 1)
ax.set_ylabel("Average Maximum Cosine Similarity")
ax.set_title("Effect of Academic Interest Extraction")

save(fig, ax, "query_refinement_average.png")


# GRAPH 2: Individual query comparison

fig, ax = plt.subplots(figsize=(12, 8))

y = np.arange(len(labels))
height = 0.35

ax.barh(
    y + height / 2,
    full_scores,
    height,
    label="Full Request",
    color=GRAY
)

ax.barh(
    y - height / 2,
    interest_scores,
    height,
    label="Extracted Interest",
    color=PURPLE
)

ax.set_yticks(y)
ax.set_yticklabels(labels)
ax.invert_yaxis()
ax.set_xlim(0, 1)
ax.set_xlabel("Maximum Cosine Similarity")
ax.set_title("Full Request vs. Extracted Academic Interest")
ax.legend()

save(fig, ax, "query_refinement_individual.png")


# GRAPH 3: Query refinement scatter plot

fig, ax = plt.subplots(figsize=(7, 7))

colors = [
    PURPLE if b > a else "#D97706"
    for a, b in zip(full_scores, interest_scores)
]

ax.scatter(
    full_scores,
    interest_scores,
    c=colors,
    s=85,
    zorder=3
)

ax.plot(
    [0, 1], [0, 1],
    linestyle="--",
    color=GRAY,
    label="Equal similarity"
)

ax.set_xlim(0, 1)
ax.set_ylim(0, 1)
ax.set_aspect("equal")
ax.set_xlabel("Full Request Similarity")
ax.set_ylabel("Extracted Interest Similarity")
ax.set_title("Effect of Query Refinement")
ax.legend()

save(fig, ax, "query_refinement_scatter.png")


# GRAPH 4: Threshold comparison

strategies = [
    "Fixed 0.64",
    "Adaptive 80%",
    "Adaptive 85%",
    "Adaptive 90%",
    "Adaptive 90% + floor"
]

counts = [
    sum(
        interest["threshold_results"][strategy]["count"]
        for record in records
        for interest in record["interest_results"]
    )
    for strategy in strategies
]

fig, ax = plt.subplots(figsize=(9, 5))

bars = ax.bar(
    ["Fixed", "80%", "85%", "90%", "90% + Floor"],
    counts,
    color=[GRAY, GRAY, GRAY, PURPLE, GRAY]
)

ax.bar_label(bars, padding=5)
ax.set_ylim(0, max(counts) * 1.2)
ax.set_ylabel("Accepted Course Candidates")
ax.set_title("Similarity Threshold Comparison")

save(fig, ax, "threshold_comparison.png")


# GRAPH 5: Machine learning similarity curve

record = next(
    r for r in records
    if r["test"] == 2
)

result = record["interest_results"][0]

scores = [
    course["score"]
    for course in result["top_10"]
]

ranks = np.arange(1, len(scores) + 1)

fig, ax = plt.subplots(figsize=(9, 6))

ax.plot(
    ranks,
    scores,
    marker="o",
    color=PURPLE,
    linewidth=2.5,
    label="Course Similarity"
)

threshold_colors = [
    "#555555",
    "#DC2626",
    "#D97706",
    PURPLE
]

for strategy, color in zip(
    strategies[:4],
    threshold_colors
):
    threshold = result["threshold_results"][strategy]["threshold"]

    ax.axhline(
        threshold,
        linestyle="--",
        color=color,
        label=f"{strategy}: {threshold:.3f}"
    )

ax.set_xticks(ranks)
ax.set_xlabel("Course Rank")
ax.set_ylabel("Cosine Similarity")
ax.set_title("Adaptive Threshold: Machine Learning")
ax.legend(fontsize=10)

save(fig, ax, "threshold_ranked_similarity.png")


print("Semantic graphs saved to graphs/")

print(f"Average full request: {full_scores.mean():.4f}")
print(f"Average extracted interest: {interest_scores.mean():.4f}")

for strategy, count in zip(strategies, counts):
    print(f"{strategy}: {count}")


import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

output = Path("graphs")
output.mkdir(exist_ok=True)

plt.rcParams.update({
    "font.size": 12,
    "axes.spines.top": False,
    "axes.spines.right": False,
})

# Relevance labels:
# 2 = directly relevant
# 1 = partially relevant
# 0 = irrelevant or insufficient evidence

# Each test has independently assigned course labels.
# Courses not listed are treated as 0.

labels = {
    # 1: Artificial intelligence
    1: {
        "CSCI 35000": 2,
        "CSCI 39532": 2,
        "CSCI 49393": 2,
        "CSCI 49394": 2,
        "MATH 37200": 1,
        "CSCI 37200": 1,
        "STAT 31900": 1,
    },

    # 2: Machine learning
    2: {
        "CSCI 35000": 2,
        "CSCI 49394": 2,
        "MATH 10150": 1,
        "CSCI 49362": 2,
        "CSCI 39543": 2,
        "CSCI 39532": 2,
        "STAT 31900": 2,
    },

    # 3: Computer networking
    3: {
        "CSCI 41500": 2,
        "CSCI 49375": 2,
        "CSCI 16000": 1,
        "CSCI 26000": 1,
        "CSCI 36000": 1,
        "CSCI 49381": 1,
    },

    # 4: Cybersecurity
    4: {
        "CSCI 49375": 2,
        "CSCI 49381": 2,
    },

    # 5: Databases
    5: {
        "CSCI 39530": 2,
        "CSCI 23200": 2,
        "CSCI 43500": 2,
        "CSCI 49376": 1,
        "CSCI 49395": 1,
        "CSCI 39579": 1,
    },

    # 6: Software engineering
    6: {
        "CSCI 40500": 2,
        "CSCI 13500": 2,
        "CSCI 23500": 2,
        "CSCI 33500": 2,
        "CSCI 39531": 1,
        "CSCI 39548": 1,
        "CSCI 26700": 1,
    },

    # 7: Operating systems
    7: {
        "CSCI 34000": 2,
        "CSCI 13200": 1,
        "CSCI 26700": 1,
        "CSCI 16000": 1,
        "CSCI 26000": 1,
        "CSCI 36000": 1,
    },

    # 8: Natural language processing
    8: {
        "CSCI 49362": 2,
        "CSCI 49394": 1,
        "CSCI 35000": 1,
    },

    # 9: Data science
    9: {
        "CSCI 35700": 2,
        "CSCI 39579": 2,
        "CSCI 39543": 2,
        "CSCI 49376": 2,
        "CSCI 39530": 1,
        "CSCI 43500": 1,
        "CSCI 12700": 1,
    },

    # 10: Computer vision
    10: {
        "CSCI 35000": 1,
    },

    # 11: Informal networking request
    11: {
        "CSCI 41500": 2,
        "CSCI 49375": 2,
        "CSCI 16000": 1,
        "CSCI 26000": 1,
        "CSCI 36000": 1,
    },

    # 12: Informal NLP request
    12: {
        "CSCI 49362": 2,
        "CSCI 49394": 1,
        "CSCI 35000": 1,
    },

    # 13: Informal cybersecurity request
    13: {
        "CSCI 49381": 2,
        "CSCI 49375": 2,
    },

    # 14: Underwater robotics
    14: {
        "CSCI 39536": 1,
        "CSCI 49394": 1,
        "CSCI 35000": 1,
    },

    # 15: Quantum game development
    15: {
        "CSCI 39541": 1,
    },
}

strategies = [
    "Fixed 0.64",
    "Adaptive 80%",
    "Adaptive 85%",
    "Adaptive 90%",
    "Adaptive 90% + floor",
]

short_names = [
    "Fixed",
    "80%",
    "85%",
    "90%",
    "90% + Floor",
]

with open(
    "semantic_benchmark_results.json",
    encoding="utf-8"
) as f:
    data = json.load(f)

summary = {
    strategy: {
        "relevant": 0,
        "partial": 0,
        "irrelevant": 0,
        "available_relevant": 0,
    }
    for strategy in strategies
}

evaluated = 0

for record in data["records"]:

    if not record.get("interest_results"):
        continue

    test = record["test"]
    relevance = labels[test]

    for interest in record["interest_results"]:

        evaluated += 1

        available_relevant = sum(
            relevance.get(course["course_id"], 0) == 2
            for course in interest["top_10"]
        )

        for strategy in strategies:

            accepted = interest[
                "threshold_results"
            ][strategy]["accepted"]

            stats = summary[strategy]

            stats["available_relevant"] += available_relevant

            for course in accepted:

                label = relevance.get(
                    course["course_id"], 0
                )

                if label == 2:
                    stats["relevant"] += 1

                elif label == 1:
                    stats["partial"] += 1

                else:
                    stats["irrelevant"] += 1


# Calculate metrics

for strategy, stats in summary.items():

    relevant = stats["relevant"]

    total = (
        relevant
        + stats["partial"]
        + stats["irrelevant"]
    )

    available = stats["available_relevant"]

    precision = relevant / total if total else 0

    recall = relevant / available if available else 0

    f1 = (
        2 * precision * recall / (precision + recall)
        if precision + recall else 0
    )

    stats["total"] = total
    stats["precision"] = precision
    stats["recall"] = recall
    stats["f1"] = f1


# Print results

print(f"\nEvaluated interests: {evaluated}")

print("=" * 100)

print(
    f"{'Strategy':<25}"
    f"{'Relevant':>10}"
    f"{'Partial':>10}"
    f"{'Other':>10}"
    f"{'Precision':>12}"
    f"{'Recall@10':>12}"
    f"{'F1':>10}"
)

print("=" * 100)

for strategy, stats in summary.items():

    print(
        f"{strategy:<25}"
        f"{stats['relevant']:>10}"
        f"{stats['partial']:>10}"
        f"{stats['irrelevant']:>10}"
        f"{stats['precision']:>11.1%}"
        f"{stats['recall']:>11.1%}"
        f"{stats['f1']:>10.3f}"
    )


def save_graph(fig, ax, filename):

    ax.grid(axis="y", alpha=0.2)
    ax.set_axisbelow(True)

    fig.tight_layout()

    fig.savefig(
        output / filename,
        dpi=300,
        bbox_inches="tight"
    )

    plt.close(fig)


# GRAPH 1: Candidate relevance breakdown

relevant = np.array([
    summary[s]["relevant"] for s in strategies
])

partial = np.array([
    summary[s]["partial"] for s in strategies
])

irrelevant = np.array([
    summary[s]["irrelevant"] for s in strategies
])

fig, ax = plt.subplots(figsize=(10, 6))

ax.bar(
    short_names,
    relevant,
    label="Relevant",
    color="#8065CD"
)

ax.bar(
    short_names,
    partial,
    bottom=relevant,
    label="Partially Relevant",
    color="#B8A9E8"
)

ax.bar(
    short_names,
    irrelevant,
    bottom=relevant + partial,
    label="Irrelevant / Uncertain",
    color="#9CA3AF"
)

ax.set_title("Course Relevance by Threshold Strategy")
ax.set_ylabel("Accepted Course Candidates")
ax.legend()

save_graph(
    fig, ax,
    "threshold_relevance_breakdown.png"
)


# GRAPH 2: Precision

fig, ax = plt.subplots(figsize=(9, 5))

bars = ax.bar(
    short_names,
    [summary[s]["precision"] * 100 for s in strategies]
)

ax.bar_label(bars, fmt="%.1f%%", padding=5)
ax.set_ylim(0, 115)
ax.set_ylabel("Precision (%)")
ax.set_title("Retrieval Precision by Threshold")

save_graph(fig, ax, "threshold_precision.png")


# GRAPH 3: Recall within top 10

fig, ax = plt.subplots(figsize=(9, 5))

bars = ax.bar(
    short_names,
    [summary[s]["recall"] * 100 for s in strategies]
)

ax.bar_label(bars, fmt="%.1f%%", padding=5)
ax.set_ylim(0, 115)
ax.set_ylabel("Recall Within Top 10 (%)")
ax.set_title("Relevant Candidate Retention by Threshold")

save_graph(fig, ax, "threshold_recall.png")


# GRAPH 4: Combined precision, recall and F1

x = np.arange(len(strategies))
width = 0.25

fig, ax = plt.subplots(figsize=(11, 6))

for offset, metric, name in [
    (-width, "precision", "Precision"),
    (0, "recall", "Recall Within Top 10"),
    (width, "f1", "F1 Score"),
]:

    bars = ax.bar(
        x + offset,
        [summary[s][metric] * 100 for s in strategies],
        width,
        label=name
    )

    ax.bar_label(
        bars,
        fmt="%.0f",
        padding=3,
        fontsize=9
    )

ax.set_xticks(x)
ax.set_xticklabels(short_names)
ax.set_ylim(0, 120)
ax.set_ylabel("Score (%)")
ax.set_title("Precision-Recall Tradeoff")
ax.legend()

save_graph(fig, ax, "threshold_precision_recall_f1.png")


# Save evaluation results

Path("threshold_evaluation_results.json").write_text(
    json.dumps({
        "method": "Provisional title-based relevance labels",
        "recall_scope": "Top 10 retrieved candidates",
        "evaluated_interests": evaluated,
        "labels": labels,
        "summary": summary,
    }, indent=2),
    encoding="utf-8"
)

print("\nThreshold evaluation complete.")
print("Graphs saved to graphs/")