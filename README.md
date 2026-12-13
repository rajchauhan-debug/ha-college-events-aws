# College Fest 2026 — Highly Available Web Application on AWS

![AWS CloudFormation](https://img.shields.io/badge/IaC-AWS%20CloudFormation-FF9900?style=flat-square&logo=amazon-aws)
![CI/CD GitHub Actions](https://img.shields.io/badge/CI%2FCD-GitHub%20Actions-2088FF?style=flat-square&logo=github-actions)
![Python Flask](https://img.shields.io/badge/Backend-Python%20Flask-000000?style=flat-square&logo=flask)
![High Availability](https://img.shields.io/badge/Architecture-Multi--AZ%20HA-10B981?style=flat-square)

A production-grade, fault-tolerant, and auto-scaling **College Events Registration Portal** deployed on **AWS (`ap-south-1` Mumbai)** using Infrastructure as Code (**CloudFormation**) and automated zero-downtime rolling deployments (**GitHub Actions**).

---

## Architecture Diagram

```mermaid
flowchart TB
    User([Students / Users]) -->|HTTP :80| IGW[Internet Gateway]
    CI([GitHub Actions CI/CD]) -->|Validate & Instance Refresh| ASG

    subgraph VPC["VPC (10.0.0.0/16) — ap-south-1 (Mumbai)"]
        IGW --> ALB[Application Load Balancer<br/>Public Subnets: AZ-1a & AZ-1b]

        subgraph PublicSubnets["Public Subnets (AZ-1a & AZ-1b)"]
            ALB
            NAT[NAT Gateway<br/>Outbound Internet for Private EC2]
        end

        subgraph PrivateApp["Private App Subnets (AZ-1a & AZ-1b)"]
            subgraph ASG["Auto Scaling Group (Min: 2 | Desired: 2 | Max: 4 | Target CPU: 50%)"]
                EC2A[EC2 Flask App Node 1<br/>Port 5000 • IMDSv2]
                EC2B[EC2 Flask App Node 2<br/>Port 5000 • IMDSv2]
            end
        end

        subgraph PrivateDB["Private Data Subnets (AZ-1a & AZ-1b)"]
            RDSP[(RDS MySQL Primary<br/>AZ-1a :3306)] <-->|Synchronous Replication| RDSS[(RDS MySQL Standby<br/>AZ-1b :3306)]
        end

        ALB -->|Health Checks /health & Traffic| EC2A
        ALB -->|Health Checks /health & Traffic| EC2B
        EC2A -->|Outbound Updates / Pip| NAT
        EC2B -->|Outbound Updates / Pip| NAT
        NAT --> IGW
        EC2A -->|PyMySQL :3306| RDSP
        EC2B -->|PyMySQL :3306| RDSP
    end

    EC2A -.->|IAM Instance Profile| SM[AWS Secrets Manager<br/>DB Credentials]
    EC2B -.->|IAM Instance Profile| SM
    ASG -.->|Metrics & Logs| CW[Amazon CloudWatch<br/>Dashboard & Alarms]
    CW -.->|High CPU / Health Alert| SNS[Amazon SNS Email Alert]
```

---

## Architectural Design & Key Engineering Decisions

| Layer | AWS Service / Implementation | Why This Choice? |
| :--- | :--- | :--- |
| **Network Isolation** | Custom VPC across **2 Availability Zones** (`ap-south-1a`, `ap-south-1b`) with Public & Private Subnets | Eliminates single-AZ datacenter failure and isolates application/database servers from direct public internet access. |
| **Traffic Distribution** | **Application Load Balancer (ALB)** on Port `80` with `/health` checks every 20s | Evenly distributes incoming requests across healthy EC2 nodes and automatically drains traffic from unhealthy instances. |
| **Compute & Elasticity** | **Auto Scaling Group (`CollegeEvents-ASG`)** (`Min=2, Desired=2, Max=4`) with **50% CPU Target Tracking** | Ensures high availability (minimum 2 active nodes across 2 AZs) and dynamically scales out during registration spikes. |
| **Outbound Access** | **NAT Gateway** in Public Subnet | Allows private EC2 instances to pull application code and Python dependencies without exposing inbound public IPs. |
| **Database Persistence** | **Amazon RDS MySQL (Multi-AZ)** in Private Subnets (`Port 3306`) | Decouples state from ephemeral EC2 instances and provides automatic synchronous standby failover across AZs. |
| **Zero-Secret Security** | **AWS Secrets Manager + IAM Instance Role + Security Group Chaining** | Zero hard-coded database credentials in GitHub or source code; strict 3-tier firewall (`ALB-SG -> EC2-SG -> RDS-SG`). |
| **Observability** | **CloudWatch Dashboard (`CollegeEvents-Dashboard`) + CloudWatch Alarms + SNS** | Tracks real-time CPU utilization, healthy/unhealthy host counts, request volume, and HTTP `5XX` errors with email alerts. |
| **Infrastructure as Code** | **AWS CloudFormation (`infrastructure/template.yaml`)** | Provisions or tears down the entire ~25-resource stack reproducibly with a single CLI command. |

---

## Repository Structure

```text
ha-college-events-aws/
├── .github/
│   └── workflows/
│       └── ci-cd.yml              # GitHub Actions CI (pytest) & CD (CFN validate + ASG Instance Refresh)
├── app/
│   ├── app.py                     # Flask portal with IMDSv2 metadata, Secrets Manager & /load endpoint
│   ├── requirements.txt           # Python dependencies (Flask, PyMySQL, Boto3, Gunicorn)
│   └── test_app.py                # Automated unit tests for routes & health checks
├── infrastructure/
│   └── template.yaml              # Complete Multi-AZ AWS CloudFormation template
└── README.md                      # Project documentation, cost analysis & evaluation mapping
```

---

## Deployment & Cleanup Guide (One-Command IaC)

### 1. Prerequisites
* AWS CLI v2 configured (`aws configure`) with permissions for VPC, EC2, ELB, Auto Scaling, RDS, IAM, Secrets Manager, CloudWatch, and SNS.
* GitHub Repository Secrets configured for CI/CD: `AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY`.

### 2. Deploy Full Stack
```bash
aws cloudformation deploy \
  --stack-name college-events-ha-stack \
  --template-file infrastructure/template.yaml \
  --capabilities CAPABILITY_IAM \
  --parameter-overrides AlertEmail=<YOUR_EMAIL> MultiAZ=true
```

### 3. Retrieve Live Endpoints
```bash
aws cloudformation describe-stacks \
  --stack-name college-events-ha-stack \
  --query "Stacks[0].Outputs" \
  --output table
```

### 4. Tear Down Stack (Prevent Ongoing Charges)
```bash
aws cloudformation delete-stack --stack-name college-events-ha-stack
```

---

## Automated CI/CD Pipeline (GitHub Actions)

Every push to `main` triggers `.github/workflows/ci-cd.yml`:
1. **Continuous Integration (`ci-test`):** Sets up Python 3.11, installs dependencies, and runs `pytest -v app/test_app.py` to verify route health and application logic.
2. **Continuous Deployment (`cd-deploy`):** Validates `infrastructure/template.yaml` via `aws cloudformation validate-template` and triggers a **Zero-Downtime Rolling Instance Refresh** (`MinHealthyPercentage: 50`) on `CollegeEvents-ASG`.

---

## Live Validation Summary (`ap-south-1`)

* **Multi-AZ Load Balancing:** Refreshing the portal alternates live traffic seamlessly between `ap-south-1a` and `ap-south-1b` (verified via IMDSv2 instance metadata badges) while sharing persistent registrations in RDS MySQL.
* **Zero-Downtime Rolling Deployment:** During GitHub Actions Instance Refresh, `HealthyHostCount` never dropped to `0` and `HTTPCode_Target_5XX_Count` remained `0`.
* **Auto Scaling Under Load:** Generating concurrent traffic against `/load` drove average CPU utilization to **98.72%** across **10.83K requests**, triggering the CloudWatch Target Tracking Alarm and automatically scaling `CollegeEvents-ASG` desired capacity from **2 → 4 instances**.

---

## AWS Monthly Cost Estimate (`ap-south-1` Mumbai)

Estimated costs below assume continuous **24/7 operation (~730 hours/month)** in `ap-south-1` (Mumbai) after AWS Free Tier credits; actual student project cost is typically under **$2–$3 total** when provisioned only for testing and live demonstration.

| AWS Resource | Configuration | Approx. Rate | Est. Monthly Cost (24/7) |
| :--- | :--- | :--- | :--- |
| **EC2 Instances (ASG Baseline)** | 2 × `t3.micro` (Linux, On-Demand) | ~$0.0112 / hr each | ~$16.35 |
| **Application Load Balancer** | 1 × ALB + minimal LCU usage | ~$0.0243 / hr + LCUs | ~$19.50 |
| **NAT Gateway** | 1 × NAT Gateway + ~5 GB data processed | ~$0.056 / hr + $0.056 / GB | ~$41.15 |
| **Amazon RDS MySQL (Multi-AZ)** | `db.t3.micro` Multi-AZ + 20 GB gp3 storage | ~$0.036 / hr + storage | ~$28.80 |
| **Secrets Manager, CloudWatch & SNS** | 1 Secret + 1 Custom Dashboard + Alarms | ~$0.40/secret + free-tier metrics | ~$1.00 |
| **Total Estimated Cost** | **Full 24/7 Production-Equivalent HA Setup** | — | **~$106.80 / month** *(~$0.15 / hr)* |

> **Cost Optimization Note:** Because the entire stack is codified in `infrastructure/template.yaml`, tearing down the stack between development and evaluation (`aws cloudformation delete-stack`) reduces idle spend to **$0.00**.

---

## Evaluation Rubric Alignment (70 Marks)

| Rubric Criterion | Weight | Project Implementation |
| :--- | :---: | :--- |
| **Infrastructure as Code (IaC)** | 15 | Parameterized `infrastructure/template.yaml` deploying VPC, Subnets, NAT, ALB, ASG, RDS, Secrets Manager, IAM, and CloudWatch. |
| **High Availability & Fault Tolerance** | 15 | Multi-AZ deployment (`ap-south-1a` & `ap-south-1b`), ALB `/health` checks, ASG self-healing, and RDS MySQL Multi-AZ standby failover. |
| **Auto Scaling & Performance Testing** | 15 | Target Tracking Scaling Policy (`50%` CPU, `Min=2, Max=4`) validated via `/load` stress testing (`2 → 4` scale-out). |
| **Security & Least Privilege** | 10 | Private subnets for EC2 & RDS, Security Group chaining, IMDSv2 enforcement, IAM Instance Profile, and AWS Secrets Manager. |
| **CI/CD Automation** | 10 | GitHub Actions workflow running automated `pytest` unit tests, CloudFormation validation, and zero-downtime ASG Instance Refresh. |
| **Observability & Documentation** | 5 | Custom CloudWatch Dashboard, High-CPU SNS Email Alerts, architectural documentation, and monthly cost estimation. |