"""
reporter.py

Formats audit results and prints them to stdout. Also handles CSV export
of the monthly cost breakdown.

Output is intentionally plain text so it pipes cleanly into files,
Slack messages, or email bodies without needing a terminal renderer.
"""

import csv
from datetime import datetime

# Width of the main output block
LINE_WIDTH = 64


class Reporter:
    """Formats and outputs cost audit results."""

    # ------------------------------------------------------------------
    # Cost summary
    # ------------------------------------------------------------------

    def print_cost_summary(
        self,
        monthly_costs: dict,
        top_n: int,
        current_total: float,
        previous_total: float,
    ) -> None:
        """
        Print a cost summary block showing:
          - Month-over-month total spend change
          - Top N services by spend for the current month
          - A simple ASCII bar chart for quick visual comparison
        """
        months = sorted(monthly_costs.keys())
        if not months:
            print("No cost data was returned from Cost Explorer.")
            return

        current_month = months[-1]
        current_services = monthly_costs.get(current_month, {})
        top_services = sorted(current_services.items(), key=lambda x: x[1], reverse=True)[:top_n]

        trend = _format_trend(current_total, previous_total)
        today_str = datetime.today().strftime("%B %d, %Y")

        print()
        print("=" * LINE_WIDTH)
        print(f"  AWS Cost Audit  -  {today_str}")
        print("=" * LINE_WIDTH)
        print(f"  Current month ({current_month}):   ${current_total:>10,.2f}")
        print(f"  Previous month:            ${previous_total:>10,.2f}   {trend}")
        print("=" * LINE_WIDTH)
        print(f"\n  Top {min(top_n, len(top_services))} services by spend - {current_month}")
        print(f"  {'-' * 58}")

        for service, cost in top_services:
            pct = (cost / current_total * 100) if current_total else 0
            bar = "#" * int(pct / 2)
            print(f"  {service[:34]:<34}  ${cost:>8,.2f}  {pct:>5.1f}%  {bar}")

        print()

    # ------------------------------------------------------------------
    # Idle resources
    # ------------------------------------------------------------------

    def print_idle_resources(self, idle: dict) -> None:
        """
        Print a section for each idle resource category. Ends with an
        estimated total monthly waste figure based on EBS and EIP findings.
        """
        volumes = idle.get("unattached_volumes", [])
        eips = idle.get("unused_elastic_ips", [])
        stopped = idle.get("stopped_instances", [])

        total_waste = sum(v["estimated_monthly_usd"] for v in volumes) + sum(
            e["estimated_monthly_usd"] for e in eips
        )

        print("=" * LINE_WIDTH)
        print("  Idle Resource Scan")
        print("=" * LINE_WIDTH)

        # EBS volumes
        if volumes:
            print(f"\n  Unattached EBS Volumes  ({len(volumes)} found)")
            print(f"  {'-' * 58}")
            for v in volumes:
                print(
                    f"  {v['id']}  {v['size_gb']:>4} GB ({v['type']:5})  "
                    f"created {v['created']}  ~${v['estimated_monthly_usd']:.2f}/mo"
                )
        else:
            print("\n  Unattached EBS Volumes:    none found")

        # Elastic IPs
        if eips:
            print(f"\n  Unused Elastic IPs  ({len(eips)} found)")
            print(f"  {'-' * 58}")
            for e in eips:
                print(
                    f"  {e['public_ip']:<16}  alloc: {e['allocation_id']}  "
                    f"~${e['estimated_monthly_usd']:.2f}/mo"
                )
        else:
            print("\n  Unused Elastic IPs:        none found")

        # Stopped instances
        if stopped:
            print(f"\n  Long-Stopped EC2 Instances  ({len(stopped)} found, >{7} days)")
            print(f"  {'-' * 58}")
            for s in stopped:
                days_label = f"{s['days_stopped']}d" if s["days_stopped"] is not None else "?"
                print(
                    f"  {s['id']}  [{s['name'][:20]:<20}]  "
                    f"{s['type']:<12}  stopped {s['stopped_since']} ({days_label})"
                )
        else:
            print(f"\n  Long-Stopped EC2 Instances: none found")

        print(f"\n  Estimated monthly waste (EBS + idle EIPs): ~${total_waste:,.2f}")
        print()

    # ------------------------------------------------------------------
    # CSV export
    # ------------------------------------------------------------------

    def export_csv(self, monthly_costs: dict, filepath: str) -> None:
        """
        Write monthly cost data to a CSV file.

        Format:
            Service, 2024-12, 2025-01, ...
            Amazon EC2, 120.50, 135.00, ...
        """
        months = sorted(monthly_costs.keys())
        all_services = sorted(
            {svc for month_data in monthly_costs.values() for svc in month_data}
        )

        with open(filepath, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["Service"] + months)
            for service in all_services:
                row = [service] + [
                    monthly_costs.get(m, {}).get(service, 0.00) for m in months
                ]
                writer.writerow(row)


# ------------------------------------------------------------------
# Helpers
# ------------------------------------------------------------------

def _format_trend(current: float, previous: float) -> str:
    """Return a human-readable month-over-month change string."""
    if previous == 0:
        return "(no prior month data)"
    delta = current - previous
    pct = (delta / previous) * 100
    direction = "up" if delta >= 0 else "down"
    sign = "+" if delta >= 0 else "-"
    return f"{direction} {sign}${abs(delta):,.2f} ({abs(pct):.1f}%)"
