import matplotlib.pyplot as plt
import pandas as pd

df = pd.DataFrame({
    "przed indeksami": [1.244, 1.356, 1.110, 1.778, 3.086],
    "po indeksach": [0.130, 0.133, 0.138, 0.134, 1.919]
}, index=["Z1", "Z2", "Z3", "Z4", "Z5"])

ax = df.plot(kind="bar", figsize=(8, 4), width=0.75, ylabel="Średni czas wykonania [ms]")

for container in ax.containers:
    ax.bar_label(container, fmt="%.3f", fontsize=8)

plt.tight_layout()
plt.savefig("database/zapis_wykresow/czasy.png", dpi=300)