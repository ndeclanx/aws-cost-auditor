"""
cost_explorer.py

Queries AWS Cost Explorer for monthly spend broken down by service.
Cost Explorer is a global AWS API - it always runs against us-east-1
regardless of where your workloads live.

IAM permissions required:
  ce:GetCostAndUsage
"""

import boto3
from datetime import datetime, timedelta
from collections import defaultdict


def _add_months(dt: datetime, n: int) -> datetime:
    """Return a datetime shifted by n months, landing on the first of the month."""
    month = dt.month - 1 + n
    year = dt.year + month // 12
    month = month % 12 + 1
    return dt.replace(year=year, month=month, day=1)


class CostExplorer:
    """Wraps the AWS Cost Explorer API for cost-by-service queries."""

    def __init__(self) -> None:
        # Cost Explorer is only available in us-east-1
        self.client = boto3.client("ce", region_name="us-east-1")

    def _build_date_range(self, months: int) -> tuple[str, str]:
        """
        Build a (start, end) date range covering the last N full months
        plus the current partial month.

        Returns ISO date strings in YYYY-MM-DD format.
        """
        today = datetime.today()
        # Start of the window: first day of (months-1) months ago
        start_dt = _add_months(today.replace(day=1), -(months - 1))
        # End of the window: first day of next month (Cost Explorer uses exclusive end)
        end_dt = _add_months(today.replace(day=1), 1)
        # Never request a future end date beyond tomorrow
        ceiling = today + timedelta(days=1)
        end_dt = min(end_dt, ceiling)
        return start_dt.strftime("%Y-%m-%d"), end_dt.strftime("%Y-%m-%d")

    def get_monthly_costs_by_service(self, months: int = 2) -> dict:
        """
        Fetch unblended cost grouped by AWS service for the last N months.

        Returns a nested dict:
            {
                "2024-12": {"Amazon EC2": 123.45, "Amazon S3": 6.78, ...},
                "2025-01": {...},
            }

        Services with less than $0.01 in spend are filtered out to keep
        the output clean.
        """
        start, end = self._build_date_range(months)

        response = self.client.get_cost_and_usage(
            TimePeriod={"Start": start, "End": end},
            Granularity="MONTHLY",
            Metrics=["UnblendedCost"],
            GroupBy=[{"Type": "DIMENSION", "Key": "SERVICE"}],
        )

        results: dict = defaultdict(dict)
        for period in response["ResultsByTime"]:
            month_key = period["TimePeriod"]["Start"][:7]  # "YYYY-MM"
            for group in period["Groups"]:
                service = group["Keys"][0]
                cost = float(group["Metrics"]["UnblendedCost"]["Amount"])
                if cost >= 0.01:
                    results[month_key][service] = round(cost, 2)

        return dict(results)

    def get_month_over_month_totals(self, months: int = 2) -> tuple[float, float]:
        """
        Return (current_month_total, previous_month_total) as USD floats.

        If there is only one period available, previous_month_total is 0.0.
        """
        start, end = self._build_date_range(months)

        response = self.client.get_cost_and_usage(
            TimePeriod={"Start": start, "End": end},
            Granularity="MONTHLY",
            Metrics=["UnblendedCost"],
        )

        periods = response["ResultsByTime"]
        if not periods:
            return 0.0, 0.0

        current = float(periods[-1]["Total"]["UnblendedCost"]["Amount"])
        previous = float(periods[-2]["Total"]["UnblendedCost"]["Amount"]) if len(periods) >= 2 else 0.0

        return round(current, 2), round(previous, 2)
