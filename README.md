# aws-cost-auditor

A focused Python script that pulls your AWS cost data and flags idle resources burning money in the background.

---

## The Problem

AWS bills accumulate quietly. A volume you forgot to delete after terminating an instance, an Elastic IP sitting unassociated for weeks, an EC2 instance you "temporarily" stopped three months ago - none of it shows up as an alert, it just shows up on the invoice.

This script addresses that in two steps: it pulls a monthly cost breakdown from Cost Explorer so you can see which services are driving spend, then it scans your account for the most common categories of quiet waste and gives you a dollar estimate of what they are costing per month.

---

## Architecture

```
+------------------+        +----------------------------------+
|  Local machine   |        |            AWS                   |
|                  |        |                                  |
|  aws-cost-       |        |  Cost Explorer API (us-east-1)   |
|  auditor         +------->+  - Monthly spend by service      |
|                  |        |  - Month-over-month totals       |
|  main.py         |        +----------------------------------+
|    |             |
|    |-- CostExplorer        +----------------------------------+
|    |-- IdleResourceScanner +  EC2 API (target region)        |
|    |-- Reporter            |  - DescribeVolumes (available)  |
|                  +-------->+  - DescribeAddresses            |
+------------------+        |  - DescribeInstances (stopped)  |
                             +----------------------------------+

         Credentials via: env vars | ~/.aws/credentials | IAM role
```

### Data flow

1. `main.py` parses CLI args and coordinates the run.
2. `CostExplorer` calls `ce:GetCostAndUsage` with monthly granularity, groups results by service dimension, and returns a dict keyed by month.
3. `IdleResourceScanner` runs three `ec2:Describe*` calls against the target region and returns categorized lists of idle resources with estimated monthly costs.
4. `Reporter` formats and prints both datasets to stdout. Optionally writes a CSV for the cost breakdown.

---

## Features

- Monthly cost breakdown by AWS service, with an ASCII bar chart
- Month-over-month spend comparison with absolute and percentage delta
- Idle resource scan covering three common waste categories:
  - Unattached EBS volumes (not mounted to any instance)
  - Unassociated Elastic IPs (allocated but idle)
  - Long-stopped EC2 instances (stopped for more than 7 days)
- Estimated monthly waste in dollars for each idle resource
- Optional CSV export of the cost breakdown
- Works with any standard AWS credential configuration

---

## Prerequisites

- Python 3.10+
- An AWS account with credentials configured

IAM permissions needed:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": [
        "ce:GetCostAndUsage"
      ],
      "Resource": "*"
    },
    {
      "Effect": "Allow",
      "Action": [
        "ec2:DescribeVolumes",
        "ec2:DescribeAddresses",
        "ec2:DescribeInstances"
      ],
      "Resource": "*"
    }
  ]
}
```

---

## Setup

```bash
git clone git@github.com:ndeclanx/aws-cost-auditor.git
cd aws-cost-auditor

python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate

pip install -r requirements.txt
```

Configure AWS credentials if you haven't already:

```bash
aws configure
# or set AWS_ACCESS_KEY_ID / AWS_SECRET_ACCESS_KEY / AWS_DEFAULT_REGION
```

---

## Usage

```
python main.py [options]

options:
  --months N        months of cost history to pull (default: 2)
  --top N           top N services to show in the breakdown (default: 10)
  --region REGION   AWS region to scan for idle resources (default: us-east-1)
  --csv FILE        export the monthly cost breakdown to a CSV file
  --skip-resources  skip the idle resource scan (cost data only)
```

**Basic run:**

```bash
python main.py
```

**Pull 3 months of history, scan eu-west-1, export to CSV:**

```bash
python main.py --months 3 --region eu-west-1 --csv costs.csv
```

**Cost data only, no resource scan:**

```bash
python main.py --skip-resources
```

---

## Sample Output

```
================================================================
  AWS Cost Audit  -  March 10, 2026
================================================================
  Current month (2026-03):   $     412.17
  Previous month:            $     389.44   up +$22.73 (5.8%)
================================================================

  Top 10 services by spend - 2026-03
  ----------------------------------------------------------
  Amazon EC2                          $   210.40   51.0%  #########################
  Amazon RDS                          $    88.12   21.4%  ##########
  AWS Lambda                          $    41.30   10.0%  #####
  Amazon S3                           $    28.55    6.9%  ###
  Amazon CloudWatch                   $    19.80    4.8%  ##
  Amazon Route 53                     $     9.00    2.2%  #
  AWS Key Management Service          $     7.20    1.7%
  Amazon SNS                          $     4.10    1.0%
  Amazon SQS                          $     2.10    0.5%
  AWS CloudTrail                      $     1.60    0.4%

================================================================
  Idle Resource Scan
================================================================

  Unattached EBS Volumes  (2 found)
  ----------------------------------------------------------
  vol-0abc1234  100 GB (gp3 )  created 2025-11-04  ~$8.00/mo
  vol-0def5678   20 GB (gp2 )  created 2026-01-18  ~$1.60/mo

  Unused Elastic IPs  (1 found)
  ----------------------------------------------------------
  54.123.45.67    alloc: eipalloc-0aabbcc  ~$3.65/mo

  Long-Stopped EC2 Instances  (1 found, >7 days)
  ----------------------------------------------------------
  i-0a1b2c3d4e  [dev-test-server     ]  t3.medium     stopped 2026-02-01 (37d)

  Estimated monthly waste (EBS + idle EIPs): ~$13.25
```

---

## Project Structure

```
aws-cost-auditor/
├── auditor/
│   ├── __init__.py
│   ├── cost_explorer.py   - Cost Explorer API queries
│   ├── idle_resources.py  - EC2 idle resource checks
│   └── reporter.py        - Output formatting and CSV export
├── main.py                - CLI entry point
├── requirements.txt
└── .gitignore
```

---

## Limitations

- Scans one region at a time. Multi-region runs require calling `--region` once per region or scripting a loop.
- Cost Explorer data has up to a 24-hour delay, so very recent spend may not appear.
- Stopped instance cost estimates are not included (they vary by attached storage), only EBS and EIP waste is estimated.
- No cross-account support in this version.

---

## Author

**Ndohnwi Declan** - AWS Cloud & Cybersecurity Engineer

GitHub: [@ndeclanx](https://github.com/ndeclanx)

CompTIA Security+ | Google Cybersecurity Certified

Available for consulting engagements in cloud security and infrastructure.
