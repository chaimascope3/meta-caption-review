from setuptools import setup, find_packages

setup(
    name="interface-labels",
    version="0.1.0",
    packages=find_packages(),
    install_requires=[
        "streamlit==1.32.0",
        "Pillow==10.1.0",
        "pandas==2.0.3",
        "numpy==1.26.4",
        "google-cloud-storage==2.14.0",
        "langdetect==1.0.9",
    ],
    python_requires=">=3.8",
    author="Christophe Bourgoin",
    description="A Streamlit interface for multimodal content labeling",
    long_description=open("README.md").read(),
    long_description_content_type="text/markdown",
) 