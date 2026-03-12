import os
import threading
import logging
import inspect
from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.pool import NullPool

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

load_dotenv()

class DBConnection:
    _engine = None
    _lock = threading.RLock()

    def __init__(self):
        pass

    def create_db_connection(self):
        """
        Returns an existing engine or creates one if not initialized.
        Uses pool_pre_ping to avoid stale connections.
        Logs the file and function calling this method.
        """
        with DBConnection._lock:
            if DBConnection._engine is None:
                user = os.getenv('DB_USER')
                password = os.getenv('DB_PASSWORD')
                host = os.getenv('DB_HOST')
                port = os.getenv('DB_PORT')
                database = os.getenv('DB_NAME')

                connection_string = f'mysql+pymysql://{user}:{password}@{host}:{port}/{database}'

                # Log the file and function that called this
                caller_frame = inspect.stack()[1]
                caller_file = caller_frame.filename
                caller_function = caller_frame.function
                logger.info(f"Creating new database engine, called from {caller_file}, function: {caller_function}")

                DBConnection._engine = create_engine(
                    connection_string,
                    echo=False,
                    pool_pre_ping=True,
                    poolclass=NullPool,
                )

                logger.info("Created new database engine")

            return DBConnection._engine