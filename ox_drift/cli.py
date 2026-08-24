import click
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from ox_drift.engine import MetricDriftAuditor

console = Console()

@click.command()
@click.option("--export-svg", is_flag=True, help="Generate a dark-mode vector SVG summary card.")
@click.option("--github-action", is_flag=True, help="Output a formatted Markdown table for GitHub Actions PR comments.")
def main(export_svg: bool, github_action: bool):
    """Run automated KPI semantic drift & divergence audit."""
    if not github_action:
        console.print(Panel.fit(
            "[bold cyan]🔍 ox-metric-drift[/bold cyan]\n"
            "[dim]Autonomous KPI Divergence & Unicode Sparkline Engine[/dim]",
            border_style="cyan"
        ))

    # Baseline Ground Truth: Net Revenue excludes refunds
    baseline_query = """
        SELECT region, SUM(gross_amount - discount) as net_revenue 
        FROM sales_mart 
        WHERE refunded = false 
        GROUP BY region
    """

    # Candidate Query: Missing refund filter
    candidate_query = """
        SELECT region, SUM(gross_amount - discount) as net_revenue 
        FROM sales_mart 
        GROUP BY region
    """

    auditor = MetricDriftAuditor()
    res = auditor.audit_metric_drift(
        baseline_sql=baseline_query,
        candidate_sql=candidate_query,
        dim_key="region",
        metric_col="net_revenue"
    )

    if not res["success"]:
        console.print(f"[bold red]Audit Failed:[/bold red] {res['error']}")
        return

    if github_action:
        print("### 🔍 ox-metric-drift Audit Summary")
        print(f"**Overall Metric Drift:** `+{res['overall_drift_pct']}%`\n")
        print("| Region | Baseline ($) | Candidate ($) | Delta ($) | Drift (%) | Sparkline |")
        print("| :--- | :---: | :---: | :---: | :---: | :--- |")
        for s in res["slices"]:
            b = s.get("net_revenue") or 0.0
            c = s.get("net_revenue_candidate") or 0.0
            d = s.get("absolute_drift") or 0.0
            p = s.get("drift_pct") or 0.0
            print(f"| **{s['region']}** | ${b:,.2f} | ${c:,.2f} | ${d:,.2f} | `+{p:.1f}%` | `{s['sparkbar']}` |")
        return

    table = Table(title="Regional KPI Drift & Unicode Sparklines")
    table.add_column("Region", style="bold cyan")
    table.add_column("Baseline ($)", justify="right")
    table.add_column("Candidate ($)", justify="right")
    table.add_column("Delta ($)", justify="right")
    table.add_column("Drift (%)", justify="right")
    table.add_column("Variance Distribution", style="magenta")

    for s in res["slices"]:
        base_val = s.get("net_revenue") or 0.0
        cand_val = s.get("net_revenue_candidate") or 0.0
        delta = s.get("absolute_drift") or 0.0
        pct = s.get("drift_pct") or 0.0
        pct_str = f"[red]+{pct:.1f}%[/red]" if pct > 0 else "[green]0.0%[/green]"

        table.add_row(
            str(s["region"]),
            f"${base_val:,.2f}",
            f"${cand_val:,.2f}",
            f"${delta:,.2f}",
            pct_str,
            s["sparkbar"]
        )

    console.print(table)
    console.print(f"\n[bold red]⚠️ Total Enterprise Metric Drift: +{res['overall_drift_pct']}%[/bold red]")
    console.print("[dim]Root Cause: Candidate query overcounts refunded transactions in EMEA and US regions.[/dim]\n")

    if export_svg:
        auditor.generate_svg_report(res, "drift_report.svg")
        console.print("[green]✔ Vector SVG report exported to: drift_report.svg[/green]\n")

if __name__ == "__main__":
    main()