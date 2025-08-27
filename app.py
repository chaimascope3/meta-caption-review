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
import torch
from transformers import BlipProcessor, BlipForConditionalGeneration
import requests

from logger import logger

# Function to try loading image and display with existing caption only
def try_load_image_with_caption(image_path, crawler_bucket, crawler_asset_filepaths, existing_caption=None):
    """Try to load an image and display with existing caption only"""
    try:
        # First try to load the image
        image = None
        bucket_used = None
        path_used = None
        
        # Build list of buckets to try
        buckets_to_try = []
        if crawler_bucket and isinstance(crawler_bucket, str) and crawler_bucket.strip():
            buckets_to_try.append(crawler_bucket.strip())
        
        # Add default buckets
        buckets_to_try.extend([
            '72025182-c572-6ca6-770e-205857c78546',
            'scope3-prod'
        ])
        
        # Remove duplicates while preserving order
        buckets_to_try = list(dict.fromkeys(buckets_to_try))
        
        # Try different path variations
        path_variations = [image_path]
        if not image_path.startswith('artifacts/assets/'):
            path_variations.append(f"artifacts/assets/{image_path}")
        
        # Try enhanced path from crawler filepaths
        enhanced_path = get_image_path(None, None, image_path, crawler_asset_filepaths)
        if enhanced_path and enhanced_path not in path_variations:
            path_variations.append(enhanced_path)
        
        # Try to load image from different sources
        for bucket_name in buckets_to_try:
            for path_var in path_variations:
                try:
                    image = load_image_from_gcs(bucket_name, path_var, crawler_bucket)
                    if image is not None:
                        bucket_used = bucket_name
                        path_used = path_var
                        break
                except Exception:
                    continue
            if image is not None:
                break
        
        if image is not None:
            # Display the image
            st.image(image)
            
            # Display caption information
            if existing_caption and existing_caption != "No caption available":
                st.markdown("### Caption")
                st.write(f"**Caption:** {existing_caption}")
            else:
                st.markdown("### Caption")
                st.info("No caption available for this frame")
            
            return True
        else:
            st.error("Failed to load image from any source")
            return False
        
    except Exception as e:
        st.error(f"Error trying to load image: {str(e)}")
        return False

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

# Helper function to check if a path is likely an image file
def is_image_file(filepath):
    """Check if a filepath appears to be an image file"""
    if not isinstance(filepath, str):
        return False
    return any(ext in filepath.lower() for ext in ['.jpg', '.jpeg', '.png', '.webp', '.gif', '.bmp', '.tiff'])

# Helper function to parse filepath data
def parse_filepath_data(filepath_data):
    """Parse various formats of filepath data"""
    try:
        if isinstance(filepath_data, str):
            try:
                # Try JSON parsing first
                return json.loads(filepath_data)
            except:
                # If not JSON, treat as single path
                return [filepath_data]
        elif isinstance(filepath_data, list):
            return filepath_data
        elif hasattr(filepath_data, '__iter__') and not isinstance(filepath_data, str):
            try:
                return filepath_data.tolist() if hasattr(filepath_data, 'tolist') else list(filepath_data)
            except:
                return []
        else:
            return []
    except:
        return []

# Helper function to extract images from content data
def extract_images_from_content(content_data):
    """Extract potential image references from content data"""
    image_refs = []
    
    def search_dict_for_images(data, path=""):
        if isinstance(data, dict):
            for key, value in data.items():
                current_path = f"{path}.{key}" if path else key
                if isinstance(value, str) and is_image_file(value):
                    image_refs.append(value)
                elif key.lower() in ['filepath', 'path', 'image_path', 'url', 'image_url'] and isinstance(value, str):
                    image_refs.append(value)
                elif isinstance(value, (dict, list)):
                    search_dict_for_images(value, current_path)
        elif isinstance(data, list):
            for i, item in enumerate(data):
                search_dict_for_images(item, f"{path}[{i}]")
    
    try:
        search_dict_for_images(content_data)
        return list(set(image_refs))  # Remove duplicates
    except:
        return []

# Helper function to try extracting images from any data structure
def try_extract_images_from_data(data, crawler_bucket, data_source_name):
    """Try to extract and load images from any data structure"""
    st.write(f"**Searching for images in {data_source_name}:**")
    
    image_refs = extract_images_from_content(data)
    if image_refs:
        st.write(f"Found {len(image_refs)} potential image references:")
        for img_ref in image_refs:
            st.write(f"- {img_ref}")
            load_success = try_load_image_with_caption(img_ref, crawler_bucket, None, "No caption available")
            if load_success:
                return True
    else:
        st.write(f"No image references found in {data_source_name}")
    return False

# Helper function to try loading image from multiple sources and buckets
def try_load_image_from_multiple_sources(image_path, crawler_bucket, crawler_asset_filepaths):
    """Try to load an image from multiple bucket sources"""
    try:
        # Build list of buckets to try
        buckets_to_try = []
        if crawler_bucket and isinstance(crawler_bucket, str) and crawler_bucket.strip():
            buckets_to_try.append(crawler_bucket.strip())
        
        # Add default buckets
        buckets_to_try.extend([
            '72025182-c572-6ca6-770e-205857c78546',
            'scope3-prod'
        ])
        
        # Remove duplicates while preserving order
        buckets_to_try = list(dict.fromkeys(buckets_to_try))
        
        # Try different path variations
        path_variations = [image_path]
        if not image_path.startswith('artifacts/assets/'):
            path_variations.append(f"artifacts/assets/{image_path}")
        
        # Try enhanced path from crawler filepaths
        enhanced_path = get_image_path(None, None, image_path, crawler_asset_filepaths)
        if enhanced_path and enhanced_path not in path_variations:
            path_variations.append(enhanced_path)
        
        for bucket_name in buckets_to_try:
            for path_var in path_variations:
                try:
                    image = load_image_from_gcs(bucket_name, path_var, crawler_bucket)
                    if image is not None:
                        st.image(image)
                        return True
                except Exception:
                    continue
        
        st.error("Failed to load image from any source")
        return False
        
    except Exception as e:
        st.error(f"Error trying to load image: {str(e)}")
        return False

# Query BigQuery - supports both CSBS and Safe classifications
@st.cache_data(ttl=7200)  # Cache for 2 hours
def query_bigquery_cached(date, limit, classification_values):
    """
    Query using the unnested asset_classifications approach
    Returns individual frames with their captions and classification values
    """
    try:
        client = init_bigquery_client()
        
        # Handle classification values filter
        if isinstance(classification_values, list):
            if len(classification_values) == 1:
                where_clause = f"SAFE_CAST(JSON_VALUE(elem, '$.classification_value') AS INT64) = {classification_values[0]}"
            else:
                classification_list = ', '.join([str(val) for val in classification_values])
                where_clause = f"SAFE_CAST(JSON_VALUE(elem, '$.classification_value') AS INT64) IN ({classification_list})"
        else:
            where_clause = f"SAFE_CAST(JSON_VALUE(elem, '$.classification_value') AS INT64) = {classification_values}"
        
        # Add date filter if needed
        date_filter = f"AND DATE(t.classified_at) = '{date}'" if date else ""
        
        query = f"""
        SELECT 
            t.artifact_id, 
            t.classified_at, 
            off AS item_index, 
            JSON_VALUE(elem, '$.caption') AS caption, 
            SAFE_CAST(JSON_VALUE(elem, '$.classification_value') AS INT64) AS classification_value, 
            JSON_VALUE(elem, '$.filepath') AS filepath
        FROM `swift-catfish-337215.postgres_datastream_aee.public_artifact_common_sense_classification` AS t 
        JOIN UNNEST(JSON_QUERY_ARRAY(t.asset_classifications)) AS elem WITH OFFSET AS off 
        WHERE ARRAY_LENGTH(JSON_QUERY_ARRAY(t.asset_classifications)) > 0 
        {date_filter}
        AND {where_clause}
        ORDER BY t.classified_at DESC, artifact_id, off 
        LIMIT {limit}
        """
        
        df = client.query(query).to_dataframe()
        
        logger.debug({"rows": len(df), "date": date, "classification_values": classification_values}, 'loaded asset classifications data')
        return df
    except Exception as e:
        logger.error({"error": str(e)}, 'failed to load asset classifications data')
        raise e

# Function to get image path based on bucket structure
def get_image_path(bucket_name, json_path, image_identifier, crawler_filepaths=None):
    try:
        # For the new query structure, the filepath should be directly usable
        if isinstance(image_identifier, str):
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
        else:
            return None
    except Exception as e:
        st.error(f"Error constructing image path: {str(e)}")
        return None

# Function to read JSON from GCS
def read_json_from_gcs(bucket_name, json_path, crawler_output_bucket=None):
    try:
        client = init_gcs_client()
        
        # Try using crawler_output_bucket from metadata table first
        if crawler_output_bucket is not None and isinstance(crawler_output_bucket, str) and crawler_output_bucket.strip():
            bucket = client.bucket(crawler_output_bucket)
        else:
            bucket = client.bucket(bucket_name)
            
        blob = bucket.blob(json_path)

        # Check if blob exists
        if not blob.exists():
            st.error(f"JSON file not found: gs://{bucket.name}/{json_path}")
            return None

        content = blob.download_as_string()
        json_data = json.loads(content.decode('utf-8'))
        return json_data
    except Exception as e:
        st.error(f"Error loading JSON: {str(e)}")
        return None

# Function to load image from GCS
def load_image_from_gcs(bucket_name, image_path, crawler_output_bucket=None):
    try:
        client = init_gcs_client()
        
        # Try using crawler_output_bucket if provided, otherwise use default buckets
        buckets_to_try = []
        if crawler_output_bucket and isinstance(crawler_output_bucket, str) and crawler_output_bucket.strip():
            buckets_to_try.append(crawler_output_bucket.strip())
        
        # Add default buckets
        buckets_to_try.extend([bucket_name, '72025182-c572-6ca6-770e-205857c78546', 'scope3-prod'])
        
        # Remove duplicates
        buckets_to_try = list(dict.fromkeys(buckets_to_try))
        
        for bucket_name_try in buckets_to_try:
            try:
                bucket = client.bucket(bucket_name_try)
                blob = bucket.blob(image_path)

                # Check if blob exists
                if blob.exists():
                    image_bytes = blob.download_as_bytes()
                    image = Image.open(io.BytesIO(image_bytes))
                    return image
            except Exception:
                continue
        
        return None
    except Exception as e:
        st.error(f"Error loading image: {str(e)}")
        return None

# Function to detect language
def detect_language(text):
    try:
        return detect(text)
    except:
        return "unknown"

# Query BigQuery by Artifact ID for both CSBS and Safe
@st.cache_data(ttl=7200)  # Cache for 2 hours
def query_bigquery_by_artifact_id(artifact_id, classification_value=None):
    """
    Query BigQuery for a specific Artifact ID using the new unnested approach
    """
    try:
        client = init_bigquery_client()
        
        where_conditions = [f't.artifact_id = "{artifact_id}"']
        if classification_value is not None:
            where_conditions.append(f'SAFE_CAST(JSON_VALUE(elem, "$.classification_value") AS INT64) = {classification_value}')
        
        where_clause = " AND ".join(where_conditions)
        
        query = f"""
        SELECT 
            t.artifact_id, 
            t.classified_at, 
            off AS item_index, 
            JSON_VALUE(elem, '$.caption') AS caption, 
            SAFE_CAST(JSON_VALUE(elem, '$.classification_value') AS INT64) AS classification_value, 
            JSON_VALUE(elem, '$.filepath') AS filepath
        FROM `swift-catfish-337215.postgres_datastream_aee.public_artifact_common_sense_classification` AS t 
        JOIN UNNEST(JSON_QUERY_ARRAY(t.asset_classifications)) AS elem WITH OFFSET AS off 
        WHERE ARRAY_LENGTH(JSON_QUERY_ARRAY(t.asset_classifications)) > 0 
        AND {where_clause}
        ORDER BY t.classified_at DESC, artifact_id, off 
        LIMIT 50
        """
        
        df = client.query(query).to_dataframe()
        logger.debug({"rows": len(df), "artifact_id": artifact_id, "classification_value": classification_value}, 'loaded data by Artifact ID')
        return df
    except Exception as e:
        logger.error({"error": str(e)}, 'failed to load data by Artifact ID')
        raise e

# Function to display the main interface content
def display_main_interface():
    """Display the main interface for CSBS content review"""
    
    # Initialize session state
    if 'current_index' not in st.session_state:
        st.session_state.current_index = 0
    if 'data' not in st.session_state:
        st.session_state.data = None

    # Use session state variables
    current_index = st.session_state.current_index
    data = st.session_state.data

    # Page title
    st.title("Meta Caption and Scene Detection Review")
    st.markdown("*Review asset classifications below common sense floor*")

    # Filter controls
    st.markdown("### Data Filters")
    col1, col2, col3, col4 = st.columns(4)

    with col1:
        selected_date = st.date_input(
            "Select Date",
            value=datetime.now().date() - timedelta(days=1),
            max_value=datetime.now().date(),
            key="date"
        )

    with col2:
        limit_type = st.radio(
            "Sample Size Type:",
            ["Quick Select", "Custom"],
            horizontal=True,
            key="limit_type"
        )
        
        if limit_type == "Quick Select":
            limit_options = [1, 5, 10, 25, 50, 100, 200, 500]
            selected_limit = st.selectbox("Number of Records", limit_options, index=2, key="limit_quick")
        else:
            selected_limit = st.number_input(
                "Custom Sample Size", 
                min_value=1, 
                max_value=10000, 
                value=10, 
                step=1,
                key="limit_custom"
            )
            if selected_limit > 1000:
                st.warning("Large sample sizes may take longer to load")
            elif selected_limit > 100:
                st.info("Sample size > 100 may take a few extra seconds")

    with col3:
        # Classification value selector
        classification_options = [0, 100, "Any"]
        default_classification = 0  # Default to CSBS
        
        # Find the index for the default value
        default_index = classification_options.index(default_classification)
        
        selected_classification = st.selectbox(
            "Classification Value", 
            classification_options, 
            index=default_index,
            key="classification_filter"
        )

    with col4:
        if st.button("Clear Cache", key="clear_cache"):
            st.cache_data.clear()
            st.success("Cache cleared!")
    # Search section
    st.markdown("### Search Options")
    search_col1, search_col2, search_col3 = st.columns([2, 1, 1])

    with search_col1:
        artifact_id_input = st.text_input("Artifact ID (optional)", placeholder="e.g., meta:aWdfbWVkaWFfM3B2OjE4Mjc4MTMzMDU1MjYwMjU4", key="artifact_id")

    with search_col2:
        if artifact_id_input.strip():
            if selected_classification == "Any":
                st.info("Searching both CSBS and Safe frames")
            elif selected_classification == 0:
                st.info("Searching CSBS frames for Artifact ID")
            else:
                st.info("Searching Safe frames for Artifact ID")

    with search_col3:
        if st.button("Load Data", key="load_data"):
            if artifact_id_input.strip():
                # Search by Artifact ID
                try:
                    with st.spinner("Searching by Artifact ID..."):
                        search_classification = selected_classification if selected_classification != "Any" else None
                        loaded_data = query_bigquery_by_artifact_id(artifact_id_input.strip(), search_classification)
                        if len(loaded_data) > 0:
                            st.session_state.data = loaded_data
                            st.session_state.current_index = 0
                            data = loaded_data
                            current_index = 0
                            st.success(f"Found {len(loaded_data)} frame record(s)")
                        else:
                            classification_text = "any" if selected_classification == "Any" else f"classification {selected_classification}"
                            st.warning(f"No frame records found for Artifact ID: {artifact_id_input} with {classification_text}")
                except Exception as e:
                    st.error(f"Error searching by Artifact ID: {str(e)}")
            else:
                # Search by Date and Classification
                try:
                    with st.spinner("Loading asset classification data..."):
                        if selected_classification == "Any":
                            # Query both classifications separately and combine
                            st.info("Loading both CSBS (0) and Safe (100) classifications...")
                            
                            # Load CSBS data (classification_value = 0)
                            csbs_data = query_bigquery_cached(selected_date.strftime('%Y-%m-%d'), selected_limit // 2, 0)
                            
                            # Load Safe data (classification_value = 100)  
                            safe_data = query_bigquery_cached(selected_date.strftime('%Y-%m-%d'), selected_limit // 2, 100)
                            
                            # Combine and sort the results
                            if len(csbs_data) > 0 and len(safe_data) > 0:
                                loaded_data = pd.concat([csbs_data, safe_data], ignore_index=True)
                            elif len(csbs_data) > 0:
                                loaded_data = csbs_data
                            elif len(safe_data) > 0:
                                loaded_data = safe_data
                            else:
                                loaded_data = pd.DataFrame()
                            
                            # Sort by classified_at and limit
                            if len(loaded_data) > 0:
                                loaded_data = loaded_data.sort_values('classified_at', ascending=False).head(selected_limit)
                        else:
                            # Use single classification value
                            loaded_data = query_bigquery_cached(selected_date.strftime('%Y-%m-%d'), selected_limit, selected_classification)
                        
                        st.session_state.data = loaded_data
                        st.session_state.current_index = 0
                        data = loaded_data
                        current_index = 0
                        
                        classification_text = "CSBS" if selected_classification == 0 else "Safe" if selected_classification == 100 else "mixed"
                        st.success(f"Loaded {len(loaded_data)} {classification_text} frame records")
                except Exception as e:
                    st.error(f"Error loading data: {str(e)}")
                    st.error(f"Classification selected: {selected_classification}")
                    st.error(f"Date: {selected_date}")
                    st.error(f"Limit: {selected_limit}")

    # Check if data is loaded
    if data is None or len(data) == 0:
        st.info("Please click 'Load Data' to start reviewing content.")
        return
    
    # Get current item based on current index
    current_item = data.iloc[current_index].to_dict()

    # Navigation controls
    st.markdown("### Navigation")
    col1, col2, col3, col4 = st.columns(4)

    with col1:
        if st.button("Previous", key="prev"):
            if st.session_state.current_index > 0:
                st.session_state.current_index -= 1
            st.rerun()

    with col2:
        if st.button("Next", key="next"):
            if st.session_state.current_index < len(data) - 1:
                st.session_state.current_index += 1
            st.rerun()

    with col3:
        st.write(f"Record {st.session_state.current_index + 1} of {len(data)}")

    with col4:
        if len(data) > 0:
            jump_to = st.number_input("Jump to record", min_value=1, max_value=len(data), value=st.session_state.current_index + 1, key="jump")
            if jump_to != st.session_state.current_index + 1:
                st.session_state.current_index = jump_to - 1
                st.rerun()

    # Display metadata
    st.markdown('<div class="section">', unsafe_allow_html=True)
    st.markdown("### Metadata")
    
    # Metadata display
    full_artifact_id = current_item.get('artifact_id', 'N/A')
    classification = current_item.get('classification_value', 'N/A')
    item_index = current_item.get('item_index', 'N/A')
    filepath = current_item.get('filepath', 'N/A')
    
    col1, col2, col3 = st.columns(3)
    with col1:
        st.write("Artifact ID:", full_artifact_id)
        st.write("Item Index:", item_index)
        st.write("Filepath:", filepath)
    with col2:
        classification_value_display = current_item.get('classification_value', 'N/A')
        if classification_value_display == 0:
            st.markdown('Classification Value: <span style="color: red; font-weight: bold; font-size: 18px;">Below Common Sense Floor (CSBS)</span>', unsafe_allow_html=True)
        elif classification_value_display == 100:
            st.markdown('Classification Value: <span style="color: green; font-weight: bold; font-size: 18px;">Safe</span>', unsafe_allow_html=True)
        else:
            st.markdown(f'Classification Value: <span style="font-weight: bold; font-size: 18px;">{classification_value_display}</span>', unsafe_allow_html=True)
        st.write("Classified At:", current_item.get('classified_at', 'N/A'))
    with col3:
        st.markdown(f'**Content Type:** <span style="font-weight: bold; font-size: 16px; color: #1f77b4;">Asset Frame</span>', unsafe_allow_html=True)
    st.markdown('</div>', unsafe_allow_html=True)

    st.markdown("<hr style='margin: 0; padding: 0;'>", unsafe_allow_html=True)

    # Main content area with two columns
    main_col1, main_col2 = st.columns([1, 1])

    with main_col1:
        st.markdown('<div class="section">', unsafe_allow_html=True)
        st.markdown("### Frame Image")
        
        try:
            filepath = current_item.get('filepath')
            existing_caption = current_item.get('caption', 'No caption available')
            
            if filepath and isinstance(filepath, str) and filepath.strip():
                st.markdown("#### Current Frame")
                
                # Try to load the image with existing caption only
                load_success = try_load_image_with_caption(
                    filepath, 
                    None,
                    None,
                    existing_caption
                )
                
                if not load_success:
                    st.error(f"Could not load frame: {filepath}")
                    st.info("This may be normal if the image file has been moved or deleted from GCS.")
            else:
                st.error("No filepath available for this frame")
                
        except Exception as e:
            st.error(f"Error loading frame image: {str(e)}")
        
        st.markdown('</div>', unsafe_allow_html=True)

    with main_col2:
        st.markdown('<div class="section">', unsafe_allow_html=True)
        st.markdown("### Frame Content")
        try:
            # Display frame caption
            caption = current_item.get('caption', 'No caption available')
            if caption and caption != 'No caption available':
                st.markdown("**Frame Caption:**")
                st.write(caption)
                
                # Add translation for non-English content
                try:
                    detected_lang = detect(caption)
                    if isinstance(detected_lang, str) and detected_lang != 'en' and detected_lang != 'unknown':
                        translator = init_translator()
                        translation = translator.translate(caption, dest='en')
                        st.markdown("**Translation:**")
                        st.info(f"({detected_lang} → en): {translation.text}")
                except Exception as e:
                    pass
                st.markdown("---")
            else:
                st.info("No caption available for this frame")
            
            # Display other frame metadata
            st.markdown("**Frame Metadata:**")
            st.write(f"Classification Value: {current_item.get('classification_value', 'N/A')}")
            st.write(f"Classified At: {current_item.get('classified_at', 'N/A')}")
            st.write(f"Item Index: {current_item.get('item_index', 'N/A')}")
            
        except Exception as e:
            st.error(f"Error parsing frame content: {str(e)}")
        st.markdown('</div>', unsafe_allow_html=True)

    # Add a horizontal line for separation
    st.markdown("<hr style='margin: 20px 0;'>", unsafe_allow_html=True)

    # Caption Audit Section - Original captions only
    st.markdown("### Caption Audit")
    
    # Get current frame caption for audit
    current_frame_caption = current_item.get('caption', 'No caption available')
    
    # Show original caption only
    caption_col1, caption_col2 = st.columns([2, 1])
    
    with caption_col1:
        st.markdown("**Current Frame Caption:**")
        st.text_area(
            "Original caption:", 
            value=current_frame_caption, 
            height=80, 
            disabled=True,
            key="caption_display"
        )
    
    with caption_col2:
        st.markdown("**Caption Audit Questions:**")
        
        # Caption accuracy
        caption_accuracy = st.radio(
            "How accurate is this caption?",
            ["Very Accurate", "Mostly Accurate", "Partially Accurate", "Inaccurate"],
            index=1,
            key="caption_accuracy"
        )
        
        # Caption completeness
        caption_completeness = st.radio(
            "How complete is this caption?",
            ["Very Complete", "Mostly Complete", "Partially Complete", "Incomplete"],
            index=1,
            key="caption_completeness"
        )
        
        # Caption relevance
        caption_relevance = st.radio(
            "How relevant is this caption?",
            ["Very Relevant", "Mostly Relevant", "Partially Relevant", "Not Relevant"],
            index=1,
            key="caption_relevance"
        )
    
    # Additional caption feedback
    st.markdown("**Additional Caption Feedback:**")
    caption_feedback_col1, caption_feedback_col2 = st.columns(2)
    
    with caption_feedback_col1:
        caption_issues = st.multiselect(
            "Select any issues with this caption:",
            [
                "Missing objects/people",
                "Wrong object description",
                "Missing actions/activities", 
                "Wrong scene description",
                "Missing text/overlays",
                "Inappropriate content described",
                "Too generic/vague",
                "Grammar/spelling errors",
                "Other"
            ],
            key="caption_issues"
        )
    
    with caption_feedback_col2:
        improved_caption = st.text_area(
            "Suggest improved caption (optional):",
            placeholder="Write a better caption if needed...",
            height=80,
            key="improved_caption"
        )
    
    # Overall caption quality score
    st.markdown("**Overall Caption Quality Score:**")
    caption_quality_score = st.slider(
        "Rate overall caption quality (1-10):",
        min_value=1,
        max_value=10,
        value=5,
        key="caption_quality_score"
    )
    
    st.markdown("<hr style='margin: 20px 0;'>", unsafe_allow_html=True)

    # Create three columns for correction sections
    corr_col1, corr_col2, corr_col3 = st.columns(3)

    with corr_col1:
        st.markdown('<div class="section">', unsafe_allow_html=True)
        st.markdown("### Data Collection")
        st.write("**Frame Data Collection Quality**")
        data_collection_quality = st.radio(
            "Evaluate the quality of frame data collection:",
            ["Bad (0)", "Good (1)"],
            index=0,
            key="data_quality"
        )
        st.markdown('</div>', unsafe_allow_html=True)

    with corr_col2:
        st.markdown('<div class="section">', unsafe_allow_html=True)
        st.markdown("### Classification Correction")
        st.write("**Frame Classification Checking**")
        
        # Dynamic options based on the actual content's classification
        current_classification = current_item.get('classification_value', 'N/A')
        if current_classification == 0:
            classification_options = ["Correct - Is CSBS", "Incorrect - Should be Safe"]
        elif current_classification == 100:
            classification_options = ["Correct - Is Safe", "Incorrect - Should be CSBS"]
        else:
            classification_options = ["Correct", "Incorrect"]  # Fallback
        
        classification_check = st.radio(
            "Select the correct classification:",
            classification_options,
            index=0,
            key="classification"
        )
        st.markdown('</div>', unsafe_allow_html=True)

    with corr_col3:
        st.markdown('<div class="section">', unsafe_allow_html=True)
        st.markdown("### Caption Quality")
        st.write("**Frame Caption Quality**")
        image_caption_quality = st.radio(
            "Evaluate the quality of frame caption:",
            ["Bad (0)", "Good (1)"],
            index=0,
            key="caption_quality"
        )
        st.markdown('</div>', unsafe_allow_html=True)

    # Add buttons directly below the classification section
    st.markdown("<br>", unsafe_allow_html=True)
    button_col1, button_col2 = st.columns(2)

    with button_col1:
        if st.button("Add Correction", key="add_correction"):
            try:
                # Determine corrected classification based on user selection
                original_classification = current_item.get('classification_value')
                if "Should be Safe" in classification_check:
                    corrected_classification = 100
                elif "Should be CSBS" in classification_check:
                    corrected_classification = 0
                else:
                    corrected_classification = original_classification  # No change
                
                # Determine page type based on original classification
                page_type = "Asset Frame CSBS" if original_classification == 0 else "Asset Frame Safe"
                
                correction = {
                    'artifact_id': current_item.get('artifact_id'),
                    'item_index': current_item.get('item_index'),
                    'filepath': current_item.get('filepath'),
                    'original_classification': original_classification,
                    'page_type': page_type,
                    'corrected_classification': corrected_classification,
                    'correction_value': classification_check,
                    'data_collection_quality': data_collection_quality,
                    'classification_check': classification_check,
                    'image_caption_quality': image_caption_quality,
                    'content_type': 'asset_frame',
                    'timestamp': datetime.now().isoformat(),
                    # Caption audit data
                    'current_frame_caption': current_frame_caption,
                    'caption_accuracy': caption_accuracy,
                    'caption_completeness': caption_completeness,
                    'caption_relevance': caption_relevance,
                    'caption_issues': ', '.join(caption_issues) if caption_issues else 'None',
                    'improved_caption': improved_caption.strip() if improved_caption.strip() else 'None',
                    'caption_quality_score': caption_quality_score,
                }
                st.session_state.corrections.append(correction)
                st.success("Frame correction added!")
                
                # Auto-advance to next record
                if st.session_state.current_index < len(data) - 1:
                    st.session_state.current_index += 1
                    st.rerun()
                else:
                    st.info("Reached end of dataset!")
            except Exception as e:
                st.error(f"Error adding correction: {str(e)}")

    with button_col2:
        if st.button("Save Corrections", key="save_corrections"):
            if st.session_state.corrections:
                try:
                    corrections_df = pd.DataFrame(st.session_state.corrections)
                    st.download_button(
                        label="Download Frame Corrections CSV",
                        data=corrections_df.to_csv(index=False),
                        file_name=f"asset_frame_corrections_CSBS_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv",
                        mime="text/csv",
                        key="download"
                    )
                    st.success(f"Saved {len(st.session_state.corrections)} frame corrections!")
                except Exception as e:
                    st.error(f"Error saving corrections: {str(e)}")
            else:
                st.warning("No corrections to save")

# Initialize session state
if 'corrections' not in st.session_state:
    st.session_state.corrections = []

# Set page configuration
st.set_page_config(
    page_title="Meta Caption and Scene Detection Review",
    page_icon="🔍",
    layout="wide"
)

# Sidebar for session stats
st.sidebar.title("🔍 Meta Caption Review")

# Display corrections count in sidebar
if st.session_state.corrections:
    st.sidebar.markdown("---")
    st.sidebar.markdown("### Session Stats")
    st.sidebar.info(f"Total frame corrections: {len(st.session_state.corrections)}")

# Main content
display_main_interface()