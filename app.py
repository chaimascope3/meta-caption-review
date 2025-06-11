import streamlit as st
import pandas as pd
from PIL import Image
import io
from google.cloud import storage
import os
from langdetect import detect
import json
import re

from config import config
from logger import logger

# Initialize GCS client
@st.cache_resource
def init_gcs_client():
    return storage.Client(project='scope3-prod')

# Function to list CSV files in the bucket
@st.cache_data(ttl=300)  # Cache for 5 minutes
def list_csv_files(bucket_name, prefix="texts_images/classification_results/"):
    try:
        client = init_gcs_client()
        bucket = client.bucket(bucket_name)
        blobs = bucket.list_blobs(prefix=prefix)
        csv_files = [blob.name for blob in blobs if blob.name.endswith('.csv')]
        logger.debug({"csvs": csv_files}, 'loaded csv files')
        return csv_files
    except Exception as e:
        logger.error({"error": str(e)}, 'failed to load csv files')
        raise e

# Function to get all CSV files from both buckets
@st.cache_data(ttl=300)  # Cache for 5 minutes
def get_all_csv_files():
    _log = logger.child("get_all_csv_files")
    files = []
    # Get files from classification-research-9e29d532 bucket
    research_files = list_csv_files("classification-research-9e29d532")
    _log.debug(f"Found {len(research_files)} CSV files in classification-research-9e29d532")
    files.extend([("classification-research-9e29d532", f) for f in research_files])
    return files

# Function to read CSV from GCS
def read_csv_from_gcs(bucket_name, file_path):
    client = init_gcs_client()
    bucket = client.bucket(bucket_name)
    blob = bucket.blob(file_path)
    content = blob.download_as_string()
    return pd.read_csv(io.StringIO(content.decode('utf-8')))

# Function to extract GCS path from URL
def extract_gcs_path(url):
    try:
        match = re.match(r'gs://([^/]+)/(.+)', url)
        if match:
            bucket_name = match.group(1)
            path = match.group(2)
            return bucket_name, path
        st.error(f"Invalid GCS URL format: {url}")
        return None, None
    except Exception as e:
        st.error(f"Error extracting GCS path from URL {url}: {str(e)}")
        return None, None

# Function to get source bucket for images
def get_source_bucket(json_bucket, image_identifier):
    try:
        # Extract the bucket from the image identifier if it's a full GCS path
        if image_identifier.startswith('gs://'):
            match = re.match(r'gs://([^/]+)/(.+)', image_identifier)
            if match:
                return match.group(1)
        
        # If no bucket in identifier, use the same bucket as the JSON
        return json_bucket
    except Exception as e:
        st.error(f"Error determining source bucket: {str(e)}")
        return json_bucket

# Function to get image path based on bucket structure
def get_image_path(bucket_name, json_path, image_identifier):
    try:
        # If the image identifier is a full GCS path, extract just the path part
        if image_identifier.startswith('gs://'):
            match = re.match(r'gs://[^/]+/(.+)', image_identifier)
            if match:
                return match.group(1)
        
        # If the image identifier already has the full path, use it as is
        if image_identifier.startswith('artifacts/assets/'):
            return image_identifier
            
        # Otherwise, construct the path
        return f"artifacts/assets/{image_identifier}"
    except Exception as e:
        st.error(f"Error constructing image path: {str(e)}")
        return None

# Function to read JSON from GCS
def read_json_from_gcs(bucket_name, json_path):
    try:
        client = init_gcs_client()
        bucket = client.bucket(bucket_name)
        blob = bucket.blob(json_path)

        # Check if blob exists
        if not blob.exists():
            st.error(f"JSON file not found: gs://{bucket_name}/{json_path}")
            return None

        content = blob.download_as_string()
        json_data = json.loads(content.decode('utf-8'))
        return json_data
    except Exception as e:
        st.error(f"Error loading JSON gs://{bucket_name}/{json_path}: {str(e)}")
        return None

# Function to load image from GCS
def load_image_from_gcs(bucket_name, image_path):
    try:
        client = init_gcs_client()
        bucket = client.bucket(bucket_name)
        blob = bucket.blob(image_path)

        # Check if blob exists
        if not blob.exists():
            st.error(f"Image file not found: gs://{bucket_name}/{image_path}")
            return None

        image_bytes = blob.download_as_bytes()
        image = Image.open(io.BytesIO(image_bytes))
        return image
    except Exception as e:
        st.error(f"Error loading image gs://{bucket_name}/{image_path}: {str(e)}")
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
if 'selected_bucket' not in st.session_state:
    st.session_state.selected_bucket = None
if 'corrections' not in st.session_state:
    st.session_state.corrections = []

# Set page configuration
st.set_page_config(
    page_title="Multimodal Content Labeling",
    page_icon="🏷️",
    layout="wide"
)

# Title and description
st.title("Multimodal Content Labeling Interface")

# File upload section
st.markdown("### Upload a new CSV file")
uploaded_file = st.file_uploader("Choose a CSV file", type="csv")

if uploaded_file is not None:
    try:
        # Read the uploaded file
        df = pd.read_csv(uploaded_file)
        
        # Save to GCS
        client = init_gcs_client()
        bucket = client.bucket("classification-research-9e29d532")
        
        # Create the target path
        target_path = f"texts_images/classification_results/{uploaded_file.name}"
        
        # Upload the file
        blob = bucket.blob(target_path)
        blob.upload_from_string(uploaded_file.getvalue().decode('utf-8'), content_type='text/csv')
        
        st.success(f"File successfully uploaded to gs://classification-research-9e29d532/{target_path}")
        
        # Refresh the file list
        st.cache_data.clear()
        csv_files = get_all_csv_files()
    except Exception as e:
        st.error(f"Error uploading file: {str(e)}")
        st.error("Please ensure you have the necessary permissions to write to the classification-research-9e29d532 bucket.")

st.markdown("### Or select an existing file")
# File selection
csv_files = get_all_csv_files()
if not csv_files:
    st.error("No CSV files found in the bucket!")
    st.stop()

# Create a list of display names for the selectbox
file_display_names = [f"{bucket}/{file}" for bucket, file in csv_files]

# Handle the transition from old to new file format
if st.session_state.selected_file is not None:
    # Try to find the file in the new format
    try:
        # Try to find it in the classification-research-9e29d532 bucket
        if f"classification-research-9e29d532/{st.session_state.selected_file}" in file_display_names:
            selected_file_display = f"classification-research-9e29d532/{st.session_state.selected_file}"
        else:
            # If not found, reset to first file
            selected_file_display = file_display_names[0]
            st.session_state.selected_file = None
            st.session_state.selected_bucket = None
    except:
        selected_file_display = file_display_names[0]
        st.session_state.selected_file = None
        st.session_state.selected_bucket = None
else:
    selected_file_display = file_display_names[0]

selected_file_display = st.selectbox(
    "Select a CSV file to review",
    file_display_names,
    index=file_display_names.index(selected_file_display)
)

# Extract bucket and file from selection
selected_bucket, selected_file = next((bucket, file) for bucket, file in csv_files if f"{bucket}/{file}" == selected_file_display)

if selected_file != st.session_state.selected_file or selected_bucket != st.session_state.selected_bucket:
    st.session_state.selected_file = selected_file
    st.session_state.selected_bucket = selected_bucket
    st.session_state.current_index = 0

# Load and process data
df = read_csv_from_gcs(selected_bucket, selected_file)
st.write(f"Total rows in CSV: {len(df)}")

# Ensure required columns exist
required_columns = ['artifact_id', 'artifact_json_gcs_url']
missing_columns = [col for col in required_columns if col not in df.columns]
if missing_columns:
    st.error(f"Missing required columns in CSV: {', '.join(missing_columns)}")
    st.stop()

# Filter rows where there are no errors
if 'error' in df.columns:
    df = df[df['error'].isna() | (df['error'] == '')]
    st.write(f"Rows after filtering for no classification errors: {len(df)}")
else:
    st.write(f"Total rows: {len(df)}")

if len(df) == 0:
    st.error("No valid items found!")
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
image_bucket = None

for content in json_data.get('text_content', []):
    if content.get('type') == 'paragraph':
        text_content += ' '.join(content.get('paragraphs', [])) + '\n'
    elif content.get('type') == 'image':
        image_identifier = content.get('image', {}).get('filepath', '')
        if image_identifier:
            # Get the source bucket for the image
            image_bucket = get_source_bucket(json_bucket, image_identifier)
            image_filepath = get_image_path(image_bucket, json_path, image_identifier)
            if not image_filepath:
                st.error(f"Failed to construct image path for identifier: {image_identifier}")

# Function to save corrections to CSV
def save_corrections_to_csv(source_bucket, source_file, corrections_df):
    try:
        client = init_gcs_client()

        # Create the target filename with HR suffix
        file_name = os.path.basename(source_file)
        name_without_ext = os.path.splitext(file_name)[0]
        target_file = f"{name_without_ext}_HR.csv"
        
        # Get the target bucket for corrections
        target_bucket = client.bucket("classification-checking-994156ae")
        
        # Create a temporary file to store the updated CSV
        temp_file = io.StringIO()
        corrections_df.to_csv(temp_file, index=False)

        # Upload the updated CSV to the target bucket
        blob = target_bucket.blob(target_file)
        blob.upload_from_string(temp_file.getvalue(), content_type='text/csv')
        
        st.success(f"Corrections saved to gs://classification-checking-994156ae/{target_file}")
        return True
    except Exception as e:
        st.error(f"Error saving corrections: {str(e)}")
        return False

# Create four columns for image, text content, model prompt, and classification
st.markdown("""
<style>
div[data-testid="stVerticalBlock"] {
    gap: 0;
}
div[data-testid="stVerticalBlock"] > div {
    padding: 0 !important;
    margin: 0 !important;
}
div[data-testid="stVerticalBlock"] > div > div {
    padding: 0 !important;
    margin: 0 !important;
}
div[data-testid="stVerticalBlock"] > div > div > div {
    padding: 0 !important;
    margin: 0 !important;
}
div[data-testid="stVerticalBlock"] > div > div > div > div {
    padding: 0 !important;
    margin: 0 !important;
}
.section {
    border: 2px solid #e0e0e0;
    border-radius: 5px;
    padding: 10px;
    margin-bottom: 20px;
    height: 100%;
}
.aligned {
    color: #28a745;
    font-weight: bold;
}
.not-aligned {
    color: #dc3545;
    font-weight: bold;
}
</style>
""", unsafe_allow_html=True)

st.write("**Artifact ID:**")
st.write(f"`{current_item['artifact_id']}`")

# Content URL section
st.write("**Content URL:**")
if 'artifact' in current_item and current_item['artifact'] and not pd.isna(current_item['artifact']):
    st.markdown(f"[{current_item['artifact']}]({current_item['artifact']})")
else:
    st.write("No URL")

# Model Prompt section
st.markdown('<div class="section">', unsafe_allow_html=True)
st.markdown("### Model Prompt")
model_prompt = current_item.get('model_prompt', 'No model prompt available')
st.write(model_prompt)
st.markdown('</div>', unsafe_allow_html=True)

st.markdown("<hr style='margin: 0; padding: 0;'>", unsafe_allow_html=True)

# Main content area with three columns
main_col1, main_col2, main_col3 = st.columns([1, 1, 1])

with main_col1:
    container = st.container()
    with container:
        st.markdown('<div class="section">', unsafe_allow_html=True)
        st.markdown("### Image")
        if image_filepath and image_bucket:
            try:
                image = load_image_from_gcs(image_bucket, image_filepath)
                if image:
                    st.image(image, caption=f"gs://{image_bucket}/{image_filepath}", width=400)
                else:
                    st.error(f"Failed to load image: gs://{image_bucket}/{image_filepath}")
            except Exception as e:
                st.error(f"Error loading image: {str(e)}")
        else:
            st.info("No image available")
        st.markdown('</div>', unsafe_allow_html=True)

with main_col2:
    container = st.container()
    with container:
        st.markdown('<div class="section">', unsafe_allow_html=True)
        st.markdown("### Text Content")
        st.write("**Text:**")
        st.write(text_content)
        st.write(f"**Detected Language:** {detect_language(text_content)}")
        st.markdown('</div>', unsafe_allow_html=True)

with main_col3:
    container = st.container()
    with container:
        st.markdown('<div class="section">', unsafe_allow_html=True)
        st.markdown("### Classification")
        st.write("**Classification Result:**")
        
        # Try to get classification from either column
        classification_value = None
        if 'classification_result' in current_item and not pd.isna(current_item['classification_result']):
            classification_value = current_item['classification_result']
        elif 'correct_classification' in current_item and not pd.isna(current_item['correct_classification']):
            classification_value = current_item['correct_classification']
        
        if classification_value is not None:
            if classification_value == 100:
                st.markdown('<span class="aligned">Aligned</span>', unsafe_allow_html=True)
            else:
                st.markdown('<span class="not-aligned">Not Aligned</span>', unsafe_allow_html=True)
        else:
            st.write("No classification available")
        
        st.write("**Reasoning:**")
        # Try to get reasoning from either column
        reasoning_result = None
        if 'reasoning_result' in current_item and not pd.isna(current_item['reasoning_result']):
            reasoning_result = current_item['reasoning_result']
        elif 'correct_reasoning' in current_item and not pd.isna(current_item['correct_reasoning']):
            reasoning_result = current_item['correct_reasoning']
        
        if reasoning_result:
            try:
                reasoning_dict = json.loads(reasoning_result)
                if isinstance(reasoning_dict, dict) and 'text' in reasoning_dict:
                    st.write(reasoning_dict['text'])
                else:
                    st.write("No reasoning available")
            except json.JSONDecodeError:
                st.write("Error parsing reasoning")
        else:
            st.write("No reasoning available")
        st.markdown('</div>', unsafe_allow_html=True)

# Add a horizontal line for separation
st.markdown("<hr style='margin: 20px 0;'>", unsafe_allow_html=True)

# Create three equal columns for correction sections
corr_col1, corr_col2, corr_col3 = st.columns(3)

with corr_col1:
    st.markdown('<div class="section">', unsafe_allow_html=True)
    st.markdown("### Data Collection")
    st.write("**Data Collection Quality**")
    data_collection_quality = st.radio(
        "Evaluate the quality of data collection:",
        ["Bad (0)", "Good (1)"],
        index=0
    )
    st.markdown('</div>', unsafe_allow_html=True)

with corr_col2:
    st.markdown('<div class="section">', unsafe_allow_html=True)
    st.markdown("### Classification Correction")
    st.write("**Classification Checking**")
    classification_check = st.radio(
        "Select the correct classification:",
        ["Floor", "Not Aligned", "Aligned", "All Good"],
        index=0
    )
    st.markdown('</div>', unsafe_allow_html=True)

with corr_col3:
    st.markdown('<div class="section">', unsafe_allow_html=True)
    st.write("**Reasoning Quality Evaluation**")
    reasoning_quality = st.radio(
        "Evaluate the quality of reasoning:",
        ["Wrong (0)", "Correct (1)"],
        index=0
    )

    # Add space above buttons
    st.markdown("<br><br>", unsafe_allow_html=True)

    # Buttons in the same container
    if st.button("Save Current Correction"):
        try:
            # Create a copy of the current row
            correction_row = current_item.copy()

            # Add new columns
            correction_row['classification_checking'] = classification_check
            correction_row['reasoning_quality'] = reasoning_quality
            correction_row['data_collection_quality'] = data_collection_quality
            correction_row['classification_type'] = 'HR'

            # Add to corrections list
            st.session_state.corrections.append(correction_row)

            st.success("Correction added to collection!")
            if st.session_state.current_index < len(df) - 1:
                st.session_state.current_index += 1
        except Exception as e:
            st.error(f"Error saving correction: {str(e)}")

    if st.button("Save All Corrections"):
        if not st.session_state.corrections:
            st.warning("No corrections to save!")
        else:
            try:
                # Create DataFrame from all corrections
                corrections_df = pd.DataFrame(st.session_state.corrections)

                # Save to classification-checking bucket
                if save_corrections_to_csv(selected_bucket, selected_file, corrections_df):
                    st.success(f"Saved {len(st.session_state.corrections)} corrections successfully!")
                    # Clear corrections after successful save
                    st.session_state.corrections = []
                else:
                    st.error("Failed to save corrections. Please try again.")
            except Exception as e:
                st.error(f"Error saving corrections: {str(e)}")

    # Show number of collected corrections
    if st.session_state.corrections:
        st.info(f"Collected {len(st.session_state.corrections)} corrections so far")
    st.markdown('</div>', unsafe_allow_html=True)
