import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

with open("rag_ablation_results_30.json") as f:
    data = json.load(f)

output = Path("graphs")
output.mkdir(exist_ok=True)

plt.rcParams.update({
    "font.size": 12,
    "axes.spines.top": False,
    "axes.spines.right": False,
})

# GRAPH 1: Overall ablation

methods = ["LLM only", "Exact only", "Hybrid"]

values = [
    data["summary"][method]["valid_ids"]
    for method in methods
]

fig, ax = plt.subplots(figsize=(8, 5))

bars = ax.bar(methods, values)

ax.bar_label(bars, padding=5, fontsize=14)
ax.set_title("RAG Ablation Study (30 Requests)")
ax.set_ylabel("Valid Course Candidates")
ax.set_ylim(0, max(values) * 1.2)
ax.grid(axis="y", alpha=0.2)
ax.set_axisbelow(True)

fig.tight_layout()

fig.savefig(
    output / "rag_ablation.png",
    dpi=300,
    bbox_inches="tight"
)

plt.close(fig)


# GRAPH 2: Retrieval by request category

categories = [
    "Explicit IDs",
    "Explicit names",
    "Single interest",
    "Multiple interests",
    "Mixed",
    "Invalid or ambiguous",
]

labels = [
    "Course IDs",
    "Course names",
    "Single\ninterest",
    "Multiple\ninterests",
    "Mixed",
    "Invalid or\nambiguous",
]

def count_candidates(category, mode):
    return sum(
        record.get("valid_ids", 0)
        for record in data["records"]
        if record["category"] == category
        and record["mode"] == mode
    )

exact = [
    count_candidates(category, "Exact only")
    for category in categories
]

hybrid = [
    count_candidates(category, "Hybrid")
    for category in categories
]

x = np.arange(len(categories))
width = 0.35

fig, ax = plt.subplots(figsize=(11, 5))

bars1 = ax.bar(
    x - width / 2,
    exact,
    width,
    label="Exact only"
)

bars2 = ax.bar(
    x + width / 2,
    hybrid,
    width,
    label="Hybrid"
)

ax.bar_label(bars1, padding=3)
ax.bar_label(bars2, padding=3)

ax.set_xticks(x)
ax.set_xticklabels(labels)
ax.set_ylabel("Valid Course Candidates")
ax.set_title("Retrieval Performance by Request Type")
ax.set_ylim(0, max(hybrid) * 1.2)
ax.legend()
ax.grid(axis="y", alpha=0.2)
ax.set_axisbelow(True)

fig.tight_layout()

fig.savefig(
    output / "rag_ablation_by_category.png",
    dpi=300,
    bbox_inches="tight"
)

plt.close(fig)

print("Graphs saved to graphs/")