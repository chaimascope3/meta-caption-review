FROM python:3.11-slim

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y \
    build-essential \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements first to leverage Docker cache
COPY requirements.txt .

# Install uv and use it to install requirements
RUN curl -LsSf https://astral.sh/uv/install.sh | bash && \
    /root/.local/bin/uv pip install --system --no-cache -r requirements.txt
ENV PATH="/root/.local/bin:${PATH}"

# Copy the rest of the application
COPY . .

# Expose the port Streamlit runs on
ENV PORT=8501
EXPOSE 8501

# Set environment variables
ENV PYTHONUNBUFFERED=1

# Command to run the application
CMD ["streamlit", "run", "app.py", "--server.port=8501", "--server.address=0.0.0.0"] 
