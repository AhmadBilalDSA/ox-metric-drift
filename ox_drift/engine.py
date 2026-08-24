import duckdb
import polars as pl
from typing import Dict, Any, List

class MetricDriftAuditor:
    """In-memory OLAP auditor detecting statistical and dimensional divergence in business metrics."""

    def __init__(self):
        self.con = duckdb.connect(":memory:")
        self._seed_warehouse()

    def _seed_warehouse(self):
        """Creates sample transactions and regional partitions."""
        self.con.execute("""
            CREATE TABLE sales_mart (
                region VARCHAR,
                customer_id INTEGER,
                gross_amount DOUBLE,
                discount DOUBLE,
                refunded BOOLEAN,
                sale_date DATE
            );
            INSERT INTO sales_mart VALUES
            ('EMEA', 1, 1000.0, 100.0, false, '2026-01-10'),
            ('EMEA', 2, 500.0,   50.0, true,  '2026-01-12'),
            ('APAC', 3, 2000.0, 200.0, false, '2026-01-15'),
            ('APAC', 4, 1500.0,   0.0, false, '2026-01-18'),
            ('US',   5, 3000.0, 300.0, false, '2026-01-20'),
            ('US',   6, 1200.0, 100.0, true,  '2026-01-22'),
            ('LATAM',7, 800.0,   40.0, false, '2026-01-25');
        """)

    @staticmethod
    def render_sparkbar(pct: float, max_pct: float = 30.0, width: int = 12) -> str:
        """Renders high-contrast Unicode sparkbar for visual terminal diffs."""
        if max_pct == 0:
            return "░" * width
        ratio = min(abs(pct) / max_pct, 1.0)
        filled_len = int(ratio * width)
        return "█" * filled_len + "░" * (width - filled_len)

    def audit_metric_drift(self, baseline_sql: str, candidate_sql: str, dim_key: str, metric_col: str) -> Dict[str, Any]:
        """Runs both queries in-memory and isolates dimensional delta, drift %, and sparkbars."""
        try:
            df_base = pl.from_arrow(self.con.execute(baseline_sql).arrow())
            df_cand = pl.from_arrow(self.con.execute(candidate_sql).arrow())

            joined = df_base.join(
                df_cand,
                on=dim_key,
                how="full",
                suffix="_candidate"
            )

            base_m = metric_col
            cand_m = f"{metric_col}_candidate"

            diff_df = joined.with_columns([
                (pl.col(cand_m).fill_null(0.0) - pl.col(base_m).fill_null(0.0)).alias("absolute_drift"),
                (((pl.col(cand_m).fill_null(0.0) - pl.col(base_m).fill_null(0.0)) / pl.col(base_m).fill_null(1.0)) * 100.0).alias("drift_pct")
            ])

            total_base = diff_df[base_m].fill_null(0.0).sum()
            total_cand = diff_df[cand_m].fill_null(0.0).sum()
            overall_drift_pct = ((total_cand - total_base) / total_base) * 100.0 if total_base != 0 else 0.0

            slices = diff_df.to_dicts()
            max_drift = max([abs(s.get("drift_pct", 0.0)) for s in slices], default=1.0)

            for s in slices:
                s["sparkbar"] = self.render_sparkbar(s.get("drift_pct", 0.0), max_drift)

            return {
                "success": True,
                "overall_drift_pct": round(overall_drift_pct, 2),
                "is_divergent": abs(overall_drift_pct) > 0.001,
                "slices": slices,
                "error": None
            }
        except Exception as e:
            return {
                "success": False,
                "overall_drift_pct": 0.0,
                "is_divergent": True,
                "slices": [],
                "error": str(e)
            }

    def generate_svg_report(self, res: Dict[str, Any], output_path: str = "drift_report.svg"):
        """Generates a dynamic dark-mode SVG card for GitHub READMEs and CI logs."""
        color = "#ff5555" if res["is_divergent"] else "#50fa7b"
        status_text = f"DRIFT DETECTED: +{res['overall_drift_pct']}%" if res["is_divergent"] else "SEMANTIC INTEGRITY: 100% MATCH"
        
        rows_svg = ""
        y_pos = 110
        for s in res["slices"][:5]:
            dim = s.get("region", "N/A")
            pct = s.get("drift_pct", 0.0)
            spark = s.get("sparkbar", "")
            r_color = "#ff79c6" if pct > 0 else "#50fa7b"
            rows_svg += f'''
            <text x="30" y="{y_pos}" fill="#f8f8f2" font-family="monospace" font-size="13">{dim:<8}</text>
            <text x="120" y="{y_pos}" fill="{r_color}" font-family="monospace" font-size="13">{spark} {pct:+.1f}%</text>
            '''
            y_pos += 26

        svg_content = f"""<svg width="460" height="{y_pos + 20}" viewBox="0 0 460 {y_pos + 20}" xmlns="http://www.w3.org/2000/svg">
  <rect width="100%" height="100%" rx="12" fill="#1e1f29" stroke="{color}" stroke-width="2"/>
  <text x="30" y="45" fill="#8be9fd" font-family="sans-serif" font-weight="bold" font-size="16">ox-metric-drift | Semantic Variance Report</text>
  <rect x="30" y="60" width="400" height="24" rx="4" fill="{color}" opacity="0.15"/>
  <text x="40" y="77" fill="{color}" font-family="monospace" font-weight="bold" font-size="12">{status_text}</text>
  <line x1="30" y1="95" x2="430" y2="95" stroke="#44475a" stroke-width="1"/>
  {rows_svg}
</svg>"""

        with open(output_path, "w", encoding="utf-8") as f:
            f.write(svg_content)