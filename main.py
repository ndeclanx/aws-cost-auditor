#!/usr/bin/env python3
"""
aws-cost-auditor - entry point

Pulls cost data from AWS Cost Explorer and scans for idle resources
that are generating unnecessary spend. Run with --help for options.

Prerequisites:
  - AWS credentials configured (env vars, ~/.aws/credentials, or instance role)
  - IAM permissions: ce:GetCostAndUsage, ec2:Describe*, (see README)
"""

import argparse
import sys

from auditor.cost_explorer import CostExplorer
from auditor.idle_resources import IdleResourceScanner
from auditor.reporter import Reporter


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="aws-cost-auditor",
        description="Audit AWS costs and surface idle resources wasting money.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
examples:
  python main.py
  python main.py --months 3 --top 15
  python main.py --region eu-west-1 --csv report.csv
  python main.py --skip-resources
        """,
    )
    parser.add_argument(
        "--months",
        type=int,
        default=2,
        metavar="N",
        help="months of cost history to pull (default: 2)",
    )
    parser.add_argument(
        "--top",
        type=int,
        default=10,
        metavar="N",
        help="top N services to show in cost breakdown (default: 10)",
    )
    parser.add_argument(
        "--region",
        default="us-east-1",
        help="AWS region to scan for idle resources (default: us-east-1)",
    )
    parser.add_argument(
        "--csv",
        metavar="FILE",
        help="export monthly cost breakdown to a CSV file",
    )
    parser.add_argument(
        "--skip-resources",
        action="store_true",
        help="skip the idle resource scan (cost data only)",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    reporter = Reporter()

    print("\nConnecting to AWS Cost Explorer...")
    try:
        ce = CostExplorer()
        monthly_costs = ce.get_monthly_costs_by_service(months=args.months)
        current_total, previous_total = ce.get_month_over_month_totals(months=args.months)
    except Exception as exc:
        print(f"\nFailed to fetch cost data: {exc}")
        print("Make sure your AWS credentials are configured and you have ce:GetCostAndUsage permission.")
        sys.exit(1)

    reporter.print_cost_summary(monthly_costs, args.top, current_total, previous_total)

    if args.csv:
        reporter.export_csv(monthly_costs, args.csv)
        print(f"Cost data exported to: {args.csv}")

    if not args.skip_resources:
        print(f"\nScanning for idle resources in {args.region}...")
        try:
            scanner = IdleResourceScanner(region=args.region)
            idle = scanner.find_all()
        except Exception as exc:
            print(f"\nFailed to scan resources: {exc}")
            print("Make sure you have ec2:Describe* permissions for the target region.")
            sys.exit(1)

        reporter.print_idle_resources(idle)


if __name__ == "__main__":
    main()
