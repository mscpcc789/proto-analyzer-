"""터미널 표 출력."""
import pandas as pd

try:
    from tabulate import tabulate
except ImportError:  # tabulate 없으면 pandas 기본 출력
    tabulate = None


def fmt_pct(x):
    return "" if x is None or pd.isna(x) else f"{x * 100:.1f}%"


def fmt_signed_pct(x):
    if x is None or pd.isna(x):
        return ""
    return "0.0%" if abs(x) < 0.0005 else f"{x * 100:+.1f}%"


def table(df: pd.DataFrame, title: str = ""):
    if title:
        print(f"\n■ {title}")
    if df is None or df.empty:
        print("  (없음)")
        return
    if tabulate:
        print(tabulate(df, headers="keys", tablefmt="simple", showindex=False, floatfmt=".3f"))
    else:
        print(df.to_string(index=False))
