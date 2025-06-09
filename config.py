import os
from dotenv import load_dotenv

from logger import logger

_logger = logger.child("config")

class Config:
    _instance = None
    buckets   = {}
    is_dev    = False
    is_prod   = True
    env       = None
    # singleton pattern
    def __new__(cls) -> 'Config':
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialize()
        return cls._instance

    def _initialize(self):
        self.buckets = {}
        self.project_id = os.getenv('PROJECT_ID', 'scope3-dev')

        self.is_dev = self.project_id == 'scope3-dev'
        self.is_prod = self.project_id == 'swift-catfish-337215'
        self.env = os.getenv('ENVIRONMENT', None)

        if self.is_dev and os.path.exists('.env'):
            load_dotenv('.env')

        research_bucket = os.getenv('RESEARCH_BUCKET')
        meta_brand_safety_output_bucket = os.getenv('META_BRAND_SAFETY_OUTPUT_BUCKET')
        checking_bucket = os.getenv('CHECKING_BUCKET')

        if not research_bucket:
            raise ValueError('RESEARCH_BUCKET environment variable is not set')
        if not meta_brand_safety_output_bucket:
            raise ValueError('META_BRAND_SAFETY_OUTPUT_BUCKET environment variable is not set')
        if not checking_bucket:
            raise ValueError('CHECKING_BUCKET environment variable is not set')

        _logger.info({
            "project_id": self.project_id,
            "is_dev": self.is_dev,
            "is_prod": self.is_prod,
            "env": self.env,
            "research_bucket": research_bucket,
            "meta_brand_safety_output_bucket": meta_brand_safety_output_bucket,
            "checking_bucket": checking_bucket
        }, "config initialized")

        self.buckets['research'] = research_bucket
        self.buckets['test-artifacts'] = meta_brand_safety_output_bucket
        self.buckets['checking'] = checking_bucket

    @classmethod
    def get_instance(cls) -> 'Config':
        return cls()

config = Config.get_instance()
