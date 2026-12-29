"""Tidies the downloaded prices into `prices_clean`. `prices_raw` is never changed, so tidying can be
switched off, or run again, without another download.

Each rule leaves out rows that are almost certainly mistakes. The last one corrects prices instead.
RULES is also what the Lab's "How tidying works" page shows, so the notes and the code stay together.
"""
from pathlib import Path

RULES = [
    ("closed_day", "Prices on days the ASX was closed", "The market was shut, so nobody could trade at that price."),
    ("impossible", "Impossible prices", "A price of zero or less, a day’s high below its low, or the filler number 999999."),
    ("outside_range", "Opening or closing price outside the day’s range", "A share can’t close above its highest price of the day, or below its lowest."),
    ("bad_tick", "One-day errors", "One price more than 3 times away from the day before and the day after, in the same direction."),
    ("spike", "Jumps that vanish the next day", "A move of more than 40% that’s undone on the next trading day. A few of these are real crashes and rebounds, so this rule can remove a genuine price."),
]
FIX = ("missed_split", "Missed share splits and consolidations",
       "When a company turns 200 shares into 1, the price jumps 200 times but nobody made money. If older prices weren’t adjusted for that, the Lab adjusts them.")
KEPT = ("big_move", "Large moves that lasted", "Moves of more than 40% that weren’t undone. They’re kept, because they’re often real, such as takeovers and crashes.")

HOLIDAYS = Path(__file__).with_name("asx_holidays.txt")
PLACEHOLDER = 999_999
BIG, REVERT, TICK = 0.40, 0.15, 3.0
SPLIT_MIN, SPLIT_DAYS, SPLIT_MATCH = 1.5, 60, 0.15   # split dates can be weeks out, so look 60 days either side


def holidays() -> list[str]:
    return [x for x in HOLIDAYS.read_text(encoding="utf-8").split("\n") if x and not x.startswith("#")]


def run(con) -> dict:
    """Rebuilds prices_clean. Returns how many rows each rule touched."""
    con.execute("BEGIN")
    try:
        con.execute("CREATE OR REPLACE TEMP TABLE closed AS SELECT unnest(?::DATE[]) AS day", [holidays()])
        con.execute("DELETE FROM left_out")
        con.execute("DELETE FROM split_fixes")
        con.execute(f"""
            INSERT INTO left_out
            SELECT ticker, day, rule FROM (
              SELECT ticker, day, CASE
                WHEN day < DATE '1980-01-01' OR isodow(day) > 5 OR day IN (SELECT day FROM closed) THEN 'closed_day'
                WHEN greatest(open, high, low, close, adj_close) >= {PLACEHOLDER}
                  OR least(open, high, low, close, adj_close) <= 0 OR high < low
                  OR close IS NULL OR adj_close IS NULL THEN 'impossible' END AS rule
              FROM prices_raw) WHERE rule IS NOT NULL""")
        # Later rules compare a price with its neighbours, so they skip the rows already left out.
        con.execute("""
            CREATE OR REPLACE TEMP TABLE near AS
            SELECT *, lag(day) OVER w AS prev_day, lag(adj_close) OVER w AS prev_adj, lead(adj_close) OVER w AS next_adj
            FROM prices_raw r WHERE NOT EXISTS (SELECT 1 FROM left_out l WHERE l.ticker = r.ticker AND l.day = r.day)
            WINDOW w AS (PARTITION BY ticker ORDER BY day)""")
        con.execute("""
            INSERT INTO left_out SELECT ticker, day, 'outside_range' FROM near
            WHERE close > high * 1.000001 OR close < low * 0.999999 OR open > high * 1.000001 OR open < low * 0.999999""")
        con.execute(f"""
            INSERT INTO left_out SELECT ticker, day, 'bad_tick' FROM near
            WHERE abs(ln(adj_close / prev_adj)) > ln({TICK}) AND abs(ln(adj_close / next_adj)) > ln({TICK})
              AND sign(ln(adj_close / prev_adj)) = sign(ln(adj_close / next_adj))""")
        big = f"""FROM near n WHERE abs(adj_close / prev_adj - 1) > {BIG}
              AND {{}} (next_adj IS NOT NULL AND abs(next_adj / prev_adj - 1) <= {REVERT})"""
        con.execute(f"""
            INSERT INTO left_out SELECT ticker, day, 'spike' {big.format('')}
              AND NOT EXISTS (SELECT 1 FROM splits s WHERE s.ticker = n.ticker AND s.day > n.prev_day AND s.day <= n.day)""")
        kept_big = con.execute(f"""
            SELECT count(*) {big.format('NOT')}
              AND NOT EXISTS (SELECT 1 FROM left_out l WHERE l.ticker = n.ticker AND l.day IN (n.day, n.prev_day))""").fetchone()[0]
        # A split was missed when, near its date, the adjusted price still jumps by the split's own ratio.
        con.execute(f"""
            INSERT INTO split_fixes
            WITH jumps AS (
              SELECT s.ticker, s.day AS split_day, n.day AS step_day, ln(s.old_shares / s.new_shares) AS log_ratio,
                     ln(n.adj_close / n.prev_adj) AS move
              FROM splits s JOIN near n ON n.ticker = s.ticker AND n.day BETWEEN s.day - {SPLIT_DAYS} AND s.day + {SPLIT_DAYS}
              WHERE n.prev_adj > 0 AND abs(ln(s.new_shares / s.old_shares)) >= ln({SPLIT_MIN})),
            biggest AS (SELECT * FROM jumps QUALIFY row_number() OVER (PARTITION BY ticker, split_day ORDER BY abs(move) DESC, step_day) = 1)
            SELECT ticker, split_day, step_day, log_ratio FROM biggest
            WHERE abs(move - log_ratio) <= {SPLIT_MATCH} * abs(log_ratio)
            QUALIFY row_number() OVER (PARTITION BY ticker, step_day ORDER BY abs(move - log_ratio)) = 1""")
        con.execute("DELETE FROM prices_clean")
        con.execute("""
            INSERT INTO prices_clean
            WITH spans AS (
              SELECT ticker, lag(step_day) OVER (PARTITION BY ticker ORDER BY step_day) AS lo, step_day AS hi,
                     sum(log_ratio) OVER (PARTITION BY ticker ORDER BY step_day DESC) AS later
              FROM split_fixes)
            SELECT p.ticker, p.day, p.open, p.high, p.low, p.close, p.adj_close * exp(coalesce(s.later, 0)), p.volume
            FROM prices_raw p
            LEFT JOIN spans s ON s.ticker = p.ticker AND p.day < s.hi AND (s.lo IS NULL OR p.day >= s.lo)
            WHERE NOT EXISTS (SELECT 1 FROM left_out l WHERE l.ticker = p.ticker AND l.day = p.day)
            ORDER BY p.ticker, p.day""")
        counts = dict(con.execute("SELECT rule, count(*) FROM left_out GROUP BY rule").fetchall())
        report = {
            "total": con.execute("SELECT count(*) FROM prices_raw").fetchone()[0],
            "left_out": con.execute("SELECT count(*) FROM (SELECT DISTINCT ticker, day FROM left_out)").fetchone()[0],
            "rules": {k: counts.get(k, 0) for k, _, _ in RULES},
            "missed_split": con.execute("SELECT count(*) FROM split_fixes").fetchone()[0],
            "big_move": kept_big,
        }
        con.execute("COMMIT")
        return report
    except Exception:
        con.execute("ROLLBACK")
        raise
