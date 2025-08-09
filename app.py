"""
AWS Automation & Monitoring - Menu Based Project
Author: Chetan's AWS Automation
"""

import os
import time
import boto3
import logging

# ---------------- Logger Setup ---------------- #
LOGS_DIR = os.path.join(os.path.dirname(__file__), "logs")
os.makedirs(LOGS_DIR, exist_ok=True)

def get_logger(name):
    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO)
    if not logger.handlers:
        fh = logging.FileHandler(os.path.join(LOGS_DIR, f"{name}.log"))
        ch = logging.StreamHandler()
        formatter = logging.Formatter("%(asctime)s - %(name)s - %(levelname)s - %(message)s")
        fh.setFormatter(formatter)
        ch.setFormatter(formatter)
        logger.addHandler(fh)
        logger.addHandler(ch)
    return logger

logger = get_logger("aws_menu")

# ---------------- Hardcoded Credentials ---------------- #
AWS_ACCESS_KEY_ID = ""
AWS_SECRET_ACCESS_KEY = ""
AWS_REGION = "us-east-1"
KEY_PAIR_NAME = "Lw_AWS_Practice"  # Hardcoded EC2 key pair name

# Global vars for created resource IDs (managed in memory)
INSTANCE_ID = ""
BUCKET_NAME = ""

def get_boto3_client(service):
    return boto3.client(
        service,
        region_name=AWS_REGION,
        aws_access_key_id=AWS_ACCESS_KEY_ID,
        aws_secret_access_key=AWS_SECRET_ACCESS_KEY
    )

# ---------------- Create Resources ---------------- #
def create_s3_bucket(bucket_name):
    s3 = get_boto3_client('s3')
    try:
        if AWS_REGION == 'us-east-1':
            # us-east-1 does not require LocationConstraint param
            s3.create_bucket(Bucket=bucket_name)
        else:
            s3.create_bucket(
                Bucket=bucket_name,
                CreateBucketConfiguration={'LocationConstraint': AWS_REGION}
            )
        logger.info(f"S3 bucket '{bucket_name}' created successfully.")
    except Exception as e:
        logger.error(f"Error creating S3 bucket: {e}")

def create_ec2_instance(image_id="ami-0c94855ba95c71c99", instance_type="t2.micro", key_name=None):
    ec2 = get_boto3_client('ec2')
    try:
        params = {
            "ImageId": image_id,
            "InstanceType": instance_type,
            "MinCount": 1,
            "MaxCount": 1
        }
        if key_name:
            params["KeyName"] = key_name

        instances = ec2.run_instances(**params)
        instance_id = instances['Instances'][0]['InstanceId']
        logger.info(f"EC2 instance created with ID: {instance_id}")
        return instance_id
    except Exception as e:
        logger.error(f"Error creating EC2 instance: {e}")
        return None


# ---------------- Monitor Resources ---------------- #
def monitor_ec2(instance_id, duration_minutes=5, interval_seconds=60):
    cloudwatch = get_boto3_client('cloudwatch')
    logger.info(f"Monitoring EC2 {instance_id} CPU for {duration_minutes} minutes...")
    start_time = time.time()
    while time.time() - start_time < duration_minutes * 60:
        metrics = cloudwatch.get_metric_statistics(
            Namespace='AWS/EC2',
            MetricName='CPUUtilization',
            Dimensions=[{'Name': 'InstanceId', 'Value': instance_id}],
            StartTime=time.time() - 300,
            EndTime=time.time(),
            Period=60,
            Statistics=['Average']
        )
        datapoints = metrics.get('Datapoints', [])
        if datapoints:
            avg_cpu = datapoints[-1]['Average']
            logger.info(f"Instance {instance_id} CPU Avg: {avg_cpu:.2f}%")
        else:
            logger.warning(f"No CPU data for instance {instance_id} yet.")
        time.sleep(interval_seconds)

def monitor_s3(bucket_name):
    cloudwatch = get_boto3_client('cloudwatch')
    metrics = cloudwatch.get_metric_statistics(
        Namespace='AWS/S3',
        MetricName='BucketSizeBytes',
        Dimensions=[
            {'Name': 'BucketName', 'Value': bucket_name},
            {'Name': 'StorageType', 'Value': 'StandardStorage'}
        ],
        StartTime=time.time() - 86400,
        EndTime=time.time(),
        Period=86400,
        Statistics=['Average']
    )
    datapoints = metrics.get('Datapoints', [])
    if datapoints:
        avg_size = datapoints[-1]['Average']
        logger.info(f"Bucket {bucket_name} average size: {avg_size:.2f} bytes")
    else:
        logger.warning(f"No size data for bucket {bucket_name} yet.")

# ---------------- Auto Manage Instance ---------------- #
def get_cpu_utilization(instance_id):
    cloudwatch = get_boto3_client('cloudwatch')
    metrics = cloudwatch.get_metric_statistics(
        Namespace='AWS/EC2',
        MetricName='CPUUtilization',
        Dimensions=[{'Name': 'InstanceId', 'Value': instance_id}],
        StartTime=time.time() - 300,
        EndTime=time.time(),
        Period=60,
        Statistics=['Average']
    )
    datapoints = metrics.get('Datapoints', [])
    return datapoints[-1]['Average'] if datapoints else None

def stop_instance(instance_id):
    ec2 = get_boto3_client('ec2')
    logger.warning(f"Stopping instance {instance_id}...")
    ec2.stop_instances(InstanceIds=[instance_id])

def start_instance(instance_id):
    ec2 = get_boto3_client('ec2')
    logger.info(f"Starting instance {instance_id}...")
    ec2.start_instances(InstanceIds=[instance_id])

def auto_manage_instance(instance_id, low_threshold=10.0, high_threshold=70.0, check_interval=60):
    logger.info(f"Starting auto management for {instance_id}...")
    while True:
        cpu = get_cpu_utilization(instance_id)
        if cpu is not None:
            logger.info(f"Instance {instance_id} CPU usage: {cpu:.2f}%")
            if cpu < low_threshold:
                stop_instance(instance_id)
            elif cpu > high_threshold:
                start_instance(instance_id)
        else:
            logger.warning(f"No CPU data available for {instance_id}")
        time.sleep(check_interval)

# ---------------- Destroy Resources ---------------- #
def destroy_resources(instance_id, bucket_name):
    ec2 = get_boto3_client('ec2')
    s3 = get_boto3_client('s3')
    try:
        ec2.terminate_instances(InstanceIds=[instance_id])
        logger.info(f"EC2 instance {instance_id} terminated.")
    except Exception as e:
        logger.error(f"Error terminating EC2: {e}")

    try:
        objects = s3.list_objects_v2(Bucket=bucket_name).get('Contents', [])
        for obj in objects:
            s3.delete_object(Bucket=bucket_name, Key=obj['Key'])
        s3.delete_bucket(Bucket=bucket_name)
        logger.info(f"S3 bucket {bucket_name} deleted.")
    except Exception as e:
        logger.error(f"Error deleting S3 bucket: {e}")

# ---------------- Menu ---------------- #
def menu():
    global INSTANCE_ID, BUCKET_NAME
    while True:
        print("\n=== AWS Automation Menu ===")
        print("1. Create Resources (S3 + EC2)")
        print("2. Monitor Resources")
        print("3. Auto Manage EC2")
        print("4. Destroy Resources")
        print("5. Exit")
        choice = input("Enter choice: ")

        if choice == '1':
            BUCKET_NAME = input("Enter S3 bucket name (must be globally unique): ").strip()
            create_s3_bucket(BUCKET_NAME)
            INSTANCE_ID = create_ec2_instance(key_name=KEY_PAIR_NAME)

        elif choice == '2':
            if not INSTANCE_ID or not BUCKET_NAME:
                print("Please create resources first.")
                continue
            monitor_ec2(INSTANCE_ID, duration_minutes=1)
            monitor_s3(BUCKET_NAME)

        elif choice == '3':
            if not INSTANCE_ID:
                print("Please create an EC2 instance first.")
                continue
            auto_manage_instance(INSTANCE_ID)

        elif choice == '4':
            if not INSTANCE_ID or not BUCKET_NAME:
                print("No resources to destroy.")
                continue
            destroy_resources(INSTANCE_ID, BUCKET_NAME)
            INSTANCE_ID = ""
            BUCKET_NAME = ""

        elif choice == '5':
            print("Exiting...")
            break
        else:
            print("Invalid choice!")

if __name__ == "__main__":
    menu()
