"""Ohio-only coursework stack. Run from infra/ with the mike-atlas profile."""
import json
from pathlib import Path
import pulumi
import pulumi_aws as aws
import pulumi_random as random

cfg = pulumi.Config()
region = aws.get_region().name
account = aws.get_caller_identity().account_id
if region != "us-east-2" or account != "763502980324":
    raise ValueError("Select the WD1450 project and us-east-2 before applying.")
owner, repo = cfg.require("repository").split("/", 1)
subject = f"repo:{owner}@{cfg.require('repositoryOwnerId')}/{repo}@{cfg.require('repositoryId')}:ref:refs/heads/main"
prefix = f"wd1450-week5-{pulumi.get_stack()}"
tags = {"Project": "WD1450", "Week": "5", "Stack": pulumi.get_stack()}
def policy(statements):
    return pulumi.Output.json_dumps({"Version": "2012-10-17", "Statement": statements})
def allow(actions, resources, **conditions):
    return {"Effect":"Allow", "Action":actions, "Resource":resources, **conditions}
def trust(service):
    return json.dumps({"Version":"2012-10-17","Statement":[{
        "Effect":"Allow","Principal":{"Service":service},"Action":"sts:AssumeRole"}]})

vpc = aws.ec2.Vpc("network", cidr_block="10.56.0.0/16", enable_dns_support=True,
                  enable_dns_hostnames=True, tags=tags)
zones = aws.get_availability_zones(state="available").names
internet = aws.ec2.InternetGateway("internet", vpc_id=vpc.id)
edge = aws.ec2.Subnet("app-subnet", vpc_id=vpc.id, cidr_block="10.56.1.0/24",
                      availability_zone=zones[0], map_public_ip_on_launch=True)
routes = aws.ec2.RouteTable("app-routes", vpc_id=vpc.id,
    routes=[{"cidr_block":"0.0.0.0/0","gateway_id":internet.id}])
edge_route = aws.ec2.RouteTableAssociation("app-route", subnet_id=edge.id, route_table_id=routes.id)
private = [aws.ec2.Subnet(f"db-subnet-{i}", vpc_id=vpc.id,
    cidr_block=f"10.56.{10+i}.0/24", availability_zone=z) for i,z in enumerate(zones[:2])]
db_subnets = aws.rds.SubnetGroup("db-subnets", subnet_ids=[s.id for s in private])
cf_prefix = aws.ec2.get_managed_prefix_list(name="com.amazonaws.global.cloudfront.origin-facing")
app_sg = aws.ec2.SecurityGroup("api-sg", vpc_id=vpc.id, description="CloudFront origin requests only",
    ingress=[{"protocol":"tcp","from_port":8080,"to_port":8080,"prefix_list_ids":[cf_prefix.id]}],
    egress=[{"protocol":"tcp","from_port":443,"to_port":443,"cidr_blocks":["0.0.0.0/0"]},
            {"protocol":"tcp","from_port":80,"to_port":80,"cidr_blocks":["0.0.0.0/0"]},
            {"protocol":"tcp","from_port":5432,"to_port":5432,"cidr_blocks":[s.cidr_block for s in private]}])
db_sg = aws.ec2.SecurityGroup("db-sg", vpc_id=vpc.id,
    ingress=[{"protocol":"tcp","from_port":5432,"to_port":5432,"security_groups":[app_sg.id]}])
db = aws.rds.Instance("postgres", engine="postgres", engine_version="16", instance_class="db.t4g.micro",
    allocated_storage=20, storage_type="gp3", storage_encrypted=True, db_name="cloudlab", username="labadmin",
    manage_master_user_password=True, publicly_accessible=False, db_subnet_group_name=db_subnets.name,
    vpc_security_group_ids=[db_sg.id], backup_retention_period=1,
    enabled_cloudwatch_logs_exports=["postgresql"], skip_final_snapshot=True, tags=tags)
password = random.RandomPassword("reader-password", length=40, special=False)
db_pass = aws.ssm.Parameter("reader-secret", name=f"/{prefix}/reader-password", type="SecureString", value=password.result)
origin_token = random.RandomPassword("origin-token", length=48, special=False)
origin_param = aws.ssm.Parameter("origin-param", name=f"/{prefix}/origin-token", type="SecureString", value=origin_token.result)
logs = aws.cloudwatch.LogGroup("logs", name=f"/wd1450/week5/{pulumi.get_stack()}", retention_in_days=14)
host_role = aws.iam.Role("host-role", assume_role_policy=trust("ec2.amazonaws.com"))
host_policy = aws.iam.RolePolicy("host-policy", role=host_role.id, policy=policy([
    allow(["ssm:GetParameter"], [db_pass.arn, origin_param.arn]),
    allow(["ssmmessages:CreateControlChannel","ssmmessages:CreateDataChannel",
           "ssmmessages:OpenControlChannel","ssmmessages:OpenDataChannel","ssm:UpdateInstanceInformation"], "*"),
    allow(["logs:CreateLogStream","logs:PutLogEvents","logs:DescribeLogStreams"],
          [logs.arn,pulumi.Output.concat(logs.arn,":*")]),
    allow("cloudwatch:PutMetricData","*",Condition={"StringEquals":{"cloudwatch:namespace":"WD1450/Host"}})
]))
profile = aws.iam.InstanceProfile("host-profile", role=host_role.name)
key = aws.ec2.KeyPair("deploy-key", public_key=cfg.require("sshPublicKey"))
ami = aws.ec2.get_ami(most_recent=True, owners=["099720109477"], filters=[
    {"name":"name","values":["ubuntu/images/hvm-ssd/ubuntu-focal-20.04-amd64-server-*"]},
    {"name":"architecture","values":["x86_64"]}])
user_data = pulumi.Output.all(db.address, db_pass.name, origin_param.name, logs.name).apply(
    lambda a: Path("bootstrap.sh").read_text().replace("@DB_HOST@",a[0]).replace("@PASS_PARAM@",a[1])
    .replace("@ORIGIN_PARAM@",a[2]).replace("@LOG_GROUP@",a[3]))
host = aws.ec2.Instance("api", ami=ami.id, instance_type="t3.micro", subnet_id=edge.id,
    vpc_security_group_ids=[app_sg.id], iam_instance_profile=profile.name, key_name=key.key_name,
    metadata_options={"http_tokens":"required","http_put_response_hop_limit":1},
    root_block_device={"volume_type":"gp3","volume_size":12,"encrypted":True},
    user_data=user_data, user_data_replace_on_change=True, tags={**tags,"Name":prefix},
    opts=pulumi.ResourceOptions(depends_on=[host_policy,edge_route]))
ip = aws.ec2.Eip("origin-ip", domain="vpc", instance=host.id, opts=pulumi.ResourceOptions(depends_on=[internet]))
origin_dns = ip.public_ip.apply(lambda addr: f"ec2-{addr.replace('.','-')}.us-east-2.compute.amazonaws.com")

site = aws.s3.Bucket("web", tags=tags)
aws.s3.BucketPublicAccessBlock("block-public", bucket=site.id, block_public_acls=True,
    block_public_policy=True, ignore_public_acls=True, restrict_public_buckets=True)
aws.s3.BucketWebsiteConfiguration("website",bucket=site.id,index_document={"suffix":"index.html"})
aws.s3.BucketVersioning("versions",bucket=site.id,versioning_configuration={"status":"Enabled"})
oac = aws.cloudfront.OriginAccessControl("site-access",origin_access_control_origin_type="s3",
    signing_behavior="always",signing_protocol="sigv4")
static = aws.cloudfront.get_cache_policy(name="Managed-CachingOptimized")
dynamic = aws.cloudfront.get_cache_policy(name="Managed-CachingDisabled")
read = ["GET","HEAD"]
cdn = aws.cloudfront.Distribution("cdn", enabled=True, is_ipv6_enabled=True, default_root_object="index.html",
    origins=[{"origin_id":"web","domain_name":site.bucket_regional_domain_name,"origin_access_control_id":oac.id},
      {"origin_id":"api","domain_name":origin_dns,"custom_headers":[{"name":"X-Lab-Origin","value":origin_token.result}],
       "custom_origin_config":{"http_port":8080,"https_port":443,"origin_protocol_policy":"http-only",
                               "origin_ssl_protocols":["TLSv1.2"]}}],
    default_cache_behavior={"target_origin_id":"web","viewer_protocol_policy":"redirect-to-https",
        "allowed_methods":read,"cached_methods":read,"compress":True,"cache_policy_id":static.id},
    ordered_cache_behaviors=[{"path_pattern":"/api/*","target_origin_id":"api","viewer_protocol_policy":"https-only",
        "allowed_methods":["DELETE","GET","HEAD","OPTIONS","PATCH","POST","PUT"],"cached_methods":read,
        "cache_policy_id":dynamic.id,
        "origin_request_policy_id":aws.cloudfront.get_origin_request_policy(name="Managed-AllViewerExceptHostHeader").id}],
    viewer_certificate={"cloudfront_default_certificate":True},price_class="PriceClass_100",
    restrictions={"geo_restriction":{"restriction_type":"none"}},tags=tags)
aws.s3.BucketPolicy("cdn-read",bucket=site.id,policy=policy([{
    "Effect":"Allow","Principal":{"Service":"cloudfront.amazonaws.com"},"Action":"s3:GetObject",
    "Resource":pulumi.Output.concat(site.arn,"/*"),"Condition":{"StringEquals":{"AWS:SourceArn":cdn.arn}}}]))
aws.s3.BucketCorsConfiguration("site-cors",bucket=site.id,cors_rules=[{
    "allowed_methods":["GET","HEAD"],"allowed_origins":[pulumi.Output.concat("https://",cdn.domain_name)],
    "allowed_headers":["Accept"],"max_age_seconds":300}])

topic = aws.sns.Topic("alerts",tags=tags)
inbox = aws.sqs.Queue("alert-inbox", sqs_managed_sse_enabled=True, message_retention_seconds=604800, tags=tags)
delivery = aws.sqs.QueuePolicy("allow-alert-topic", queue_url=inbox.url, policy=policy([{
    "Effect":"Allow","Principal":{"Service":"sns.amazonaws.com"},"Action":"sqs:SendMessage",
    "Resource":inbox.arn,"Condition":{"ArnEquals":{"aws:SourceArn":topic.arn}}}]))
aws.sns.TopicSubscription("retain-alerts", topic=topic.arn, protocol="sqs", endpoint=inbox.arn,
    opts=pulumi.ResourceOptions(depends_on=[delivery]))
pulumi.export("alertInbox", inbox.url)
if cfg.get("alertEmail"):
    aws.sns.TopicSubscription("email",topic=topic.arn,protocol="email",endpoint=cfg.get("alertEmail"))
def alarm(name, namespace, metric, dimensions, threshold, stat="Average", periods=2):
    return aws.cloudwatch.MetricAlarm(name,namespace=namespace,metric_name=metric,dimensions=dimensions,
        statistic=stat,period=300,evaluation_periods=periods,threshold=threshold,
        comparison_operator="GreaterThanOrEqualToThreshold",treat_missing_data="notBreaching",
        alarm_actions=[topic.arn],ok_actions=[topic.arn])
alarm("cpu","AWS/EC2","CPUUtilization",{"InstanceId":host.id},80)
alarm("instance-status","AWS/EC2","StatusCheckFailed",{"InstanceId":host.id},1,"Maximum",1)
alarm("memory","WD1450/Host","mem_used_percent",{"InstanceId":host.id},85)
alarm("disk","WD1450/Host","disk_used_percent",{"InstanceId":host.id},85)
alarm("connections","AWS/RDS","DatabaseConnections",{"DBInstanceIdentifier":db.identifier},20)
alarm("database-cpu","AWS/RDS","CPUUtilization",{"DBInstanceIdentifier":db.identifier},80)
def api_query(id, name):
    return {"id":id,"return_data":False,"metric":{"namespace":"WD1450/Week5","metric_name":name,
        "dimensions":{"Service":"api"},"stat":"Sum","period":300}}
aws.cloudwatch.MetricAlarm("api-error-rate",comparison_operator="GreaterThanOrEqualToThreshold",threshold=5,
    evaluation_periods=1,treat_missing_data="notBreaching",alarm_actions=[topic.arn],ok_actions=[topic.arn],
    metric_queries=[api_query("requests","Requests"),api_query("errors","Errors"),
        {"id":"rate","expression":"IF(requests>0,100*errors/requests,0)","label":"Error percent","return_data":True}])
issuer = "token.actions.githubusercontent.com"
provider = cfg.get("oidcProviderArn")
if not provider:
    provider = aws.iam.OpenIdConnectProvider("github-oidc",url=f"https://{issuer}",client_id_lists=["sts.amazonaws.com"]).arn
deploy = aws.iam.Role("actions", assume_role_policy=policy([{"Effect":"Allow","Principal":{"Federated":provider},
    "Action":"sts:AssumeRoleWithWebIdentity","Condition":{"StringEquals":{
    f"{issuer}:aud":"sts.amazonaws.com",f"{issuer}:sub":subject}}}]))
aws.iam.RolePolicy("actions-policy",role=deploy.id,policy=policy([
    allow("s3:ListBucket",site.arn),allow(["s3:GetObject","s3:PutObject","s3:DeleteObject"],pulumi.Output.concat(site.arn,"/*")),
    allow(["cloudfront:CreateInvalidation","cloudfront:GetInvalidation"],cdn.arn),
    allow("ec2-instance-connect:SendSSHPublicKey",host.arn,Condition={"StringEquals":{"ec2:osuser":"ubuntu"}}),
    allow("ssm:StartSession",[host.arn,"arn:aws:ssm:us-east-2::document/AWS-StartSSHSession"]),
    allow(["ssm:TerminateSession","ssm:ResumeSession"],f"arn:aws:ssm:us-east-2:{account}:session/${{aws:userid}}-*"),
    allow("sns:Publish",topic.arn)
]))
for name,value in {"site":pulumi.Output.concat("https://",cdn.domain_name),"bucket":site.id,
    "distribution":cdn.id,"instance":host.id,"role":deploy.arn,"alerts":topic.arn,"logGroup":logs.name,
    "databaseHost":db.address,"readerParameter":db_pass.name,
    "adminSecret":db.master_user_secrets.apply(lambda s:s[0].secret_arn)}.items():
    pulumi.export(name,value)
