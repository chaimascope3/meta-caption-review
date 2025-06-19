# Below Common Sense Floor Checking Interface

A Streamlit-based interface for reviewing and correcting moderation results of our below common sense floor layer

## Features

- Review and correct classification results for multimodal content
- View images and associated text content with automatic translation
- Evaluate classification results and data collection quality
- Support for multiple languages with automatic translation
- Integration with BigQuery for data querying
- Search by Artifact ID or date range
- Export corrections to CSV

## Prerequisites

- Python 3.9 or higher (recommended: Python 3.11)
- Google Cloud credentials configured
- Access to BigQuery and Google Cloud Storage

## Installation

1. Clone the repository:
```bash
git clone <repository-url>
cd interface-bcsf
```

2. Create and activate a virtual environment:
```bash
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

3. Install dependencies:
```bash
# Using pip
pip install -r requirements.txt

# Or using uv for faster installs
uv pip install -r requirements.txt
```

4. Create a .env file with your configuration:
```bash
# Project configuration
PROJECT_ID=scope3-dev
ENVIRONMENT=development

# Bucket configurations
RESEARCH_BUCKET=your-research-bucket-name
META_BRAND_SAFETY_OUTPUT_BUCKET=your-meta-brand-safety-bucket-name
CHECKING_BUCKET=your-checking-bucket-name
```

## Usage

1. Set up your Google Cloud credentials:
```bash
export GOOGLE_APPLICATION_CREDENTIALS="path/to/your/credentials.json"
```

2. Run the application:
```bash
streamlit run app.py
```

3. Open your browser and navigate to `http://localhost:8501`

## Features

### Search Options
- **Date-based Search**: Query content by date, limit, and classification value
- **Artifact ID Search**: Direct lookup of specific content by Artifact ID
- **Classification Filtering**: Filter by Safe (0), Below Common Sense Floor (1), or Any

### Content Review
- **Image Display**: View images from multiple bucket sources
- **Text Content**: Display original text with automatic translation for non-English content
- **Image Captions**: Show image captions (English only)
- **Metadata**: View artifact ID, language, classification value, and timestamps

### Correction System
- **Data Collection Quality**: Evaluate data collection quality (Good/Bad)
- **Classification Correction**: Correct classifications (Floor/Not Floor)
- **Export Functionality**: Download corrections as CSV

## Project Structure

```
interface-bcsf/
├── app.py              # Main application file
├── requirements.txt    # Python dependencies
├── config.py          # Configuration management
├── logger.py          # Logging configuration
├── README.md          # Project documentation
├── .env               # Environment variables (create this)
├── .gitignore         # Git ignore file
├── input/             # Input data directory
│   └── BCSF_output.csv # Example input data
└── outputs/           # Output directory
```

## Configuration

The application requires:
- **BigQuery Access**: For querying classification data
- **Google Cloud Storage**: For accessing images and assets
- **Environment Variables**: Configured in `.env` file

## Local Development

This project is designed for local development only. To run:

1. Ensure you have the required Google Cloud permissions
2. Set up your `.env` file with the correct bucket names
3. Run `streamlit run app.py`
4. Access the interface at `http://localhost:8501`

## License

This is a private project. All rights reserved.
