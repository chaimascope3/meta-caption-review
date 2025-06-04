import streamlit as st
import pandas as pd
from PIL import Image
import io
from google.cloud import storage
import os
from langdetect import detect
import json
import re

# Initialize GCS client
@st.cache_resource
def init_gcs_client():
    return storage.Client()

# Function to list CSV files in the bucket
@st.cache_data(ttl=300)  # Cache for 5 minutes
def list_csv_files(bucket_name, prefix="texts_images/classification_results/"):
    client = init_gcs_client()
    bucket = client.bucket(bucket_name)
    blobs = bucket.list_blobs(prefix=prefix)
    return [blob.name for blob in blobs if blob.name.endswith('.csv')]

# Function to read CSV from GCS
def read_csv_from_gcs(bucket_name, file_path):
    client = init_gcs_client()
    bucket = client.bucket(bucket_name)
    blob = bucket.blob(file_path)
    content = blob.download_as_string()
    return pd.read_csv(io.StringIO(content.decode('utf-8')))

# Function to read JSON from GCS
def read_json_from_gcs(bucket_name, json_path):
    try:
        client = init_gcs_client()
        bucket = client.bucket(bucket_name)
        blob = bucket.blob(json_path)
        content = blob.download_as_string()
        return json.loads(content.decode('utf-8'))
    except Exception as e:
        st.error(f"Error loading JSON {json_path}: {str(e)}")
        return None

# Function to extract GCS path from URL
def extract_gcs_path(url):
    match = re.match(r'gs://([^/]+)/(.+)', url)
    if match:
        return match.group(1), match.group(2)
    return None, None

# Function to load image from GCS
def load_image_from_gcs(bucket_name, image_path):
    try:
        client = init_gcs_client()
        bucket = client.bucket(bucket_name)
        blob = bucket.blob(image_path)
        image_bytes = blob.download_as_bytes()
        return Image.open(io.BytesIO(image_bytes))
    except Exception as e:
        st.error(f"Error loading image {image_path}: {str(e)}")
        return None

# Function to detect language
def detect_language(text):
    try:
        return detect(text)
    except:
        return "unknown"

# Initialize session state
if 'current_index' not in st.session_state:
    st.session_state.current_index = 0
if 'selected_file' not in st.session_state:
    st.session_state.selected_file = None

# Set page configuration
st.set_page_config(
    page_title="Multimodal Content Labeling",
    page_icon="🏷️",
    layout="wide"
)

# Title and description
st.title("Multimodal Content Labeling Interface")

# Sidebar for configuration
with st.sidebar:
    st.title("Description")
    st.markdown("""
    This interface allows you to review and correct classification results for multimodal content.
    For each item, you'll see:
    - The image
    - The associated text
    - The current classification
    - The model's reasoning
    - Your correction options
    """)
    
    st.title("Configuration")
    source_bucket = st.text_input("Source GCS Bucket", "classification-research")
    target_bucket = st.text_input("Target GCS Bucket", "72025182-c572-6ca6-770e-205857c78546")

# File selection
csv_files = list_csv_files(source_bucket)
if not csv_files:
    st.error("No CSV files found in the bucket!")
    st.stop()

selected_file = st.selectbox(
    "Select a CSV file to review",
    csv_files,
    index=0 if st.session_state.selected_file is None else csv_files.index(st.session_state.selected_file)
)

if selected_file != st.session_state.selected_file:
    st.session_state.selected_file = selected_file
    st.session_state.current_index = 0

# Load and process data
df = read_csv_from_gcs(source_bucket, selected_file)
st.write(f"Total rows in CSV: {len(df)}")

# Ensure required columns exist
required_columns = ['artifact_id', 'artifact_json_gcs_url']
missing_columns = [col for col in required_columns if col not in df.columns]
if missing_columns:
    st.error(f"Missing required columns in CSV: {', '.join(missing_columns)}")
    st.stop()

# Filter rows where JSON is in target bucket and there are no errors
df = df[
    (df['artifact_json_gcs_url'].str.contains(f'gs://{target_bucket}/')) & 
    (df['error'].isna() | (df['error'] == ''))
]

st.write(f"Rows after filtering for target bucket and no errors: {len(df)}")

# Debug information about the filtering
st.write("Debug Information:")
st.write(f"Rows with JSON in target bucket: {len(df[df['artifact_json_gcs_url'].str.contains(f'gs://{target_bucket}/')])}")
st.write(f"Rows with no errors: {len(df[df['error'].isna() | (df['error'] == '')])}")

if len(df) == 0:
    st.error("No valid items found in the target bucket!")
    st.stop()

# Navigation controls
col1, col2, col3 = st.columns([1, 2, 1])
with col1:
    if st.button("Previous") and st.session_state.current_index > 0:
        st.session_state.current_index -= 1
with col2:
    st.write(f"Item {st.session_state.current_index + 1} of {len(df)}")
with col3:
    if st.button("Next") and st.session_state.current_index < len(df) - 1:
        st.session_state.current_index += 1

# Display current item
current_item = df.iloc[st.session_state.current_index]

# Extract GCS path from JSON URL
json_bucket, json_path = extract_gcs_path(current_item['artifact_json_gcs_url'])
if not json_bucket or not json_path:
    st.error("Invalid JSON GCS URL format")
    st.stop()

# Read and parse JSON file
json_data = read_json_from_gcs(json_bucket, json_path)
if not json_data:
    st.error("Failed to load JSON data")
    st.stop()

# Extract text content and image filepath from JSON
text_content = ""
image_filepath = None
for content in json_data.get('text_content', []):
    if content.get('type') == 'paragraph':
        text_content += ' '.join(content.get('paragraphs', [])) + '\n'
    elif content.get('type') == 'image':
        image_filepath = content.get('image', {}).get('filepath', '')

# Create three columns for image, text content, and model prompt
col1, col2, col3 = st.columns([1, 1, 1])

with col1:
    st.subheader("Image")
    if image_filepath:
        try:
            client = init_gcs_client()
            bucket = client.bucket(target_bucket)
            image_blob = bucket.blob(image_filepath)
            image_data = image_blob.download_as_bytes()
            image = Image.open(io.BytesIO(image_data))
            st.image(image, caption=image_filepath, width=500)
        except Exception as e:
            st.error(f"Error loading image: {str(e)}")
    else:
        st.info("No image available")

with col2:
    st.subheader("Text Content")
    st.write("**Text:**")
    st.write(text_content)
    st.write(f"**Detected Language:** {detect_language(text_content)}")
    
    st.write("**Artifact ID:**")
    st.write(current_item['artifact_id'])
    
    st.write("**Classification Result:**")
    classification_value = current_item.get('classification_result', 'No classification available')
    if classification_value == 0:
        st.write("Not Aligned")
    elif classification_value == 1:
        st.write("Aligned")
    else:
        st.write(classification_value)
    
    st.write("**Reasoning:**")
    reasoning_result = current_item.get('reasoning_result', '{}')
    try:
        reasoning_dict = json.loads(reasoning_result)
        if isinstance(reasoning_dict, dict) and 'text' in reasoning_dict:
            st.write(reasoning_dict['text'])
        else:
            st.write("No reasoning available")
    except json.JSONDecodeError:
        st.write("Error parsing reasoning")

with col3:
    st.subheader("Model Prompt")
    model_prompt = current_item.get('model_prompt', 'No model prompt available')
    st.write(model_prompt)

# Classification correction
st.subheader("Classification Correction")

# Create two columns for the evaluation parts
col1, col2 = st.columns(2)

with col1:
    # Part 1: Classification Checking
    st.write("**Classification Checking**")
    classification_check = st.radio(
        "Select the correct classification:",
        ["Floor", "Not Aligned", "Aligned", "All Good"],
        index=0
    )

with col2:
    # Part 2: Reasoning Quality Evaluation
    st.write("**Reasoning Quality Evaluation**")
    reasoning_quality = st.radio(
        "Evaluate the quality of reasoning:",
        ["Wrong (0)", "Correct (1)"],
        index=0
    )

if st.button("Save Correction"):
    # Here you would implement the logic to save the correction
    st.success("Correction saved!")
    if st.session_state.current_index < len(df) - 1:
        st.session_state.current_index += 1 