import json
from pathlib import Path

import matplotlib.pyplot as plt


RESULT_PATH = Path("results/review1_result.json")
OUTPUT_PATH = Path("results/fitness_progression.png")


def main() -> None:
    with RESULT_PATH.open("r", encoding="utf-8") as file:
        result = json.load(file)

    generations = [
        item["generation"]
        for item in result["generations"]
    ]

    best_fitness = [
        item["best_fitness"]
        for item in result["generations"]
    ]

    average_fitness = [
        item["average_fitness"]
        for item in result["generations"]
    ]

    plt.figure(figsize=(9, 5))

    plt.plot(
        generations,
        best_fitness,
        marker="o",
        label="Best Fitness",
    )

    plt.plot(
        generations,
        average_fitness,
        marker="o",
        label="Average Fitness",
    )

    plt.xlabel("Generation")
    plt.ylabel("Fitness")
    plt.title("EvoAgent Fitness Progression — Review 1")

    plt.xticks(generations)
    plt.ylim(0, 1.05)

    plt.grid(True, alpha=0.3)
    plt.legend()

    OUTPUT_PATH.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    plt.tight_layout()
    plt.savefig(
        OUTPUT_PATH,
        dpi=200,
        bbox_inches="tight",
    )

    plt.close()

    print(f"Chart saved to {OUTPUT_PATH}")


if __name__ == "__main__":
    main()