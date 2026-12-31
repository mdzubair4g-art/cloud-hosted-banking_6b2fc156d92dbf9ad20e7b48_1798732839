# Milestone 4 implementation artifact

This CloudFormation JSON template creates an EC2 instance role, instance profile, a least-privilege inline DynamoDB/SNS policy, an Amazon Linux 2023 EC2 instance, and an HTTP security group. It requires the actual VPC, subnet, table ARNs, and SNS topic ARN as parameters from the assigned environment.

Before deployment:
- Confirm the Milestone 2 AWS lab is active and the Milestone 3 tables/topic exist.
- Confirm the lab identity is allowed to create IAM roles/profiles, security groups, and EC2 instances.
- Use the assigned region and only the project account.
- Review quota/cost impact and obtain mentor authorization for resource creation.
- Keep public SSH closed. Use Systems Manager Session Manager through the attached managed policy.

This file is infrastructure-as-code. It is not evidence that a CloudFormation stack or EC2 instance has already been created.
