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

models = ["Qwen3:4B", "Qwen3:8B"]

# Benchmark results
accuracy = [91, 100]
perfect = [5, 10]
valid = [10, 10]

times_4b = [
    1.65, 1.03, 1.04, 1.01, 1.05,
    1.25, 1.54, 1.22, 1.40, 1.46
]

times_8b = [
    9.22, 1.86, 1.61, 1.64, 1.68,
    1.84, 2.11, 1.80, 2.00, 2.11
]

average_times = [
    np.mean(times_4b),
    np.mean(times_8b)
]

warm_times = [
    np.mean(times_4b[1:]),
    np.mean(times_8b[1:])
]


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


# GRAPH 1: Extraction accuracy

fig, ax = plt.subplots(figsize=(7, 5))

bars = ax.bar(models, accuracy)

ax.bar_label(bars, fmt="%.0f%%", padding=5)
ax.set_title("LLM Extraction Accuracy")
ax.set_ylabel("Correctly Extracted Fields (%)")
ax.set_ylim(0, 115)

save_graph(fig, ax, "llm_accuracy.png")


# GRAPH 2: Extraction latency

x = np.arange(len(models))
width = 0.35

fig, ax = plt.subplots(figsize=(8, 5))

bars1 = ax.bar(
    x - width / 2,
    average_times,
    width,
    label="All successful requests"
)

bars2 = ax.bar(
    x + width / 2,
    warm_times,
    width,
    label="Excluding first request"
)

ax.bar_label(bars1, fmt="%.2fs", padding=4)
ax.bar_label(bars2, fmt="%.2fs", padding=4)

ax.set_xticks(x)
ax.set_xticklabels(models)
ax.set_title("LLM Extraction Latency")
ax.set_ylabel("Average Time (Seconds)")
ax.set_ylim(0, 5)
ax.legend()

save_graph(fig, ax, "llm_latency.png")


# GRAPH 3: Interpretation reliability

fig, ax = plt.subplots(figsize=(8, 5))

bars1 = ax.bar(
    x - width / 2,
    perfect,
    width,
    label="Perfect interpretations"
)

bars2 = ax.bar(
    x + width / 2,
    valid,
    width,
    label="Valid interpretations"
)

ax.bar_label(bars1, fmt="%d/10", padding=4)
ax.bar_label(bars2, fmt="%d/10", padding=4)

ax.set_xticks(x)
ax.set_xticklabels(models)
ax.set_title("LLM Interpretation Reliability")
ax.set_ylabel("Number of Requests")
ax.set_ylim(0, 12)
ax.legend()

save_graph(fig, ax, "llm_reliability.png")


# GRAPH 4: Prompt engineering improvement

fig, ax = plt.subplots(figsize=(7, 5))

bars = ax.bar(
    ["Before Refinement", "After Refinement"],
    [77, 91],
    color=["#9CA3AF", "#8065CD"]
)

ax.bar_label(bars, fmt="%.0f%%", padding=5)
ax.set_ylim(0, 110)
ax.set_ylabel("Field Extraction Accuracy (%)")
ax.set_title("Qwen3:4B Extraction Accuracy Improvement")

save_graph(fig, ax, "llm_prompt_improvement.png")

print("LLM graphs saved to graphs/")