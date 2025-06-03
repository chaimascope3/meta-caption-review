# Multimodal Content Labeling Interface

A Streamlit-based interface for labeling multimodal content (text and images) and checking our classification results .

## Features

- Clean and intuitive interface for viewing content
- Easy navigation between items
- Progress tracking
- Label selection and saving
- Support for text and image content

## Setup

1. Install the required dependencies:
```bash
uv pip install -r requirements.txt
```

2. Create a `sample_images` directory and add your images:
```bash
mkdir sample_images
```

3. Run the Streamlit app:
```bash
streamlit run app.py
```

## Usage

1. The interface will show one content item at a time
2. Use the sidebar to navigate between items
3. Select a label for the current content
4. Click 'Save Label' to store your selection
5. Use the progress bar to track your progress

## Customization

To use your own data:
1. Modify the `load_sample_data()` function in `app.py`
2. Update the image paths to point to your actual images
3. Adjust the label options in the radio button if needed

## Data Structure

Each content item should have the following structure:
```python
{
    "id": "unique_id",
    "text": "text content",
    "image_path": "path/to/image.jpg",
    "label": None  # Will be filled with user selection
}
```