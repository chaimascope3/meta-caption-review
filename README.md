# Multimodal Content Labeling Interface

A Streamlit-based interface for reviewing and correcting classification results for multimodal content (images and text).

## Features

- Review and correct classification results for multimodal content
- View images and associated text content
- Evaluate classification results and reasoning
- Support for multiple languages
- Integration with Google Cloud Storage

## Prerequisites

- Python 3.9 or higher (recommended: Python 3.11)
- Google Cloud credentials configured
- Access to Google Cloud Storage buckets

## Installation

1. Clone the repository:
```bash
git clone https://github.com/yourusername/interface-labels.git
cd interface-labels
```

2. Create and activate a virtual environment:
```bash
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

3. Install dependencies:
```bash
pip install -r requirements.txt
```
(Optional: For faster installs, you can use [uv](https://github.com/astral-sh/uv): `uv pip install -r requirements.txt`)

4. Make a .env file:
```bash
cp .env.template .env
```

The defaults should suffice for local development. If you need to customize the settings, edit the .env file. These values will be loaded via `config.py`.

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

## Docker Deployment

1. Build the Docker image:
```bash
docker build -t interface-labels .
```

2. Run the container:
```bash
docker run -p 8501:8501 -e GOOGLE_APPLICATION_CREDENTIALS=/path/to/credentials.json interface-labels
```

## Project Structure

```
interface-labels/
├── app.py              # Main application file
├── requirements.txt    # Python dependencies
├── setup.py           # Package configuration
├── Dockerfile         # Docker configuration
├── .dockerignore      # Docker ignore file
├── README.md          # Project documentation
├── outputs/           # Output directory
└── sample_images/     # Sample images directory
```

## Configuration

The application requires two Google Cloud Storage buckets:
- Source bucket: Contains the CSV files with classification results
- Target bucket: Contains the JSON files and images

Configure these in the sidebar of the application.

## License

This is a private project. All rights reserved.
