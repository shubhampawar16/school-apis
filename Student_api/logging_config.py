import logging
from logging.handlers import TimedRotatingFileHandler
import os
from pythonjsonlogger import jsonlogger
from dotenv import load_dotenv

load_dotenv()

# Create logs directory if it doesn't exist
LOGS_DIR = os.getenv("LOGS_DIR", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'logs'))
if not os.path.exists(LOGS_DIR):
    os.makedirs(LOGS_DIR)

# --- Formatter ---
formatter = jsonlogger.JsonFormatter(
    '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

# --- Handlers ---
def create_handler(log_file):
    handler = TimedRotatingFileHandler(
        os.path.join(LOGS_DIR, log_file),
        when='midnight',
        backupCount=30,
        encoding='utf-8',
        delay=False
    )
    handler.setFormatter(formatter)
    return handler

# --- Loggers ---
def get_logger(name, log_file, level=logging.INFO):
    logger = logging.getLogger(name)
    logger.setLevel(level)
    
    # Avoid adding handlers multiple times
    if not logger.handlers:
        handler = create_handler(log_file)
        logger.addHandler(handler)
        
    return logger

api_logger = get_logger('api', 'api.log')
db_logger = get_logger('db', 'db.log')
security_logger = get_logger('security', 'security.log')
error_logger = get_logger('error', 'error.log', level=logging.ERROR)
