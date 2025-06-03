import streamlit as st
import pandas as pd
from PIL import Image
import json
import os
from pathlib import Path
from google.cloud import storage
import io
from datetime import datetime, timedelta
from langdetect import detect, DetectorFactory
from langdetect.lang_detect_exception import LangDetectException

# Set page configuration
st.set_page_config(
    page_title="Multimodal Content Labeling",
    page_icon="🏷️",
    layout="wide"
)

# Initialize language detection
@st.cache_resource
def init_language_detector():
    # Set seed for reproducibility
    DetectorFactory.seed = 0
    return True

# Initialize GCS client
@st.cache_resource
def init_gcs_client():
    return storage.Client()

# Function to detect language
def detect_language(text):
    if not text or not text.strip():
        return "No text to analyze"
    try:
        # Convert text to string and ensure it's not empty
        text = str(text).strip()
        if not text:
            return "No text to analyze"
            
        # Get language code
        lang_code = detect(text)
        
        # Map common language codes to full names
        lang_names = {
            'en': 'English',
            'fr': 'French',
            'es': 'Spanish',
            'de': 'German',
            'it': 'Italian',
            'pt': 'Portuguese',
            'nl': 'Dutch',
            'pl': 'Polish',
            'ru': 'Russian',
            'ja': 'Japanese',
            'ko': 'Korean',
            'zh': 'Chinese',
            'ar': 'Arabic',
            'hi': 'Hindi',
            'tr': 'Turkish'
        }
        
        # Get full language name if available
        lang_name = lang_names.get(lang_code, lang_code)
        
        return f"{lang_name} ({lang_code})"
    except LangDetectException as e:
        return f"Error detecting language: {str(e)}"
    except Exception as e:
        return f"Error detecting language: {str(e)}"

# Function to list content paths from GCS
@st.cache_data(ttl=300)  # Cache for 5 minutes
def list_gcs_content_paths(bucket_name, prefix):
    client = init_gcs_client()
    bucket = client.bucket(bucket_name)
    blobs = bucket.list_blobs(prefix=prefix)
    return [blob.name for blob in blobs if blob.name.endswith(".json")]

# Function to load and filter text content from GCS
def load_text_content(bucket_name, blob_path):
    client = init_gcs_client()
    bucket = client.bucket(bucket_name)
    blob = bucket.blob(blob_path)
    content = json.loads(blob.download_as_text())
    
    # Filter content items that have both paragraphs and filepath
    filtered_content = []
    for item in content.get("text_content", []):
        if item.get("type") == "paragraph" and item.get("paragraphs"):
            # Find corresponding image
            for img_item in content.get("text_content", []):
                if (img_item.get("type") == "image" and 
                    img_item.get("image") and 
                    img_item["image"].get("filepath")):
                    text = item["paragraphs"][0] if item["paragraphs"] else ""
                    try:
                        language = detect_language(text)
                    except Exception as e:
                        language = f"Error in language detection: {str(e)}"
                        
                    filtered_content.append({
                        "text": text,
                        "language": language,
                        "image_path": img_item["image"]["filepath"],
                        "url": content.get("url", ""),
                        "artifact_id": content.get("artifact_id", ""),
                        "metadata": content.get("metadata", {})
                    })
                    break
    
    return filtered_content

# Function to load image from GCS
def load_image(bucket_name, blob_path):
    client = init_gcs_client()
    bucket = client.bucket(bucket_name)
    blob = bucket.blob(blob_path)
    image_bytes = blob.download_as_bytes()
    return Image.open(io.BytesIO(image_bytes))

# Initialize language detector
init_language_detector()

# Initialize session state
if 'current_index' not in st.session_state:
    st.session_state.current_index = 0
if 'content_list' not in st.session_state:
    st.session_state.content_list = []

# Sidebar for configuration
with st.sidebar:
    st.title("Configuration")
    
    # GCS Configuration
    bucket_name = st.text_input("GCS Bucket Name", "72025182-c572-6ca6-770e-205857c78546")
    
    # Date selection
    selected_date = st.date_input(
        "Select Date",
        datetime.now() - timedelta(days=1)
    )
    
    # Hour selection
    st.subheader("Hour Selection")
    load_all_hours = st.checkbox("Load all hours", value=True)
    
    if not load_all_hours:
        selected_hour = st.selectbox(
            "Select Hour",
            [f"{i:02d}" for i in range(24)],
            index=7  # Default to 07:00
        )
    
    # Load button
    if st.button("Load Content"):
        date_str = selected_date.strftime("%Y-%m-%d")
        
        try:
            if load_all_hours:
                # Load content for all hours
                prefix = f"artifacts/json/date={date_str}/"
            else:
                # Load content for specific hour
                prefix = f"artifacts/json/date={date_str}/hour={selected_hour}/"
            
            # Get list of paths
            content_paths = list_gcs_content_paths(bucket_name, prefix)
            
            # Create content list from paths
            all_content = []
            for path in content_paths:
                try:
                    content_items = load_text_content(bucket_name, path)
                    all_content.extend(content_items)
                except Exception as e:
                    st.warning(f"Error processing {path}: {str(e)}")
            
            st.session_state.content_list = all_content
            
            if not st.session_state.content_list:
                st.warning(f"No content found for the selected date{' and hour' if not load_all_hours else ''}")
            else:
                st.success(f"Loaded {len(st.session_state.content_list)} items")
                
        except Exception as e:
            st.error(f"Error loading content: {str(e)}")

# Main content area
st.title("Multimodal Content Labeling Interface")

if not st.session_state.content_list:
    st.info("Please configure and load content from the sidebar")
else:
    # Navigation controls
    col1, col2 = st.columns(2)
    with col1:
        if st.button("Previous"):
            st.session_state.current_index = max(0, st.session_state.current_index - 1)
    with col2:
        if st.button("Next"):
            st.session_state.current_index = min(len(st.session_state.content_list) - 1, st.session_state.current_index + 1)
    
    # Progress indicator
    st.progress((st.session_state.current_index + 1) / len(st.session_state.content_list))
    st.write(f"Item {st.session_state.current_index + 1} of {len(st.session_state.content_list)}")
    
    # Display current item
    current_item = st.session_state.content_list[st.session_state.current_index]
    
    # Create two columns for content display
    col1, col2 = st.columns(2)
    
    with col1:
        # Create two sub-columns for content info and language
        info_col, lang_col = st.columns(2)
        
        with info_col:
            st.subheader("Content Information")
            st.write("URL:", current_item["url"])
            st.write("Artifact ID:", current_item["artifact_id"])
            
            # Label selection moved here
            st.subheader("Label Selection")
            label = st.radio(
                "Select label:",
                ["floor", "not aligned", "aligned", "all good"],
                key=f"label_{st.session_state.current_index}"
            )
        
        with lang_col:
            st.subheader("Language Detection")
            st.write(current_item["language"])
        
        st.subheader("Text Content")
        st.text_area("", current_item["text"], height=200, disabled=True)
        
        # Display metadata
        with st.expander("Metadata"):
            st.json(current_item["metadata"])
    
    with col2:
        st.subheader("Image Content")
        try:
            image = load_image(bucket_name, current_item["image_path"])
            st.image(image, use_container_width=True)
        except Exception as e:
            st.error(f"Error loading image: {str(e)}")
    
    # Save button
    if st.button("Save Label"):
        st.session_state.content_list[st.session_state.current_index]["label"] = label
        st.success("Label saved!")

# Footer with instructions
st.markdown("---")
st.markdown("""
### Instructions
1. Configure GCS bucket name and select date in the sidebar
2. Choose whether to load all hours or a specific hour
3. Click 'Load Content' to fetch data
4. Use navigation buttons to move between items
5. Select a label for the current content
6. Click 'Save Label' to store your selection
""") 