import streamlit as st
import pandas as pd
from PIL import Image
import io
from google.cloud import storage
from google.cloud import bigquery
import os
from langdetect import detect
import json
import re
from datetime import datetime, timedelta
from googletrans import Translator

from config import config
from logger import logger

# Initialize translator
@st.cache_resource
def init_translator():
    return Translator()

# Initialize BigQuery client
@st.cache_resource
def init_bigquery_client():
    return bigquery.Client(project='swift-catfish-337215')

# Initialize GCS client
@st.cache_resource
def init_gcs_client():
    return storage.Client(project='scope3-prod')

# Function to query BigQuery with enhanced caching
@st.cache_data(ttl=7200)  # Cache for 2 hours
def query_bigquery_cached(date, limit, classification_values):
    """
    Query BigQuery with enhanced caching
    classification_values can be a list like [0, 1] or a single value like 0
    """
    try:
        client = init_bigquery_client()
        
        if isinstance(classification_values, list):
            # Query for multiple classification values
            classification_conditions = " OR ".join([f"cl.classification_value = {val}" for val in classification_values])
            where_clause = f"({classification_conditions})"
        else:
            # Query for single classification value
            where_clause = f"cl.classification_value = {classification_values}"
        
        query = f"""
        SELECT
        cl.*,c.artifact, meta.text_content
        FROM
         `swift-catfish-337215.postgres_datastream_aee.public_artifact_common_sense_classification` cl
        INNER JOIN
         `swift-catfish-337215.meta_brand_safety.content_output_external` c
        ON
         SPLIT(cl.artifact_id,':')[SAFE_OFFSET(1)] = c.content_id
         inner join `swift-catfish-337215.postgres_datastream_aee.public_artifact_metadata` meta on cl.artifact_id = meta.artifact_id
        WHERE
         c.date = "{date}"
         AND {where_clause}
         order by classified_at desc
         limit {limit * len(classification_values) if isinstance(classification_values, list) else limit}
        """
        
        df = client.query(query).to_dataframe()
        logger.debug({"rows": len(df), "date": date, "classification_values": classification_values, "cache_hit": False}, 'loaded data from BigQuery')
        return df
    except Exception as e:
        logger.error({"error": str(e)}, 'failed to load data from BigQuery')
        raise e

# Function to query BigQuery (legacy function for backward compatibility)
@st.cache_data(ttl=300)  # Cache for 5 minutes
def query_bigquery(date, limit, classification_value):
    return query_bigquery_cached(date, limit, classification_value)

# Function to query BigQuery with batching (legacy)
@st.cache_data(ttl=3600)  # Cache for 1 hour
def query_bigquery_batch(date, limit, classification_values):
    return query_bigquery_cached(date, limit, classification_values)

# Function to list CSV files in the bucket
@st.cache_data(ttl=300)  # Cache for 5 minutes
def list_csv_files(bucket_name, prefix="texts_images/"):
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
    # Get files from research bucket
    research_files = list_csv_files(config.buckets['research'])
    _log.debug(f"Found {len(research_files)} CSV files in {config.buckets['research']}")
    files.extend([(config.buckets['research'], f) for f in research_files])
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

# Function to query BigQuery by Artifact ID
@st.cache_data(ttl=7200)  # Cache for 2 hours
def query_bigquery_by_artifact_id(artifact_id, classification_value=None):
    """
    Query BigQuery for a specific Artifact ID
    """
    try:
        client = init_bigquery_client()
        
        # Build the WHERE clause
        where_conditions = [f'cl.artifact_id = "{artifact_id}"']
        if classification_value is not None:
            where_conditions.append(f'cl.classification_value = {classification_value}')
        
        where_clause = " AND ".join(where_conditions)
        
        query = f"""
        SELECT
        cl.*, c.artifact, meta.text_content
        FROM
         `swift-catfish-337215.postgres_datastream_aee.public_artifact_common_sense_classification` cl
        INNER JOIN
         `swift-catfish-337215.meta_brand_safety.content_output_external` c
        ON
         SPLIT(cl.artifact_id,':')[SAFE_OFFSET(1)] = c.content_id
         inner join `swift-catfish-337215.postgres_datastream_aee.public_artifact_metadata` meta on cl.artifact_id = meta.artifact_id
        WHERE
         {where_clause}
        order by classified_at desc
        limit 1
        """
        
        df = client.query(query).to_dataframe()
        logger.debug({"rows": len(df), "artifact_id": artifact_id, "classification_value": classification_value}, 'loaded data from BigQuery by Artifact ID')
        return df
    except Exception as e:
        logger.error({"error": str(e)}, 'failed to load data from BigQuery by Artifact ID')
        raise e

# Initialize session state
if 'current_index' not in st.session_state:
    st.session_state.current_index = 0
if 'data' not in st.session_state:
    st.session_state.data = None
if 'corrections' not in st.session_state:
    st.session_state.corrections = []

# Set page configuration
st.set_page_config(
    page_title="Below Common Sense Floor Checking Interface",
    page_icon="🏷️",
    layout="wide"
)

# Title and description
st.title("Below Common Sense Floor Checking Interface")

# Filter controls
st.markdown("### Data Filters")
col1, col2, col3, col4 = st.columns(4)

with col1:
    # Date picker
    selected_date = st.date_input(
        "Select Date",
        value=datetime.now().date() - timedelta(days=1),
        max_value=datetime.now().date()
    )

with col2:
    # Limit selector
    limit_options = [1, 10, 25, 50, 100, 200]
    selected_limit = st.selectbox("Number of Records", limit_options, index=1)

with col3:
    # Classification value selector
    classification_options = [0, 1, "Any"]
    selected_classification = st.selectbox("Classification Value", classification_options, index=2)

with col4:
    # Cache management
    if st.button("Clear Cache"):
        st.cache_data.clear()
        st.success("Cache cleared!")

# Search section
st.markdown("### Search Options")
search_col1, search_col2, search_col3 = st.columns([2, 1, 1])

with search_col1:
    artifact_id_input = st.text_input("Artifact ID (optional)", placeholder="e.g., meta:aWdfbWVkaWFfM3B2OjE4Mjc4MTMzMDU1MjYwMjU4")

with search_col2:
    # Auto-adjust limit based on search type
    if artifact_id_input.strip():
        st.info("Limit set to 1 for Artifact ID search")
        effective_limit = 1
    else:
        effective_limit = selected_limit

with search_col3:
    if st.button("Load Data"):
        if artifact_id_input.strip():
            # Search by Artifact ID
            try:
                with st.spinner("Searching by Artifact ID..."):
                    data = query_bigquery_by_artifact_id(artifact_id_input.strip(), selected_classification if selected_classification != "Any" else None)
                    if len(data) > 0:
                        st.session_state.data = data
                        st.session_state.current_index = 0
                        st.success(f"Found {len(data)} record(s) for Artifact ID: {artifact_id_input}")
                    else:
                        st.warning(f"No records found for Artifact ID: {artifact_id_input}")
            except Exception as e:
                st.error(f"Error searching by Artifact ID: {str(e)}")
        else:
            # Search by Date
            try:
                with st.spinner("Loading data from BigQuery..."):
                    if selected_classification == "Any":
                        # Use cached query for both classification values
                        data = query_bigquery_cached(selected_date.strftime('%Y-%m-%d'), effective_limit, [0, 1])
                        # Sort and limit the combined results
                        data = data.sort_values('classified_at', ascending=False).head(effective_limit)
                    else:
                        # Use cached query for single classification value
                        data = query_bigquery_cached(selected_date.strftime('%Y-%m-%d'), effective_limit, selected_classification)
                    
                    st.session_state.data = data
                    st.session_state.current_index = 0
                    st.success(f"Loaded {len(data)} records (cached for 2 hours)")
            except Exception as e:
                st.error(f"Error loading data: {str(e)}")

# Check if data is loaded
if 'data' not in st.session_state or st.session_state.data is None:
    st.info("Please click 'Load Data' to start reviewing content.")
    st.stop()

data = st.session_state.data

# Navigation controls
st.markdown("### Navigation")
col1, col2, col3, col4 = st.columns(4)

with col1:
    if st.button("Previous"):
        if st.session_state.current_index > 0:
            st.session_state.current_index -= 1
        st.rerun()

with col2:
    if st.button("Next"):
        if st.session_state.current_index < len(data) - 1:
            st.session_state.current_index += 1
        st.rerun()

with col3:
    st.write(f"Record {st.session_state.current_index + 1} of {len(data)}")

with col4:
    # Jump to specific record
    if len(data) > 0:
        jump_to = st.number_input("Jump to record", min_value=1, max_value=len(data), value=st.session_state.current_index + 1)
        if jump_to != st.session_state.current_index + 1:
            st.session_state.current_index = jump_to - 1
            st.rerun()
    else:
        st.write("No records to navigate")

# Display the current item
current_item = data.iloc[st.session_state.current_index].to_dict()

# Display metadata
st.markdown('<div class="section">', unsafe_allow_html=True)
st.markdown("### Metadata")
col1, col2 = st.columns(2)
with col1:
    st.write("ID:", current_item.get('id', 'N/A'))
    st.write("Artifact ID:", current_item.get('artifact_id', 'N/A'))
    st.write("Language:", current_item.get('artifact_lang', 'N/A'))
with col2:
    classification_value = current_item.get('classification_value', 'N/A')
    if classification_value == 1:
        st.markdown('Classification Value: <span style="color: red; font-weight: bold; font-size: 18px;">Below Common Sense Floor</span>', unsafe_allow_html=True)
    elif classification_value == 0:
        st.markdown('Classification Value: <span style="color: green; font-weight: bold; font-size: 18px;">Safe</span>', unsafe_allow_html=True)
    else:
        st.markdown(f'Classification Value: <span style="font-weight: bold; font-size: 18px;">{classification_value}</span>', unsafe_allow_html=True)
    st.write("Classified At:", current_item.get('classified_at', 'N/A'))
st.markdown('</div>', unsafe_allow_html=True)

st.markdown("<hr style='margin: 0; padding: 0;'>", unsafe_allow_html=True)

# Main content area with two columns
main_col1, main_col2 = st.columns([1, 1])

with main_col1:
    st.markdown('<div class="section">', unsafe_allow_html=True)
    st.markdown("### Image")
    try:
        # Get image filepath from asset_classifications
        asset_classifications_raw = current_item.get('asset_classifications', '[]')
        if isinstance(asset_classifications_raw, str):
            asset_classifications = json.loads(asset_classifications_raw)
        else:
            asset_classifications = asset_classifications_raw if asset_classifications_raw is not None else []
            
        if asset_classifications:
            for classification in asset_classifications:
                image_path = classification.get('filepath')
                if image_path:
                    # Try different buckets for the image
                    buckets_to_try = [
                        '72025182-c572-6ca6-770e-205857c78546',  # New bucket from user
                        config.buckets['research'],
                        config.buckets['test-artifacts'],
                        'classification-pipeline-test-artifacts',
                        'meta-brand-safety-output'
                    ]
                    
                    image_loaded = False
                    for bucket_name in buckets_to_try:
                        try:
                            image = load_image_from_gcs(bucket_name, image_path)
                            if image:
                                st.image(image)
                                st.info(f"Image loaded from: {bucket_name}")
                                image_loaded = True
                                break
                        except Exception as e:
                            continue
                    
                    if not image_loaded:
                        st.error(f"Could not load image from any bucket. Path: {image_path}")
                        st.write("Tried buckets:", buckets_to_try)
                        # Show the image path for debugging
                        st.write("Image path:", image_path)
                        
                        # Try to find the image in the JSON bucket structure
                        try:
                            # Extract date and hour from the image path if it follows the pattern
                            if 'date=' in image_path and 'hour=' in image_path:
                                # Try to construct the JSON path and load image from there
                                json_bucket = '72025182-c572-6ca6-770e-205857c78546'
                                # Extract the filename from the image path
                                image_filename = image_path.split('/')[-1]
                                # Try to find the image in the artifacts directory
                                json_image_path = f"artifacts/assets/{image_path.split('artifacts/assets/')[-1] if 'artifacts/assets/' in image_path else image_path}"
                                
                                st.write(f"Trying JSON bucket path: {json_image_path}")
                                image = load_image_from_gcs(json_bucket, json_image_path)
                                if image:
                                    st.image(image)
                                    st.info(f"Image loaded from JSON bucket: {json_bucket}")
                                    image_loaded = True
                        except Exception as e:
                            st.write(f"JSON bucket attempt failed: {str(e)}")
    except Exception as e:
        st.error(f"Error loading image: {str(e)}")
        st.write("Raw asset_classifications:", current_item.get('asset_classifications', 'N/A'))
    st.markdown('</div>', unsafe_allow_html=True)

with main_col2:
    st.markdown('<div class="section">', unsafe_allow_html=True)
    st.markdown("### Content")
    try:
        # Display text content
        text_content_raw = current_item.get('text_content', '[]')
        if isinstance(text_content_raw, str):
            text_content = json.loads(text_content_raw)
        else:
            text_content = text_content_raw if text_content_raw is not None else []
            
        for item in text_content:
            if item.get('type') == 'paragraph':
                st.markdown("**Text:**")
                for paragraph in item.get('paragraphs', []):
                    # Display original text
                    st.markdown("**Original:**")
                    st.write(paragraph)
                    
                    # Add translation for non-English content
                    try:
                        detected_lang = detect(paragraph)
                        if detected_lang != 'en' and detected_lang != 'unknown':
                            translator = init_translator()
                            translation = translator.translate(paragraph, dest='en')
                            st.markdown("**🌐 Translation:**")
                            st.info(f"({detected_lang} → en): {translation.text}")
                    except Exception as e:
                        # Translation failed, continue without it
                        pass
                    st.markdown("---")
        
        # Display image caption from asset_classifications
        asset_classifications_raw = current_item.get('asset_classifications', '[]')
        if isinstance(asset_classifications_raw, str):
            asset_classifications = json.loads(asset_classifications_raw)
        else:
            asset_classifications = asset_classifications_raw if asset_classifications_raw is not None else []
            
        if asset_classifications:
            st.markdown("**Image Caption:**")
            for classification in asset_classifications:
                caption = classification.get('caption', 'No caption available')
                # Display original caption
                st.write(caption)
                st.markdown("---")
    except Exception as e:
        st.error(f"Error parsing content: {str(e)}")
        st.write("Raw text_content:", current_item.get('text_content', 'N/A'))
    st.markdown('</div>', unsafe_allow_html=True)

# Add a horizontal line for separation
st.markdown("<hr style='margin: 20px 0;'>", unsafe_allow_html=True)

# Create two columns for correction sections
corr_col1, corr_col2 = st.columns(2)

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
        ["Floor", "Not Floor"],
        index=0
    )
    
    # Add buttons directly below the classification section
    st.markdown("<br>", unsafe_allow_html=True)
    button_col1, button_col2 = st.columns(2)
    
    with button_col1:
        if st.button("Add Correction"):
            try:
                correction = {
                    'artifact_id': current_item.get('artifact_id'),
                    'original_classification': current_item.get('classification_value'),
                    'corrected_classification': 1 if classification_check == "Floor" else 0,
                    'correction_value': classification_check,
                    'data_collection_quality': data_collection_quality,
                    'classification_check': classification_check,
                    'timestamp': datetime.now().isoformat()
                }
                st.session_state.corrections.append(correction)
                st.success("Correction added to collection!")
                if st.session_state.current_index < len(data) - 1:
                    st.session_state.current_index += 1
            except Exception as e:
                st.error(f"Error adding correction: {str(e)}")
    
    with button_col2:
        if st.button("Save Corrections"):
            if st.session_state.corrections:
                try:
                    corrections_df = pd.DataFrame(st.session_state.corrections)
                    st.download_button(
                        label="Download Corrections CSV",
                        data=corrections_df.to_csv(index=False),
                        file_name=f"corrections_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv",
                        mime="text/csv"
                    )
                    st.success(f"Saved {len(st.session_state.corrections)} corrections!")
                except Exception as e:
                    st.error(f"Error saving corrections: {str(e)}")
            else:
                st.warning("No corrections to save")
    
    # Display corrections count
    if st.session_state.corrections:
        st.info(f"Total corrections: {len(st.session_state.corrections)}")
    
    st.markdown('</div>', unsafe_allow_html=True)

# Display corrections count
if st.session_state.corrections:
    st.info(f"Total corrections collected: {len(st.session_state.corrections)}")
