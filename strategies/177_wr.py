import pandas as pd

t = pd.read_csv("results/152_prop_book_trades.csv")
t["entry_time"] = pd.to_datetime(t["entry_time"], utc=True)
t["yr"] = t["entry_time"].dt.year

for s, g in t.groupby("symbol"):
    print(f"--- {s}")
    print(f"{'yr':<6}{'n':>5}{'wr%':>7}{'meanR':>9}")
    for y, h in g.groupby("yr"):
        print(f"{y:<6}{len(h):>5}{(h.r > 0).mean() * 100:>7.1f}{h.r.mean():>+9.3f}")
    print()
