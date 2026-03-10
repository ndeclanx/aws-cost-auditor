"""
idle_resources.py

Scans a single AWS region for resources that are running up a bill
without doing useful work. Three checks are included:

  1. Unattached EBS volumes - volumes in 'available' state (no instance).
     gp2/gp3 volumes cost ~$0.08-0.10/GB/month whether attached or not.

  2. Unassociated Elastic IPs - EIPs not linked to any instance or ENI.
     AWS charges ~$0.005/hr ($3.65/mo) per idle EIP.

  3. Long-stopped EC2 instances - instances stopped for more than
     STOPPED_DAYS_THRESHOLD days. The instance itself has no compute cost
     when stopped, but attached EBS volumes and associated EIPs still accrue.

IAM permissions required:
  ec2:DescribeVolumes
  ec2:DescribeAddresses
  ec2:DescribeInstances
"""

import boto3
from datetime import datetime, timezone

# Instances stopped for fewer than this many days are excluded from results.
STOPPED_DAYS_THRESHOLD = 7

# Conservative $/GB/month estimate for gp2/gp3 EBS volumes.
EBS_COST_PER_GB_MONTH = 0.08

# AWS charges this per hour for each idle (unassociated) Elastic IP.
EIP_HOURLY_RATE = 0.005
EIP_MONTHLY_ESTIMATE = round(EIP_HOURLY_RATE * 24 * 30.5, 2)


class IdleResourceScanner:
    """Scans one AWS region for idle resources."""

    def __init__(self, region: str = "us-east-1") -> None:
        self.region = region
        self.ec2 = boto3.client("ec2", region_name=region)

    # ------------------------------------------------------------------
    # Individual checks
    # ------------------------------------------------------------------

    def find_unattached_volumes(self) -> list[dict]:
        """
        Return EBS volumes in 'available' state (not attached to any instance).

        Each result dict contains:
          id, size_gb, type, created, region, estimated_monthly_usd
        """
        response = self.ec2.describe_volumes(
            Filters=[{"Name": "status", "Values": ["available"]}]
        )

        results = []
        for vol in response["Volumes"]:
            monthly_cost = round(vol["Size"] * EBS_COST_PER_GB_MONTH, 2)
            results.append(
                {
                    "id": vol["VolumeId"],
                    "size_gb": vol["Size"],
                    "type": vol["VolumeType"],
                    "created": vol["CreateTime"].strftime("%Y-%m-%d"),
                    "region": self.region,
                    "estimated_monthly_usd": monthly_cost,
                }
            )
        return results

    def find_unused_elastic_ips(self) -> list[dict]:
        """
        Return Elastic IPs that are allocated but not associated with any
        instance or network interface.

        Each result dict contains:
          public_ip, allocation_id, region, estimated_monthly_usd
        """
        response = self.ec2.describe_addresses()

        results = []
        for addr in response["Addresses"]:
            if "AssociationId" not in addr:
                results.append(
                    {
                        "public_ip": addr["PublicIp"],
                        "allocation_id": addr.get("AllocationId", "N/A"),
                        "region": self.region,
                        "estimated_monthly_usd": EIP_MONTHLY_ESTIMATE,
                    }
                )
        return results

    def find_stopped_instances(self) -> list[dict]:
        """
        Return EC2 instances that have been in the stopped state for more than
        STOPPED_DAYS_THRESHOLD days.

        AWS embeds the stop timestamp in the StateTransitionReason field
        ("User initiated (YYYY-MM-DD HH:MM:SS GMT)"). Instances where the
        timestamp cannot be parsed are included conservatively.

        Each result dict contains:
          id, name, type, stopped_since, days_stopped, region
        """
        response = self.ec2.describe_instances(
            Filters=[{"Name": "instance-state-name", "Values": ["stopped"]}]
        )

        now = datetime.now(timezone.utc)
        results = []

        for reservation in response["Reservations"]:
            for inst in reservation["Instances"]:
                stopped_since = _parse_stop_time(inst.get("StateTransitionReason", ""))
                days_stopped = None

                if stopped_since is not None:
                    days_stopped = (now - stopped_since).days
                    if days_stopped < STOPPED_DAYS_THRESHOLD:
                        continue  # Recently stopped - skip

                name = next(
                    (t["Value"] for t in inst.get("Tags", []) if t["Key"] == "Name"),
                    "unnamed",
                )

                results.append(
                    {
                        "id": inst["InstanceId"],
                        "name": name,
                        "type": inst["InstanceType"],
                        "stopped_since": stopped_since.strftime("%Y-%m-%d") if stopped_since else "unknown",
                        "days_stopped": days_stopped,
                        "region": self.region,
                    }
                )

        return results

    # ------------------------------------------------------------------
    # Combined runner
    # ------------------------------------------------------------------

    def find_all(self) -> dict:
        """
        Run all idle-resource checks and return a single results dict:
            {
                "unattached_volumes": [...],
                "unused_elastic_ips": [...],
                "stopped_instances":  [...],
            }
        """
        return {
            "unattached_volumes": self.find_unattached_volumes(),
            "unused_elastic_ips": self.find_unused_elastic_ips(),
            "stopped_instances": self.find_stopped_instances(),
        }


# ------------------------------------------------------------------
# Helpers
# ------------------------------------------------------------------

def _parse_stop_time(reason: str) -> datetime | None:
    """
    Extract the datetime from an EC2 StateTransitionReason string such as:
        "User initiated (2024-11-15 09:31:04 GMT)"

    Returns a timezone-aware UTC datetime, or None if parsing fails.
    """
    if "User initiated (" not in reason:
        return None
    try:
        date_str = reason.split("(")[1].rstrip(")")
        dt = datetime.strptime(date_str.strip(), "%Y-%m-%d %H:%M:%S GMT")
        return dt.replace(tzinfo=timezone.utc)
    except (IndexError, ValueError):
        return None
