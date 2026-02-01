"""
Database migrations for PictoPy.

This module handles schema migrations and index creation for performance optimization.
Run migrations on application startup to ensure indexes exist.

Design Principles:
- Idempotent: Safe to run multiple times (IF NOT EXISTS)
- Non-blocking: Uses CREATE INDEX which doesn't lock reads
- Backward compatible: Adds new capabilities without breaking existing queries
"""

import sqlite3
from typing import List, Tuple
from app.config.settings import DATABASE_PATH
from app.logging.setup_logging import get_logger

logger = get_logger(__name__)


# Index definitions: (index_name, table_name, columns, is_unique)
PERFORMANCE_INDEXES: List[Tuple[str, str, str, bool]] = [
    # Images table - most queried table
    ("idx_images_folder_id", "images", "folder_id", False),
    ("idx_images_isTagged", "images", "isTagged", False),
    ("idx_images_isFavourite", "images", "isFavourite", False),
    ("idx_images_path", "images", "path", False),  # For path lookups and sorting
    
    # Composite index for common filter combinations
    ("idx_images_folder_tagged", "images", "folder_id, isTagged", False),
    
    # Image classes junction table - critical for tag queries
    ("idx_image_classes_image_id", "image_classes", "image_id", False),
    ("idx_image_classes_class_id", "image_classes", "class_id", False),
    
    # Faces table - for clustering operations
    ("idx_faces_image_id", "faces", "image_id", False),
    ("idx_faces_cluster_id", "faces", "cluster_id", False),
    
    # Face clusters
    ("idx_face_clusters_cluster_id", "face_clusters", "cluster_id", False),
    
    # Folders
    ("idx_folders_path", "folders", "path", False),
    
    # Albums
    ("idx_album_images_album_id", "album_images", "album_id", False),
    ("idx_album_images_image_path", "album_images", "image_path", False),
]


def _connect() -> sqlite3.Connection:
    """Create database connection with foreign key support."""
    conn = sqlite3.connect(DATABASE_PATH)
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _index_exists(cursor: sqlite3.Cursor, index_name: str) -> bool:
    """Check if an index already exists."""
    cursor.execute(
        "SELECT 1 FROM sqlite_master WHERE type='index' AND name=?",
        (index_name,)
    )
    return cursor.fetchone() is not None


def _table_exists(cursor: sqlite3.Cursor, table_name: str) -> bool:
    """Check if a table exists."""
    cursor.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
        (table_name,)
    )
    return cursor.fetchone() is not None


def run_migrations() -> dict:
    """
    Run all database migrations.
    
    Returns:
        dict with migration results: {
            "indexes_created": int,
            "indexes_skipped": int,
            "errors": List[str]
        }
    """
    conn = _connect()
    cursor = conn.cursor()
    
    results = {
        "indexes_created": 0,
        "indexes_skipped": 0,
        "errors": []
    }
    
    try:
        for index_name, table_name, columns, is_unique in PERFORMANCE_INDEXES:
            # Skip if table doesn't exist yet
            if not _table_exists(cursor, table_name):
                logger.debug(f"Table {table_name} doesn't exist, skipping index {index_name}")
                results["indexes_skipped"] += 1
                continue
            
            # Skip if index already exists
            if _index_exists(cursor, index_name):
                logger.debug(f"Index {index_name} already exists")
                results["indexes_skipped"] += 1
                continue
            
            # Create the index
            try:
                unique_clause = "UNIQUE" if is_unique else ""
                sql = f"CREATE {unique_clause} INDEX IF NOT EXISTS {index_name} ON {table_name} ({columns})"
                cursor.execute(sql)
                logger.info(f"Created index: {index_name} on {table_name}({columns})")
                results["indexes_created"] += 1
            except sqlite3.Error as e:
                error_msg = f"Failed to create index {index_name}: {e}"
                logger.error(error_msg)
                results["errors"].append(error_msg)
        
        conn.commit()
        
        if results["indexes_created"] > 0:
            logger.info(f"Migration complete: {results['indexes_created']} indexes created")
        
    except Exception as e:
        logger.error(f"Migration failed: {e}")
        results["errors"].append(str(e))
        conn.rollback()
    finally:
        conn.close()
    
    return results


def analyze_tables() -> None:
    """
    Run ANALYZE on all tables to update query planner statistics.
    Call this after bulk imports for optimal query performance.
    """
    conn = _connect()
    try:
        conn.execute("ANALYZE")
        conn.commit()
        logger.info("Database statistics updated (ANALYZE complete)")
    except Exception as e:
        logger.error(f"ANALYZE failed: {e}")
    finally:
        conn.close()


def get_index_stats() -> List[dict]:
    """
    Get information about existing indexes for debugging.
    
    Returns:
        List of dicts with index information
    """
    conn = _connect()
    cursor = conn.cursor()
    
    try:
        cursor.execute("""
            SELECT name, tbl_name, sql 
            FROM sqlite_master 
            WHERE type='index' AND sql IS NOT NULL
            ORDER BY tbl_name, name
        """)
        
        return [
            {"name": row[0], "table": row[1], "sql": row[2]}
            for row in cursor.fetchall()
        ]
    finally:
        conn.close()
