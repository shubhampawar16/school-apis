"""Utility functions for interacting with Amazon S3.

This module provides functions to upload files and generate pre-signed URLs
for accessing files stored in an S3 bucket. It reads AWS credentials and
bucket information from environment variables.
"""

import os
import boto3
from botocore.exceptions import NoCredentialsError, ClientError
from dotenv import load_dotenv

load_dotenv()

AWS_ACCESS_KEY_ID = os.getenv("AWS_ACCESS_KEY_ID")
AWS_SECRET_ACCESS_KEY = os.getenv("AWS_SECRET_ACCESS_KEY")
S3_BUCKET_NAME = os.getenv("S3_BUCKET_NAME")

s3_client = boto3.client(
    's3',
    aws_access_key_id=AWS_ACCESS_KEY_ID,
    aws_secret_access_key=AWS_SECRET_ACCESS_KEY
)

def upload_file_to_s3(file, object_name=None):
    """Upload a file to an S3 bucket.

    Parameters:
        file: File-like object to upload.
        object_name: S3 object name. If not specified, the file's name is used.

    Returns:
        str: The S3 object name if upload is successful, else None.
    """
    if object_name is None:
        object_name = file.filename

    try:
        s3_client.upload_fileobj(file, S3_BUCKET_NAME, object_name)
        return object_name
    except (NoCredentialsError, ClientError):
        return None

def get_s3_file_url(object_name):
    """Generate a pre-signed URL to share an S3 object.

    Parameters:
        object_name: S3 object name.

    Returns:
        str: Pre-signed URL as string. If error, returns None.
    """
    try:
        response = s3_client.generate_presigned_url(
            'get_object',
            Params={'Bucket': S3_BUCKET_NAME, 'Key': object_name},
            ExpiresIn=3600  # URL expires in 1 hour
        )
        return response
    except (NoCredentialsError, ClientError):
        return None
